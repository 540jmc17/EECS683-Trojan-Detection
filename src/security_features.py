
"""
Security feature extraction using combinational SCOAP.

Features:
    CC0: Combinational cost of setting a net to 0.
    CC1: Combinational cost of setting a net to 1.
    CO:  Combinational cost of observing a net.

Sequential convention:
    - Primary inputs and flip-flop Q outputs are pseudo-primary inputs.
    - Primary outputs and flip-flop D inputs are pseudo-primary outputs.
    - Clock, reset, and set pins are excluded from data-path propagation.

Constants:
    - A constant's actual value has cost 0.
    - Its opposite value has infinite cost.

Inputs:
    A circuit dictionary returned by netlist_parser.parse_netlist().

Outputs:
    A dictionary mapping each net to its CC0, CC1, and CO values.

Author: Umair Chaudhry
"""

from collections import defaultdict
from itertools import combinations, product
from math import inf


# ============================================================
# IMPORT LIBRARIES
# ============================================================

# ============================================================
# GLOBAL VARIABLES
# ============================================================

SUPPORTED_GATES = {
    "and", "nand",
    "or", "nor",
    "not", "buf",
    "xor", "xnor",
}


def constant_cost(signal):
    """Return CC0 and CC1 for a Verilog constant, or None."""
    value = signal.strip().lower()

    if value in {"1'b0", "1'h0", "1'd0", "1'b00"}:
        return 0, inf

    if value in {"1'b1", "1'h1", "1'd1"}:
        return inf, 0

    return None


def gate_value(gate_type, values):
    """Evaluate a supported logic gate for binary input values."""
    gate_type = gate_type.lower()

    if gate_type == "and":
        return int(all(values))

    if gate_type == "nand":
        return int(not all(values))

    if gate_type == "or":
        return int(any(values))

    if gate_type == "nor":
        return int(not any(values))

    if gate_type == "not":
        return 1 - values[0]

    if gate_type == "buf":
        return values[0]

    if gate_type == "xor":
        return sum(values) % 2

    if gate_type == "xnor":
        return 1 - (sum(values) % 2)

    raise ValueError(f"Unsupported gate type: {gate_type}")





def calculate_gate_controllability(gate, input_costs):
    """
    Calculate CC0 and CC1 for a combinational gate.

    Enumerates subsets of unique input signals that must be
    controlled. Unselected signals are allowed to vary freely.

    Repeated input pins connected to the same signal always
    receive the same Boolean value.

    Returns:
        (CC0, CC1)
    """
    from itertools import combinations, product

    gate_type = gate["type"].lower()
    inputs = gate["inputs"]

    # Preserve order while removing duplicate signals.
    unique_inputs = list(dict.fromkeys(inputs))

    # Separate variable signals from fixed constants.
    variable_inputs = []
    constant_values = {}

    for signal in unique_inputs:
        if signal in input_costs:
            variable_inputs.append(signal)
        else:
            cc0, cc1 = constant_cost(signal)

            if cc0 == 0 and cc1 == float("inf"):
                constant_values[signal] = 0
            elif cc1 == 0 and cc0 == float("inf"):
                constant_values[signal] = 1
            else:
                raise ValueError(
                    f"Unsupported or unresolved gate input: {signal}"
                )

    best_cost = {
        0: float("inf"),
        1: float("inf"),
    }

    # Try controlling increasingly large subsets of signals.
    for subset_size in range(len(variable_inputs) + 1):
        for subset in combinations(variable_inputs, subset_size):

            # Try every possible assignment to the selected signals.
            for assignment in product([0, 1], repeat=subset_size):
                controlled = dict(zip(subset, assignment))
                controlled.update(constant_values)

                total_cost = 0

                for signal, value in controlled.items():
                    if signal in input_costs:
                        cc0, cc1 = input_costs[signal]
                        total_cost += cc0 if value == 0 else cc1

                # The remaining signals are uncontrolled.
                remaining = [
                    signal
                    for signal in variable_inputs
                    if signal not in controlled
                ]

                # Check every possible completion of the remaining
                # signals. The selected subset is sufficient only
                # if every completion produces the same output.
                possible_outputs = set()

                for remaining_assignment in product(
                    [0, 1], repeat=len(remaining)
                ):
                    signal_values = dict(controlled)
                    signal_values.update(
                        zip(remaining, remaining_assignment)
                    )

                    pin_values = [
                        signal_values[signal]
                        for signal in inputs
                    ]

                    possible_outputs.add(
                        gate_value(gate_type, pin_values)
                    )

                # A subset is sufficient if the output is guaranteed.
                if len(possible_outputs) == 1:
                    output = possible_outputs.pop()

                    best_cost[output] = min(
                        best_cost[output],
                        total_cost
                    )

    # Add the cost of the gate itself.
    cc0 = (
        best_cost[0] + 1
        if best_cost[0] != float("inf")
        else float("inf")
    )

    cc1 = (
        best_cost[1] + 1
        if best_cost[1] != float("inf")
        else float("inf")
    )

    return cc0, cc1





def calculate_controllability(circuit):
    """
    Calculate CC0 and CC1 for every net.

    Primary inputs and flip-flop outputs are treated as
    pseudo-primary inputs.
    """
    nets = set(circuit["nets"])
    primary_inputs = set(circuit["primary_inputs"])

    input_costs = {}

    # Primary inputs have unit controllability cost.
    for signal in primary_inputs:
        input_costs[signal] = (1, 1)

    # Flip-flop outputs are sequential boundaries.
    for ff in circuit["flip_flops"]:
        output = ff["output"]

        if output in input_costs:
            raise ValueError(f"Multiple drivers for net: {output}")

        input_costs[output] = (1, 1)

    gates = circuit["gates"]
    pending = list(gates)

    # Resolve gates once all their inputs are available.
    while pending:
        progress = False
        remaining = []

        for gate in pending:
            output = gate["output"]

            if output not in nets:
                raise ValueError(f"Gate output missing from net list: {output}")

            if output in input_costs:
                raise ValueError(f"Multiple drivers for net: {output}")

            costs = {}
            ready = True

            for signal in gate["inputs"]:
                const = constant_cost(signal)

                if const is not None:
                    costs[signal] = const
                elif signal in input_costs:
                    costs[signal] = input_costs[signal]
                else:
                    ready = False
                    break

            if not ready:
                remaining.append(gate)
                continue

            input_costs[output] = calculate_gate_controllability(
                gate, costs
            )
            progress = True

        if not progress and remaining:
            unresolved = [
                (gate["name"], gate["output"], gate["inputs"])
                for gate in remaining
            ]
            raise ValueError(
                "Unable to resolve gate dependencies. "
                "The circuit may contain a combinational cycle or "
                f"an undriven signal: {unresolved[:5]}"
            )

        pending = remaining

    # Undriven nets remain unknown.
    results = {}

    for net in sorted(nets):
        cc0, cc1 = input_costs.get(net, (inf, inf))
        results[net] = {"cc0": cc0, "cc1": cc1}

    return results


def calculate_observability(circuit, controllability):
    """
    Calculate CO for every net.

    Primary outputs and flip-flop D inputs are observation
    boundaries with CO = 0.
    """
    nets = set(circuit["nets"])

    observability = {net: inf for net in nets}

    # Observation endpoints.
    observation_endpoints = set(circuit["primary_outputs"])

    for ff in circuit["flip_flops"]:
        observation_endpoints.add(ff["input"])

    for net in observation_endpoints:
        if net in observability:
            observability[net] = 0

    # Map each input net to the gates that consume it.
    consumers = defaultdict(list)

    for gate in circuit["gates"]:
        for index, signal in enumerate(gate["inputs"]):
            if signal in nets:
                consumers[signal].append((gate, index))

    # Backward relaxation. Positive gate costs ensure convergence
    # to the minimum cost when a path to an observation endpoint exists.
    changed = True

    while changed:
        changed = False

        for gate in circuit["gates"]:
            gate_type = gate["type"]
            inputs = gate["inputs"]
            output_co = observability[gate["output"]]

            # Treat repeated gate inputs as one signal.
            unique_inputs = list(dict.fromkeys(inputs))

            for target in unique_inputs:
                if target not in nets:
                    continue

            # Remaining calculation goes here.

                best_side_cost = inf

                other_signals = [
                    signal for signal in unique_inputs
                    if signal != target
                ]

                for side_values in product(
                    (0, 1), repeat=len(other_signals)
                ):
                    side_assignment = dict(
                        zip(other_signals, side_values)
                    )

                    values_zero = []
                    values_one = []

                    for signal in inputs:
                        if signal == target:
                            values_zero.append(0)
                            values_one.append(1)
                        else:
                            value = side_assignment[signal]
                            values_zero.append(value)
                            values_one.append(value)

                    result_zero = gate_value(
                        gate_type, values_zero
                    )
                    result_one = gate_value(
                        gate_type, values_one
                    )

                    # The target must actually affect the output.
                    if result_zero == result_one:
                        continue

                    side_cost = 0
                    possible = True

                    for signal, value in side_assignment.items():
                        const = constant_cost(signal)

                        if const is not None:
                            cost = const[value]
                        elif signal in controllability:
                            cost = controllability[signal][
                                "cc0" if value == 0 else "cc1"
                            ]
                        else:
                            cost = inf

                        if cost == inf:
                            possible = False
                            break

                        side_cost += cost

                    if possible:
                        best_side_cost = min(
                            best_side_cost, side_cost
                        )

                if best_side_cost == inf:
                    continue

                candidate = output_co + 1 + best_side_cost

                if candidate < observability[target]:
                    observability[target] = candidate
                    changed = True


    return observability


def extract_security_features(circuit):
    """Calculate all currently implemented security features."""
    controllability = calculate_controllability(circuit)

    observability = calculate_observability(
        circuit, controllability
    )

    results = {}

    for net in sorted(circuit["nets"]):
        results[net] = {
            "cc0": controllability[net]["cc0"],
            "cc1": controllability[net]["cc1"],
            "co": observability[net],
        }

    return results
