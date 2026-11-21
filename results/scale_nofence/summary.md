# PACT fleet-size scaling (hub loss)

40 runs: s1_hub_loss (hub dies at t = 180 s) x fleet 12 / 48 x 2 systems x 10 seeds, 900 s each. Load per drone is constant: arrivals 2.5/min per 12 drones, 2 drones per charging pad. Means with a 95 % bootstrap CI. Messages and bytes exclude the 1 Hz heartbeat beacons. Simulation only.

| Fleet | Depots x pads | System | On-time rate % | Delivered | Dup. deliveries / run | Msgs / drone / min | Radio bytes / drone / s | Backhaul copies / depot / min | Tick p95 ms |
|---|---|---|---|---|---|---|---|---|---|
| 12 | 6 x 1 | `pact` | 82.5 [72.3, 92.5] | 20.2 [18.7, 22.1] | 0.00 [0.00, 0.00] | 77.6 [75.9, 79.4] | 2225 [2156, 2305] | 355.0 [354.7, 355.4] | 0.34 [0.33, 0.36] |
| 12 | 6 x 1 | `pact_nofence` | 82.5 [72.3, 92.5] | 20.2 [18.7, 22.1] | 0.00 [0.00, 0.00] | 77.6 [75.9, 79.4] | 2225 [2156, 2305] | 355.0 [354.7, 355.4] | 0.35 [0.34, 0.36] |
| 48 | 8 x 3 | `pact` | 84.6 [80.5, 88.8] | 74.2 [68.4, 80.5] | 0.00 [0.00, 0.00] | 85.1 [84.0, 86.1] | 6576 [6411, 6758] | 500.7 [500.1, 501.3] | 3.69 [3.38, 4.00] |
| 48 | 8 x 3 | `pact_nofence` | 84.6 [80.5, 88.8] | 74.2 [68.4, 80.5] | 0.00 [0.00, 0.00] | 85.1 [84.0, 86.1] | 6576 [6411, 6758] | 500.7 [500.1, 501.3] | 2.53 [2.37, 2.69] |
