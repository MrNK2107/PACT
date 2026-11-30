# Faults beyond the lease assumptions: pact vs pact_nofence (Decision 27)

30 seeds per (variant, system), seeds paired, 900 s each. Means with 95 % percentile-bootstrap CIs. Scenario files: sim3d/eval_scenarios/faults_lock/.

| Variant | System | Duplicates / run | Runs with a duplicate | Depot lock refusals / run | task_taken metric / run | Zombie pickups / run | On-time % | Delivered / run | Re-opens / run | Identical logs |
|---|---|---|---|---|---|---|---|---|---|---|
| fl_b_latency | `pact` | 0.00 | 0/30 | 0.23 [0.00, 0.57] | 0.43 [0.20, 0.70] | 0.00 | 27.9 [22.3, 33.2] | 9.8 [8.6, 10.9] | 11.8 [10.2, 13.3] | - |
| fl_b_latency | `pact_nofence` | 0.00 | 0/30 | 0.17 [0.00, 0.47] | 0.43 [0.20, 0.70] | 0.00 | 28.4 [22.8, 33.6] | 9.8 [8.6, 10.9] | 11.6 [9.9, 13.1] | 28/30 |

- **fl_b_latency**: Faults-lock (b): at03 with network latency U[200, 25000] ms on every radio message (heartbeats at the 200 ms floor).
