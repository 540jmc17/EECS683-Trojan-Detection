# Security Feature Extraction and Manual Validation

## 1. Overview

This document describes the implementation and manual validation of security features for the EECS 683 Hardware Trojan Detection project.

The security features implemented include:

- **Controllability (CC0):** The difficulty of forcing a net to logic 0.
- **Controllability (CC1):** The difficulty of forcing a net to logic 1.
- **Observability (CO):** The difficulty of propagating a net's value to a primary output or sequential data input.

The implementation uses a combinational SCOAP-style approach with sequential boundaries.

## 2. Controllability Calculations

### 2.1 NOT Gate

For a NOT gate with input A and output Y:

- CC0(Y) = CC1(A) + 1
- CC1(Y) = CC0(A) + 1

**Manual validation: design48, gate g0**

Input: n15[3]
Output: n64

| Feature | Input | Expected output | Extracted output |
|---|---:|---:|---:|
| CC0 | 1 | 2 | 2 |
| CC1 | 1 | 2 | 2 |

Both calculations passed.

**Manual validation: design8, gate g1**

Input: n46
Output: n10[0]

| Feature | Input | Expected output | Extracted output |
|---|---:|---:|---:|
| CC0 | 8 | 3 | 3 |
| CC1 | 2 | 9 | 9 |

Both calculations passed.

### 2.2 NAND Gate

For a two-input NAND gate with inputs A and B and output Y:

- CC0(Y) = CC1(A) + CC1(B) + 1
- CC1(Y) = min(CC0(A), CC0(B)) + 1

**Manual validation: design8, gate g0**

Inputs: n4[0], n38
Output: n45

| Feature | Input A | Input B |
|---|---:|---:|
| CC0 | 1 | 4 |
| CC1 | 1 | 6 |

Expected output:

- CC0(n45) = 1 + 6 + 1 = 8
- CC1(n45) = min(1, 4) + 1 = 2

Extracted values:

- CC0(n45) = 8
- CC1(n45) = 2

Both calculations passed.

## 3. Observability Calculations

For a two-input NAND gate, the cost of observing one input through that gate is:

- CO(A) = CO(Y) + CC1(B) + 1
- CO(B) = CO(Y) + CC1(A) + 1

When a net has multiple possible observation paths, the minimum path cost is selected.

### 3.1 Manual validation: n38

Net n38 in design8 feeds four NAND gates.

| Gate | Output | Other input CC1 | Output CO | Path CO |
|---|---|---:|---:|---:|
| g0 | n45 | 1 | 18 | 20 |
| g7 | n47 | 1 | 22 | 24 |
| g36 | n44 | 1 | 6 | 8 |
| g60 | n46 | 1 | 1 | 3 |

Therefore:

CO(n38) = min(20, 24, 8, 3) = 3

Extracted CO(n38) = 3.

**Result: Passed.**

### 3.2 Manual validation: n4[0]

Net n4[0] feeds three gates.

| Gate | Output | Path CO |
|---|---|---:|
| g0 | n45 | 25 |
| g68 | n40 | 27 |
| g69 | n33 | 24 |

Therefore:

CO(n4[0]) = min(25, 27, 24) = 24

Extracted CO(n4[0]) = 24.

**Result: Passed.**

## 4. Automated Validation

The security feature implementation was also tested using automated unit tests.

Tests covered:

- All eight supported gate types: AND, NAND, OR, NOR, NOT, BUF, XOR, and XNOR.
- Constant-zero and constant-one inputs.
- Repeated gate inputs.
- Asymmetric input controllability costs.
- Repeated-input XOR observability.

All 11 security feature tests passed.

The parser's four unit tests also passed.

## 5. Feature Extraction Results

The combined feature extractor successfully generated CSV files containing 16 features per net.

| Netlist | Nets extracted | Feature columns |
|---|---:|---:|
| design8 | 107 | 16 |
| design48 | 320 | 16 |

The extracted security features include CC0, CC1, and CO.

Simulation feature validation:

| Netlist | Known activity | Unknown-only |
|---|---:|---:|
| design8 | 91 | 16 |
| design48 | 311 | 9 |

Unknown-only nets retain blank probability and rarity values rather than being assigned misleading measurements.

Both CSV files passed row-count, column-count, and simulation probability consistency checks.

## 6. Limitations and Considerations

- Observability uses combinational propagation with sequential boundaries; it is not a full sequential SCOAP analysis.
- Simulation probabilities and rarity scores depend on the applied testbench input patterns.
- Unknown-only nets are retained in the feature dataset but do not receive simulation probability or rarity measurements.
- Manual validation currently covers selected gates and nets rather than every extracted feature value.

## 7. Conclusion

The security feature extraction implementation successfully calculates controllability and observability values for the tested netlists.

Manual calculations for two NOT gates, one NAND gate, and two observability examples agreed with the automated extraction results.

Automated unit tests and combined CSV validation also passed for design8 and design48.

Further validation will be performed as additional benchmark netlists and Trojan detection experiments are incorporated into the project.
