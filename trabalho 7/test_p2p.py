import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from p2p import ALGORITHMS, Network, Simulator


def config(*edges):
    nodes = sorted({node for edge in edges for node in edge})
    return {
        "num_nodes": len(nodes),
        "min_neighbors": 0,
        "max_neighbors": len(nodes) - 1,
        "resources": {node: [f"r{node}"] for node in nodes},
        "edges": [list(edge) for edge in edges],
    }


class NetworkTests(unittest.TestCase):
    def test_rejects_disconnected_nodes(self):
        with self.assertRaisesRegex(ValueError, "particionada"):
            Network.from_dict(config(("a", "b"), ("c", "d")))

    def test_rejects_degree_below_and_above_limits(self):
        for bounds in ({"min_neighbors": 2}, {"max_neighbors": 1}):
            with self.subTest(bounds=bounds), self.assertRaisesRegex(ValueError, "vizinhos"):
                Network.from_dict(config(("a", "b"), ("b", "c")) | bounds)

    def test_rejects_empty_resources_loop_unknown_peer_and_duplicate_edge(self):
        cases = [
            ({"resources": {"a": [], "b": ["rb"]}}, "recursos"),
            ({"edges": [["a", "a"], ["a", "b"]]}, "mesmo nó"),
            ({"edges": [["a", "c"]]}, "desconhecido"),
            ({"edges": [["a", "b"], ["b", "a"]]}, "duplicada"),
        ]
        for changes, message in cases:
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, message):
                Network.from_dict(config(("a", "b")) | changes)


class SearchTests(unittest.TestCase):
    def test_two_hops_and_two_reply_messages_for_all_variants(self):
        network = Network.from_dict(config(("a", "b"), ("b", "c")))
        for algo in ALGORITHMS:
            with self.subTest(algo=algo):
                result = Simulator(network).search("a", "rc", 2, algo, seed=0, trace=True)
                self.assertEqual(result.owner, "c")
                self.assertEqual(result.route, ("a", "b", "c"))
                self.assertEqual((result.messages, result.request_messages, result.reply_messages), (4, 2, 2))
                self.assertEqual(result.nodes_involved, 3)
                self.assertEqual(len(result.events), result.messages)
                self.assertEqual(
                    [(step.kind, step.sender, step.recipient, step.ttl, step.owner) for step in result.steps],
                    [("request", "a", "b", 1, None), ("request", "b", "c", 0, None),
                     ("reply", "c", "b", None, "c"), ("reply", "b", "a", None, "c")],
                )

    def test_ttl_zero_and_resource_at_last_hop(self):
        simulator = Simulator(Network.from_dict(config(("a", "b"), ("b", "c"))))
        local = simulator.search("a", "ra", 0, "flooding")
        self.assertEqual((local.owner, local.messages, local.nodes_involved), ("a", 0, 1))
        miss = simulator.search("a", "rc", 1, "flooding")
        self.assertEqual((miss.owner, miss.messages, miss.nodes_involved), (None, 1, 2))
        hit = simulator.search("a", "rb", 1, "flooding")
        self.assertEqual((hit.owner, hit.messages), ("b", 2))

    def test_flooding_sends_in_other_branches_while_reply_returns(self):
        simulator = Simulator(Network.from_dict(config(("a", "b"), ("a", "c"), ("c", "d"))))
        result = simulator.search("a", "rb", 2, "flooding")
        self.assertEqual((result.owner, result.request_messages, result.reply_messages), ("b", 3, 1))
        self.assertEqual(result.nodes_involved, 4)

    def test_flooding_suppresses_duplicate_receptions_on_cycles(self):
        network = Network.from_dict(config(("a", "b"), ("b", "c"), ("c", "a")))
        result = Simulator(network).search("a", "inexistente", 20, "flooding")
        self.assertEqual((result.owner, result.messages, result.nodes_involved), (None, 4, 3))

    def test_random_walk_revisits_peers_and_seed_repeats_the_path(self):
        network = Network.from_dict(config(("a", "b"), ("b", "c")))
        first = Simulator(network).search("a", "rc", 2, "random_walk", seed=1, trace=True)
        second = Simulator(network).search("a", "rc", 2, "random_walk", seed=1, trace=True)
        self.assertEqual(first, second)
        self.assertEqual((first.owner, first.messages, first.nodes_involved), (None, 2, 2))
        self.assertIn("b -> a", first.events[-1])

    def test_cache_is_learned_at_each_reply_hop_and_used_by_informed_variants(self):
        network = Network.from_dict(config(("a", "b"), ("b", "c"), ("a", "d")))
        simulator = Simulator(network)
        cold = simulator.search("a", "rc", 2, "informed_flooding")
        self.assertEqual(cold.owner, "c")
        self.assertFalse(cold.cache_hit)
        for algo in ("informed_flooding", "informed_random_walk"):
            warm = simulator.search("a", "rc", 0, algo)
            self.assertEqual((warm.owner, warm.messages, warm.nodes_involved), ("c", 0, 1))
            self.assertTrue(warm.cache_hit)
        relay = simulator.search("d", "rc", 1, "informed_flooding")
        self.assertTrue(relay.cache_hit)
        self.assertEqual((relay.owner, relay.messages, relay.route), ("c", 2, ("d", "a")))
        self.assertTrue(simulator.search("b", "rc", 0, "informed_random_walk").cache_hit)
        self.assertIsNone(simulator.search("a", "rc", 0, "flooding").owner)
        self.assertIsNone(simulator.search("a", "rc", 0, "random_walk").owner)
        self.assertIsNone(Simulator(network).search("a", "rc", 0, "informed_flooding").owner)

    def test_shell_keeps_cache_between_commands(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "rede.json"
            path.write_text(json.dumps(config(("a", "b"), ("b", "c"))), encoding="utf-8")
            completed = subprocess.run(
                [sys.executable, str(Path(__file__).with_name("p2p.py")), str(path), "shell"],
                input="search a rc 2 informed_flooding\nsearch a rc 0 informed_flooding\nsair\n",
                text=True,
                capture_output=True,
                check=True,
            )
        self.assertIn("Mensagens totais: 4", completed.stdout)
        self.assertIn("Mensagens totais: 0", completed.stdout)
        self.assertIn("Acerto no cache: sim", completed.stdout)


if __name__ == "__main__":
    unittest.main()
