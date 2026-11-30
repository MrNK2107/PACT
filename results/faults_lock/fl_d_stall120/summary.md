# Faults beyond the lease assumptions: pact vs pact_nofence (Decision 27)

30 seeds per (variant, system), seeds paired, 900 s each. Means with 95 % percentile-bootstrap CIs. Scenario files: sim3d/eval_scenarios/faults_lock/.

| Variant | System | Duplicates / run | Runs with a duplicate | Depot lock refusals / run | task_taken metric / run | Zombie pickups / run | On-time % | Delivered / run | Re-opens / run | Identical logs |
|---|---|---|---|---|---|---|---|---|---|---|
| fl_d_stall120 | `pact` | 0.00 | 0/30 | 4.63 [3.90, 5.37] | 0.00 | 0.00 | 57.2 [51.1, 62.9] | 18.2 [16.7, 19.6] | 6.9 [6.2, 7.7] | - |
| fl_d_stall120 | `pact_nofence` | 0.20 [0.03, 0.40] | 5/30 | 0.67 [0.37, 1.00] | 0.00 | 0.00 | 60.3 [54.0, 66.4] | 19.7 [18.0, 21.1] | 7.1 [6.2, 7.8] | 1/30 |

- **fl_d_stall120**: Faults-lock (c'): at03 + every 60 s from 60 s one drone (round robin A01..A06) stalls 120 s: link_loss both and clock -900000 ppm, then clock back to 0.
