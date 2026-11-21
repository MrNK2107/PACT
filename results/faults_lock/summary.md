# Faults beyond the lease assumptions: pact vs pact_nofence (Decision 27)

30 seeds per (variant, system), seeds paired, 900 s each. Means with 95 % percentile-bootstrap CIs. Scenario files: sim3d/eval_scenarios/faults_lock/.

| Variant | System | Duplicates / run | Runs with a duplicate | Depot lock refusals / run | task_taken metric / run | Zombie pickups / run | On-time % | Delivered / run | Re-opens / run | Identical logs |
|---|---|---|---|---|---|---|---|---|---|---|
| fl_a_clock_skew | `pact` | 0.00 | 0/30 | 0.00 | 0.00 | 0.00 | 70.8 [63.9, 77.8] | 25.1 [23.3, 26.8] | 6.8 [6.0, 7.5] | - |
| fl_a_clock_skew | `pact_nofence` | 0.00 | 0/30 | 0.00 | 0.00 | 0.00 | 70.8 [63.9, 77.8] | 25.1 [23.3, 26.8] | 6.8 [6.0, 7.5] | 30/30 |
| fl_b_latency | `pact` | 0.00 | 0/30 | 0.23 [0.00, 0.57] | 0.43 [0.20, 0.70] | 0.00 | 27.9 [22.3, 33.2] | 9.8 [8.6, 10.9] | 11.8 [10.2, 13.3] | - |
| fl_b_latency | `pact_nofence` | 0.00 | 0/30 | 0.17 [0.00, 0.47] | 0.43 [0.20, 0.70] | 0.00 | 28.4 [22.8, 33.6] | 9.8 [8.6, 10.9] | 11.6 [9.9, 13.1] | 28/30 |
| fl_c_stall90 | `pact` | 0.00 | 0/30 | 4.23 [3.47, 5.00] | 0.00 | 0.00 | 63.6 [56.1, 70.9] | 20.7 [19.2, 22.3] | 7.0 [6.1, 7.9] | - |
| fl_c_stall90 | `pact_nofence` | 0.20 [0.07, 0.33] | 6/30 | 0.33 [0.17, 0.50] | 0.00 | 0.00 | 65.1 [57.9, 71.8] | 22.4 [20.9, 23.7] | 6.5 [5.7, 7.4] | 1/30 |
| fl_d_stall120 | `pact` | 0.00 | 0/30 | 4.63 [3.90, 5.37] | 0.00 | 0.00 | 57.2 [51.1, 62.9] | 18.2 [16.7, 19.6] | 6.9 [6.2, 7.7] | - |
| fl_d_stall120 | `pact_nofence` | 0.20 [0.03, 0.40] | 5/30 | 0.67 [0.37, 1.00] | 0.00 | 0.00 | 60.3 [54.0, 66.4] | 19.7 [18.0, 21.1] | 7.1 [6.2, 7.8] | 1/30 |

- **fl_a_clock_skew**: Faults-lock (a): at03 + depots D1-D3 +100000 ppm from 0 s; every 60 s from 60 s one drone (round robin A01..A06) is isolated (link_loss both) for 40 s with its clock at -100000 ppm, then back to 0.
- **fl_b_latency**: Faults-lock (b): at03 with network latency U[200, 25000] ms on every radio message (heartbeats at the 200 ms floor).
- **fl_c_stall90**: Faults-lock (c): at03 + every 60 s from 60 s one drone (round robin A01..A06) stalls 90 s: link_loss both and clock -900000 ppm, then clock back to 0.
- **fl_d_stall120**: Faults-lock (c'): at03 + every 60 s from 60 s one drone (round robin A01..A06) stalls 120 s: link_loss both and clock -900000 ppm, then clock back to 0.
