
"""
Combined Feature Extractor

Combines structural, security, and simulation features for
each net in a gate-level Verilog netlist.

Structural and security features:
    1. Fan-in
    2. Fan-out
    3. Logic depth
    4. Controllability 0 (CC0)
    5. Controllability 1 (CC1)
    6. Observability (CO)

Connectivity metadata:
    7. Primary input indicator
    8. Primary output indicator
    9. Flip-flop output indicator
    10. Flip-flop input indicator

Simulation features:
    11. Probability of 0
    12. Probability of 1
    13. Rarity score
    14. Toggle count
    15. Known simulation time
    16. Unknown-only indicator

Inputs:
    Gate-level Verilog netlist
    VCD simulation file

Outputs:
    CSV containing one row per net and sixteen features.

Sources:
    netlist_parser.py
    structural_features.py
    security_features.py
    simulation_features.py

Author: Umair Chaudhry
"""

import argparse
import csv
import sys
from pathlib import Path

from netlist_parser import parse_netlist, resolve_input
from structural_features import extract_structural_features
from security_features import extract_security_features
from simulation_features import extract_simulation_features


FEATURE_COLUMNS = [
    "fan_in",
    "fan_out",
    "logic_depth",
    "cc0",
    "cc1",
    "co",
    "is_primary_input",
    "is_primary_output",
    "is_flip_flop_output",
    "is_flip_flop_input",
    "probability_0",
    "probability_1",
    "rarity_score",
    "toggle_count",
    "known_time",
    "unknown_only",
]


def extract_all_features(circuit: dict, vcd_path) -> dict:
    """
    Combine structural, security, and simulation features.

    Every feature source must describe exactly the same set of nets.

    Args:
        circuit: Parsed gate-level netlist.
        vcd_path: Corresponding VCD simulation file.

    Returns:
        Dictionary mapping each net to its extracted features.
    """

    structural = extract_structural_features(circuit)
    security = extract_security_features(circuit)
    simulation, final_time = extract_simulation_features(vcd_path)

    feature_sources = {
        "structural": structural,
        "security": security,
        "simulation": simulation,
    }

    expected_nets = set(structural)

    for source_name, source_features in feature_sources.items():
        actual_nets = set(source_features)

        if actual_nets != expected_nets:
            missing = expected_nets - actual_nets
            extra = actual_nets - expected_nets

            raise ValueError(
                f"{source_name} feature net set does not match "
                f"structural features. "
                f"Missing: {sorted(missing)}; "
                f"Extra: {sorted(extra)}"
            )

    primary_inputs = set(circuit["primary_inputs"])
    primary_outputs = set(circuit["primary_outputs"])

    flip_flop_outputs = {
        ff["output"] for ff in circuit["flip_flops"]
    }

    flip_flop_inputs = {
        ff["input"] for ff in circuit["flip_flops"]
    }

    combined = {}

    for net in sorted(expected_nets):
        combined[net] = {
            **structural[net],
            **security[net],
            "is_primary_input": int(net in primary_inputs),
            "is_primary_output": int(net in primary_outputs),
            "is_flip_flop_output": int(net in flip_flop_outputs),
            "is_flip_flop_input": int(net in flip_flop_inputs),
            **simulation[net],
        }

    return combined


def write_features_csv(features: dict, output_file) -> None:
    """
    Write combined features to CSV.

    Args:
        features: Combined per-net feature dictionary.
        output_file: Output file path or file-like object.
    """

    fieldnames = ["net_name"] + FEATURE_COLUMNS

    writer = csv.DictWriter(
        output_file,
        fieldnames=fieldnames,
        extrasaction="raise",
    )

    writer.writeheader()

    for net, values in features.items():
        row = {"net_name": net}

        for feature in FEATURE_COLUMNS:
            row[feature] = values.get(feature)

        writer.writerow(row)


def main() -> None:
    """Command-line entry point."""

    parser = argparse.ArgumentParser(
        description=(
            "Extract combined structural, security, "
            "and simulation features."
        )
    )

    parser.add_argument(
        "netlist",
        help="Verilog netlist filename or path.",
    )

    parser.add_argument(
        "-v",
        "--vcd",
        required=True,
        help="Corresponding VCD simulation file.",
    )

    parser.add_argument(
        "-o",
        "--output",
        help="Output CSV filename. Defaults to standard output.",
    )

    args = parser.parse_args()

    netlist_path = resolve_input(args.netlist)
    vcd_path = Path(args.vcd)

    if not vcd_path.is_file():
        parser.error(f"VCD file not found: {vcd_path}")

    circuit = parse_netlist(netlist_path)

    features = extract_all_features(circuit, vcd_path)

    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        with output_path.open(
            "w",
            newline="",
            encoding="utf-8",
        ) as output_file:
            write_features_csv(features, output_file)

        print(
            f"Extracted {len(features)} nets "
            f"with {len(FEATURE_COLUMNS)} features "
            f"into {output_path}",
            file=sys.stderr,
        )

    else:
        write_features_csv(features, sys.stdout)


if __name__ == "__main__":
    main()
