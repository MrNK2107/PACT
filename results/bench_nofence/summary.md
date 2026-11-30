# PACT benchmark summary

180 runs: 2 scenario(s) x 3 system(s) x 30 seed(s), 900 s of simulated time each.
Metrics come from the event log only. Values are means with a 95 % bootstrap CI in brackets. Simulation only: no claim of real-world flight readiness.

**On-time rate** = tasks that fell due inside the window and were delivered by their deadline, divided by the tasks that fell due.

## s1_hub_loss

| System | On-time rate % | Delivered | Delivered after first fault | Mean lateness s | Dup. deliveries | Zombie pickups | Loss of sep. | Msgs / drone / min | Backhaul copies / depot / min | Tick p95 ms |
|---|---|---|---|---|---|---|---|---|---|---|
| `pact` | 72.5 [62.0, 82.0] | 19.0 [18.1, 20.0] | 15.9 [15.1, 16.8] | 0.9 [0.1, 2.2] | 0 | 0 | 0 | 77.3 [76.3, 78.4] | 142.6 [142.5, 142.7] | 0.3 |
| `cbba_plain` | 73.1 [64.5, 81.9] | 18.9 [18.0, 20.0] | 15.7 [15.0, 16.6] | 1.4 [0.4, 2.7] | 26 | 0 | 0 | 0.3 [0.3, 0.3] | 0.0 | 0.1 |
| `pact_nofence` | 72.5 [62.0, 82.0] | 19.0 [18.1, 20.0] | 15.9 [15.1, 16.8] | 0.9 [0.1, 2.2] | 0 | 0 | 0 | 77.3 [76.3, 78.4] | 142.6 [142.5, 142.7] | 0.3 |

## s0_healthy

| System | On-time rate % | Delivered | Delivered after first fault | Mean lateness s | Dup. deliveries | Zombie pickups | Loss of sep. | Msgs / drone / min | Backhaul copies / depot / min | Tick p95 ms |
|---|---|---|---|---|---|---|---|---|---|---|
| `pact` | 72.5 [62.0, 82.0] | 19.0 [18.1, 20.0] | 0.0 | 0.9 [0.1, 2.2] | 0 | 0 | 0 | 77.3 [76.3, 78.4] | 142.6 [142.5, 142.7] | 0.2 |
| `cbba_plain` | 73.1 [64.5, 81.9] | 18.9 [18.0, 20.0] | 0.0 | 1.4 [0.4, 2.7] | 26 | 0 | 0 | 0.3 [0.3, 0.3] | 0.0 | 0.1 |
| `pact_nofence` | 72.5 [62.0, 82.0] | 19.0 [18.1, 20.0] | 0.0 | 0.9 [0.1, 2.2] | 0 | 0 | 0 | 77.3 [76.3, 78.4] | 142.6 [142.5, 142.7] | 0.2 |

## Acceptance checks

- **AT-05**: not evaluated — needs s0_healthy and s1_hub_loss with pact and central_hub_loss in the matrix
- **Invariants I1 / I3**: PASS — 180 runs completed; fenced systems: duplicate deliveries 0, zombie pickups 0; unfenced (pact_nofence, cbba_plain; not gated): duplicate deliveries 52 in 120 runs (the AT-12 policy sweep is `make sweep`)

## Systems

- `pact`: decentralised bid / claim / back-off over the radio; every drone and depot keeps its own CRDT replica, synchronised by gossip over the simulated network; epoch-fenced leases on local clocks, depot arbitration, the scenario partition policy (STRICT / QUORUM / OPTIMISTIC_BOUNDED) and failure detection with physical evidence.
- `central_full`: central hub, global greedy assignment every auction period, no radio limits, never fails (upper bound).
- `central_hub_loss`: the same hub; `kill_service(central_hub)` stops all new dispatches.
- `greedy_nearest`: decentralised, nearest feasible task first, no priorities, deadlines or bids.
- `cbba_plain`: the PACT radio auction on an unfenced board: no atomic claim, no leases, no depot arbitration (duplicates are expected and not gated).
- `pact_nofence`: evaluation-only ablation (Decision 25): `pact` with only the depot epoch fence removed; the depot hands the parcel to any drone that asks while the task is not delivered / aborted (not gated).
