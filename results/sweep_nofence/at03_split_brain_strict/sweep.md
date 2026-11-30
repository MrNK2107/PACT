# PACT AT-12 policy sweep

210 runs: scenario x (policy x `pact` + `pact_nofence` + `cbba_plain` reference) x 30 seed(s), 900 s of simulated time each. Values are means with a 95 % bootstrap CI. Simulation only.

The policy axis is the partition policy (`policy.partition`). `cbba_plain` has no fencing and no partition policy; it runs once per scenario as the unfenced reference (policy `unfenced`, scenario defaults). `pact_nofence` (Decision 25) is `pact` with only the depot epoch fence removed; it honours the partition policy. Only fenced systems (`pact`, `pact_fixed_lease`, ...) are gated by AT-12.

**Violations** = duplicate deliveries + zombie pickups per run. **Refusals** = pickups the depot refused (`task_taken`, a wasted sortie) per run. **Pareto** = not dominated within the scenario on (on-time rate up, violations down).

- `STRICT`: claim only under a live shard lease held on my side (REQ-OWN-005)
- `QUORUM`: claim only while a strict majority of the fleet roster is reachable
- `OPTIMISTIC_BOUNDED`: QUORUM, or at most 1 priority >= 2 claim without it; never priority 1

## at03_split_brain_strict

coastal_testbed: AT-03. STRICT, 6 drones, 6 orders/min; partition {D1, A01, A04} | {D2, D3, A02, A03, A05, A06} from 120 s to 420 s.

| System | Policy | Runs | On-time rate % | Delivered | Duplicates / run | Zombie pickups / run | Refusals / run | Msgs / drone / min | Battery depleted | Pareto |
|---|---|---|---|---|---|---|---|---|---|---|
| `pact` | `STRICT` | 30 | 76.9 [70.2, 83.4] | 28.8 [26.4, 30.9] | 0.00 | 0.00 | 0.00 | 90.8 [87.5, 94.6] | 0 |  |
| `pact_nofence` | `STRICT` | 30 | 76.9 [70.2, 83.4] | 28.8 [26.4, 30.9] | 0.00 | 0.00 | 0.00 | 90.8 [87.5, 94.6] | 0 |  |
| `pact` | `QUORUM` | 30 | 80.8 [75.9, 85.7] | 30.0 [28.3, 31.6] | 0.00 | 0.00 | 0.00 | 85.6 [84.0, 87.6] | 0 |  |
| `pact_nofence` | `QUORUM` | 30 | 80.8 [75.9, 85.7] | 30.0 [28.3, 31.6] | 0.00 | 0.00 | 0.00 | 85.6 [84.0, 87.6] | 0 |  |
| `pact` | `OPTIMISTIC_BOUNDED` | 30 | 80.9 [75.7, 86.0] | 31.4 [29.7, 33.1] | 0.00 | 0.00 | 0.00 | 85.2 [83.4, 87.4] | 0 | yes |
| `pact_nofence` | `OPTIMISTIC_BOUNDED` | 30 | 80.9 [75.7, 86.0] | 31.4 [29.7, 33.1] | 0.00 | 0.00 | 0.00 | 85.2 [83.4, 87.4] | 0 | yes |
| `cbba_plain` | `unfenced` | 30 | 84.1 [78.9, 89.0] | 28.8 [27.1, 30.6] | 3.67 [3.13, 4.17] | 0.00 | 0.00 | 0.5 [0.5, 0.5] | 0 | yes |

## Acceptance check

- **AT-12**: PASS — 210/210 runs completed without crashing; fenced-system I1 / I3 violations 0
