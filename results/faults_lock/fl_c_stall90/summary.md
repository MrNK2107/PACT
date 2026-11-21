# Faults beyond the lease assumptions: pact vs pact_nofence (Decision 27)

30 seeds per (variant, system), seeds paired, 900 s each. Means with 95 % percentile-bootstrap CIs. Scenario files: sim3d/eval_scenarios/faults_lock/.

| Variant | System | Duplicates / run | Runs with a duplicate | Depot lock refusals / run | task_taken metric / run | Zombie pickups / run | On-time % | Delivered / run | Re-opens / run | Identical logs |
|---|---|---|---|---|---|---|---|---|---|---|
| fl_c_stall90 | `pact` | 0.00 | 0/30 | 4.23 [3.47, 5.00] | 0.00 | 0.00 | 63.6 [56.1, 70.9] | 20.7 [19.2, 22.3] | 7.0 [6.1, 7.9] | - |
| fl_c_stall90 | `pact_nofence` | 0.20 [0.07, 0.33] | 6/30 | 0.33 [0.17, 0.50] | 0.00 | 0.00 | 65.1 [57.9, 71.8] | 22.4 [20.9, 23.7] | 6.5 [5.7, 7.4] | 1/30 |

- **fl_c_stall90**: Faults-lock (c): at03 + every 60 s from 60 s one drone (round robin A01..A06) stalls 90 s: link_loss both and clock -900000 ppm, then clock back to 0.
