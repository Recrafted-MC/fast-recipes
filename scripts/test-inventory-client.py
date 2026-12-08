#!/usr/bin/env python3
"""Exercise actual inventory client handlers without Minecraft or mc-tooling."""
import ast
import struct
import unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / "benchmarks/server_baseline.py"


class Reader:
    def __init__(self, values):
        self.values = iter(values)

    def varint(self):
        return next(self.values)

    def take(self, size):
        assert size == 2
        return struct.pack(">h", next(self.values))


class Bot:
    def _update(self, callback):
        callback(None)

    def wait_for(self, predicate, timeout, description):
        if not predicate(None):
            raise TimeoutError(description)


def load():
    tree = ast.parse(SOURCE.read_text())
    names = {"read_stack_prefix", "read_simple_container", "InventoryClient"}
    nodes = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name in names]
    assert {n.name for n in nodes} == names
    ns = dict(Bot=Bot, struct=struct)
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(SOURCE), "exec"), ns)
    return ns["InventoryClient"]


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.client = load()()
        self.client.slot_stacks = {}

    def slot(self, slot, count, item=None, state=2):
        self.client._play_container_set_slot(Reader([0, state, slot, count] + ([item] if count else [])))

    def test_unrelated_packet_cannot_acknowledge_staging(self):
        self.slot(8, 64, 17)
        with self.assertRaises(TimeoutError):
            self.client.await_stack(36, (17, 64))
        self.slot(36, 64, 18)
        with self.assertRaises(TimeoutError):
            self.client.await_stack(36, (17, 64))
        self.slot(36, 64, 17)
        self.client.await_stack(36, (17, 64))

    def test_full_snapshot_observes_preview_without_counting_slot_packet(self):
        self.slot(0, 1, 17)
        before = self.client.result_observations
        self.client._play_container_set_content(Reader([0, 3, 2, 0, 1, 18, 0, 0]))
        self.client.await_result(before, 0)
        self.assertEqual(self.client.result_updates, 1)
        self.assertEqual(self.client.full_result_updates, 1)
        self.assertEqual(self.client.full_content_updates, 1)
        self.assertEqual(self.client.slot_stacks[1], (18, 1))

    def test_full_snapshot_decodes_hotbar(self):
        self.client._play_container_set_content(Reader([0, 3, 46] + [0] * 36 + [64, 17, 0, 0] + [0] * 9))
        self.client.await_stack(36, (17, 64))
        self.assertEqual(self.client.result_updates, 0)

    def test_opaque_component_tail_invalidates_stale_slots(self):
        self.slot(36, 64, 17)
        self.client._play_container_set_content(Reader([0, 3, 46, 1, 19, 1, 0]))
        self.assertEqual(self.client.result_count, 1)
        self.assertNotIn(36, self.client.slot_stacks)
        with self.assertRaises(TimeoutError):
            self.client.await_stack(36, (17, 64))

    def test_other_container_ignored(self):
        self.client._play_container_set_content(Reader([7]))
        self.assertEqual(self.client.full_content_updates, 0)
        self.assertEqual(self.client.result_observations, 0)


if __name__ == "__main__":
    unittest.main()
