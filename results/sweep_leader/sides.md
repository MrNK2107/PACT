# leader_elect vs pact on the radio splits: per side of the split (Decision 26)

30 seeds, 900 s. Hub killed at 60 s in both scenarios (no-op for pact). "In split" = events from the partition start to its end, by drones of that side. Leader share = fraction of the split during which a drone of that side was leader (leader_elect only). Means with 95 % bootstrap CI.

## at03_split_brain_strict_hubless (split 120-420 s)

| System | Policy | Side | Drones | Majority of roster? | Delivered in split | Claimed in split | Leader share of split | Stale-leader assignments / run | Elections started / run |
|---|---|---|---|---|---|---|---|---|---|
| `pact` | `STRICT` | 0 | A01 A04 | no | 3.7 [3.2, 4.2] | 3.7 [3.2, 4.3] | n/a | n/a | n/a |
| `pact` | `STRICT` | 1 | A02 A03 A05 A06 | yes | 5.9 [5.1, 6.7] | 5.7 [4.8, 6.6] | n/a | n/a | n/a |
| `pact` | `QUORUM` | 0 | A01 A04 | no | 3.0 [2.3, 3.6] | 2.6 [1.7, 3.4] | n/a | n/a | n/a |
| `pact` | `QUORUM` | 1 | A02 A03 A05 A06 | yes | 7.3 [6.7, 7.8] | 7.0 [6.3, 7.7] | n/a | n/a | n/a |
| `pact` | `OPTIMISTIC_BOUNDED` | 0 | A01 A04 | no | 4.1 [3.7, 4.5] | 4.3 [3.9, 4.7] | n/a | n/a | n/a |
| `pact` | `OPTIMISTIC_BOUNDED` | 1 | A02 A03 A05 A06 | yes | 7.4 [6.9, 7.8] | 7.1 [6.4, 7.7] | n/a | n/a | n/a |
| `leader_elect` | `n/a (Raft)` | 0 | A01 A04 | no | 1.2 [0.9, 1.4] | 0.0 | 0.4 [0.2, 0.6] % | 0.00 | 5.6 [4.4, 6.9] |
| `leader_elect` | `n/a (Raft)` | 1 | A02 A03 A05 A06 | yes | 6.4 [6.0, 6.8] | 5.8 [5.3, 6.2] | 99.1 [98.6, 99.6] % | (per run, above) | (per run, above) |

## dm_canyon_partition_hubless (split 300-600 s)

| System | Policy | Side | Drones | Majority of roster? | Delivered in split | Claimed in split | Leader share of split | Stale-leader assignments / run | Elections started / run |
|---|---|---|---|---|---|---|---|---|---|
| `pact` | `STRICT` | 0 | A01 A04 A05 A08 | no | 5.9 [5.5, 6.4] | 8.0 [7.6, 8.4] | n/a | n/a | n/a |
| `pact` | `STRICT` | 1 | A02 A03 A06 A07 | no | 5.7 [5.1, 6.4] | 7.5 [6.9, 8.2] | n/a | n/a | n/a |
| `pact` | `QUORUM` | 0 | A01 A04 A05 A08 | no | 2.0 [1.5, 2.6] | 0.6 [0.1, 1.3] | n/a | n/a | n/a |
| `pact` | `QUORUM` | 1 | A02 A03 A06 A07 | no | 2.3 [1.7, 3.0] | 1.8 [0.9, 2.9] | n/a | n/a | n/a |
| `pact` | `OPTIMISTIC_BOUNDED` | 0 | A01 A04 A05 A08 | no | 6.2 [5.7, 6.7] | 8.0 [7.4, 8.6] | n/a | n/a | n/a |
| `pact` | `OPTIMISTIC_BOUNDED` | 1 | A02 A03 A06 A07 | no | 6.7 [5.9, 7.4] | 7.9 [7.2, 8.6] | n/a | n/a | n/a |
| `leader_elect` | `n/a (Raft)` | 0 | A01 A04 A05 A08 | no | 2.3 [2.0, 2.6] | 0.0 [0.0, 0.1] | 0.4 [0.2, 0.5] % | 0.00 | 53.2 [47.1, 59.6] |
| `leader_elect` | `n/a (Raft)` | 1 | A02 A03 A06 A07 | no | 2.4 [2.1, 2.8] | 0.0 [0.0, 0.1] | 0.4 [0.2, 0.6] % | (per run, above) | (per run, above) |
