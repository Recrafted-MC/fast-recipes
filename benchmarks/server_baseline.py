#!/usr/bin/env python3
"""Measure inventory crafting on a dedicated Fabric 26.3 baseline."""

import argparse
import hashlib
from itertools import chain, combinations_with_replacement, islice
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import threading
import time
from uuid import uuid4

HERE = Path(__file__).resolve().parent
TOOLING = HERE.parents[1] / "mc-tooling"
sys.path[:0] = [str(TOOLING / "mc-testkit"), str(TOOLING / "mc-lab")]

from mc_lab import __version__ as lab_version
from mc_lab.cpu import ServerThread
from mc_lab.host import (cpu_busy_percent, cpu_thread_siblings, read_cpu_counters, snapshot_host,
                         wait_for_quiet_cpu_core, wait_for_quiet_host)
from mc_lab.profile import LabConfig, apply_gamerules
from mc_testkit.bot import Bot
from mc_testkit.protocol import PacketIds, Writer
from mc_testkit.server import ServerProcess

INPUT_COUNT = 64
HEAVY_COUNT = 10_000
MISS_SWAPS = 32
COLORS = (
    "white", "orange", "magenta", "light_blue", "yellow", "lime", "pink", "gray",
    "light_gray", "cyan", "purple", "blue", "brown", "green", "red", "black",
)
BLOCKS = tuple(f"minecraft:{color}_concrete" for color in COLORS)


def read_stack_prefix(reader):
    """Read count and item registry ID; leave component payload untouched."""
    count = reader.varint()
    if count < 0:
        raise ValueError("Negative item count")
    return (reader.varint() if count else None, count)


def read_simple_container(reader):
    """Decode a prefix of a full snapshot, stopping at an opaque component patch.

    The first stack (crafting result) is always observable. Do not guess the
    lengths of arbitrary data component codecs or retain stale tail slots.
    """
    size = reader.varint()
    if not 1 <= size <= 256:
        raise ValueError(f"Unexpected crafting container size: {size}")
    slots = {}
    for slot in range(size):
        stack = read_stack_prefix(reader)
        slots[slot] = stack
        if stack[1]:
            added, removed = reader.varint(), reader.varint()
            if added or removed:
                break
    return slots


class InventoryClient(Bot):
    """Observe inventory state IDs and send vanilla clicks with an empty prediction map."""

    container_id = 0
    inventory_state = None
    inventory_updates = 0
    result_updates = 0
    result_count = 0
    nonempty_results = 0
    full_content_updates = 0
    full_result_updates = 0
    slot_stacks = None
    item_ids = None
    trace_workload = False

    def enable_inventory_tracking(self, packets_path):
        registries = json.loads(packets_path.with_name("registries.json").read_text())
        self.item_ids = {name: entry["protocol_id"] for name, entry in
                         registries["minecraft:item"]["entries"].items()}
        self.slot_stacks = {}

    @property
    def result_observations(self):
        return self.result_updates + self.full_result_updates

    def hotbar_zero(self):
        return 37 if self.container_id else 36

    def await_stack(self, slot, stack):
        self.wait_for(lambda _: self.slot_stacks.get(slot) == stack, 10,
                      f"receive exact stack {stack} in menu slot {slot}")

    def _update_inventory(self, state_id: int, result: int | None = None,
                          *, snapshot=False, slots=None) -> None:
        def set_state(_):
            self.inventory_state = state_id
            self.inventory_updates += 1
            if snapshot:
                self.full_content_updates += 1
            if slots is not None:
                if snapshot:
                    self.slot_stacks = slots
                else:
                    self.slot_stacks.update(slots)
            if result is not None:
                self.result_count = result
                if snapshot:
                    self.full_result_updates += 1
                else:
                    self.result_updates += 1
                    self.nonempty_results += int(result != 0)

        self._update(set_state)

    def _play_container_set_slot(self, reader):
        if reader.varint() == self.container_id:
            state_id = reader.varint()
            slot = struct.unpack(">h", reader.take(2))[0]
            if self.slot_stacks is None:
                self._update_inventory(state_id, reader.varint() if slot == 0 else None)
            else:
                stack = read_stack_prefix(reader)
                self._update_inventory(state_id, stack[1] if slot == 0 else None,
                                       slots={slot: stack})

    def _play_container_set_content(self, reader):
        if reader.varint() == self.container_id:
            state_id = reader.varint()
            if self.slot_stacks is None:
                self._update_inventory(state_id, snapshot=True)
            else:
                slots = read_simple_container(reader)
                self._update_inventory(state_id, slots[0][1], snapshot=True, slots=slots)

    def _play_open_screen(self, reader):
        container_id = reader.varint()

        def open_screen(_):
            self.container_id = container_id
            self.inventory_state = None
            if self.slot_stacks is not None:
                self.slot_stacks = {}

        self._update(open_screen)

    def open_crafting_table(self, server: ServerProcess) -> None:
        server.rcon("setblock 0 199 0 minecraft:stone")
        server.rcon("setblock 0 200 1 minecraft:crafting_table")
        teleports = self.state.teleports
        server.rcon(f"tp {self.name} 0.5 200 0.5 0 0")
        self.wait_for(lambda state: state.teleports > teleports, 10, "teleport next to the table")
        # Main hand, block (0, 200, 1), north face and hit offsets, then sequence.
        packet = (Writer().varint(0).long((1 << 12) | 200).varint(2)
                  .float(0.5).float(0.5).float(0.0).raw(b"\0\0").varint(1).bytes())
        self._send("play", "use_item_on", packet)
        self.wait_for(lambda _: self.container_id != 0 and self.inventory_state is not None,
                      10, "open the crafting table")

    def four_slot_grid(self) -> tuple[int, ...]:
        return (1, 2, 4, 5) if self.container_id else (1, 2, 3, 4)

    def click(self, slot: int, button: int, action: int) -> None:
        if self.inventory_state is None:
            raise RuntimeError("Player inventory has no server-provided state ID")
        if self.trace_workload:
            print(json.dumps({"workload_click": {"menu": self.container_id,
                "state": self.inventory_state, "slot": slot, "button": button,
                "action": action, "result": self.result_count,
                "observations": self.result_observations}}), flush=True)
        packet = (Writer().varint(self.container_id).varint(self.inventory_state)
                  .raw(struct.pack(">hb", slot, button)).varint(action)
                  .varint(0).raw(b"\0").bytes())
        self._send("play", "container_click", packet)

    def await_update(self, after: int) -> None:
        self.wait_for(lambda _: self.inventory_updates > after, 10, "receive an inventory update")

    def await_result(self, after: int, count: int | None = None) -> None:
        self.wait_for(lambda _: self.result_observations > after and (count is None or self.result_count == count),
                      10, "receive the expected crafting result")


def install_heavy_pack(world: Path, dataset: str) -> str:
    pack = world / "datapacks" / "fast-recipes-heavy"
    recipes = pack / "data" / "fast_recipes_load" / "recipe"
    recipes.mkdir(parents=True)
    digest = hashlib.sha256()
    meta = json.dumps({"pack": {"description": "Fast Recipes deterministic load fixture",
                                "min_format": [121, 0], "max_format": [121, 0]}})
    (pack / "pack.mcmeta").write_text(meta, encoding="utf-8")
    digest.update(meta.encode())
    if dataset == "dense-pivot":
        fillers = BLOCKS + tuple(f"minecraft:{color}_{material}"
                                 for material in ("terracotta", "wool") for color in COLORS)
        combinations = (("minecraft:oak_planks", *rest) for rest in combinations_with_replacement(fillers, 3))
    elif dataset == "same-slots":
        extra = tuple(f"minecraft:{color}_terracotta" for color in
                      ("white", "orange", "magenta", "light_blue", "yellow", "lime", "pink", "gray"))
        combinations = combinations_with_replacement(BLOCKS + extra, 4)
    else:
        by_count = (combinations_with_replacement(BLOCKS, count) for count in range(4, 9))
        combinations = chain.from_iterable(zip(*by_count))
    fixtures = islice(combinations, HEAVY_COUNT)
    for index, ingredients in enumerate(fixtures):
        recipe = {"type": "minecraft:crafting_shapeless", "ingredients": ingredients,
                  "result": {"id": "minecraft:smooth_stone", "count": 1}}
        name = f"load_{index:05}.json"
        payload = json.dumps(recipe, separators=(",", ":"))
        (recipes / name).write_text(payload, encoding="utf-8")
        digest.update(name.encode())
        digest.update(payload.encode())
    return digest.hexdigest()


def write_fabric_fixture(recipes: Path) -> str:
    """One stock shapeless recipe containing a public Fabric custom ingredient."""
    ingredient = {"fabric:type": "fabric:difference",
                  "base": ["minecraft:structure_block", "minecraft:command_block"],
                  "subtracted": "minecraft:command_block"}
    payload = json.dumps({
        "type": "minecraft:crafting_shapeless",
        "ingredients": [ingredient] * 4,
        "result": {"id": "minecraft:emerald", "count": 1},
    }, sort_keys=True)
    (recipes / "fabric_four_slot.json").write_text(payload, encoding="utf-8")
    return hashlib.sha256(payload.encode()).hexdigest()


def install_fabric_fixture(world: Path) -> str:
    pack = world / "datapacks" / "fast-recipes-fabric-fixture"
    recipes = pack / "data" / "fast_recipes_probe" / "recipe"
    recipes.mkdir(parents=True)
    meta = json.dumps({"pack": {"description": "Fast Recipes public Fabric ingredient fixture",
                                "min_format": [121, 0], "max_format": [121, 0]}})
    (pack / "pack.mcmeta").write_text(meta, encoding="utf-8")
    return write_fabric_fixture(recipes)


def fill_crafting_slot(server: ServerProcess, player: InventoryClient, slot: int,
                       item: str, count: int, expected_result: int | None = None) -> None:
    updates = player.inventory_updates
    reply = server.rcon(f"item replace entity {player.name} hotbar.0 with minecraft:{item} {count}")
    if not reply.startswith("Replaced 1 slot(s)"):
        raise RuntimeError(f"Failed to insert inputs: {reply}")
    if player.slot_stacks is None:
        player.await_update(updates)
        updates = player.result_observations
        player.click(slot, 0, 2)  # SWAP with hotbar slot 0
        player.await_result(updates, expected_result)
        return
    # Match item identity AND count, not merely any inventory activity.
    expected = (player.item_ids["minecraft:" + item], count)
    hotbar = player.hotbar_zero()
    player.await_stack(hotbar, expected)
    previous = player.slot_stacks.get(slot)
    updates = player.result_observations
    player.click(slot, 0, 2)
    player.await_stack(slot, expected)
    if previous is not None:
        player.await_stack(hotbar, previous)
    player.await_result(updates, expected_result)


def craft_stack(server: ServerProcess, player: InventoryClient, four_slots: bool,
                count: int = INPUT_COUNT, *, fabric_fixture: bool = False) -> int:
    """Fill the 2×2 grid through vanilla inventory clicks and shift-click the output."""
    slots, ingredient, result, per_craft = (
        (player.four_slot_grid(), "oak_planks", "crafting_table", 1)
        if four_slots else ((1,), "oak_log", "oak_planks", 4)
    )
    if fabric_fixture:
        if not four_slots:
            raise ValueError("Fabric fixture requires four slots")
        ingredient, result, per_craft = "structure_block", "emerald", 1
    for slot in slots:
        fill_crafting_slot(server, player, slot, ingredient, count, per_craft if slot == slots[-1] else None)
    updates = player.result_observations
    player.click(0, 0, 1)  # QUICK_MOVE the crafting result
    player.await_result(updates, 0)
    reply = server.rcon(f"clear {player.name} minecraft:{result} 0")
    if not reply.startswith(f"Found {count * per_craft} "):
        raise RuntimeError(f"Unexpected crafting output: {reply}")
    reply = server.rcon(f"clear {player.name} minecraft:{result}")
    if not reply.startswith(f"Removed {count * per_craft} "):
        raise RuntimeError(f"Unexpected cleared output: {reply}")
    return count


def craft_ordinary(server, player, batch, count=16):
    """Ordinary pickup only; all output must fit on the cursor."""
    if not 1 <= count <= 16 or player.container_id:
        raise ValueError("Ordinary fixture requires the inventory menu and at most 16 crafts")
    fill_crafting_slot(server, player, 1, "oak_log", count, 4)
    for remaining in range(count - 1, -1, -1):
        updates = player.result_observations
        player.click(0, 0, 0)
        player.await_result(updates, 4 if remaining else 0)
    player.click(9, 0, 0)
    marker = f"fast-recipes-mixed-{batch}-deposit"
    player.command(f"tellraw {player.name} " + json.dumps({"text": marker}))
    player.wait_for_message(marker, 10)
    if count == 16 and player.slot_stacks is not None:
        # /clear can also remove a carried stack: require the actual deposit.
        player.await_stack(9, (player.item_ids["minecraft:oak_planks"], 4 * count))
    reply = server.rcon(f"clear {player.name} minecraft:oak_planks")
    if not reply.startswith(f"Removed {4 * count} "):
        raise RuntimeError(f"Unexpected ordinary crafting output: {reply}")
    return count


def craft_mixed(server: ServerProcess, player: InventoryClient, batch: int, shift_count: int = 4,
                *, fabric_fixture: bool = False) -> int:
    """Take eight single results, then shift-click a four-input recipe."""
    return craft_ordinary(server, player, batch, 8) + craft_stack(
        server, player, four_slots=True, count=shift_count, fabric_fixture=fabric_fixture)


def craft_table9(server, player, count=64):
    """Fill all nine table slots and take exactly count iron blocks."""
    if not player.container_id:
        raise ValueError("Nine-slot fixture requires a crafting table")
    # Opposite corners first establish a 3x3 bounding box. Fill the
    # remaining corners, center and edges without forming intermediate
    # iron-only recipes (including armor). Keep the exact preview checks.
    order = (1, 9, 3, 7, 5, 2, 4, 6, 8)
    previews = {1: ("iron_nugget", 9), 9: ("iron_block", 1)}
    for stage, slot in enumerate(order, 1):
        item, result_count = previews.get(stage, (None, 0))
        fill_crafting_slot(server, player, slot, "iron_ingot", count, result_count)
        if player.slot_stacks is not None:
            player.await_stack(0, (player.item_ids["minecraft:" + item] if item else None, result_count))
    updates = player.result_observations
    player.click(0, 0, 1)
    player.await_result(updates, 0)
    if not server.rcon(f"clear {player.name} minecraft:iron_block 0").startswith(f"Found {count} "):
        raise RuntimeError("Incorrect nine-slot craft output")
    if not server.rcon(f"clear {player.name} minecraft:iron_block").startswith(f"Removed {count} "):
        raise RuntimeError("Incorrect nine-slot output removal")
    return count


def craft_mixed_isolated(server, player, batch, shift_count, thread, wait_limit):
    """Time actual result-taking phases, with staging and validation outside.
    The outer window still measures the entire original transaction.
    """
    fill_crafting_slot(server, player, 1, "oak_log", 8, 4)
    with thread.window(max_wait_fraction=wait_limit) as ordinary:
        for remaining in range(7, -1, -1):
            updates = player.result_observations
            player.click(0, 0, 0)
            player.await_result(updates, 4 if remaining else 0)
        player.click(9, 0, 0)
        marker = f"fast-recipes-mixed-{batch}-deposit"
        player.command(f"tellraw {player.name} " + json.dumps({"text": marker}))
        player.wait_for_message(marker, 10)
    reply = server.rcon(f"clear {player.name} minecraft:oak_planks")
    if not reply.startswith("Removed 32 "):
        raise RuntimeError(f"Unexpected ordinary crafting output: {reply}")

    slots = player.four_slot_grid()
    for slot in slots:
        fill_crafting_slot(server, player, slot, "oak_planks", shift_count, 1 if slot == slots[-1] else None)
    with thread.window(max_wait_fraction=wait_limit) as shift:
        updates = player.result_observations
        player.click(0, 0, 1)
        player.await_result(updates, 0)
    reply = server.rcon(f"clear {player.name} minecraft:crafting_table 0")
    if not reply.startswith(f"Found {shift_count} "):
        raise RuntimeError(f"Unexpected crafting output: {reply}")
    reply = server.rcon(f"clear {player.name} minecraft:crafting_table")
    if not reply.startswith(f"Removed {shift_count} "):
        raise RuntimeError(f"Unexpected cleared output: {reply}")
    segments = {"ordinary": ordinary.result, "shift": shift.result}
    return 8 + shift_count, {
        "isolated_segments": segments,
        "isolated_cpu_ns": sum(segment["cpu_ns"] for segment in segments.values()),
        "isolated_wall_ns": sum(segment["wall_ns"] for segment in segments.values()),
        "isolated_quality_pass": all(segment["quality_pass"] for segment in segments.values()),
    }


def craft_recrafted_shears(server: ServerProcess, player: InventoryClient) -> int:
    """Use the native packaged copper-shears recipe, not a synthetic overlap."""
    for slot in (2, 3):
        fill_crafting_slot(server, player, slot, "copper_ingot", 8, 1 if slot == 3 else 0)
    updates = player.result_observations
    player.click(0, 0, 1)
    player.await_result(updates, 0)
    item = "recrafted_armory:copper_shears"
    reply = server.rcon(f"clear {player.name} {item} 0")
    if not reply.startswith("Found 8 "):
        raise RuntimeError(f"Unexpected packaged copper-shears output: {reply}")
    reply = server.rcon(f"clear {player.name} {item}")
    if not reply.startswith("Removed 8 "):
        raise RuntimeError(f"Unexpected copper-shears removal: {reply}")
    return 8


def check_remainders(server: ServerProcess, player: InventoryClient) -> None:
    slots = player.four_slot_grid()
    for slot in slots:
        fill_crafting_slot(server, player, slot, "honey_bottle", 1, 1 if slot == slots[-1] else None)
    updates = player.result_observations
    player.click(0, 0, 1)
    player.await_result(updates, 0)
    reply = server.rcon(f"clear {player.name} minecraft:honey_block")
    if not reply.startswith("Removed 1 "):
        raise RuntimeError(f"Expected one honey block: {reply}")

    for slot in slots:
        tracked = player.slot_stacks is not None
        if tracked:
            bottle = (player.item_ids["minecraft:glass_bottle"], 1)
            player.await_stack(slot, bottle)
            player.await_stack(player.hotbar_zero(), (None, 0))
        updates = player.result_observations
        player.click(slot, 0, 2)
        if tracked:
            # Observe the actual exchange before a command reads or clears it.
            player.await_stack(slot, (None, 0))
            player.await_stack(player.hotbar_zero(), bottle)
        player.await_result(updates, 0)
        contents = server.rcon(f"data get entity {player.name} Inventory[{{Slot:0b}}]")
        if 'id: "minecraft:glass_bottle"' not in contents or "count: 1" not in contents:
            raise RuntimeError(f"Expected one glass bottle in grid slot {slot}: {contents}")
        cleared = server.rcon(f"item replace entity {player.name} hotbar.0 with minecraft:air")
        if not cleared.startswith("Replaced 1 slot(s)"):
            raise RuntimeError(f"Could not clear verified remainder: {cleared}")
        if tracked:
            player.await_stack(player.hotbar_zero(), (None, 0))
    print("Verified one honey block and four glass bottle remainders", flush=True)


def craft_remainders(server, player):
    """Eight independent four-bottle crafts with explicit remainder recovery."""
    for _ in range(8):
        check_remainders(server, player)
    return 8


def paired_workload_shape(workload, shift_count):
    # Completed crafts and actual menu clicks, including staging/recovery.
    return {"mixed": (8 + shift_count, 15), "ordinary": (16, 18),
            "remainders": (8, 72), "table9": (shift_count, 10)}[workload]


def run_paired_workload(server, player, label, workload, shift_count, packet_only):
    if workload == "ordinary":
        return craft_ordinary(server, player, label)
    if workload == "remainders":
        return craft_remainders(server, player)
    if workload == "table9":
        return craft_table9(server, player, shift_count)
    if workload != "mixed":
        raise ValueError(f"Unknown paired workload: {workload}")
    return (craft_mixed(server, player, label, shift_count, fabric_fixture=True)
            if packet_only else craft_mixed(server, player, label, shift_count))


def trace_paired_workload(server, player, label, workload, shift_count, packet_only):
    """Diagnostic only: retain completed and failed transaction evidence."""
    server.rcon("fastrecipes_click_trace_start")
    player.trace_workload = True
    failure = None
    try:
        return run_paired_workload(server, player, label, workload, shift_count, packet_only)
    except BaseException as error:
        failure = repr(error)
        raise
    finally:
        player.trace_workload = False
        try:
            print(json.dumps({"workload_snapshot": server.rcon_json("fastrecipes_click_snapshot"),
                              "label": label, "failure": failure}), flush=True)
        except Exception as error:
            print(json.dumps({"workload_snapshot_error": repr(error), "label": label}), flush=True)
            if failure is None:
                raise
        finally:
            try:
                print(json.dumps({"workload_trace_finish": server.rcon_json("fastrecipes_click_trace_finish"),
                                  "label": label}), flush=True)
            except Exception as error:
                print(json.dumps({"workload_trace_error": repr(error), "label": label}), flush=True)
                if failure is None:
                    raise


def await_client_fence(server: ServerProcess, player: InventoryClient, batch: int | str) -> None:
    # The command response and preceding slot updates share the player's connection.
    marker = f"fast-recipes-batch-{batch}-complete"
    server.rcon(f"tellraw {player.name} " + json.dumps({"text": marker}))
    player.wait_for_message(marker, 10)


def prepare_dense_misses(server: ServerProcess, player: InventoryClient) -> None:
    for slot in (2, 3, 4):
        fill_crafting_slot(server, player, slot, "bedrock", 1, 0)
    fill_crafting_slot(server, player, 1, "oak_planks", 1, 0)
    updates = player.inventory_updates
    reply = server.rcon(f"item replace entity {player.name} hotbar.0 with minecraft:barrier")
    if not reply.startswith("Replaced 1 slot(s)"):
        raise RuntimeError(f"Failed to stage the alternating item: {reply}")
    player.await_update(updates)
    await_client_fence(server, player, "setup")


def expose_heap_keys(server, player, dense_misses, generation):
    """Expose sixteen distinct holder-key grids through real menu swaps.
    This is a matched pre-histogram exposure, not an estimate of cache occupancy.
    Restore the fixture afterwards so the reload phase can reuse its original workload.
    """
    if dense_misses:
        inputs = [f"{color}_concrete" for color in COLORS]
        for item in inputs:
            fill_crafting_slot(server, player, 1, item, 1, 0)
        fill_crafting_slot(server, player, 1, "oak_planks", 1, 0)
        updates = player.inventory_updates
        reply = server.rcon(f"item replace entity {player.name} hotbar.0 with minecraft:barrier")
        if not reply.startswith("Replaced 1 slot(s)"):
            raise RuntimeError(reply)
        player.await_update(updates)
    else:
        woods = ("oak", "spruce", "birch", "jungle", "acacia", "dark_oak", "mangrove", "cherry")
        inputs = [f"{wood}_log" for wood in woods] + [f"stripped_{wood}_log" for wood in woods]
        for item in inputs:
            fill_crafting_slot(server, player, 1, item, 1, 4)
        updates = player.inventory_updates
        reply = server.rcon(f"item replace entity {player.name} hotbar.0 with minecraft:air")
        if not reply.startswith("Replaced 1 slot(s)"):
            raise RuntimeError(reply)
        player.await_update(updates)
        updates = player.result_observations
        player.click(1, 0, 2)
        player.await_result(updates, 0)
        reply = server.rcon(f"clear {player.name}")
        if not reply.startswith("Removed 1 "):
            raise RuntimeError(f"Unexpected heap exposure remainder: {reply}")
    await_client_fence(server, player, f"heap-keys-{generation}")
    return {"generation": generation, "distinct_exposed_keys": len(inputs), "inputs": inputs}


def verify_dense_misses(player: InventoryClient) -> int:
    updates, nonempty = player.result_updates, player.nonempty_results
    for _ in range(MISS_SWAPS):
        player.click(1, 0, 2)
    player.await_result(updates + MISS_SWAPS - 1, 0)
    if player.nonempty_results != nonempty:
        raise RuntimeError("The invalid crafting grid received a result")
    return 0


def measure_lookup_probe(server, lab: LabConfig, output: Path, args) -> None:
    if args.dataset != "vanilla" and "file/fast-recipes-heavy" not in server.rcon("datapack list enabled"):
        raise RuntimeError("The heavy recipe pack is not enabled")
    thread = ServerThread.of(server.pid)
    repeats = 1024 if args.dataset == "vanilla" else 128
    with output.open("x", encoding="utf-8", buffering=1) as stream:
        for index in range(-args.warmup, args.trials):
            start_epoch_ns = time.time_ns()
            with thread.window(lab.max_wait_fraction()) as window:
                result = server.rcon_json(f"fastrecipes_lookup_probe {repeats}")
            end_epoch_ns = time.time_ns()
            if result["lookups"] != 13 * repeats or result["cpu_ns"] <= 0 or result["allocated_bytes"] < 0:
                raise RuntimeError(f"Invalid lookup probe result: {result}")
            stream.write(json.dumps({"batch": index, **window.result,
                                     "command_cpu_ns": window.result["cpu_ns"],
                                     "start_epoch_ns": start_epoch_ns, "end_epoch_ns": end_epoch_ns, **result}) + "\n")
            # Give the normal tick loop a turn between RCON commands. A series
            # of long commands can otherwise occupy one tick until the watchdog fires.
            time.sleep(0.1)


def measure_paired_lookup_probe(server, lab: LabConfig, output: Path, args) -> None:
    if args.dataset != "vanilla" and "file/fast-recipes-heavy" not in server.rcon("datapack list enabled"):
        raise RuntimeError("The heavy recipe pack is not enabled")
    thread = ServerThread.of(server.pid)
    repeats = 16384 if args.paired_lookup_mode.startswith(("combined-to-", "adaptive-to-", "adaptive16-to-", "hashed16-to-")) else (1024 if args.dataset == "vanilla" else 128)
    trace_length = {"original": 13, "alternating": 16, "diverse": 16, "wide32": 32, "wide64": 64, "wide64-burst": 256, "wide64-hot": 128, "wide64-mixed": 256, "wide64-phase": 1024}[args.paired_trace]
    if args.paired_trace.startswith("wide"):
        repeats = 262144 // trace_length
    siblings = cpu_thread_siblings(args.server_thread_cpu)
    sibling_cpus = tuple(cpu for cpu in siblings if cpu != args.server_thread_cpu)
    with output.open("x", encoding="utf-8", buffering=1) as stream:
        for index in range(-args.warmup, args.trials):
            candidate_first = (index % 2 == 0) == args.paired_candidate_first
            start_epoch_ns = time.time_ns()
            sibling_before = read_cpu_counters(sibling_cpus) if sibling_cpus else {}
            with thread.window(args.paired_max_wait_fraction) as window:
                result = server.rcon_json(
                    f"fastrecipes_lookup_pair {args.paired_lookup_mode} {repeats} {str(candidate_first).lower()} "
                    f"{args.paired_trace} {args.cache_entries}")
            sibling_after = read_cpu_counters(sibling_cpus) if sibling_cpus else {}
            end_epoch_ns = time.time_ns()
            sibling_error = None
            try:
                sibling_busy = cpu_busy_percent(sibling_before, sibling_after) if sibling_cpus else {}
                max_sibling_busy = max(sibling_busy.values(), default=0.0)
            except ValueError as error:
                # /proc/stat is quantized; a short window may not advance.
                # Preserve the sample, but never accept unobservable activity.
                sibling_error = str(error)
                max_sibling_busy = None
            window.result["smt_sibling_counter_error"] = sibling_error
            window.result["smt_sibling_cpu_busy_percent"] = max_sibling_busy
            window.result["quality_pass"] = (window.result["quality_pass"] and max_sibling_busy is not None
                                              and max_sibling_busy <= args.smt_sibling_max_busy_percent)
            expected = trace_length * repeats
            if (result["lookups_per_arm"] != expected or result["baseline_cpu_ns"] <= 0
                    or result["candidate_cpu_ns"] <= 0 or result["baseline_allocated_bytes"] < 0
                    or result["candidate_allocated_bytes"] < 0
                    or result["candidate_first"] is not candidate_first):
                raise RuntimeError(f"Invalid paired lookup probe result: {result}")
            stream.write(json.dumps({"batch": index, **window.result,
                                     "command_cpu_ns": window.result["cpu_ns"],
                                     "start_epoch_ns": start_epoch_ns, "end_epoch_ns": end_epoch_ns,
                                     "smt_sibling_cpu_busy_percent": max_sibling_busy,
                                     "smt_sibling_cpus": list(sibling_cpus),
                                     "lookups_per_arm": expected, "candidate_first": candidate_first,
                                     **result}) + "\n")
            time.sleep(0.1)


def profile_lookup_probe(server, lab: LabConfig, report: Path, args) -> None:
    thread = ServerThread.of(server.pid)
    task_stat = Path(f"/proc/{thread.pid}/task/{thread.tid}/stat")
    stopped = threading.Event()
    errors = []

    def sample_frequency():
        try:
            with (report / "frequency.jsonl").open("x", encoding="utf-8", buffering=1) as output:
                while not stopped.is_set():
                    cpu = int(task_stat.read_text().rsplit(")", 1)[1].split()[36])
                    frequency = Path(f"/sys/devices/system/cpu/cpu{cpu}/cpufreq/scaling_cur_freq")
                    output.write(json.dumps({"epoch_ns": time.time_ns(), "cpu": cpu,
                                             "frequency_khz": int(frequency.read_text()) if frequency.is_file() else None}) + "\n")
                    stopped.wait(0.05)
        except (OSError, ValueError, IndexError) as error:
            errors.append(error)

    recording = report / "server.jfr"
    subprocess.run(["jcmd", str(server.pid), "JFR.start", "name=lookup-probe", "settings=profile",
                    "jdk.Compilation#threshold=0ms", "dumponexit=true", f"filename={recording}"],
                   check=True, timeout=30)
    sampler = threading.Thread(target=sample_frequency)
    sampler.start()
    try:
        measure_lookup_probe(server, lab, report / "windows.jsonl", args)
    finally:
        stopped.set()
        sampler.join()
        subprocess.run(["jcmd", str(server.pid), "JFR.stop", "name=lookup-probe"], check=True, timeout=60)
    if errors:
        raise RuntimeError("Failed to collect CPU frequency samples") from errors[0]


def record_sibling_quality(result, before, cpus, limit):
    try:
        busy = max(cpu_busy_percent(before, read_cpu_counters(cpus)).values())
        error = None
    except ValueError as exc:
        busy, error = None, str(exc)
    result["smt_sibling_cpu_busy_percent"] = busy
    result["smt_sibling_cpus"] = list(cpus)
    result["smt_sibling_counter_error"] = error
    result["quality_pass"] = result["quality_pass"] and busy is not None and busy <= limit


def verify_benchmark_world(server):
    """Query actual settings; do not trust command submission alone."""
    state = {}
    for rule in ("spawn_mobs", "spawn_phantoms", "advance_time", "advance_weather"):
        reply = server.rcon(f"gamerule minecraft:{rule}").strip()
        if not reply.lower().endswith("false"):
            raise RuntimeError(f"Benchmark world gamerule {rule} not false: {reply}")
        state[rule] = False
    reply = server.rcon("difficulty").strip()
    if not reply.lower().endswith("peaceful"):
        raise RuntimeError(f"Benchmark difficulty not peaceful: {reply}")
    state["difficulty"] = "peaceful"
    reply = server.rcon("time query minecraft:day").strip()
    if not re.search(r"\b6000\b", reply):
        raise RuntimeError(f"Benchmark clock not at noon: {reply}")
    state["day_ticks"] = 6000
    return state


def configure_benchmark_world(server):
    """Opt-in isolation for long-running paired crafting benchmarks."""
    for rule in ("spawn_mobs", "spawn_phantoms", "advance_time", "advance_weather"):
        server.rcon(f"gamerule minecraft:{rule} false")
    server.rcon("difficulty peaceful")
    server.rcon("time set noon")
    reply = server.rcon("weather clear")
    if "clear" not in reply.lower() or "incorrect" in reply.lower():
        raise RuntimeError(f"Unable to clear benchmark weather: {reply}")
    return verify_benchmark_world(server)


def benchmark_player_state(player):
    player.assert_connected()
    state = {"health": player.state.health, "respawns": player.state.respawns}
    if state != {"health": 20.0, "respawns": 0}:
        raise RuntimeError(f"Benchmark player survival invariant failed: {state}")
    return state


def protect_benchmark_player(server, player):
    # Survival mode, not creative: preserve the exact inventory-click semantics.
    reply = server.rcon(f"effect give {player.name} minecraft:resistance infinite 4 true")
    if "resistance" not in reply.lower() or player.name not in reply:
        raise RuntimeError(f"Failed to protect benchmark player: {reply}")
    player.wait_for(lambda state: state.health == 20.0 and state.respawns == 0,
                    10, "receive full benchmark player health")
    return benchmark_player_state(player)


def measure_paired_transactions(server, player, thread, sibling_cpus, report, args):
    """AB/BA real player transactions, one pair per scheduled window."""
    if args.warmup < 1:
        raise ValueError("Paired transactions require at least one warmup pair for the arm audit")
    batching = getattr(args, "paired_batching", None)
    packet_only = getattr(args, "packet_only_batching", False)
    workload = getattr(args, "paired_workload", "mixed")
    repetitions = getattr(args, "paired_window_transactions", 1)
    isolated_world = getattr(args, "isolated_benchmark_world", False)
    hook_diagnostic = getattr(args, "batch_hook_diagnostic", None)
    lifecycle = getattr(args, "batch_lifecycle_experiment", None)
    reuse = getattr(args, "batch_reuse_experiment", None)
    if repetitions < 1:
        raise ValueError("Paired window requires positive transaction count")
    unit_crafts, unit_clicks = paired_workload_shape(workload, args.mixed_shift_count)
    expected_crafts, expected_clicks = unit_crafts * repetitions, unit_clicks * repetitions
    baseline_mode = "adaptive-hashed" if batching else "off"
    baseline_capacity = 16 if batching else 1
    audits = {}
    audit_path = report / "arm-audit.json"
    with (report / "windows.jsonl").open("x", encoding="utf-8", buffering=1) as output:
        for index in range(-args.warmup, args.trials):
            if index == 0:
                audits["after_warmup"] = server.rcon_json("fastrecipes_arm_audit")
                audit_path.write_text(json.dumps(audits, indent=2) + "\n")
            candidate_first = (index % 2 == 0) == args.paired_candidate_first
            arms = (1, 0) if candidate_first else (0, 1)
            samples = {}
            for arm in arms:
                survival_before = benchmark_player_state(player) if isolated_world else None
                mode = baseline_mode if arm == 0 else args.paired_transactions
                capacity = baseline_capacity if arm == 0 else args.cache_entries
                label = f"pair-{index}-arm-{arm}"
                expected = {"arm": arm, "mode": mode, "capacity": capacity, "lookup_calls": 0}
                actual = server.rcon_json(f"fastrecipes_select_arm {arm} {mode} {capacity}")
                if actual != expected:
                    raise RuntimeError(f"Arm selection failed: expected {expected}; got {actual}")
                enabled = batching == "on" and (lifecycle is not None or reuse is not None or arm == 1)
                if batching and server.rcon_json(f"fastrecipes_batch_arm {str(enabled).lower()}") != {"batching": enabled}:
                    raise RuntimeError("Batch arm selection failed")
                if lifecycle:
                    retain = lifecycle == "ab" and arm == 1
                    if server.rcon_json(f"fastrecipes_batch_lifecycle {str(retain).lower()}") != {"retain_entry": retain}:
                        raise RuntimeError("Lifecycle selection failed")
                if reuse:
                    reuse_scope = reuse == "ab" and arm == 1
                    if server.rcon_json(f"fastrecipes_batch_reuse {str(reuse_scope).lower()}") != {"reuse_scope": reuse_scope}:
                        raise RuntimeError("Reuse selection failed")
                server.rcon("fastrecipes_menu_start")
                if hook_diagnostic:
                    if server.rcon_json(f"fastrecipes_batch_hooks_start {hook_diagnostic}") != {"mode": hook_diagnostic}:
                        raise RuntimeError("Batch hook diagnostic did not start")
                before = read_cpu_counters(sibling_cpus)
                updates = player.result_updates
                full_updates = getattr(player, "full_content_updates", 0)
                with thread.window(args.paired_max_wait_fraction) as window:
                    runner = trace_paired_workload if getattr(args, "trace_workload", False) else run_paired_workload
                    crafted = 0
                    for repetition in range(repetitions):
                        unit_label = label if repetitions == 1 else f"{label}-tx-{repetition}"
                        completed = runner(server, player, unit_label, workload, args.mixed_shift_count, packet_only)
                        if completed != unit_crafts:
                            raise RuntimeError(f"Unexpected transaction craft count: {unit_label}: {completed}")
                        crafted += completed
                        if isolated_world:
                            benchmark_player_state(player)
                try:
                    busy = max(cpu_busy_percent(before, read_cpu_counters(sibling_cpus)).values())
                except ValueError:
                    busy = None
                await_client_fence(server, player, label)
                survival_after = benchmark_player_state(player) if isolated_world else None
                hooks = server.rcon_json("fastrecipes_batch_hooks_finish") if hook_diagnostic else None
                menu = server.rcon_json("fastrecipes_menu_finish")
                status = server.rcon_json("fastrecipes_arm_status")
                if (crafted != expected_crafts or menu["menu_clicks"] != expected_clicks
                        or menu["menu_cpu_ns"] <= 0 or menu["menu_allocated_bytes"] < 0
                        or any(status[key] != expected[key] for key in ("arm", "mode", "capacity"))
                        or status["lookup_calls"] <= 0 or player.result_updates <= updates):
                    raise RuntimeError(f"Invalid paired transaction: {crafted}, {menu}, {status}")
                batch_status = server.rcon_json("fastrecipes_batch_status") if batching else {}
                if batching and (batch_status.get("batching") is not enabled or (enabled and workload != "ordinary" and batch_status.get("recomputations") is not (not packet_only))):
                    raise RuntimeError(f"Unexpected batching state: {batch_status}")
                samples[arm] = {**window.result, **menu, **status, **batch_status, "crafts": crafted, "transactions": repetitions,
                                "result_updates": player.result_updates - updates,
                                "full_content_updates": getattr(player, "full_content_updates", 0) - full_updates,
                                "smt_sibling_cpu_busy_percent": busy,
                                "quality_pass": window.result["quality_pass"] and busy is not None
                                    and busy <= args.smt_sibling_max_busy_percent}
                if lifecycle:
                    lifecycle_state = server.rcon_json("fastrecipes_batch_lifecycle_status")
                    if lifecycle_state != {"retain_entry": retain}:
                        raise RuntimeError("Unexpected lifecycle state")
                    samples[arm]["retain_entry"] = retain
                if reuse:
                    reuse_state = server.rcon_json("fastrecipes_batch_reuse_status")
                    expected_reuse = {"reuse_scope": reuse_scope, "idle_scope": reuse_scope and workload != "ordinary"}
                    if reuse_state != expected_reuse:
                        raise RuntimeError(f"Unexpected reuse state: {reuse_state}, expected {expected_reuse}")
                    samples[arm].update(reuse_state)
                if hook_diagnostic:
                    if not isinstance(hooks, dict) or hooks.get("mode") != hook_diagnostic:
                        raise RuntimeError(f"Invalid hook diagnostic: {hooks}")
                    samples[arm]["batch_hooks"] = hooks
                if isolated_world:
                    samples[arm]["survival_before"] = survival_before
                    samples[arm]["survival_after"] = survival_after
            a, b = samples[0], samples[1]
            if lifecycle or reuse:
                if any(a[key] != b[key] for key in ("lookup_calls", "result_updates", "crafts", "menu_clicks")):
                    raise RuntimeError(f"Lifecycle variants changed functional counts: {a}, {b}")
            elif batching == "on":
                # Ordinary pickup never enters the quick-move batching path.
                lookup_ok = (b["lookup_calls"] == a["lookup_calls"] if packet_only or workload == "ordinary"
                             else b["lookup_calls"] < a["lookup_calls"])
                packets_ok = (b["result_updates"] == a["result_updates"] if workload == "ordinary"
                              else b["result_updates"] < a["result_updates"])
                if not (lookup_ok and packets_ok):
                    raise RuntimeError(f"Unexpected batching lookup/packet counts (workload={workload}, packet_only={packet_only}): {a}, {b}")
                if workload == "table9" and 2 * b["result_updates"] > a["result_updates"]:
                    raise RuntimeError(f"Nine-slot shift-click failed 50% packet reduction: {a}, {b}")
            elif batching == "off" and a["result_updates"] != b["result_updates"]:
                raise RuntimeError("Identical batching arms sent different result update counts")
            if batching != "on" and a["lookup_calls"] != b["lookup_calls"]:
                raise RuntimeError(f"Lookup invocation count changed within pair {index}: {a['lookup_calls']} != {b['lookup_calls']}")
            output.write(json.dumps({"batch": index, "candidate_first": candidate_first,
                                     "baseline": a, "candidate": b,
                                     "quality_pass": a["quality_pass"] and b["quality_pass"]}) + "\n")
    # Confirm the last transaction also left an empty menu.
    final = server.rcon_json(f"fastrecipes_select_arm 0 {baseline_mode} {baseline_capacity}")
    if final != {"arm": 0, "mode": baseline_mode, "capacity": baseline_capacity, "lookup_calls": 0}:
        raise RuntimeError(f"Final empty-menu check failed: {final}")
    if batching and server.rcon_json("fastrecipes_batch_arm false") != {"batching": False}:
        raise RuntimeError("Could not reset benchmark batching")
    if lifecycle and server.rcon_json("fastrecipes_batch_lifecycle false") != {"retain_entry": False}:
        raise RuntimeError("Could not reset benchmark lifecycle")
    if reuse and server.rcon_json("fastrecipes_batch_reuse false") != {"reuse_scope": False}:
        raise RuntimeError("Could not reset benchmark reuse")
    audits["after_measurement"] = server.rcon_json("fastrecipes_arm_audit")
    audit_path.write_text(json.dumps(audits, indent=2) + "\n")
    if set(audits) != {"after_warmup", "after_measurement"} or audits["after_warmup"] != audits["after_measurement"]:
        raise RuntimeError(f"Arm isolation audit changed or missing: {audits}")
    state = audits["after_warmup"]
    if state.get("production_lookup_absent") is not True or len(state.get("arms", [])) != 2:
        raise RuntimeError(f"Invalid arm isolation audit: {state}")
    for arm, entry in enumerate(state["arms"]):
        mode = baseline_mode if arm == 0 else args.paired_transactions
        expected = {"arm": arm, "mode": mode, "capacity": baseline_capacity if arm == 0 else args.cache_entries,
                    "lookup_present": mode != "off", "hashed_storage": mode == "adaptive-hashed"}
        if any(entry.get(key) != value for key, value in expected.items()):
            raise RuntimeError(f"Arm isolation manifest mismatch: {entry}")


def measure(args) -> None:
    quiet_gate = None
    if args.require_quiet_host:
        quiet_gate = wait_for_quiet_host(args.quiet_load, args.quiet_timeout)
        if not quiet_gate.quiet:
            raise RuntimeError(
                f"Quiet-host gate timed out after {quiet_gate.waited_seconds:.1f}s "
                f"at load {quiet_gate.load_1m:.2f} (limit {quiet_gate.quiet_load:.2f})")
    quiet_core_gate = None
    if args.quiet_core_cpu is not None:
        quiet_core_gate = wait_for_quiet_cpu_core(
            args.quiet_core_cpu, max_busy_percent=args.quiet_core_busy_percent,
            max_cpu_pressure_some_avg10=args.quiet_core_pressure,
            stable_samples=args.quiet_core_stable_samples, timeout_seconds=args.quiet_timeout)
        if not quiet_core_gate.quiet:
            raise RuntimeError(
                f"Quiet-core gate timed out after {quiet_core_gate.waited_seconds:.1f}s; "
                f"consecutive quiet samples={quiet_core_gate.consecutive_quiet_samples}/"
                f"{quiet_core_gate.stable_samples_required}; "
                f"CPU busy={quiet_core_gate.busy_percent}, "
                f"CPU pressure some avg10={quiet_core_gate.cpu_pressure_some_avg10}, "
                f"limits busy<={quiet_core_gate.max_busy_percent}% and "
                f"pressure<={quiet_core_gate.max_cpu_pressure_some_avg10}%")
    session = f"recipe-baseline-{args.dataset}-{uuid4().hex[:10]}"
    install = args.install.resolve()
    mods = install / "test-mods" / session
    mods.mkdir(parents=True)
    for jar in [args.mod, *args.extra_mod]:
        if (mods / jar.name).exists():
            raise ValueError(f"Duplicate mod filename: {jar.name}")
        shutil.copy2(jar, mods)
    packets = PacketIds.load(args.packets)
    lab = LabConfig.from_env()
    options = lab.server_options()
    server = ServerProcess(install, session, "java", packets, loader="fabric", mods=mods,
                           command_prefix=options["command_prefix"],
                           jvm_args=["-Xms2G", "-Xmx2G", *options["jvm_args"], f"-Dfastrecipes.lookup={args.lookup}",
                                     f"-Dfastrecipes.craftingCacheEntries={args.cache_entries}",
                                     f"-Dfastrecipes.benchmarkInterleave={str(args.paired_transactions is not None).lower()}",
                                     f"-Dfastrecipes.batchCrafting={str(args.batch_crafting).lower()}",
                                     f"-Dfastrecipes.benchmarkBatching={str(args.paired_batching is not None).lower()}",
                                     f"-Dfastrecipes.measureSetup={str(args.heap_diagnostic or args.natural_gc).lower()}",
                                     *(["-Xlog:gc*:file=gc.log:time,uptimemillis,level,tags:filecount=0"] if args.cold_diagnostic or args.natural_gc else [])])
    report = HERE.parent / "results" / session
    report.mkdir(parents=True)
    print(f"Results: {report}; console: {server.directory / 'console.log'}", flush=True)
    player = InventoryClient("RecipeBaseline", "127.0.0.1", server.port, packets, protocol_version=777)
    if args.packet_only_batching or args.paired_workload != "mixed" or args.paired_inventory_tracking:
        player.enable_inventory_tracking(args.packets)
    try:
        dense_misses = args.dataset == "dense-pivot"
        four_slots = args.four_slot_craft or args.dataset == "same-slots" or args.table_craft
        pack_hash = install_heavy_pack(server.world, args.dataset) if args.dataset != "vanilla" else None
        fabric_hash = install_fabric_fixture(server.world) if args.packet_only_batching else None
        craft = "invalid_grid" if dense_misses else "crafting_table" if four_slots else "oak_planks"
        if args.mixed_crafting:
            craft = "mixed_pickup_and_shift_click"
        if args.paired_workload != "mixed":
            craft = args.paired_workload
        if args.lookup_probe:
            craft = "server_recipe_manager_probe"
        metadata = {"dataset": args.dataset, "craft": craft,
                    "additional_recipes": HEAVY_COUNT if pack_hash else 0,
                    "fabric_fixture_recipe_sha256": fabric_hash, "packet_only_batching": args.packet_only_batching,
                    "datapack_sha256": pack_hash, "jar_sha256": hashlib.sha256(args.mod.read_bytes()).hexdigest(),
                    "trials": args.trials, "warmup": args.warmup, "mc_lab": lab_version, "host": snapshot_host(),
                    "extra_mods": {jar.name: hashlib.sha256(jar.read_bytes()).hexdigest() for jar in args.extra_mod},
                    "jvm_args": server.jvmOptions(), "seed": 4242, "profiled": args.profile, "lookup": args.lookup,
                    "cache_entries": args.cache_entries,
                    "batch_crafting": args.batch_crafting, "table_menu": args.table_craft,
                    "mixed_shift_count": args.mixed_shift_count,
                    "menu_probe": args.menu_probe, "recrafted_mixed": args.recrafted_mixed,
                    "isolated_transactions": args.isolated_transactions,
                    "paired_transactions": args.paired_transactions, "paired_batching": args.paired_batching,
                    "paired_workload": args.paired_workload, "trace_workload": args.trace_workload,
                    "paired_window_transactions": args.paired_window_transactions,
                    "paired_inventory_tracking": args.paired_inventory_tracking,
                    "isolated_benchmark_world": args.isolated_benchmark_world,
                    "batch_hook_diagnostic": args.batch_hook_diagnostic,
                    "batch_lifecycle_experiment": args.batch_lifecycle_experiment,
                    "batch_reuse_experiment": args.batch_reuse_experiment,
                    "natural_gc": args.natural_gc,
                    "heap_key_exposure": args.heap_key_exposure,
                    "lab": lab.as_dict(), "heap_diagnostic": args.heap_diagnostic}
        if quiet_gate is not None:
            metadata["quiet_host_gate"] = quiet_gate.as_dict()
        if quiet_core_gate is not None:
            metadata["quiet_core_gate"] = quiet_core_gate.as_dict()
        if args.server_thread_cpu is not None:
            metadata["server_thread_cpu"] = args.server_thread_cpu
        if args.transaction_quality_cpu is not None:
            metadata["transaction_quality_cpu"] = args.transaction_quality_cpu
        if args.paired_lookup_mode is not None:
            metadata["paired_lookup_probe"] = {"candidate_mode": args.paired_lookup_mode,
                                                 "trace": args.paired_trace, "capacity": args.cache_entries,
                                                 "candidate_first_initially": ((-args.warmup % 2 == 0)
                                                                                == args.paired_candidate_first),
                                                 "baseline_mode": "combined" if args.paired_lookup_mode.startswith("combined-to-") else "adaptive-cache" if args.paired_lookup_mode.startswith(("adaptive-to-", "adaptive16-to-", "hashed16-to-")) else "off"}
        (report / "run.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
        server.start()
        if args.separate_transaction_workers:
            transaction_thread = ServerThread.of(server.pid)
            quality_cpu = args.transaction_quality_cpu
            workers = os.sched_getaffinity(transaction_thread.pid)
            if workers & set(cpu_thread_siblings(quality_cpu)) or len(workers) < 2:
                raise RuntimeError("Worker affinity overlaps the measured physical core or lacks worker CPUs")
            os.sched_setaffinity(transaction_thread.tid, {quality_cpu})
            if os.sched_getaffinity(transaction_thread.tid) != {quality_cpu}:
                raise RuntimeError("Server thread migration did not take effect")
        server.wait_for_log(r"Loading Minecraft 26\.3 with Fabric Loader 0\.20\.1", 5)
        server.rcon("whitelist off")
        apply_gamerules(server.rcon, lab.gamerules)
        world_audit = {}
        if args.isolated_benchmark_world:
            world_audit["before"] = {"world": configure_benchmark_world(server)}
            (report / "world-isolation.json").write_text(json.dumps(world_audit, indent=2) + "\n")
        if args.lookup_probe or args.paired_lookup_mode is not None:
            if args.server_thread_cpu is not None:
                thread = ServerThread.of(server.pid)
                available = os.sched_getaffinity(thread.tid)
                if args.server_thread_cpu not in available:
                    raise ValueError(f"CPU {args.server_thread_cpu} is outside the server affinity {sorted(available)}")
                os.sched_setaffinity(thread.tid, {args.server_thread_cpu})
                if os.sched_getaffinity(thread.tid) != {args.server_thread_cpu}:
                    raise RuntimeError("Server thread affinity did not take effect")
            if args.paired_lookup_mode is not None:
                measure_paired_lookup_probe(server, lab, report / "windows.jsonl", args)
            elif args.profile:
                profile_lookup_probe(server, lab, report, args)
            else:
                measure_lookup_probe(server, lab, report / "windows.jsonl", args)
            if args.lookup != "off":
                server.wait_for_log(f"Fast Recipes recipe experiment initialized: {args.lookup}", 5)
            diagnostics = server.suspicious_lines()
            if diagnostics:
                raise RuntimeError("Unexpected server diagnostics:\n" + "\n".join(diagnostics))
            return
        player.connect()
        player.wait_for(lambda _: player.inventory_state is not None, 10, "receive the player inventory")
        if args.isolated_benchmark_world:
            protect_benchmark_player(server, player)
        if args.mixed_crafting or args.paired_transactions is not None:
            server.rcon(f"op {player.name}")
        if pack_hash:
            enabled = server.rcon("datapack list enabled")
            reply = server.rcon(f"recipe give {player.name} fast_recipes_load:load_09999")
            # Recipe-book optimizers can expose the whole recipe book on login.
            if "file/fast-recipes-heavy" not in enabled or reply not in (
                f"Unlocked 1 recipe(s) for {player.name}", "No new recipes were learned",
            ):
                raise RuntimeError(f"The heavy dataset did not load: {enabled}; {reply}")
        if fabric_hash and "file/fast-recipes-fabric-fixture" not in server.rcon("datapack list enabled"):
            raise RuntimeError("Public Fabric ingredient pack did not load")
        if args.table_craft:
            player.open_crafting_table(server)
        if args.check_remainders:
            check_remainders(server, player)
        thread = ServerThread.of(server.pid)
        phase_events = []
        if args.cold_diagnostic:
            phase_events.append({"phase": "initial-exposure-start", "epoch_ns": time.time_ns()})
        if dense_misses:
            if args.cold_diagnostic:
                with thread.window(max_wait_fraction=args.paired_max_wait_fraction) as cold_setup:
                    prepare_dense_misses(server, player)
                (report / "cold-prepare.json").write_text(json.dumps(cold_setup.result, indent=2) + "\n")
            else:
                prepare_dense_misses(server, player)
        if args.profile:
            subprocess.run(["jcmd", str(server.pid), "JFR.start", "name=recipe-baseline",
                            "settings=profile", "dumponexit=true",
                            f"filename={report / 'server.jfr'}"], check=True)
        quality_cpu = args.transaction_quality_cpu
        sibling_cpus = ()
        if quality_cpu is not None:
            actual_workers = os.sched_getaffinity(thread.pid)
            if os.sched_getaffinity(thread.tid) != {quality_cpu}:
                raise RuntimeError("Transaction server thread not pinned to declared CPU")
            if args.separate_transaction_workers:
                if actual_workers & set(cpu_thread_siblings(quality_cpu)) or len(actual_workers) < 2:
                    raise RuntimeError("Worker affinity overlaps measured physical core")
            elif actual_workers != {quality_cpu}:
                raise RuntimeError("Transaction JVM not pinned to declared CPU")
            metadata["observed_transaction_affinity"] = {"server_thread": [quality_cpu],
                                                         "jvm_leader": sorted(actual_workers)}
            (report / "run.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
            sibling_cpus = tuple(cpu for cpu in cpu_thread_siblings(quality_cpu) if cpu != quality_cpu)
            if len(sibling_cpus) != 1:
                raise RuntimeError("Transaction screen requires one exposed SMT sibling")
        if args.paired_transactions is not None:
            if args.isolated_benchmark_world:
                world_audit["before"]["player"] = benchmark_player_state(player)
                (report / "world-isolation.json").write_text(json.dumps(world_audit, indent=2) + "\n")
            measure_paired_transactions(server, player, thread, sibling_cpus, report, args)
            player.assert_connected()
            if args.isolated_benchmark_world:
                world_audit["after"] = {"world": verify_benchmark_world(server),
                                        "player": benchmark_player_state(player)}
                (report / "world-isolation.json").write_text(json.dumps(world_audit, indent=2) + "\n")
                if world_audit["before"] != world_audit["after"]:
                    raise RuntimeError(f"Benchmark world changed: {world_audit}")
            if server.suspicious_lines():
                raise RuntimeError(f"Unexpected server diagnostics: {server.suspicious_lines()}")
            return
        with (report / "windows.jsonl").open("w", encoding="utf-8", buffering=1) as output:
            for index in range(-args.warmup, args.trials):
                if args.natural_gc and index == 0:
                    phase_events.append({"phase": "steady-start", "epoch_ns": time.time_ns()})
                updates = player.result_updates
                if args.menu_probe:
                    server.rcon("fastrecipes_menu_start")
                sibling_before = read_cpu_counters(sibling_cpus) if sibling_cpus else None
                wait_limit = args.paired_max_wait_fraction if quality_cpu is not None else lab.max_wait_fraction()
                isolated = {}
                with thread.window(max_wait_fraction=wait_limit) as window:
                    if args.isolated_transactions:
                        crafted, isolated = craft_mixed_isolated(server, player, index, args.mixed_shift_count, thread, wait_limit)
                    elif args.mixed_crafting:
                        crafted = craft_mixed(server, player, index, args.mixed_shift_count)
                        if args.recrafted_mixed:
                            crafted += craft_recrafted_shears(server, player)
                    elif dense_misses:
                        crafted = verify_dense_misses(player)
                    else:
                        crafted = craft_stack(server, player, four_slots)
                if sibling_before is not None:
                    record_sibling_quality(window.result, sibling_before, sibling_cpus, args.smt_sibling_max_busy_percent)
                await_client_fence(server, player, index)
                menu_result = server.rcon_json("fastrecipes_menu_finish") if args.menu_probe else {}
                if args.menu_probe:
                    expected_clicks = 18 if args.recrafted_mixed else 15
                    if (menu_result["menu_clicks"] != expected_clicks or menu_result["menu_cpu_ns"] <= 0
                            or menu_result["menu_allocated_bytes"] < 0):
                        raise RuntimeError(f"Unexpected menu timing result: {menu_result}")
                output.write(json.dumps({"batch": index, "crafts": crafted,
                                         "result_updates": player.result_updates - updates,
                                         **window.result, **menu_result, **isolated}) + "\n")
        if args.natural_gc:
            phase_events.append({"phase": "steady-end", "epoch_ns": time.time_ns()})
        if args.batch_crafting:
            server.wait_for_log("Fast Recipes crafting (?:update|packet batching) experiment initialized", 5)
        if args.lookup != "off":
            server.wait_for_log(f"Fast Recipes recipe experiment initialized: {args.lookup}", 5)
        if args.profile:
            subprocess.run(["jcmd", str(server.pid), "JFR.stop", "name=recipe-baseline"], check=True)
        if args.natural_gc:
            # No explicit GC or heap histogram in this study. Reloads are
            # separate episodes after the fixed steady exposure.
            with (report / "natural-reloads.jsonl").open("x", encoding="utf-8") as reload_output:
                for generation in range(1, 4):
                    started = time.time_ns()
                    start_line = len(server.lines)
                    server.rcon("reload")
                    server.wait_for_log(r"Loaded \d+ advancements", 45, start=start_line)
                    await_client_fence(server, player, f"natural-reload-{generation}-ready")
                    ready = time.time_ns()
                    for exposure in range(4):
                        before = read_cpu_counters(sibling_cpus)
                        with thread.window(max_wait_fraction=args.paired_max_wait_fraction) as sample:
                            if dense_misses:
                                crafts = verify_dense_misses(player)
                            else:
                                crafts = craft_mixed(server, player, f"natural-{generation}-{exposure}", args.mixed_shift_count)
                        try:
                            busy = max(cpu_busy_percent(before, read_cpu_counters(sibling_cpus)).values())
                        except ValueError:
                            busy = None
                        sample.result["smt_sibling_cpu_busy_percent"] = busy
                        sample.result["quality_pass"] = (sample.result["quality_pass"] and busy is not None
                                                         and busy <= args.smt_sibling_max_busy_percent)
                        await_client_fence(server, player, f"natural-reload-{generation}-{exposure}")
                        reload_output.write(json.dumps({"generation": generation, "exposure": exposure,
                                                        "reload_start_epoch_ns": started,
                                                        "reload_ready_epoch_ns": ready,
                                                        "crafts": crafts, **sample.result}) + "\n")
                        reload_output.flush()
            (report / "phase-events.json").write_text(json.dumps(phase_events, indent=2) + "\n")
            (report / "setup.log").write_text("\n".join(line for line in server.lines
                if "Fast Recipes setup" in line) + "\n", encoding="utf-8")
        if args.heap_diagnostic:
            heap_exposures = []
            for generation in ("initial", "reloaded"):
                if args.cold_diagnostic:
                    phase_events.append({"phase": f"{generation}-pre-histogram" if generation == "initial" else "reload-start",
                                         "epoch_ns": time.time_ns()})
                if generation == "reloaded":
                    start = len(server.lines)
                    server.rcon("reload")
                    server.wait_for_log(r"Loaded \d+ advancements", 45, start=start)
                    if args.cold_diagnostic:
                        phase_events.append({"phase": "reload-exposure-start", "epoch_ns": time.time_ns()})
                        with (report / "reload-windows.jsonl").open("x", encoding="utf-8") as reload_samples:
                            for index in range(args.trials):
                                sibling_before = read_cpu_counters(sibling_cpus) if sibling_cpus else None
                                with thread.window(max_wait_fraction=args.paired_max_wait_fraction) as sample:
                                    if dense_misses:
                                        crafts = verify_dense_misses(player)
                                    else:
                                        crafts = craft_stack(server, player, four_slots)
                                if sibling_before is not None:
                                    record_sibling_quality(sample.result, sibling_before, sibling_cpus, args.smt_sibling_max_busy_percent)
                                await_client_fence(server, player, f"reload-{index}")
                                reload_samples.write(json.dumps({"batch": index, "crafts": crafts, **sample.result}) + "\n")
                        phase_events.append({"phase": "reloaded-pre-histogram", "epoch_ns": time.time_ns()})
                    elif dense_misses:
                        verify_dense_misses(player)
                    else:
                        craft_stack(server, player, four_slots)
                if args.heap_key_exposure:
                    heap_exposures.append(expose_heap_keys(server, player, dense_misses, generation))
                with (report / f"heap-{generation}.txt").open("w", encoding="utf-8") as heap:
                    subprocess.run(["jcmd", str(server.pid), "GC.class_histogram"], stdout=heap,
                                   stderr=subprocess.STDOUT, check=True, timeout=60)
                if args.cold_diagnostic:
                    phase_events.append({"phase": f"{generation}-post-histogram", "epoch_ns": time.time_ns()})
            if args.heap_key_exposure:
                (report / "heap-key-exposure.json").write_text(json.dumps(heap_exposures, indent=2) + "\n")
            if args.cold_diagnostic:
                (report / "phase-events.json").write_text(json.dumps(phase_events, indent=2) + "\n")
            (report / "setup.log").write_text("\n".join(line for line in server.lines
                if "Fast Recipes setup" in line) + "\n", encoding="utf-8")
        player.assert_connected()
        diagnostics = server.suspicious_lines()
        if diagnostics:
            raise RuntimeError("Unexpected server diagnostics:\n" + "\n".join(diagnostics))
        if dense_misses:
            print(f"Verified {args.trials * MISS_SWAPS} empty results from measured grid swaps", flush=True)
        else:
            print(f"Verified {args.trials * crafted} measured crafts", flush=True)
    finally:
        player.disconnect()
        try:
            server.stop()
        finally:
            if server.running:
                server.kill()
            if args.natural_gc and (server.directory / "gc.log").is_file():
                shutil.copy2(server.directory / "gc.log", report / "gc.log")


    if args.cold_diagnostic:
        shutil.copy2(server.directory / "gc.log", report / "gc.log")

    if args.check_remainders:
        stats_path = server.world / "players" / "stats" / f"{player.uuid}.json"
        stats = json.loads(stats_path.read_text(encoding="utf-8"))["stats"]["minecraft:crafted"]
        item, per_craft = ("crafting_table", 1) if four_slots else ("oak_planks", 4)
        if stats.get("minecraft:honey_block") != 1 or stats.get(f"minecraft:{item}") != (
            (args.trials + args.warmup) * INPUT_COUNT * per_craft
        ):
            raise RuntimeError(f"Unexpected saved crafting statistics: {stats}")
        print("Verified saved crafting statistics", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("install", "packets", "mod"):
        parser.add_argument(f"--{flag}", type=Path, required=True)
    parser.add_argument("--dataset", choices=("vanilla", "heavy", "same-slots", "dense-pivot"), required=True)
    parser.add_argument("--four-slot-craft", action="store_true",
                        help="craft tables instead of planks on the built-in or mixed-slot pack")
    parser.add_argument("--table-craft", action="store_true", help="use a 3×3 crafting table menu")
    parser.add_argument("--mixed-crafting", action="store_true", help="alternate ordinary clicks and shift-click runs")
    parser.add_argument("--paired-transactions", choices=("off", "adaptive-cache", "adaptive-hashed"), help="alternate production lookup arms inside one experimental server")
    parser.add_argument("--paired-batching", choices=("off", "on"), help="compare batching with hash16 in both arms; off is A/A")
    parser.add_argument("--paired-window-transactions", type=int, choices=(1, 2, 4, 8, 16), default=1,
                        help="complete transactions per arm window; experimental calibration")
    parser.add_argument("--paired-inventory-tracking", action="store_true",
                        help="use exact inventory acknowledgements in stock mixed crossover too")
    parser.add_argument("--batch-reuse-experiment", choices=("aa", "ab"),
                        help="both batching arms enabled; compare fresh/fresh or fresh/reused scope storage")
    parser.add_argument("--batch-lifecycle-experiment", choices=("aa", "ab"),
                        help="both batching arms enabled; compare remove/remove or remove/set(null)")
    parser.add_argument("--batch-hook-diagnostic", choices=("counts", "timed"),
                        help="companion-only instrumented hook diagnostic, not qualification")
    parser.add_argument("--isolated-benchmark-world", action="store_true",
                        help="freeze daylight/weather, prevent spawning and assert full player health")
    parser.add_argument("--trace-workload", action="store_true",
                        help="baseline-only functional click trace, not performance evidence")
    parser.add_argument("--paired-workload", choices=("mixed", "ordinary", "remainders", "table9"),
                        default="mixed", help="paired batching workload; expanded fixtures opt into inventory tracking")
    parser.add_argument("--packet-only-batching", action="store_true",
                        help="install and exercise a public Fabric custom ingredient in paired batching")
    parser.add_argument("--isolated-transactions", action="store_true", help="also time result-taking phases with staging outside")
    parser.add_argument("--menu-probe", action="store_true", help="measure menu-click CPU and allocation with the companion JAR")
    parser.add_argument("--recrafted-mixed", action="store_true", help="append eight packaged Recrafted copper-shears crafts per mixed window")
    parser.add_argument("--mixed-shift-count", type=int, choices=(4, 64), default=4)
    parser.add_argument("--lookup-probe", action="store_true", help="measure direct lookups with the local probe JAR")
    parser.add_argument("--paired-trace", choices=("original", "alternating", "diverse", "wide32", "wide64", "wide64-burst", "wide64-hot", "wide64-mixed", "wide64-phase"), default="original")
    parser.add_argument("--paired-lookup-mode", choices=("off", "combined", "hash-tree", "cache", "combined-cache", "adaptive-cache", "combined-to-combined", "combined-to-adaptive-cache", "adaptive-to-adaptive-cache", "adaptive16-to-adaptive-cache", "adaptive16-to-hashed", "hashed16-to-hashed", "hashed16-to-admission", "hashed16-to-probation", "combined-to-hashed", "adaptive-to-hashed", "combined-to-probation", "adaptive-to-probation"),
                        help="compare two lookup instances in the same server JVM")
    parser.add_argument("--paired-candidate-first", action="store_true",
                        help="start the paired window schedule with the candidate first")
    parser.add_argument("--paired-max-wait-fraction", type=float, default=0.05,
                        help="maximum server-thread runqueue wait fraction for paired probe windows")
    parser.add_argument("--smt-sibling-max-busy-percent", type=float, default=10.0,
                        help="maximum busy percentage for the target core's SMT sibling during a paired window")
    parser.add_argument("--trials", type=int, default=12)
    parser.add_argument("--warmup", type=int, default=4)
    parser.add_argument("--extra-mod", action="append", type=Path, default=[])
    parser.add_argument("--lookup", choices=("off", "loop", "occupancy", "ingredient", "combined", "cache", "combined-cache", "hash-tree", "hash-tree-cache", "adaptive-cache", "adaptive-hashed"), default="off")
    parser.add_argument("--batch-crafting", action="store_true")
    parser.add_argument("--cache-entries", type=int, choices=range(1, 17), default=1)
    parser.add_argument("--check-remainders", action="store_true")
    parser.add_argument("--heap-diagnostic", action="store_true")
    parser.add_argument("--heap-key-exposure", action="store_true", help="matched sixteen-key menu exposure before heap histograms")
    parser.add_argument("--natural-gc", action="store_true", help="steady crafting or dense misses, natural GC logs, three subsequent reloads")
    parser.add_argument("--cold-diagnostic", action="store_true", help="record first exposure, matched reload exposure and GC logs separately")
    parser.add_argument("--profile", action="store_true", help="keep a separate JFR diagnostic recording")
    parser.add_argument("--transaction-quality-cpu", type=int, help="require pinned server thread and qualify SMT activity during transactions")
    parser.add_argument("--separate-transaction-workers", action="store_true",
                        help="launch JVM workers off the measured core, then pin the server thread")
    parser.add_argument("--server-thread-cpu", type=int, help="pin the profiled lookup probe's server thread to this CPU")
    parser.add_argument("--require-quiet-host", action="store_true",
                        help="wait for a quiet host before creating or starting the test server")
    parser.add_argument("--quiet-load", type=float, default=4.0, help="maximum one-minute load for the quiet-host gate")
    parser.add_argument("--quiet-timeout", type=float, default=600.0,
                        help="seconds to wait for the quiet-host gate")
    parser.add_argument("--quiet-core-cpu", type=int,
                        help="wait for this logical CPU and all SMT siblings to be quiet before server startup")
    parser.add_argument("--quiet-core-busy-percent", type=float, default=10.0,
                        help="maximum pre-run busy percentage for every thread on the selected physical core")
    parser.add_argument("--quiet-core-pressure", type=float, default=5.0,
                        help="maximum system CPU PSI some avg10 percentage for the quiet-core gate")
    parser.add_argument("--quiet-core-stable-samples", type=int, default=1,
                        help="consecutive one-second quiet-core samples required before startup")
    parser.add_argument("--accept-eula", action="store_true")
    args = parser.parse_args()
    if args.server_thread_cpu is not None and not ((args.lookup_probe and args.profile)
                                                   or args.paired_lookup_mode is not None):
        parser.error("--server-thread-cpu requires a profiled or paired lookup probe")
    if args.packet_only_batching and args.paired_batching is None:
        parser.error("--packet-only-batching requires --paired-batching")
    if args.paired_batching is not None and (args.paired_transactions != "adaptive-hashed" or args.cache_entries != 16 or args.batch_crafting):
        parser.error("paired batching requires hash16 arms and startup batching off")
    if args.batch_reuse_experiment and args.batch_lifecycle_experiment:
        parser.error("reuse and lifecycle experiments are mutually exclusive")
    if (args.batch_lifecycle_experiment or args.batch_reuse_experiment) and (args.paired_batching != "on" or not args.isolated_benchmark_world
            or not args.paired_inventory_tracking or args.batch_hook_diagnostic or args.trace_workload
            or args.paired_transactions != "adaptive-hashed" or args.cache_entries != 16):
        parser.error("lifecycle experiment requires isolated uninstrumented hash16 batching")
    if args.batch_hook_diagnostic and (args.paired_batching != "on" or not args.isolated_benchmark_world
            or args.trace_workload or not args.paired_inventory_tracking):
        parser.error("batch hook diagnostic requires isolated, tracked A/B batching without click tracing")
    if args.isolated_benchmark_world and args.paired_batching is None:
        parser.error("isolated benchmark world requires paired batching")
    if (args.paired_window_transactions != 1 or args.paired_inventory_tracking) and args.paired_batching is None:
        parser.error("aggregated windows and paired inventory tracking require paired batching")
    if args.trace_workload and args.paired_window_transactions != 1:
        parser.error("trace individual transactions, not aggregated windows")
    if args.trace_workload and (args.paired_batching != "off" or args.paired_workload == "mixed"):
        parser.error("--trace-workload requires a batching-disabled expanded workload")
    if args.paired_workload != "mixed" and (args.paired_batching is None or args.mixed_crafting
            or args.dataset not in ("vanilla", "same-slots") or args.check_remainders
            or args.table_craft != (args.paired_workload == "table9")):
        parser.error("expanded workload requires paired batching, no mixed flag, and table menu only for table9")
    if args.paired_transactions is not None and (args.lookup != "off" or (args.paired_workload == "mixed" and not args.mixed_crafting)
            or not args.separate_transaction_workers or args.transaction_quality_cpu is None or args.menu_probe
            or args.isolated_transactions or args.natural_gc or args.recrafted_mixed):
        parser.error("paired transactions require off launch, supported fixture and separate worker affinity")
    if args.isolated_transactions and (not args.mixed_crafting or args.menu_probe or args.recrafted_mixed):
        parser.error("isolated transaction windows require the stock mixed fixture without menu instrumentation")
    if (args.menu_probe or args.recrafted_mixed) and not args.mixed_crafting:
        parser.error("menu or Recrafted diagnostics require mixed crafting")
    if args.heap_key_exposure and not args.cold_diagnostic:
        parser.error("heap key exposure requires cold heap diagnostics")
    if args.natural_gc and (args.heap_diagnostic or args.lookup_probe or args.transaction_quality_cpu is None
                            or not (args.mixed_crafting or args.dataset == "dense-pivot")):
        parser.error("natural GC requires hosted mixed/dense transactions without heap inspection")
    if args.cold_diagnostic and (not args.heap_diagnostic or args.warmup != 0 or args.lookup_probe):
        parser.error("cold diagnostics require heap diagnostics, zero warmup and transaction fixture")
    if args.separate_transaction_workers and args.transaction_quality_cpu is None:
        parser.error("separate workers require a transaction quality CPU")
    if args.transaction_quality_cpu is not None and (args.lookup_probe or args.transaction_quality_cpu != args.quiet_core_cpu):
        parser.error("transaction quality requires a matching quiet-core gate and a non-probe fixture")
    if args.paired_lookup_mode is not None and not args.lookup_probe:
        parser.error("--paired-lookup-mode requires --lookup-probe")
    if args.quiet_load < 0 or args.quiet_timeout < 0 or args.quiet_core_cpu is not None and args.quiet_core_cpu < 0:
        parser.error("quiet-host load and timeout and quiet-core CPU must be nonnegative")
    if (args.paired_max_wait_fraction < 0 or args.paired_max_wait_fraction > 1
            or args.smt_sibling_max_busy_percent < 0 or args.smt_sibling_max_busy_percent > 100
            or args.quiet_core_busy_percent < 0 or args.quiet_core_busy_percent > 100
            or args.quiet_core_pressure < 0 or args.quiet_core_stable_samples < 1):
        parser.error("paired wait and quiet-core limits are out of range")
    if args.paired_lookup_mode is not None and args.quiet_core_cpu != args.server_thread_cpu:
        parser.error("paired lookup requires a quiet-core gate for the server-thread CPU")
    if not args.accept_eula:
        parser.error("--accept-eula is required to start the isolated server")
    if args.trials < 1 or args.warmup < 0:
        parser.error("trials must be positive and warmup nonnegative")
    if args.dataset == "dense-pivot" and (args.check_remainders or args.table_craft or args.batch_crafting):
        parser.error("dense-pivot measures empty inventory-grid updates without result takes")
    if args.mixed_crafting and (args.dataset == "dense-pivot" or args.table_craft or args.check_remainders
                               or args.heap_diagnostic or args.four_slot_craft or args.batch_crafting):
        parser.error("mixed crafting uses the player inventory with its own verified output and no batching")
    measure(args)


if __name__ == "__main__":
    main()
