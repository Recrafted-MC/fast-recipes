#!/usr/bin/env python3
"""Compare furnace caches against stock Fabric and Lithium on dedicated servers."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
from statistics import median
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
TOOLING = ROOT.parent / "mc-tooling"
sys.path[:0] = [str(TOOLING / "mc-testkit"), str(TOOLING / "mc-lab")]

from mc_lab.cpu import ServerThread
from mc_lab.design import balanced_orders
from mc_lab.profile import LabConfig
from mc_lab.stats import summarize_paired_changes
from mc_testkit.protocol import PacketIds
from mc_testkit.server import ServerProcess

ARMS = {
    "off": (False, False), "off-repeat": (False, False), "hits": (True, False),
    "misses": (False, True), "both": (True, True),
}
INPUTS = {
    "raw_iron": "iron_ingot", "sand": "glass", "cobblestone": "stone", "bedrock": None,
}
WORKLOADS = {"steady": ("raw_iron",), "alternating": ("sand", "cobblestone"), "invalid": ("bedrock",)}
POSITIONS = tuple(f"{x} 200 {z}" for x in range(2, 14) for z in range(2, 10))
NAMESPACE = "fast_recipes_furnace_study"
TICKS = 405


def save(path: Path, data) -> None:
    pending = path.with_suffix(".tmp")
    pending.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    pending.replace(path)


def install_fixture(world: Path, extra_recipes: int) -> str:
    pack = world / "datapacks" / NAMESPACE
    data = pack / "data" / NAMESPACE
    functions = data / "function"
    functions.mkdir(parents=True)
    save(pack / "pack.mcmeta", {
        "pack": {"description": "Fast Recipes furnace study", "min_format": [121, 0], "max_format": [121, 0]},
    })

    def write(name, commands):
        (functions / f"{name}.mcfunction").write_text("\n".join(commands) + "\n", encoding="utf-8")

    write("place", (f"setblock {pos} minecraft:furnace" for pos in POSITIONS))
    write("remove", (
        command for pos in POSITIONS
        for command in (f"data merge block {pos} {{Items:[]}}", f"setblock {pos} minecraft:air")
    ))
    for source, output in INPUTS.items():
        write(f"load_{source}", (
            command
            for pos in POSITIONS
            for command in (
                f"item replace block {pos} container.0 with minecraft:{source} 2",
                f"item replace block {pos} container.1 with minecraft:coal 2",
                f"item replace block {pos} container.2 with minecraft:air",
            )
        ))
        if output is None:
            condition = (
                'if data block {pos} {Items:[{Slot:0b,id:"minecraft:bedrock",count:2},'
                '{Slot:1b,id:"minecraft:coal",count:2}]} unless data block {pos} Items[{Slot:2b}]'
            )
        else:
            condition = (
                f'if data block {{pos}} {{Items:[{{Slot:2b,id:"minecraft:{output}",count:2}}]}} '
                'unless data block {pos} Items[{Slot:0b}]'
            )
        write(f"check_{source}", (
            f"execute {condition.replace('{pos}', pos)} run scoreboard players add verified fr_furnaces 1"
            for pos in POSITIONS
        ))

    if extra_recipes:
        recipes = data / "recipe"
        recipes.mkdir()
        fixture = json.dumps({
            "type": "minecraft:smelting", "ingredient": "minecraft:barrier",
            "result": {"id": "minecraft:emerald"}, "cookingtime": 200, "experience": 0,
        })
        for number in range(extra_recipes):
            (recipes / f"load_{number:05}.json").write_text(fixture, encoding="utf-8")

    digest = sha256()
    for file in sorted(path for path in pack.rglob("*") if path.is_file()):
        digest.update(file.relative_to(pack).as_posix().encode() + b"\0" + file.read_bytes() + b"\0")
    return digest.hexdigest()


def function(server, name: str) -> None:
    reply = server.rcon(f"function {NAMESPACE}:{name}")
    if reply != f"Running function {NAMESPACE}:{name}":
        raise RuntimeError(f"Fixture function {name} failed: {reply}")


def measure(server, lab: LabConfig, output: Path, windows: int, warmup: int, workloads) -> dict:
    thread = ServerThread.of(server.pid)
    measured = {workload: [] for workload in workloads}
    with output.open("x", encoding="utf-8", buffering=1) as stream:
        for name in workloads:
            sources = WORKLOADS[name]
            function(server, "place")
            for index in range(warmup + windows):
                source = sources[index % len(sources)]
                with thread.window(lab.max_wait_fraction()) as window:
                    function(server, f"load_{source}")
                    start = len(server.lines)
                    server.rcon(f"tick sprint {TICKS}t")
                    server.wait_for_log("Sprint completed", 45, start=start)
                server.rcon("scoreboard players set verified fr_furnaces 0")
                function(server, f"check_{source}")
                reply = server.rcon("scoreboard players get verified fr_furnaces")
                if reply != f"verified has {len(POSITIONS)} [fr_furnaces]":
                    raise RuntimeError(f"{name} with {source} did not verify every furnace: {reply}")
                row = {"workload": name, "batch": index - warmup, "source": source, "ticks": TICKS,
                       "verified_furnaces": len(POSITIONS), **window.result}
                stream.write(json.dumps(row) + "\n")
                if index >= warmup:
                    measured[name].append(row)
            function(server, "remove")
    return {
        name: {"cpu_ns": median(row["cpu_ns"] for row in rows),
               "wall_ns": median(row["wall_ns"] for row in rows),
               "windows": len(rows), "quality_passes": sum(row["quality_pass"] for row in rows),
               "verified_furnaces": sum(row["verified_furnaces"] for row in rows)}
        for name, rows in measured.items()
    }


def run(args, lab, packets, lithium, arm, samples, workloads):
    session = f"furnace-study-{uuid4().hex[:10]}"
    mods = args.install / "test-mods" / session
    mods.mkdir(parents=True)
    for jar in (args.mod, *([args.lithium] if lithium else [])):
        shutil.copy2(jar, mods)
    options = lab.server_options()
    hits, misses = ARMS[arm]
    server = ServerProcess(
        args.install, session, "java", packets, loader="fabric", mods=mods,
        command_prefix=options["command_prefix"],
        jvm_args=["-Xmx2G", *options["jvm_args"], f"-Dfastrecipes.furnaceHits={str(hits).lower()}",
                  f"-Dfastrecipes.furnaceMisses={str(misses).lower()}"],
    )
    console = server.directory / "console.log"
    print(f"{samples.stem}: {console}", flush=True)
    save(samples.with_suffix(".meta.json"), {"console": str(console)})
    try:
        fixture = install_fixture(server.world, args.extra_recipes)
        if args.ordinary:
            properties = server.directory / "server.properties"
            generator = {"biome": "minecraft:plains", "layers": [
                {"block": "minecraft:bedrock", "height": 1},
                {"block": "minecraft:dirt", "height": 2},
                {"block": "minecraft:grass_block", "height": 1},
            ]}
            with properties.open("a", encoding="utf-8") as stream:
                stream.write("level-type=minecraft:flat\n")
                stream.write(f"generator-settings={json.dumps(generator)}\n")
        server.start()
        server.rcon("whitelist off")
        for rule, value in lab.gamerules.items():
            reply = server.rcon(f"gamerule {rule} {value}")
            if reply != f"Game rule {rule} is now set to {value}":
                raise RuntimeError(f"Failed to set {rule}={value}: {reply}")
        bot = server.bot("FurnaceStudy")
        bot.assert_connected()
        server.rcon("setblock 0 200 0 minecraft:stone")
        server.rcon(f"tp {bot.name} 0.5 201 0.5")
        server.rcon("scoreboard objectives add fr_furnaces dummy")
        server.rcon("tick freeze")
        measurements = measure(server, lab, samples, args.windows, args.warmup, workloads)
        bot.assert_connected()
        for enabled, message in ((hits, "a successful result"),
                                 (misses and "invalid" in workloads, "a negative result")):
            observed = any(f"experiment reused {message} for smelting" in line for line in server.lines)
            if observed != enabled:
                raise RuntimeError(f"Unexpected smelting cache reuse for {message}: expected {enabled}, observed {observed}")
        diagnostics = server.suspicious_lines()
        if diagnostics:
            raise RuntimeError(f"Unexpected server diagnostics: {diagnostics}")
        return {"fixture_sha256": fixture, "console": str(console), "samples": str(samples),
                "measurements": measurements}
    finally:
        try:
            server.stop()
        finally:
            if server.running:
                server.kill()


def summarize(output, orders, workloads):
    summary = {}
    fixture_hashes = set()
    for stack in ("fabric", "lithium"):
        complete = []
        for block, order in enumerate(orders):
            paths = {arm: output / f"{stack}-{block:02}-{arm}.json" for arm in order}
            if all(path.is_file() for path in paths.values()):
                runs = {arm: json.loads(path.read_text()) for arm, path in paths.items()}
                fixture_hashes.update(run["fixture_sha256"] for run in runs.values())
                complete.append({arm: run["measurements"] for arm, run in runs.items()})
        results = {}
        for workload in workloads:
            effects = {}
            for arm in orders[0]:
                if arm == "off":
                    continue
                changes = [100 * (block[arm][workload]["cpu_ns"] / block["off"][workload]["cpu_ns"] - 1)
                           for block in complete]
                effects[arm] = {"paired_deltas": changes, **summarize_paired_changes(
                    changes, minimum_gain_percent=None if arm == "off-repeat" else 5)}
            totals = {key: sum(run[workload][key] for block in complete for run in block.values())
                      for key in ("windows", "quality_passes", "verified_furnaces")}
            results[workload] = {**totals, "effects": effects}
        summary[stack] = {"complete_blocks": len(complete), "workloads": results}
    if len(fixture_hashes) > 1:
        raise RuntimeError("Campaign used different furnace fixtures")
    save(output / "summary.json", summary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    for key in ("install", "packets", "mod", "lithium"):
        parser.add_argument(f"--{key}", type=Path, required=True)
    parser.add_argument("--extra-recipes", type=int, default=0)
    parser.add_argument("--misses-only", action="store_true", help="compare miss caching with two off controls")
    parser.add_argument("--ordinary", action="store_true", help="measure valid smelts in a flat world")
    parser.add_argument("--blocks", type=int, default=6)
    parser.add_argument("--windows", type=int, default=4)
    parser.add_argument("--warmup", type=int, default=3)
    parser.add_argument("--accept-eula", action="store_true", required=True)
    args = parser.parse_args()
    if min(args.blocks, args.windows) < 1 or min(args.warmup, args.extra_recipes) < 0:
        parser.error("use positive blocks and windows and nonnegative warmups and extra recipes")
    if args.ordinary and not args.misses_only:
        parser.error("--ordinary requires --misses-only")
    args.install = args.install.resolve()
    args.output = args.output.resolve()
    args.output.mkdir(parents=True, exist_ok=True)
    os.environ["MC_TEST_PROTOCOL_VERSION"] = "777"
    lab = LabConfig.from_env()
    arms = ("off", "off-repeat", "misses") if args.misses_only else tuple(ARMS)
    workloads = ("steady", "alternating") if args.ordinary else tuple(WORKLOADS)
    orders = [list(order) for order in balanced_orders(arms, args.blocks, 263)]
    paths = (args.mod, args.lithium, args.packets, Path(__file__).resolve(),
             args.install / "fabric-server-launch.jar", args.install / "fabric-server-launcher.properties")
    plan = {"inputs": {str(path.resolve()): sha256(path.read_bytes()).hexdigest() for path in paths},
            "lab": lab.as_dict(), "orders": orders, "windows": args.windows, "warmup": args.warmup,
            "extra_recipes": args.extra_recipes, "ordinary": args.ordinary, "workloads": list(workloads)}
    path = args.output / "plan.json"
    if path.is_file() and json.loads(path.read_text()) != plan:
        parser.error("the existing plan differs; use a new output directory")
    save(path, plan)
    packets = PacketIds.load(args.packets)
    for block, order in enumerate(orders):
        for stack in ("fabric", "lithium"):
            for arm in order:
                name = f"{stack}-{block:02}-{arm}"
                checkpoint = args.output / f"{name}.json"
                if checkpoint.is_file():
                    continue
                for attempt in range(3):
                    number = 0
                    while (samples := args.output / f"{name}.{number}.jsonl").with_suffix(".meta.json").exists():
                        number += 1
                    try:
                        result = run(args, lab, packets, stack == "lithium", arm, samples, workloads)
                    except (ValueError, RuntimeError) as error:
                        save(samples.with_suffix(".error.json"), {"error": str(error)})
                        transient = str(error) == "server-thread CPU counters did not advance" or (
                            str(error).startswith("Unexpected server diagnostics: [")
                            and "Failed to request Minecraft Services public key" in str(error))
                        if attempt == 2 or not transient:
                            raise
                        print(f"Retrying {name}: {error}", flush=True)
                    else:
                        save(checkpoint, result)
                        summarize(args.output, orders, workloads)
                        print(f"Finished {name}", flush=True)
                        break
    summarize(args.output, orders, workloads)


if __name__ == "__main__":
    main()
