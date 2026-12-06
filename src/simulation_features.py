
"""
Simulation-based security feature extraction from VCD files.

Inputs:
    - Gate-level Verilog Value Change Dump (VCD) file.

Outputs:
    - One CSV row per circuit net.
    - Probability of logic 0 and logic 1.
    - Rarity score.
    - Toggle count.

Method:
    Probabilities are calculated using known-value simulation duration.
    X and Z intervals are excluded from binary probability calculations.

Author: Umair Chaudhry
"""

import argparse
import csv
import re
from collections import defaultdict
from pathlib import Path


def parse_vcd_declarations(vcd_path):
    """
    Read VCD declarations belonging only to top_tb.uut.

    Returns:
        A dictionary mapping VCD identifier codes to circuit net names.
    """

    identifier_to_nets = defaultdict(list)
    scope = []

    declaration_pattern = re.compile(
        r"\$var\s+\S+\s+(\d+)\s+(\S+)\s+(\S+)"
        r"(?:\s+\[(\d+):(\d+)\])?\s+\$end"
    )

    with open(vcd_path, "r") as file:
        for line in file:
            line = line.strip()

            if line.startswith("$scope"):
                scope.append(line.split()[2])

            elif line.startswith("$upscope"):
                if scope:
                    scope.pop()

            elif line.startswith("$var") and scope == ["top_tb", "uut"]:
                match = declaration_pattern.fullmatch(line)

                if not match:
                    raise ValueError(
                        f"Could not parse VCD declaration: {line}"
                    )

                width = int(match.group(1))
                identifier = match.group(2)
                name = match.group(3)
                msb = match.group(4)
                lsb = match.group(5)

                if msb is None:
                    if width != 1:
                        raise ValueError(
                            f"Unexpected width for scalar {name}: {width}"
                        )

                    identifier_to_nets[identifier].append(name)

                else:
                    msb = int(msb)
                    lsb = int(lsb)

                    bit_indices = list(
                        range(msb, lsb - 1, -1)
                        if msb >= lsb
                        else range(msb, lsb + 1)
                    )

                    if len(bit_indices) != width:
                        raise ValueError(
                            f"Width mismatch in declaration: {line}"
                        )

                    for bit in bit_indices:
                        identifier_to_nets[identifier].append(
                            f"{name}[{bit}]"
                        )

    if not identifier_to_nets:
        raise ValueError("No circuit nets found in top_tb.uut scope.")

    return identifier_to_nets


def normalize_vector(value, width):
    """Normalize a VCD binary vector to its declared width."""

    value = value.lower()

    if len(value) > width:
        value = value[-width:]

    if len(value) < width:
        padding = value[0] if value and value[0] in ("x", "z") else "0"
        value = padding * (width - len(value)) + value

    return value


def extract_simulation_features(vcd_path):
    """
    Extract time-weighted activity features for every circuit net.

    Unknown X/Z intervals are excluded from probability calculations.
    """

    identifier_to_nets = parse_vcd_declarations(vcd_path)

    # Each individual circuit net has its own state.
    current_values = {}
    durations = defaultdict(lambda: {"0": 0, "1": 0})
    toggle_counts = defaultdict(int)

    last_time = 0
    final_time = 0

    def accumulate_duration(next_time):
        """Accumulate the previous state up to the next timestamp."""

        nonlocal last_time

        elapsed = next_time - last_time

        if elapsed < 0:
            raise ValueError("VCD timestamps are not increasing.")

        for net, value in current_values.items():
            if value in ("0", "1"):
                durations[net][value] += elapsed

        last_time = next_time

    with open(vcd_path, "r") as file:
        for raw_line in file:
            line = raw_line.strip()

            if not line:
                continue

            # A new timestamp closes the previous time interval.
            if line.startswith("#"):
                timestamp = int(line[1:])
                accumulate_duration(timestamp)
                final_time = timestamp
                continue

            # Ignore VCD directives and scope declarations.
            if line.startswith("$"):
                continue

            # Vector value: b1010 identifier
            if line[0] in "bB":
                parts = line.split()

                if len(parts) != 2:
                    continue

                binary_value = parts[0][1:].lower()
                identifier = parts[1]

                if identifier not in identifier_to_nets:
                    continue

                nets = identifier_to_nets[identifier]
                binary_value = normalize_vector(
                    binary_value, len(nets)
                )

                for net, new_value in zip(nets, binary_value):
                    old_value = current_values.get(net, "x")

                    if old_value in ("0", "1") and new_value in ("0", "1"):
                        if old_value != new_value:
                            toggle_counts[net] += 1

                    current_values[net] = new_value

            # Scalar value: 0identifier or 1identifier
            elif line[0].lower() in ("0", "1", "x", "z"):
                new_value = line[0].lower()
                identifier = line[1:]

                if identifier not in identifier_to_nets:
                    continue

                for net in identifier_to_nets[identifier]:
                    old_value = current_values.get(net, "x")

                    if old_value in ("0", "1") and new_value in ("0", "1"):
                        if old_value != new_value:
                            toggle_counts[net] += 1

                    current_values[net] = new_value

    # Include all nets, even if they never received a known value.
    all_nets = {
        net
        for nets in identifier_to_nets.values()
        for net in nets
    }

    features = {}

    for net in sorted(all_nets):
        zero_time = durations[net]["0"]
        one_time = durations[net]["1"]
        known_time = zero_time + one_time

        if known_time == 0:
            probability_0 = None
            probability_1 = None
            rarity_score = None
            unknown_only = 1
        else:
            probability_0 = zero_time / known_time
            probability_1 = one_time / known_time
            rarity_score = min(probability_0, probability_1)
            unknown_only = 0

        features[net] = {
            "net_name": net,
            "probability_0": probability_0,
            "probability_1": probability_1,
            "rarity_score": rarity_score,
            "toggle_count": toggle_counts[net],
            "known_time": known_time,
            "unknown_only": unknown_only,
        }

    return features, final_time


def write_features_csv(features, output_path):
    """Write simulation features to CSV."""

    columns = [
        "net_name",
        "probability_0",
        "probability_1",
        "rarity_score",
        "toggle_count",
        "known_time",
        "unknown_only",
    ]

    with open(output_path, "w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()

        for net in sorted(features):
            writer.writerow(features[net])


def main():
    parser = argparse.ArgumentParser(
        description="Extract simulation features from a VCD file."
    )

    parser.add_argument("vcd_file", help="Input VCD file")
    parser.add_argument(
        "-o",
        "--output",
        required=True,
        help="Output CSV file"
    )

    args = parser.parse_args()

    features, final_time = extract_simulation_features(args.vcd_file)
    write_features_csv(features, args.output)

    known_nets = sum(
        1 for row in features.values()
        if row["unknown_only"] == 0
    )

    print(f"VCD file: {args.vcd_file}")
    print(f"Total circuit nets: {len(features)}")
    print(f"Nets with known binary activity: {known_nets}")
    print(f"Nets with only unknown activity: {len(features) - known_nets}")
    print(f"Final simulation timestamp: {final_time}")
    print(f"Output CSV: {args.output}")


if __name__ == "__main__":
    main()
