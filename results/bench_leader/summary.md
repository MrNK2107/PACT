# PACT benchmark summary

180 runs: 2 scenario(s) x 3 system(s) x 30 seed(s), 900 s of simulated time each.
Metrics come from the event log only. Values are means with a 95 % bootstrap CI in brackets. Simulation only: no claim of real-world flight readiness.

**On-time rate** = tasks that fell due inside the window and were delivered by their deadline, divided by the tasks that fell due.

## s0_healthy

| System | On-time rate % | Delivered | Delivered after first fault | Mean lateness s | Dup. deliveries | Zombie pickups | Loss of sep. | Msgs / drone / min | Backhaul copies / depot / min | Tick p95 ms |
|---|---|---|---|---|---|---|---|---|---|---|
| `pact` | 72.5 [62.0, 82.0] | 19.0 [18.1, 20.0] | 0.0 | 0.9 [0.1, 2.2] | 0 | 0 | 0 | 77.3 [76.3, 78.4] | 142.6 [142.5, 142.7] | 0.2 |
| `central_hub_loss` | 74.5 [65.9, 83.0] | 19.3 [18.5, 20.4] | 0.0 | 0.6 [0.1, 1.2] | 0 | 0 | 0 | 0.0 | 0.0 | 0.1 |
| `leader_elect` | 74.5 [65.9, 83.0] | 19.3 [18.5, 20.4] | 0.0 | 0.6 [0.1, 1.2] | 0 | 0 | 0 | 0.0 | 0.0 | 0.1 |

## s1_hub_loss

| System | On-time rate % | Delivered | Delivered after first fault | Mean lateness s | Dup. deliveries | Zombie pickups | Loss of sep. | Msgs / drone / min | Backhaul copies / depot / min | Tick p95 ms |
|---|---|---|---|---|---|---|---|---|---|---|
| `pact` | 72.5 [62.0, 82.0] | 19.0 [18.1, 20.0] | 15.9 [15.1, 16.8] | 0.9 [0.1, 2.2] | 0 | 0 | 0 | 77.3 [76.3, 78.4] | 142.6 [142.5, 142.7] | 0.2 |
| `central_hub_loss` | 44.7 [35.9, 54.4] | 7.0 [6.6, 7.5] | 3.6 [3.2, 4.0] | 0.0 | 0 | 0 | 0 | 0.0 | 0.0 | 0.0 |
| `leader_elect` | 71.4 [61.4, 81.2] | 19.0 [18.2, 20.0] | 15.6 [14.9, 16.3] | 1.1 [0.1, 2.7] | 0 | 0 | 0 | 186.4 [180.7, 192.8] | 122.2 [95.0, 149.2] | 0.1 |

## Acceptance checks

- **AT-05**: PASS — on-time rate, healthy -> hub loss: pact 72.5 -> 72.5 % (drop 0.0 %, gate <= 15 %); central_hub_loss 74.5 -> 44.7 % (drop 40.0 %, gate > 40 %)
- **Invariants I1 / I3**: PASS — 180 runs completed; fenced systems: duplicate deliveries 0, zombie pickups 0 (the AT-12 policy sweep is `make sweep`)

## Systems

- `pact`: decentralised bid / claim / back-off over the radio; every drone and depot keeps its own CRDT replica, synchronised by gossip over the simulated network; epoch-fenced leases on local clocks, depot arbitration, the scenario partition policy (STRICT / QUORUM / OPTIMISTIC_BOUNDED) and failure detection with physical evidence.
- `central_full`: central hub, global greedy assignment every auction period, no radio limits, never fails (upper bound).
- `central_hub_loss`: the same hub; `kill_service(central_hub)` stops all new dispatches.
- `greedy_nearest`: decentralised, nearest feasible task first, no priorities, deadlines or bids.
- `cbba_plain`: the PACT radio auction on an unfenced board: no atomic claim, no leases, no depot arbitration (duplicates are expected and not gated).
- `leader_elect`: evaluation-only competitor (Decision 26): `central_hub_loss` while the hub lives; after `kill_service(central_hub)` the drones elect a dispatcher by Raft-style leader election over the simulated radio (strict majority of the roster, PreVote + CheckQuorum, RPCs routed hop by hop via drones and depots), and the leader assigns the idle drones it hears with the hub rule. Claims use the same atomic, leased board as the central baselines (fenced, gated).
