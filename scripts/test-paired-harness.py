#!/usr/bin/env python3
"""Execute the real harness functions with stubbed server/CPU boundaries.

No Minecraft install or external tooling is needed. Extract only these
functions from the actual harness AST to avoid unrelated imports.
"""
import ast
from contextlib import contextmanager
import json
from pathlib import Path
import re
import tempfile
from types import SimpleNamespace
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "benchmarks/server_baseline.py"


class FakeThread:
    @contextmanager
    def window(self, fraction):
        yield SimpleNamespace(result={"cpu_ns": 100, "quality_pass": True})


class FakeServer:
    pid = 1

    def __init__(self, change=False, bad_state=False, packet_only=False, wrong_lookup_count=False):
        self.events = []
        self.audit_count = 0
        self.current = None
        self.modes = {}
        self.batching = False
        self.retain_entry = False
        self.reuse_scope = False
        self.change = change
        self.bad_state = bad_state
        self.packet_only = packet_only
        self.wrong_lookup_count = wrong_lookup_count
        self.workload = "mixed"
        self.repetitions = 1

    def rcon(self, command):
        self.events.append(command)
        return "file/fast-recipes-heavy"

    def rcon_json(self, command):
        self.events.append(command)
        parts = command.split()
        if parts[0] == "fastrecipes_select_arm":
            _, arm, mode, capacity = parts
            self.current = dict(arm=int(arm), mode=mode, capacity=int(capacity), lookup_calls=0)
            self.modes[int(arm)] = (mode, int(capacity))
            return self.current.copy()
        if command == "fastrecipes_menu_finish":
            return dict(menu_clicks=self.repetitions * {"mixed": 15, "ordinary": 18, "remainders": 72, "table9": 10}[self.workload],
                        menu_cpu_ns=50, menu_allocated_bytes=100)
        if parts[0] == "fastrecipes_batch_arm":
            self.batching = parts[1] == "true"
            return {"batching": self.batching}
        if parts[0] == "fastrecipes_batch_lifecycle":
            self.retain_entry = parts[1] == "true"
            return {"retain_entry": self.retain_entry}
        if command == "fastrecipes_batch_lifecycle_status":
            return {"retain_entry": self.retain_entry}
        if parts[0] == "fastrecipes_batch_reuse":
            self.reuse_scope = parts[1] == "true"
            return {"reuse_scope": self.reuse_scope}
        if command == "fastrecipes_batch_reuse_status":
            return {"reuse_scope": self.reuse_scope, "idle_scope": self.reuse_scope and self.workload != "ordinary"}
        if command == "fastrecipes_batch_status":
            return {"batching": self.batching, "recomputations": self.batching and not self.packet_only}
        if command == "fastrecipes_arm_status":
            return dict(self.current, lookup_calls=self.repetitions * (151 if self.batching and self.workload != "ordinary" and (not self.packet_only or self.wrong_lookup_count) else 343))
        if command == "fastrecipes_arm_audit":
            self.audit_count += 1
            return dict(production_lookup_absent=not self.bad_state,
                        manager_identity=2 if self.change and self.audit_count == 2 else 1,
                        arms=[dict(arm=arm, mode=mode, capacity=capacity,
                                   lookup_present=mode != "off", hashed_storage=mode == "adaptive-hashed")
                              for arm, (mode, capacity) in sorted(self.modes.items())])
        if parts[0] == "fastrecipes_lookup_pair":
            return dict(lookups_per_arm=16 * int(parts[2]), baseline_cpu_ns=100,
                        candidate_cpu_ns=100, baseline_allocated_bytes=1,
                        candidate_allocated_bytes=1, candidate_first=parts[3] == "true")
        raise AssertionError(command)


def craft_mixed(server, player, label, count, *, fabric_fixture=False):
    if fabric_fixture != server.packet_only:
        raise AssertionError("Wrong workload")
    server.events.append(label)
    player.result_updates += 1 if server.batching else 4
    return 8 + count


def fake_workload(server, player, label, count):
    server.events.append(label)
    player.result_updates += 4 if server.workload == "ordinary" or not server.batching else 1
    return count


def load_harness():
    tree = ast.parse(SOURCE.read_text(), filename=str(SOURCE))
    wanted = {"measure_paired_transactions", "measure_paired_lookup_probe", "paired_workload_shape",
              "run_paired_workload", "verify_benchmark_world", "configure_benchmark_world",
              "benchmark_player_state", "protect_benchmark_player"}
    functions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in wanted]
    assert {node.name for node in functions} == wanted
    ns = dict(json=json, Path=Path, LabConfig=object, re=re,
              ServerThread=SimpleNamespace(of=lambda pid: FakeThread()),
              cpu_thread_siblings=lambda cpu: (0, 1),
              read_cpu_counters=lambda cpus: {},
              cpu_busy_percent=lambda before, after: {1: 0.0},
              craft_mixed=craft_mixed, await_client_fence=lambda *args: None,
              craft_ordinary=lambda server, player, label: fake_workload(server, player, label, 16),
              craft_remainders=lambda server, player: fake_workload(server, player, "remainders", 8),
              craft_table9=lambda server, player, count: fake_workload(server, player, "table9", count),
              time=SimpleNamespace(time_ns=lambda: 1, sleep=lambda _: None))
    exec(compile(ast.Module(body=functions, type_ignores=[]), str(SOURCE), "exec"), ns)
    return ns


class HarnessTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.report = Path(tmp.name)
        self.harness = load_harness()
        self.args = SimpleNamespace(warmup=1, trials=2, paired_candidate_first=False,
                                    paired_transactions="adaptive-hashed", cache_entries=16,
                                    mixed_shift_count=64, paired_max_wait_fraction=.25,
                                    smt_sibling_max_busy_percent=15, dataset="vanilla",
                                    paired_lookup_mode="hashed16-to-hashed", paired_trace="diverse",
                                    server_thread_cpu=0)

    def run_transactions(self, server):
        self.harness["measure_paired_transactions"](server, SimpleNamespace(result_updates=0),
                                                   FakeThread(), (1,), self.report, self.args)

    def test_world_settings_and_readback(self):
        class World:
            def __init__(self):
                self.rules = {}
                self.level = "normal"
                self.clock = 0
                self.weather = None

            def rcon(self, command):
                parts = command.split()
                if parts[0] == "gamerule":
                    if len(parts) == 3:
                        self.rules[parts[1]] = parts[2]
                    return f"Gamerule {parts[1]} is currently set to: {self.rules[parts[1]]}"
                if command == "difficulty peaceful":
                    self.level = "peaceful"
                elif command == "difficulty":
                    return f"The difficulty is {self.level}"
                elif command == "time set noon":
                    self.clock = 6000
                elif command == "time query minecraft:day":
                    return f"Timeline minecraft:day is at {self.clock} tick(s)"
                elif command == "weather clear":
                    self.weather = "clear"
                    return "Set the weather to clear"
                return "OK"
        world = World()
        state = self.harness["configure_benchmark_world"](world)
        self.assertEqual(state, {"spawn_mobs": False, "spawn_phantoms": False,
                         "advance_time": False, "advance_weather": False,
                         "difficulty": "peaceful", "day_ticks": 6000})
        self.assertEqual(world.weather, "clear")
        world.rules["minecraft:spawn_mobs"] = "true"
        with self.assertRaisesRegex(RuntimeError, "not false"):
            self.harness["verify_benchmark_world"](world)

    def test_survival_at_both_boundaries_and_failed_unit(self):
        self.args.paired_batching = "off"
        self.args.isolated_benchmark_world = True
        player = SimpleNamespace(result_updates=0, state=SimpleNamespace(health=20.0, respawns=0),
                                 assert_connected=lambda: None)
        server = FakeServer()
        self.harness["measure_paired_transactions"](server, player, FakeThread(), (1,), self.report, self.args)
        rows = [json.loads(line) for line in (self.report / "windows.jsonl").read_text().splitlines()]
        for r in rows:
            for arm in ("baseline", "candidate"):
                self.assertEqual(r[arm]["survival_before"], {"health": 20.0, "respawns": 0})
                self.assertEqual(r[arm]["survival_after"], r[arm]["survival_before"])
        (self.report / "windows.jsonl").unlink()
        def damage(server, player, label, count, **kwargs):
            player.state.health = 19.0
            player.result_updates += 4
            return 8 + count
        self.harness["craft_mixed"] = damage
        with self.assertRaisesRegex(RuntimeError, "survival invariant"):
            self.harness["measure_paired_transactions"](FakeServer(), player, FakeThread(), (1,), self.report, self.args)
        self.assertEqual((self.report / "windows.jsonl").read_text(), "")
        player.state.health = 20.0
        player.state.respawns = 1
        with self.assertRaisesRegex(RuntimeError, "survival invariant"):
            self.harness["benchmark_player_state"](player)

    def test_transaction_audits_and_order(self):
        server = FakeServer()
        self.run_transactions(server)
        audit = json.loads((self.report / "arm-audit.json").read_text())
        self.assertEqual(set(audit), {"after_warmup", "after_measurement"})
        self.assertEqual(audit["after_warmup"], audit["after_measurement"])
        audit_indices = [i for i, x in enumerate(server.events) if x == "fastrecipes_arm_audit"]
        self.assertEqual(len(audit_indices), 2)
        self.assertLess(server.events.index("pair--1-arm-0"), audit_indices[0])
        self.assertLess(server.events.index("pair--1-arm-1"), audit_indices[0])
        self.assertLess(audit_indices[0], server.events.index("pair-0-arm-0"))
        self.assertGreater(audit_indices[1], server.events.index("pair-1-arm-1"))
        rows = [json.loads(line) for line in (self.report / "windows.jsonl").read_text().splitlines()]
        self.assertEqual([row["batch"] for row in rows], [-1, 0, 1])
        self.assertEqual([row["candidate_first"] for row in rows], [True, False, True])

    def test_off_off_audits(self):
        self.args.paired_transactions = "off"
        self.args.cache_entries = 1
        self.run_transactions(FakeServer())
        state = json.loads((self.report / "arm-audit.json").read_text())["after_warmup"]
        self.assertTrue(all(not arm["lookup_present"] for arm in state["arms"]))

    def test_batching_keeps_hash16_in_both_arms(self):
        self.args.paired_batching = "on"
        server = FakeServer()
        self.run_transactions(server)
        self.assertEqual(server.modes, {0: ("adaptive-hashed", 16), 1: ("adaptive-hashed", 16)})
        self.assertFalse(server.batching)
        rows = [json.loads(line) for line in (self.report / "windows.jsonl").read_text().splitlines()]
        for row in rows:
            self.assertFalse(row["baseline"]["batching"])
            self.assertTrue(row["candidate"]["batching"])
            self.assertLess(row["candidate"]["lookup_calls"], row["baseline"]["lookup_calls"])
            self.assertLess(row["candidate"]["result_updates"], row["baseline"]["result_updates"])

    def test_reuse_compares_enabled_arms_and_resets(self):
        self.args.paired_batching = "on"
        self.args.packet_only_batching = True
        for phase in ("aa", "ab"):
            self.args.batch_reuse_experiment = phase
            server = FakeServer(packet_only=True)
            self.run_transactions(server)
            for row in map(json.loads, (self.report / "windows.jsonl").read_text().splitlines()):
                a, b = row["baseline"], row["candidate"]
                self.assertTrue(a["batching"] and b["batching"])
                self.assertFalse(a["reuse_scope"])
                self.assertIs(b["reuse_scope"], phase == "ab")
                self.assertFalse(a["idle_scope"])
                self.assertIs(b["idle_scope"], phase == "ab")
                self.assertEqual(a["lookup_calls"], b["lookup_calls"])
                self.assertEqual(a["result_updates"], b["result_updates"])
            self.assertFalse(server.reuse_scope)
            self.assertFalse(server.batching)
            (self.report / "windows.jsonl").unlink()
        self.harness["craft_mixed"] = lambda server, player, label, count, **kw: (
            setattr(player, "result_updates", player.result_updates + (2 if server.reuse_scope else 1)) or 8 + count)
        with self.assertRaisesRegex(RuntimeError, "Lifecycle variants changed functional counts"):
            self.run_transactions(FakeServer(packet_only=True))

    def test_lifecycle_compares_enabled_arms_and_resets(self):
        self.args.paired_batching = "on"
        self.args.packet_only_batching = True
        for phase in ("aa", "ab"):
            self.args.batch_lifecycle_experiment = phase
            server = FakeServer(packet_only=True)
            self.run_transactions(server)
            for row in map(json.loads, (self.report / "windows.jsonl").read_text().splitlines()):
                a, b = row["baseline"], row["candidate"]
                self.assertTrue(a["batching"] and b["batching"])
                self.assertFalse(a["retain_entry"])
                self.assertIs(b["retain_entry"], phase == "ab")
                self.assertEqual(a["lookup_calls"], b["lookup_calls"])
                self.assertEqual(a["result_updates"], b["result_updates"])
            self.assertFalse(server.retain_entry)
            self.assertFalse(server.batching)
            (self.report / "windows.jsonl").unlink()
        self.harness["craft_mixed"] = lambda server, player, label, count, **kw: (
            setattr(player, "result_updates", player.result_updates + (2 if server.retain_entry else 1)) or 8 + count)
        with self.assertRaisesRegex(RuntimeError, "Lifecycle variants changed functional counts"):
            self.run_transactions(FakeServer(packet_only=True))

    def test_packet_only_requires_same_lookup_count_and_reduced_packets(self):
        self.args.paired_batching = "on"
        self.args.packet_only_batching = True
        self.run_transactions(FakeServer(packet_only=True))
        rows = [json.loads(line) for line in (self.report / "windows.jsonl").read_text().splitlines()]
        for row in rows:
            self.assertEqual(row["baseline"]["lookup_calls"], row["candidate"]["lookup_calls"])
            self.assertLess(row["candidate"]["result_updates"], row["baseline"]["result_updates"])
            self.assertFalse(row["candidate"]["recomputations"])

    def test_packet_only_rejects_lookup_reduction(self):
        self.args.paired_batching = "on"
        self.args.packet_only_batching = True
        with self.assertRaisesRegex(RuntimeError, "Unexpected batching lookup/packet counts"):
            self.run_transactions(FakeServer(packet_only=True, wrong_lookup_count=True))

    def test_expanded_workloads(self):
        for workload in ("ordinary", "remainders", "table9"):
            for packet_only in (False, True):
                with self.subTest(workload=workload, packet_only=packet_only):
                    self.report = Path(tempfile.mkdtemp(dir=self.report.parent))
                    self.addCleanup(__import__("shutil").rmtree, self.report)
                    self.args.paired_batching = "on"
                    self.args.packet_only_batching = packet_only
                    self.args.paired_workload = workload
                    server = FakeServer(packet_only=packet_only)
                    server.workload = workload
                    self.run_transactions(server)
                    for row in map(json.loads, (self.report / "windows.jsonl").read_text().splitlines()):
                        a, b = row["baseline"], row["candidate"]
                        self.assertEqual(a["crafts"], {"ordinary": 16, "remainders": 8, "table9": 64}[workload])
                        self.assertEqual(a["crafts"], b["crafts"])
                        if workload == "ordinary":
                            self.assertEqual(a["lookup_calls"], b["lookup_calls"])
                            self.assertEqual(a["result_updates"], b["result_updates"])
                        else:
                            self.assertLess(b["result_updates"], a["result_updates"])

    def test_aggregated_windows(self):
        self.args.paired_batching = "off"
        self.args.paired_window_transactions = 4
        server = FakeServer()
        server.repetitions = 4
        self.run_transactions(server)
        rows = [json.loads(line) for line in (self.report / "windows.jsonl").read_text().splitlines()]
        for row in rows:
            for name in ("baseline", "candidate"):
                self.assertEqual(row[name]["transactions"], 4)
                self.assertEqual(row[name]["crafts"], 288)
                self.assertEqual(row[name]["menu_clicks"], 60)
                self.assertEqual(row[name]["lookup_calls"], 1372)
        labels = [event for event in server.events if event.startswith("pair-")]
        self.assertEqual(len(labels), 24)
        self.assertEqual(len(set(labels)), 24)

    def test_aggregation_rejects_incorrect_unit(self):
        self.args.paired_batching = "off"
        self.args.paired_window_transactions = 4
        self.harness["craft_mixed"] = lambda *args, **kwargs: 71
        with self.assertRaisesRegex(RuntimeError, "Unexpected transaction craft count"):
            self.run_transactions(FakeServer())

    def test_changed_audit_fails_and_preserves_evidence(self):
        with self.assertRaisesRegex(RuntimeError, "changed or missing"):
            self.run_transactions(FakeServer(change=True))
        audit = json.loads((self.report / "arm-audit.json").read_text())
        self.assertNotEqual(audit["after_warmup"], audit["after_measurement"])

    def test_invalid_state_fails(self):
        with self.assertRaisesRegex(RuntimeError, "Invalid arm isolation"):
            self.run_transactions(FakeServer(bad_state=True))

    def test_requires_warmup(self):
        self.args.warmup = 0
        with self.assertRaisesRegex(ValueError, "warmup"):
            self.run_transactions(FakeServer())

    def test_lookup_probe_does_not_call_transaction_audit(self):
        server = FakeServer()
        output = self.report / "windows.jsonl"
        self.harness["measure_paired_lookup_probe"](server, None, output, self.args)
        self.assertEqual(server.audit_count, 0)
        self.assertEqual(len(output.read_text().splitlines()), 3)
        self.assertFalse((self.report / "arm-audit.json").exists())


if __name__ == "__main__":
    unittest.main()
