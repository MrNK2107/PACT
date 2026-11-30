# Faults beyond the lease assumptions: pact vs pact_nofence (Decision 27)

30 seeds per (variant, system), seeds paired, 900 s each. Means with 95 % percentile-bootstrap CIs. Scenario files: sim3d/eval_scenarios/faults_lock/.

| Variant | System | Duplicates / run | Runs with a duplicate | Depot lock refusals / run | task_taken metric / run | Zombie pickups / run | On-time % | Delivered / run | Re-opens / run | Identical logs |
|---|---|---|---|---|---|---|---|---|---|---|
| fl_a_clock_skew | `pact` | 0.00 | 0/30 | 0.00 | 0.00 | 0.00 | 70.8 [63.9, 77.8] | 25.1 [23.3, 26.8] | 6.8 [6.0, 7.5] | - |
| fl_a_clock_skew | `pact_nofence` | 0.00 | 0/30 | 0.00 | 0.00 | 0.00 | 70.8 [63.9, 77.8] | 25.1 [23.3, 26.8] | 6.8 [6.0, 7.5] | 30/30 |

- **fl_a_clock_skew**: Faults-lock (a): at03 + depots D1-D3 +100000 ppm from 0 s; every 60 s from 60 s one drone (round robin A01..A06) is isolated (link_loss both) for 40 s with its clock at -100000 ppm, then back to 0.
