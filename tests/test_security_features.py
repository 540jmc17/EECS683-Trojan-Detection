
import sys
import unittest
from math import inf
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from netlist_parser import parse_netlist, resolve_input

from security_features import (
    calculate_gate_controllability,
    calculate_controllability,
    calculate_observability,
    constant_cost,
    extract_security_features,
)


class TestSecurityFeatures(unittest.TestCase):

    def test_supported_gate_controllability(self):
        cases = [
            ("and", (2, 3)),
            ("nand", (3, 2)),
            ("or", (3, 2)),
            ("nor", (2, 3)),
            ("not", (2, 2)),
            ("buf", (2, 2)),
            ("xor", (3, 3)),
            ("xnor", (3, 3)),
        ]

        for gate_type, expected in cases:
            with self.subTest(gate=gate_type):
                gate = {
                    "type": gate_type,
                    "inputs": ["a", "b"] if gate_type not in {"not", "buf"}
                    else ["a"],
                }

                input_costs = {
                    "a": (1, 1),
                    "b": (1, 1),
                }

                result = calculate_gate_controllability(
                    gate, input_costs
                )

                self.assertEqual(result, expected)

    def test_constant_zero(self):
        result = constant_cost("1'b0")

        self.assertEqual(result[0], 0)
        self.assertEqual(result[1], inf)

    def test_constant_one(self):
        result = constant_cost("1'b1")

        self.assertEqual(result[0], inf)
        self.assertEqual(result[1], 0)

    def test_asymmetric_input_costs(self):
        # a = NOT(p), so a has CC0=2 and CC1=2.
        # b is a primary input, so b has CC0=1 and CC1=1.

        gate = {
            "type": "and",
            "inputs": ["a", "b"],
        }

        input_costs = {
            "a": (2, 2),
            "b": (1, 1),
        }

        result = calculate_gate_controllability(
            gate, input_costs
        )

        self.assertEqual(result, (2, 4))

    def test_repeated_input_xor(self):
        # XOR(a, a) is always zero.
        # This test documents a case that the implementation
        # must handle correctly.

        circuit = {
            "nets": ["a", "result"],
            "primary_inputs": ["a"],
            "primary_outputs": ["result"],
            "gates": [
                {
                    "name": "g1",
                    "type": "xor",
                    "output": "result",
                    "inputs": ["a", "a"],
                }
            ],
            "flip_flops": [],
        }

        features = extract_security_features(circuit)

        self.assertEqual(features["result"]["cc0"], 1)
        self.assertEqual(features["result"]["cc1"], inf)

    def test_constant_buffer(self):
        circuit = {
            "nets": ["result"],
            "primary_inputs": [],
            "primary_outputs": ["result"],
            "gates": [
                {
                    "name": "g1",
                    "type": "buf",
                    "output": "result",
                    "inputs": ["1'b0"],
                }
            ],
            "flip_flops": [],
        }

        features = extract_security_features(circuit)

        self.assertEqual(features["result"]["cc0"], 1)
        self.assertEqual(features["result"]["cc1"], inf)
        self.assertEqual(features["result"]["co"], 0)


    def test_repeated_input_xor_observability(self):
        # XOR(a, a) is always zero.
        # Changing a changes both inputs simultaneously,
        # so the output cannot reveal a change in a.

        circuit = {
            "nets": ["a", "result"],
            "primary_inputs": ["a"],
            "primary_outputs": ["result"],
            "gates": [
                {
                    "name": "g1",
                    "type": "xor",
                    "output": "result",
                    "inputs": ["a", "a"],
                }
            ],
            "flip_flops": [],
        }

        controllability = calculate_controllability(circuit)

        observability = calculate_observability(
            circuit, controllability
        )

        self.assertEqual(observability["result"], 0)
        self.assertEqual(observability["a"], inf)

    def test_and_gate_observability(self):
        circuit = {
            "nets": ["a", "b", "result"],
            "primary_inputs": ["a", "b"],
            "primary_outputs": ["result"],
            "gates": [
                {
                    "name": "g1",
                    "type": "and",
                    "output": "result",
                    "inputs": ["a", "b"],
                }
            ],
            "flip_flops": [],
        }

        controllability = calculate_controllability(circuit)

        observability = calculate_observability(
            circuit, controllability
        )

        self.assertEqual(observability["result"], 0)
        self.assertEqual(observability["a"], 2)
        self.assertEqual(observability["b"], 2)

    def test_or_gate_observability(self):
        circuit = {
            "nets": ["a", "b", "result"],
            "primary_inputs": ["a", "b"],
            "primary_outputs": ["result"],
            "gates": [
                {
                    "name": "g1",
                    "type": "or",
                    "output": "result",
                    "inputs": ["a", "b"],
                }
            ],
            "flip_flops": [],
        }

        controllability = calculate_controllability(circuit)

        observability = calculate_observability(
            circuit, controllability
        )

        self.assertEqual(observability["result"], 0)
        self.assertEqual(observability["a"], 2)
        self.assertEqual(observability["b"], 2)

    def test_not_gate_observability(self):
        circuit = {
            "nets": ["a", "result"],
            "primary_inputs": ["a"],
            "primary_outputs": ["result"],
            "gates": [
                {
                    "name": "g1",
                    "type": "not",
                    "output": "result",
                    "inputs": ["a"],
                }
            ],
            "flip_flops": [],
        }

        controllability = calculate_controllability(circuit)

        observability = calculate_observability(
            circuit, controllability
        )

        self.assertEqual(observability["result"], 0)
        self.assertEqual(observability["a"], 1)

    def test_full_netlist_extraction(self):
        circuit = parse_netlist(resolve_input("design8.v"))

        features = extract_security_features(circuit)

        self.assertEqual(len(features), len(circuit["nets"]))

        for net in circuit["nets"]:
            self.assertIn(net, features)
            self.assertIn("cc0", features[net])
            self.assertIn("cc1", features[net])
            self.assertIn("co", features[net])


if __name__ == "__main__":
    unittest.main()
