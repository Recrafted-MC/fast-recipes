#!/usr/bin/env python3
"""Exercise real workload functions against a deterministic boundary model."""
import ast
import json
from pathlib import Path
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "benchmarks/server_baseline.py"
NAMES = {"fill_crafting_slot", "craft_ordinary", "craft_table9", "check_remainders",
         "craft_remainders", "paired_workload_shape"}
nodes = [n for n in ast.parse(SOURCE.read_text()).body
         if isinstance(n, ast.FunctionDef) and n.name in NAMES]
assert {n.name for n in nodes} == NAMES
ns = dict(ServerProcess=object, InventoryClient=object, json=json)
exec(compile(ast.Module(body=nodes, type_ignores=[]), str(SOURCE), "exec"), ns)

EMPTY = (None, 0)


class Fixture:
    """Model only the specified workload, not arbitrary Minecraft recipes."""
    def __init__(self, workload, *, missing_deposit=False, missing_remainder=False):
        self.workload = workload
        self.container_id = int(workload == "table9")
        self.name = "RecipeBaseline"
        self.item_ids = {"minecraft:" + item: item for item in
                         ("oak_log", "oak_planks", "iron_ingot", "iron_nugget", "iron_bars",
                          "iron_block", "honey_bottle", "honey_block", "glass_bottle")}
        self.slot_stacks = dict.fromkeys(range(46), EMPTY)
        self.inventory_updates = self.result_observations = 0
        self.result_count = 0
        self.carried = 0
        self.clicks = []
        self.previews = []
        self.bottles = 0
        self.output = 0
        self.missing_deposit = missing_deposit
        self.missing_remainder = missing_remainder

    def hotbar_zero(self):
        return 37 if self.container_id else 36

    def four_slot_grid(self):
        return (1, 2, 3, 4)

    def await_stack(self, slot, stack):
        if self.slot_stacks[slot] != stack:
            raise RuntimeError(f"Wrong stack in slot {slot}: expected {stack}, got {self.slot_stacks[slot]}")

    def await_result(self, after, count=None):
        if self.result_observations <= after or (count is not None and count != self.result_count):
            raise RuntimeError(f"Wrong preview: expected {count}, got {self.result_count}")

    def command(self, _):
        pass

    def wait_for_message(self, *_):
        pass

    def refresh(self):
        grid = [self.slot_stacks[i] for i in range(1, 10 if self.container_id else 5)]
        occupied = [stack for stack in grid if stack[1]]
        result = EMPTY
        if self.workload == "ordinary" and occupied:
            result = ("oak_planks", 4)
        elif self.workload == "table9":
            result = {1: ("iron_nugget", 9), 6: ("iron_bars", 16),
                      9: ("iron_block", 1)}.get(len(occupied), EMPTY)
        elif self.workload == "remainders" and len(occupied) == 4 and all(
                stack == ("honey_bottle", 1) for stack in occupied):
            result = ("honey_block", 1)
        self.slot_stacks[0] = result
        self.result_count = result[1]
        self.result_observations += 1

    def click(self, slot, button, action):
        self.clicks.append((slot, button, action))
        if action == 2:
            h = self.hotbar_zero()
            self.slot_stacks[slot], self.slot_stacks[h] = self.slot_stacks[h], self.slot_stacks[slot]
            self.refresh()
            if self.workload == "table9":
                self.previews.append(self.slot_stacks[0])
        elif slot == 0 and action == 0:
            item, count = self.slot_stacks[1]
            assert item == "oak_log" and count > 0
            self.slot_stacks[1] = (item, count - 1) if count > 1 else EMPTY
            self.carried += 4
            self.refresh()
        elif slot == 9 and action == 0:
            if not self.missing_deposit:
                self.slot_stacks[9] = ("oak_planks", self.carried)
                self.output, self.carried = self.carried, 0
        elif slot == 0 and action == 1:
            if self.workload == "table9":
                counts = {self.slot_stacks[i][1] for i in range(1, 10)}
                assert len(counts) == 1
                self.output = counts.pop()
                for i in range(1, 10):
                    self.slot_stacks[i] = EMPTY
            else:
                self.output = 1
                for i in self.four_slot_grid():
                    self.slot_stacks[i] = ("glass_bottle", 1)
                if self.missing_remainder:
                    self.slot_stacks[1] = EMPTY
            self.refresh()
        else:
            raise AssertionError((slot, action))

    def rcon(self, command):
        parts = command.split()
        if parts[:2] == ["item", "replace"]:
            item = parts[6].split(":")[-1]
            count = int(parts[7]) if len(parts) > 7 else 1
            h = self.hotbar_zero()
            if item == "air":
                assert self.slot_stacks[h] == ("glass_bottle", 1)
                self.bottles += 1
                self.slot_stacks[h] = EMPTY
            else:
                self.slot_stacks[h] = (item, count)
            self.inventory_updates += 1
            return "Replaced 1 slot(s)"
        if parts[:2] == ["data", "get"]:
            assert self.slot_stacks[self.hotbar_zero()] == ("glass_bottle", 1)
            return '{id: "minecraft:glass_bottle", count: 1}'
        if parts[0] == "clear":
            n = self.output + self.carried
            if parts[-1] == "0":
                return f"Found {n} items"
            self.output = self.carried = 0
            self.slot_stacks[9] = EMPTY
            return f"Removed {n} items"
        raise AssertionError(command)


class Tests(unittest.TestCase):
    def test_ordinary_real_sequence(self):
        f = Fixture("ordinary")
        self.assertEqual(ns["craft_ordinary"](f, f, "test"), 16)
        self.assertEqual(f.clicks, [(1, 0, 2)] + [(0, 0, 0)] * 16 + [(9, 0, 0)])
        self.assertEqual(len(f.clicks), ns["paired_workload_shape"]("ordinary", 64)[1])

    def test_clear_cannot_hide_missing_deposit(self):
        f = Fixture("ordinary", missing_deposit=True)
        with self.assertRaisesRegex(RuntimeError, "Wrong stack in slot 9"):
            ns["craft_ordinary"](f, f, "test")

    def test_table9_real_sequence_and_previews(self):
        f = Fixture("table9")
        self.assertEqual(ns["craft_table9"](f, f, 64), 64)
        self.assertEqual(f.previews, [("iron_nugget", 9)] + [EMPTY] * 4 +
                         [("iron_bars", 16)] + [EMPTY] * 2 + [("iron_block", 1)])
        self.assertEqual(f.clicks, [(i, 0, 2) for i in range(1, 10)] + [(0, 0, 1)])

    def test_remainders_real_sequence(self):
        f = Fixture("remainders")
        self.assertEqual(ns["craft_remainders"](f, f), 8)
        self.assertEqual(f.bottles, 32)
        self.assertEqual(len(f.clicks), ns["paired_workload_shape"]("remainders", 64)[1])
        self.assertFalse(any(stack[1] for stack in f.slot_stacks.values()))

    def test_missing_remainder_fails_before_clear(self):
        f = Fixture("remainders", missing_remainder=True)
        with self.assertRaisesRegex(RuntimeError, "Wrong stack in slot 1"):
            ns["check_remainders"](f, f)
        self.assertEqual(f.bottles, 0)


if __name__ == "__main__":
    unittest.main()
