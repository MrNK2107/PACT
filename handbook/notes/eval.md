# PACT sim3d: evaluation, presentation and published results (onboarding notes)

Scope of these notes: everything in `sim3d/` that measures, reports or shows the protocol (not the protocol itself):
`sim3d/src/eval`, `sim3d/scripts`, `sim3d/eval_scenarios`, `sim3d/src/app`, `sim3d/src/ui`, `sim3d/src/render`,
`sim3d/package.json`, the test layout, the baselines, the metrics, every pipeline that writes `results/`, the published
numbers, `docs/05_evaluation_plan.md`, `.github/workflows/`, the root `Makefile`, the viewer URL options, and `video/`.
Every number below was read from the files named next to it (checked 2026-11-30, branch `deck-final-kpit-sparkle`).

---

## 0. Ten-line summary

1. A run = (scenario YAML, system id, seed). It is headless, fixed 20 Hz step (`eng.update(0.05)`), 900 s simulated
   window by default, and fully deterministic: the event log hash (`eventHash`) is identical across runs.
2. Metrics are computed **only from the structured event log** (`src/eval/metrics.ts`, REQ-EVAL-003).
3. Headline metric: **on-time rate** = tasks whose deadline fell inside the window AND were delivered by it / tasks
   whose deadline fell inside the window. Only ~4-16 tasks per run fall due (see caveat 9.1), so CIs are wide.
4. Statistics: mean + 95 % **percentile bootstrap** CI, 2000 resamples, seeded (`bootstrapMean`, `src/eval/bench.ts`).
   Systems are **paired**: run i of every system uses seed `scenario.seed + i`.
5. Published bench: 720 runs = 4 scenarios x 6 systems x 30 seeds (`results/summary.md`, Decision 23).
6. Hub loss (s1): PACT 72.5 % on time, no drop; central_hub_loss 74.5 -> 44.7 % (-40.0 %); AT-05 PASS.
7. Partitions (AT-12 sweep): PACT 0 duplicates in every cell; `cbba_plain` 3.67 / 17.80 duplicates per run.
8. Ablations: `pact_nofence` (fence off) = identical logs to `pact` in every shipped scenario; the fence only matters
   under a "stalled drone" fault (Decision 27: 12 duplicates in 60 runs without it, 0 with it). `pact_fixed_lease`
   (no radio map) shows planned silence cuts false failovers 14.33 -> 6.33 per run on the canyon map.
9. Competitor `leader_elect` (Raft-elected dispatcher) matches PACT on hub loss (71.4 vs 72.5 %) but stalls minority /
   even splits and uses 1.3-2.4x the messages.
10. Where PACT does not win: healthy efficiency (central_full 74.5 vs 72.5 %, cbba_plain 84.1/98.5 % on time in
   splits, leader_elect 86.0/88.7 %), radio bytes grow with fleet (1.2 -> 6.6 KB/s per drone), and baselines carry 0
   message cost because they run on an idealised shared board.

---

## 1. File map (what lives where)

| Path | Lines | Role |
|---|---|---|
| `sim3d/src/eval/metrics.ts` | 159 | `computeMetrics(events, windowS)` -> `RunMetrics`. Pure, event-log only. |
| `sim3d/src/eval/bench.ts` | 290 | `runOne` / `runOneWith` (one headless run), `runBench` (matrix), `runRecovery` (AT-06 experiment), `bootstrapMean`, `acceptanceChecks` (AT-05 + I1/I3), `toCsv`, `summaryMarkdown`, message/byte/backhaul counters. |
| `sim3d/src/eval/sweep.ts` | 242 | AT-12 policy sweep: `POLICIES` (STRICT / QUORUM / OPTIMISTIC_BOUNDED), `SWEEP_VARIANTS` (`dm_canyon_partition`, `*_hubless`), `runSweep`, `sweepCells` (Pareto), `dominates`, `at12Check`, `sweepMarkdown`. |
| `sim3d/src/eval/radiomap.ts` | 153 | Decision 22 evaluation: `pact` vs `pact_fixed_lease`, `pairedCells` (paired per-seed differences), `recoverySummary`, `radiomapMarkdown`, `WARMUP_S = 300`. |
| `sim3d/src/eval/plots.ts` | 268 | Hand-written SVG (no deps): `benchOnTimeSvg`, `sweepParetoSvg`, `messageLoadSvg` (AT-11 budget line 120), `recoveryCdfSvg`. Light/dark colours per system, `<title>` tooltips. |
| `sim3d/src/eval/eval.test.ts` | 159 | 11 tests: metrics, bootstrap reproducibility, AT-05 logic, tiny end-to-end bench, false re-opens, paired cells. |
| `sim3d/src/eval/sweep.test.ts` | 86 | 7 tests: Pareto marking, AT-12 check, unfenced not gated, AT-05 FAIL on 0 healthy, policy list, sweep variants, tiny sweep + plots. |
| `sim3d/scripts/bench.ts` | 76 | `npm run bench` / `make bench`. |
| `sim3d/scripts/sweep.ts` | 61 | `npm run sweep` / `make sweep`. |
| `sim3d/scripts/scale.ts` | 81 | `npm run scale` (fleet 6/12/24/48). |
| `sim3d/scripts/radiomap.ts` | 132 | `npm run radiomap` (multi-process workers, `--jobs`). |
| `sim3d/scripts/plots.ts` | 42 | `npm run plots` / `make plots`. |
| `sim3d/scripts/faults_lock.ts` | 102 | Decision 27; NOT an npm script: `npx vite-node scripts/faults_lock.ts`. |
| `sim3d/scripts/leader.ts` | 207 | Decision 26 experiments B and C; NOT an npm script: `npx vite-node scripts/leader.ts`. |
| `sim3d/eval_scenarios/faults_lock/*.yaml` | 4 files | `fl_a_clock_skew`, `fl_b_latency`, `fl_c_stall90`, `fl_d_stall120` (kept out of the scenario registry because `coastal_testbed` already has its max of 6 scenarios). |
| `sim3d/src/sim/systems.ts` | 82 | The 8 system ids and their predicates (`isP2P`, `usesRadioMap`, `isFenced`, `depotFence`, `allocationOf`, `dependsOnHub`). |
| `sim3d/src/sim/CentralHub.ts` | 95 | Central planner (`assignGreedy`) + hub service (`CentralHub`, `kill()`). |
| `sim3d/src/sim/AgentCoordinator.ts` | 227 | `scoreTask` (shared bid function), `chooseTask` (PACT/cbba auction), `chooseNearest` (greedy baseline). |
| `sim3d/src/sim/LocalAgentController.ts` | 591 | Per-drone FSM; branches on `allocation` (`central` / `greedy` / `auction` / `cbba`) around line 200. |
| `sim3d/src/sim/TaskBoard.ts` | 385 | Global board; `fenced` flag; `believedOpen` and co-claims for `cbba_plain`. |
| `sim3d/src/sim/LeaderElection.ts`, `LeaderElectService.ts` | 272, 223 | `leader_elect` competitor (Raft election, hop-by-hop transport). |
| `sim3d/src/app/*` | | Viewer glue: `simContext.ts` (URL -> map/scenario/system singletons), `uiStore.ts` (zustand), `hooks.ts` (5 Hz snapshot), `replay.ts` (re-simulation replay), `demo.ts` (scripted demo), `director.ts` (`window.pact`), `offline.ts` (`window.pactRender`), `netGraph.ts` / `netView.ts` (radio components, ledger views). |
| `sim3d/src/ui/*` | | React panels: `SimulationControls` (toolbar + `LayerPanel`), `TelemetryPanel` (+ `FleetPanel`, `EventLog`), `NetworkPanel`, `InspectorPanel`, `TaskBoardPanel`, `ReplayBar`. |
| `sim3d/src/render/*` | | Three.js / R3F scene: `EnvironmentScene`, `CityScene`, `LogisticsScene`, `DroneLayer`, `RouteOverlay`, `NetworkOverlay`, `Overlays`, `Instances`, `ChunkedInstances`, `materials`, `terrain`, `textures`. |
| `results/` | | Published outputs (section 6). |
| `docs/05_evaluation_plan.md` | 92 | The evaluation plan (questions, systems, scenario matrix, metrics, hypotheses H1-H4, threats, demo script). |
| `docs/DECISIONS.md` | 908 | Decisions 13, 14, 19, 20, 21, 22, 23, 24, 25, 26, 27 are the evaluation-relevant ones. |

---

## 2. package.json, tooling and tests

### 2.1 `sim3d/package.json`
- name `pact-sim3d`, version 0.1.0, `"type": "module"`, private.
- Scripts:
  - `dev` = `vite` (viewer at http://localhost:5173)
  - `build` = `tsc --noEmit && vite build`; `preview` = `vite preview`
  - `typecheck` = `tsc --noEmit` (this is `make lint`)
  - `test` = `vitest run` (unit + property tests, config `vite.config.ts`)
  - `scenarios` = `vitest run --config vitest.scenarios.config.ts`
  - `bench` / `sweep` / `plots` / `radiomap` / `scale` = `vite-node scripts/<name>.ts`
  - There is NO npm script for `faults_lock.ts` or `leader.ts`; run them with `npx vite-node scripts/<file>.ts`.
- Dependencies: `@react-three/drei ^9.114.3`, `@react-three/fiber ^8.17.10`, `react ^18.3.1`, `react-dom ^18.3.1`,
  `three ^0.169.0`, `yaml ^2.6.1`, `zustand ^4.5.5`.
- devDependencies: `@types/react ^18.3.12`, `@types/react-dom ^18.3.1`, `@types/three ^0.169.0`,
  `@vitejs/plugin-react ^4.3.3`, `typescript ^5.6.3`, `vite ^5.4.10`, `vitest ^2.1.4`.
- Why `vite-node` for scripts: the scenario registry uses Vite's `import.meta.glob` to bundle every YAML, so plain
  Node cannot load it (Decision 13). `vite-node` ships with vitest.
- No plotting library, no stats library, no property-testing library (fast-check is NOT used): bootstrap, SVG and
  property tests are hand-written with the project's seeded `Rng` (`src/world/rng.ts`).

### 2.2 Vitest configs
- `sim3d/vite.config.ts`: `test: { environment: 'node', include: ['src/**/*.test.ts'] }` (plus React plugin,
  `chunkSizeWarningLimit: 2000`).
- `sim3d/vitest.scenarios.config.ts`: `include: ['src/**/*.scenarios.ts']`, `testTimeout: 300000`, `hookTimeout: 60000`.
  Two files: `src/scenario/suite.scenarios.ts` (every scenario vs its tier gate, invariants, determinism) and
  `src/scenario/acceptance.scenarios.ts` (P2P acceptance AT-03/04/06/09/10/11). README quotes 75 / 75 passing and
  "about 17 min" (`npm run scenarios -- suite` or `-- acceptance` runs one part).

### 2.3 Unit / property test layout (`npm test`)
- **30 test files** (`src/**/*.test.ts`). Fresh run on 2026-11-30: **30 files passed, 444 tests passed, 1 skipped
  (445)**, ~48 s wall. README still says 422 (1 skipped) and `results/test_run.log` shows the older 29 files / 422;
  `src/sim/leaderElection.test.ts` (Decision 26) was added after. `docs/PACT_LLM_CONTEXT.md` says 391 (older still).
- The 1 skip: `src/world/golden.test.ts` `it.skipIf(!process.env.RUN_HEAVY)('s10_scale world is unchanged')`.
- Files by folder: `app/` netGraph, replay; `eval/` eval, sweep; `map/` map; `net/` clock, network; `p2p/` failure,
  gossip, integration, nodes, ownership, radiomap, replica; `scenario/` scenario; `sim/` cbba, leaderElection, pads,
  radio, sim, systems, taskboard, weather, workload; `world/` depotAirspace, golden, islands, maps, terrain, world.
- Property tests (seeded, hand-rolled loops, not a library):
  - `p2p/ownership.test.ts`: "I3 / AT-09: owner zombie-stop strictly precedes any re-open (property, seeded)" under
    drift, delay and loss; "two sides of a partition never both hold the same shard lease (drift up to 2 %)"; a
    depot + 3 drones with drifting clocks, lossy links and random partitions.
  - `p2p/replica.test.ts`: "AT-02: CRDT merge properties over the replica" (merge laws).
  - `p2p/radiomap.test.ts`: radio-map CRDT laws; forecast bounds `0 <= forecast <= length / speed`, monotone; planned
    lease within `[base, max(base, cap)]`, monotone.
  - `app/netGraph.test.ts`: connected components match a BFS reference, independent of edge order.
  - `world/maps.test.ts`, `world/depotAirspace.test.ts`: generation over every map / many seeds never throws and no
    depot sits in a no-fly zone.
- Eval-specific tests: `eval.test.ts` (11) and `sweep.test.ts` (7); `sim/systems.test.ts` (17) pins the baselines
  (e.g. `pact_fixed_lease` event hash pinned from pre-Decision-22 code; `kill_service` stops new claims in
  `central_hub_loss` only; `leader_elect` elects only after the hub dies); `sim/cbba.test.ts` (8) pins `cbba_plain`
  (co-claims, no leases, both claimants handed a parcel, suspects cannot outbid).

### 2.4 CI (`.github/workflows/`)
- `sim3d.yml`: on push / PR touching `sim3d/**` (or the workflow) + manual. ubuntu-24.04, Node 20, `npm ci`,
  `npm run typecheck`, `npm test`. The scenario suite, bench and sweep are NOT run in CI ("stay local").
- `aeropact.yml`: three ROS-free / ROS jobs for `aeropact/**`: `python` (pytest + ruff on `tests`, aeropact_eval
  metrics/shots, world generator), `core` (standalone CMake build of `aeropact_core`, gtest via ctest, hypothesis
  properties against the C++ merge oracle), `ros` (container `ros:jazzy-ros-base`, rosdep, colcon build, `colcon test
  --ctest-args -LE scenario`, ament linters; no PX4, no scenarios).

### 2.5 Root `Makefile`
| Target | Runs |
|---|---|
| `make test` | `cd sim3d && npm test` |
| `make scenarios` | `cd sim3d && npm run scenarios` |
| `make lint` | `cd sim3d && npm run typecheck` |
| `make bench` | `npm run bench -- --seeds=$(SEEDS) --window=$(WINDOW) [--scenarios=..] [--systems=..]`, defaults `SEEDS ?= 5`, `WINDOW ?= 900` |
| `make sweep` | `npm run sweep -- --seeds=$(SWEEP_SEEDS) --window=$(SWEEP_WINDOW)`, defaults 30 / 900 |
| `make plots` | `npm run plots` |
| `make demo` | `npm run dev -- --open "/?demo"` |
| `make gz-build / gz-test / gz-scenarios / gz-scenarios-px4 / gz-demo / gz-bench` | forward to `aeropact/Makefile` (Ubuntu 24.04) |
| `make test-all` | `test` + `gz-test` |
Note: the Makefile comment says `SWEEP_SCENARIOS` / `SWEEP_SYSTEMS` but the `sweep` recipe does not forward them; they
work only because `scripts/sweep.ts` also reads those names from the environment. `make bench` defaults to 5 seeds, the
published results use 30.

---

## 3. Systems under test (baselines, ablations, competitor)

Defined in `sim3d/src/sim/systems.ts`. `SYSTEM_IDS = ['pact', 'pact_fixed_lease', 'central_full', 'central_hub_loss',
'greedy_nearest', 'cbba_plain', 'pact_nofence', 'leader_elect']`. A scenario may set `system:`; the bench overrides it per
run so every system sees the same world, workload, fault script and seed.

| System | Allocation (`allocationOf`) | P2P stack (`isP2P`) | Radio map | Fenced (`isFenced`, gated) | Depends on hub |
|---|---|---|---|---|---|
| `pact` | auction | yes | yes | yes | no |
| `pact_fixed_lease` | auction | yes | no | yes | no |
| `central_full` | central | no | no | yes | no (never dies) |
| `central_hub_loss` | central | no | no | yes | yes |
| `greedy_nearest` | greedy | no | no | yes | no |
| `cbba_plain` | cbba | no | no | **no** | no |
| `pact_nofence` | auction | yes | yes | **no** (depot fence off) | no |
| `leader_elect` | central | no | no | yes | yes (elects after kill) |

### 3.1 How each one works

- **`pact`**: each drone is a P2P node with its own CRDT replica of the order board, synced by gossip over the
  simulated radio (`src/net/Network.ts`, `src/p2p/*`); bid / claim / back-off auction (`AgentCoordinator.chooseTask`,
  `startClaim`, `outbid`, claim window `SIM.claimWait`); epoch-fenced leases on local clocks; depot arbitration at
  pickup; partition policy from the scenario; failure detector with physical evidence (Decision 18); radio-shadow-aware
  ownership (Decision 22). Under P2P systems the global `TaskBoard` is only a read-only ledger view (`applyLedger`).
- **`pact_fixed_lease`** (ablation, Decision 22): `pact` exactly as it was before the radio map: fixed 20 s pre-pickup
  lease, depot re-opens after `20 x 1.02 + 2 s`, no connectivity term in the bid. Its event hashes equal old `pact`
  (pinned in `systems.test.ts`).
- **`central_full`** (upper bound): `CentralHub` plans every `policy.auction_period_s` (default 2.0 s,
  `src/scenario/defaults.ts`). `SimulationEngine.planCentral()` collects every idle drone (global knowledge, no radio
  limits) and `assignGreedy` scores every feasible (drone, task) pair with the **same `scoreTask` bid function and hard
  constraints PACT uses**, sorts by score (ties: lower task id, then lower drone id) and takes the best remaining pair
  repeatedly (global greedy, not Hungarian; Decision 13). Drones claim the dispatched task directly on the board. The
  hub never fails.
- **`central_hub_loss`**: same hub; `kill_service(central_hub)` (s1: t = 180 s) calls `hub.kill()`: assignments cleared,
  no new plans; drones finish what they hold, then hold / return to pad. `dependsOnHub` is true only for this and
  `leader_elect`; for other systems the fault is logged with `affected: false`.
- **`greedy_nearest`**: decentralised, no radio negotiation: each idle drone calls `chooseNearest` (minimum of
  pickup + drop distance among tasks that pass `scoreTask`'s hard constraints: payload, no-fly, energy reserve) and
  claims it atomically on the (fenced, global) board. Ignores priority, deadline and neighbours' bids.
- **`cbba_plain`** (unfenced reference, Decision 14): the same radio auction as PACT but on an unfenced `TaskBoard`
  (`fenced: false`): a claim on a task someone else holds pre-pickup succeeds as a co-claim, no lease renewal or
  expiry, no zombie-stop, no depot arbitration (every claimant is handed a parcel). Its candidate set is
  `board.believedOpen(heardIds)`: open tasks plus pre-pickup tasks whose holder it cannot hear. Duplicates are
  expected and NOT gated. It does not run the P2P stack (no replicas, no gossip) - the reason `pact_nofence` exists.
- **`pact_nofence`** (same-stack ablation, Decision 25): identical to `pact` except P2P config `fence: false`: the
  origin depot answers `PICKUP_REQ` with `depotPickupUnfenced` (`src/p2p/ownership.ts`): hands the parcel to anyone
  while the task is not DELIVERED / ABORTED (no epoch comparison, no "already granted" refusal), the depot re-fence in
  `DepotNode.step()` is off, and a drone handed a parcel delivers it even if its replica names another owner
  (`P2PNode.physical` set). Leases, zombie-stop, partition policy, failure detector, re-open, gossip, radio map
  untouched. Never a configuration of the real system.
- **`leader_elect`** (competitor, Decision 26): `central_hub_loss` while the hub lives. After the kill, drones run
  Raft leader election (`src/sim/LeaderElection.ts`, `RaftNode`): monotonic terms, one vote per term, strict majority
  of the FULL roster (floor(n/2)+1, killed drones stay in the roster), randomized timeouts U(1.5, 3) s, heartbeats
  every 0.5 s, PreVote, CheckQuorum (step down if < majority acked in 3 s), leader stickiness (1.5 s). RPCs are unicasts
  carried hop by hop over the simulated radio (`LeaderElectService.ts`, message types ELECT_REQ / ELECT_VOTE /
  LEADER_HB / LEADER_ACK / ASSIGN, counted in message stats), next hops from an **idealised** link-state table
  (shortest paths over current `linkUp` links, refreshed 0.5 s, routing overhead not counted), hop limit 8; depots
  forward (radio or backhaul) but never vote. The leader runs `assignGreedy` every auction period over idle followers
  whose acks arrived in the last 1.5 s. Simplifications that FAVOUR it: no replicated log (reads the global open-task
  list), claims go through the atomic leased global `TaskBoard` (so duplicates are impossible by construction), ideal
  routing, vacuous "log up to date" check.

### 3.2 What the docs/05 plan asked for vs what exists
- docs/05 section 5.2 lists `pact_strict / pact_quorum / pact_optimistic` as systems; implemented instead as the
  policy axis of the AT-12 sweep (`policy.partition`) under `pact`.
- docs/05 "Ablations: PACT minus {leases, fencing, depot arbitration, shard leases, charging penalty, indirect probing}":
  only two ablations exist: `pact_nofence` (depot fence) and `pact_fixed_lease` (radio map / planned silence).
  `cbba_plain` approximates "minus leases + fencing + arbitration" but on a different stack. Not done: shard leases,
  charging penalty, indirect probing ablations, and plot 6 (ablation bar chart).
- docs/05 "Hungarian/greedy" central planner: greedy was chosen (Decision 13).

---

## 4. Metrics: exact definitions

All from `computeMetrics(events, windowS)` in `sim3d/src/eval/metrics.ts`, events with `t > windowS + 1e-9` ignored;
plus engine counters added in `runOneWith` (`bench.ts`).

| Metric (`RunMetrics` / `BenchRow` field) | Definition |
|---|---|
| `released` | Distinct tasks with a `task_created` event (deadline map size) in the window. |
| `delivered` | Distinct tasks with a `delivered` event in the window. A second `delivered` of the same task is a duplicate, not a delivery. |
| `onTime` | Delivered at `t <= deadline + 1e-9` (or with no known deadline). |
| `onTimeRate` (**headline**) | `100 x (due tasks delivered on time) / due`, where `due` = tasks whose deadline `<= windowS`. Rounded to 0.1. `null` if nothing fell due. Tasks not yet due count neither way. |
| `onTimePctOfDelivered` | On-time share of delivered tasks (the order-board panel uses this kind of number, not the headline). |
| `meanLatenessS` | Sum of `(t_delivered - deadline)` over late deliveries / number of delivered tasks (0 for on-time ones). |
| `duplicateDeliveries` (I1) | Count of `delivered` events for a task already delivered. |
| `zombiePickups` (I3) | `picked_up` by a drone after it logged `zombie_stop` for that task and before it re-`claimed` it. |
| `leaseExpiries` | Count of `lease_expired` events (depot re-opens). |
| `falseReopens` | `lease_expired` whose `owner` was not in `gone` (not killed via `fault_kill_drone`, not `drone_removed`, not `drone_lost_in_flight` earlier). Ground truth used only in the metric. |
| `plannedSilences` | Count of `planned_silence` events (lease announced above base ahead of a forecast shadow). |
| `depotRefusals` | Count of `task_taken` events (a drone's pickup refused; "wasted sortie"). Note faults_lock separately counts depot-side `board_task_taken`. |
| `lossOfSeparation` | Count of `loss_of_separation` events. |
| `batteryDepleted` | Count of `battery_depleted` events. |
| `deliveredAfterFirstFault` | Deliveries at `t >= firstFault`, where firstFault = earliest event whose type starts with `fault_` and does not end `_failed` and is not `fault_unsupported`. Subtlety: `fault_kill_drone` is handled by its own `case`, so a kill alone does not set firstFault. |
| `msgsPerDroneMin` | Sum over current live drones of radio messages sent of every type except `HEARTBEAT`, / number of live drones / minutes. Rounded to 0.1. The AT-11 budget is 120. |
| `bytesPerDroneS` | Same, payload bytes per drone per second ("KB/s" in README = this / 1000). |
| `backhaulPerDepotMin` / `backhaulBytesPerDepotS` | Mean over depots of `net.backhaulStats(depot)` copies per minute / bytes per second (Decision 20 depot backhaul). |
| `tickP95Ms` | 95th percentile of wall-clock time per `eng.update(0.05)`. Bench table shows the MAX over the cell's runs. Wall clock, so not reproducible (radiomap sets it to 0). |
| `eventHash`, `events` | Hash and length of the event log (determinism check). |

Recovery metrics (`runRecovery`, `bench.ts`, AT-06 measure, Decision 18 definition):
- Procedure per (system, seed): run the scenario (`at06_drone_failure`, faults stripped) for `afterS + 210` s (afterS =
  120) and find the first `picked_up` after 120 s; rerun with `kill_drone` of that carrier at `pick.t + 10` s
  (rounded to 0.05 s), for `tKill + 200` s.
- `detectS` = kill -> declaration. pact: the origin depot's `peer_failed` for that peer (`node` = task's depot prefix).
  Baselines: the `task_reordered` event, which fires after the fixed stand-in `SIM.tFailed = 60` s
  (`src/sim/config.ts`). `null` = never declared.
- `recoveryS` = declaration -> first `claimed` of the replacement task (`task_reordered.data.task`) by a different drone.
- `totalS` = kill -> replacement claimed.
- Summary: medians over rows with `detectS !== null` ("Runs" column); "Not recovered" = rows with detectS but no claim.
- Every system re-orders a lost parcel the same way: priority 1, fresh window of the original length, at least 60 s
  (`urgentReplacementTerms`, `src/sim/Task.ts`; Decision 19 "reorder parity").

Derived / report-level:
- **Violations** (sweep) = duplicates + zombie pickups per run. **Pareto** = not dominated within the scenario on
  (on-time up, violations down); `dominates(a,b)`: `a.onTime >= b.onTime && a.viol <= b.viol` with one strict.
- **AT-05** (`acceptanceChecks`): relative drop of mean on-time rate s0 -> s1: pact `<= 15 %` AND central_hub_loss
  `> 40 %` (relative to its own s0 cell). FAIL if a healthy cell is 0; `null` (not evaluated) if a cell is missing.
- **Invariant check**: sum of duplicates + zombies over fenced systems must be 0. Unfenced systems reported, not gated.
- **AT-12** (`at12Check`): all planned runs completed (crashes recorded via `onError`) and fenced violations = 0.

Statistics (`bootstrapMean(xs, resamples = 2000, seed = 1)`): percentile bootstrap, CI = sorted resample means at
index floor(0.025 x 2000) = 50 and floor(0.975 x 2000) = 1950; seeded `Rng`, so summaries are byte-reproducible.
Paired differences in radiomap use seed 7. Medians in recovery tables carry no CI (radiomap adds a mean + CI for
kill -> claimed).

Not implemented from docs/05 section 5.4: p95 lateness in reports (only in the UI), priority-weighted completion,
orphaned jobs, throughput-over-time plot, total distance / energy per delivery in reports, pad utilisation, bytes per
assignment, false suspicion rate (failure detection), per-tick CPU p50.

---

## 5. Pipelines and exact reproduction commands

All commands run inside `sim3d/` after `npm install` (Node 18+; CI uses Node 20). Every run is sequential and
deterministic except `radiomap`, which splits units over worker processes but sorts results canonically ("the result
does not depend on --jobs").

### 5.1 Bench (`scripts/bench.ts`, Decision 13 / 23)
- Defaults: `--seeds` 5 (`BENCH_SEEDS`), `--window` 900 (`BENCH_WINDOW`), `--scenarios`
  `s0_healthy,s1_hub_loss,s6_battery_crunch,s7_urgent_burst`, `--systems` all of `SYSTEM_IDS` (now 8), `--out ../results`,
  `--recovery` 8 (seeds of the AT-06 recovery experiment on `at06_drone_failure`, 0 skips), `--strict` / `BENCH_STRICT=1`.
- Loop order: scenario -> seed -> system (systems interleaved per seed).
- Writes `bench.json`, `results.csv` (stands in for the PRD's results.parquet), `summary.md`, `recovery.json`.
- Exit code 1 on any fenced I1/I3 break; AT-05 failure only with `--strict`.
- Published `results/` (720 runs, Decision 23; log `results/bench_run.log`: `vite-node scripts/bench.ts --seeds=30
  --recovery=30`, 766 s). Because `SYSTEM_IDS` has since grown to 8, reproduce with the system list pinned:
  `npm run bench -- --seeds=30 --recovery=30 --systems=pact,pact_fixed_lease,central_full,central_hub_loss,greedy_nearest,cbba_plain`
  (without `--systems` you get 960 runs including `pact_nofence` and `leader_elect`; per Decisions 25/26 the 6
  original systems' rows are unchanged).
- 10-second determinism check (README): `npm run bench -- --scenarios=s1_hub_loss --systems=pact,central_hub_loss
  --seeds=1 --recovery=0 --out=../tmp_check`, then compare `eventHash` with `results/results.csv` (seed 42).
- `bench_nofence` (Decision 25): `npm run bench -- --seeds=30 --scenarios=s1_hub_loss,s0_healthy
  --systems=pact,cbba_plain,pact_nofence --recovery=0 --out=../results/bench_nofence` (180 runs; log order s1 first).
- `bench_leader` part A (Decision 26, verbatim from DECISIONS): `npx vite-node scripts/bench.ts
  --scenarios=s0_healthy,s1_hub_loss --systems=pact,central_hub_loss,leader_elect --seeds=30 --recovery=0
  --out=../results/bench_leader`.
- 1800 s check of AT-05 (Decision 13): `make bench WINDOW=1800 SCENARIOS=s0_healthy,s1_hub_loss SYSTEMS=pact,central_hub_loss`.

### 5.2 AT-12 sweep (`scripts/sweep.ts`, `src/eval/sweep.ts`)
- Defaults: `--seeds` 30, `--window` 900, `--scenarios` `at03_split_brain_strict,dm_canyon_partition`, `--systems`
  `pact` (run once per policy), `--references` `cbba_plain` (run once per scenario, policy `unfenced`), `--out
  ../results/sweep`. Env names `SWEEP_SEEDS / SWEEP_WINDOW / SWEEP_SCENARIOS / SWEEP_SYSTEMS / SWEEP_REFERENCES / SWEEP_OUT`.
- Size = scenarios x seeds x (systems x 3 policies + references) = 2 x 30 x (3 + 1) = 240.
- Sweep variants (built by `sweepScenario` from shipped scenarios via `scenarioWith`):
  - `dm_canyon_partition` = `dm_canyon_shadow` + partition {D1, D4, A01, A04, A05, A08} | {D2, D3, A02, A03, A06, A07}
    from 300 to 600 s (before the scenario's own radio blackout of RAD-01 from 600 to 900 s).
  - `at03_split_brain_strict_hubless`, `dm_canyon_partition_hubless`: same + `kill_service(central_hub)` at 60 s (for
    `leader_elect`; a no-op for pact).
- Writes `sweep.json` (with crashes and cells), `sweep.csv`, `sweep.md`. Exit 1 if AT-12 fails.
- Commands: `make sweep` or `npm run sweep` (published 240-run `results/sweep/`). For the nofence sweep (Decision 25):
  `npm run sweep -- --systems=pact,pact_nofence --scenarios=at03_split_brain_strict --out=../results/sweep_nofence/at03_split_brain_strict`
  and the same with `dm_canyon_partition` (210 runs each per the logs in `results/sweep_nofence/logs/`; the combined
  `results/sweep_nofence/sweep.md` reports 420).
- IMPORTANT: `results/sweep/sweep.md` was last regenerated on 2026-10-30 (commit 2986394), BEFORE the radio map
  (Decision 22, 2026-11-20). Its `pact` canyon rows equal today's `pact_fixed_lease`. Running `npm run sweep` today
  reproduces the `pact` rows of `results/sweep_nofence/sweep.md` instead (canyon STRICT 90.7 not 88.6). The at03 rows
  and the `cbba_plain` rows are the same in both.

### 5.3 Fleet-size scaling (`scripts/scale.ts`, Decision 24)
- `npm run scale` defaults: `--seeds` 10, `--window` 900, `--sizes` 6,12,24,48, `--systems`
  `pact,cbba_plain,central_hub_loss`, `--out ../results/scale` (120 runs, 581 s in `results/scale_run.log`).
- Base scenario `s1_hub_loss` (hub killed at 180 s) modified per size: `fleet.n_drones = n`, arrivals
  `2.5 x n / 12` per min, depots x pads from `infra(n)` to keep 2 drones per pad: 6 -> 3x1, 12 -> 6x1, 24 -> 6x2, 48 -> 8x3.
- Seeds here are **1..10** (the loop is `for seed = 1..seeds`), not `scenario.seed + i` like bench / sweep.
- `scale_nofence`: `npm run scale -- --sizes=12,48 --systems=pact,pact_nofence --out=../results/scale_nofence` (40 runs).
- Text bug: `scale/summary.md` says "excludes the 1 Hz heartbeat beacons"; beacons are 10 Hz (`SIM.heartbeatPeriod =
  0.1` s, `src/sim/config.ts`). The measure itself (HEARTBEAT excluded) is correct.

### 5.4 Radio map (`scripts/radiomap.ts`, Decision 22)
- `npm run radiomap` defaults: `--seeds` 30, `--window` 900, `--scenarios`
  `dm_canyon_shadow,dm_canyon_partition,dm_healthy,s0_healthy,s1_hub_loss`, `--recovery` 30 (AT-06 for both systems),
  `--jobs` = min(12, CPUs - 1), `--out ../results/radiomap`; `--summarize` rewrites summary.md from radiomap.json.
- Systems fixed: `RADIOMAP_SYSTEMS = ['pact_fixed_lease', 'pact']`. 300 runs + 60 recovery units.
- Extra per-run measures: `leaseExpiriesAfterWarmup` (expiries at t >= 300 s), `mapCells` (cells known to A01).
- Published run used `--jobs=4` (`results/radiomap_run.log`, 249 s).

### 5.5 Faults beyond the lease assumptions (`scripts/faults_lock.ts`, Decision 27)
- `npx vite-node scripts/faults_lock.ts` (options `--seeds=30 --window=900 --out=../results/faults_lock
  --scenarios=a,b`). Loads every YAML in `sim3d/eval_scenarios/faults_lock/`, systems `pact` vs `pact_nofence`, paired
  seeds. Writes `runs.json`, `runs.csv`, `summary.md`; per-variant folders (`fl_a_clock_skew/` etc.) hold per-variant
  summaries.
- Extra counts: `depotLockRefusals` = depot-side `board_task_taken` events; `unfencedDeliveries`; "Identical logs" =
  per seed, `pact_nofence` event hash equals `pact`'s.
- Needed a validation-only change: `clock_drift.ppm` accepts down to -990000 (was -100000), `src/scenario/load.ts`.

### 5.6 Leader election (`scripts/leader.ts`, Decision 26)
- `npx vite-node scripts/leader.ts` (options `--seeds=30 --window=900 --outB=../results/sweep_leader
  --outC=../results/bench_leader --only=B|C`).
- B: the two `*_hubless` sweep scenarios, `pact` x 3 policies + `leader_elect` reference -> `sweep.{json,csv,md}` and
  `sides.md` (per side of the split: delivered / claimed during the split, leader share, elections).
- C: `s1_hub_loss`, 30 seeds: kill -> first `leader_elected`, -> first ASSIGN, -> first claim; reference
  `central_full` same seed (kill -> next hub dispatch / claim) -> `election_downtime.{md,json}`.

### 5.7 Plots (`scripts/plots.ts`)
- `npm run plots` (`--results=dir` override). Inputs -> outputs:
  - `results/bench.json` -> `results/plots/bench_on_time.svg` (on-time rate per system, small multiple per scenario,
    95 % CI whiskers) and `message_load.svg` (msgs/drone/min per system, AT-11 budget line at 120).
  - `results/recovery.json` -> `recovery_cdf.svg` (empirical CDF of kill -> claimed (left) and declaration -> claimed
    (right); `tFailedS = SIM.tFailed` marked).
  - `results/sweep/sweep.json` -> `sweep_pareto.svg` (on-time vs violations per cell; policy = marker shape). This
    reads the STALE pre-radio-map sweep (5.2).
- Missing inputs are skipped with a warning. No PNG output.

---

## 6. Published results (exact numbers)

Conventions: "x [lo, hi]" = mean with 95 % percentile bootstrap CI; Dup / Zombie / LoS columns in the bench table are
TOTALS over the 30 runs of a cell; sweep columns are per run.

### 6.1 Main bench: `results/summary.md` (720 runs, 30 seeds, 900 s; Decision 23)

Scenarios (all on `coastal_metro`, 4 x 4 km, seed 42 so seeds 42..71):
- `s0_healthy`: 12 drones requested but only 6 pads (3 depots x 2) -> **6 drones run** (fleet capped at one drone per
  pad, logged `fleet_capped`, Decision 5); 2.5 orders/min, priority mix [0.1, 0.3, 0.6]; radio range 1500 m, loss 0,
  latency 50-800 ms; QUORUM; lease 20 s; no faults.
- `s1_hub_loss`: s0 + `kill_service(central_hub)` at 180 s (20 % of the window).
- `s6_battery_crunch`: 1 pad per depot (3 drones run), 4 orders/min, wind 6 m/s, `battery_drain` x1.5 from 120 s.
- `s7_urgent_burst`: 2 pads per depot, 2 orders/min, mix [0.05, 0.3, 0.65], 10 priority-1 hospital jobs within 60 s at 600 s.

Per run, on average: s0/s1 released 42.4 tasks, **only 4.9 fell due** in the window; s6 66.3 released / 6.8 due;
s7 44.9 / 4.2 (computed from `results/results.csv`). Default deadlines: P1 240-480 s, P2 600-1200 s, P3 1200-2400 s
(`src/scenario/defaults.ts`).

s0_healthy:

| System | On-time % | Delivered | Mean lateness s | Dup (total) | Msgs/drone/min | Backhaul/depot/min |
|---|---|---|---|---|---|---|
| pact | 72.5 [62.0, 82.0] | 19.0 [18.1, 20.0] | 0.9 [0.1, 2.2] | 0 | 77.3 [76.3, 78.4] | 142.6 [142.5, 142.7] |
| pact_fixed_lease | 72.5 [62.0, 82.0] | 19.0 [18.1, 20.0] | 0.9 [0.1, 2.2] | 0 | 77.3 [76.3, 78.4] | 142.6 |
| central_full | 74.5 [65.9, 83.0] | 19.3 [18.5, 20.4] | 0.6 [0.1, 1.2] | 0 | 0.0 | 0.0 |
| central_hub_loss | 74.5 [65.9, 83.0] | 19.3 [18.5, 20.4] | 0.6 [0.1, 1.2] | 0 | 0.0 | 0.0 |
| greedy_nearest | 66.5 [55.8, 77.0] | 19.9 [19.0, 20.9] | 0.6 [0.1, 1.4] | 0 | 0.0 | 0.0 |
| cbba_plain | 73.1 [64.5, 81.9] | 18.9 [18.0, 20.0] | 1.4 [0.4, 2.7] | 26 | 0.3 [0.3, 0.3] | 0.0 |

s1_hub_loss (adds "Delivered after first fault"):

| System | On-time % | Delivered | After fault | Mean lateness s | Dup | Msgs/drone/min |
|---|---|---|---|---|---|---|
| pact | 72.5 [62.0, 82.0] | 19.0 [18.1, 20.0] | 15.9 [15.1, 16.8] | 0.9 [0.1, 2.2] | 0 | 77.3 [76.3, 78.4] |
| pact_fixed_lease | 72.5 [62.0, 82.0] | 19.0 [18.1, 20.0] | 15.9 [15.1, 16.8] | 0.9 | 0 | 77.3 |
| central_full | 74.5 [65.9, 83.0] | 19.3 [18.5, 20.4] | 15.9 [15.1, 16.7] | 0.6 | 0 | 0.0 |
| central_hub_loss | **44.7 [35.9, 54.4]** | **7.0 [6.6, 7.5]** | **3.6 [3.2, 4.0]** | 0.0 | 0 | 0.0 |
| greedy_nearest | 66.5 [55.8, 77.0] | 19.9 [19.0, 20.9] | 16.6 [15.8, 17.4] | 0.6 | 0 | 0.0 |
| cbba_plain | 73.1 [64.5, 81.9] | 18.9 [18.0, 20.0] | 15.7 [15.0, 16.6] | 1.4 | 26 | 0.3 |

s6_battery_crunch:

| System | On-time % | Delivered | After fault | Mean lateness s | Dup | Msgs/drone/min |
|---|---|---|---|---|---|---|
| pact / pact_fixed_lease | 46.0 [37.4, 55.0] | 11.6 [11.1, 12.2] | 10.7 [10.3, 11.3] | 2.0 [1.1, 3.0] | 0 | 73.7 [73.3, 74.3] |
| central_full / central_hub_loss | 47.0 [37.7, 56.1] | 11.5 [11.0, 12.1] | 10.5 [10.0, 11.1] | 1.7 [0.9, 2.7] | 0 | 0.0 |
| greedy_nearest | **28.6 [22.0, 35.4]** | **13.7 [13.0, 14.3]** | 12.4 [11.8, 13.0] | 2.7 [0.4, 6.4] | 0 | 0.0 |
| cbba_plain | 47.0 [38.2, 56.0] | 11.4 [10.9, 12.0] | 10.4 [9.8, 11.0] | 1.3 [0.5, 2.1] | 7 | 0.3 |

s7_urgent_burst:

| System | On-time % | Delivered | After fault | Mean lateness s | Dup | Msgs/drone/min |
|---|---|---|---|---|---|---|
| pact / pact_fixed_lease | 57.2 [47.6, 66.9] | 18.4 [17.5, 19.5] | 7.0 [6.5, 7.5] | 0.7 [0.0, 1.9] | 0 | 76.8 [76.0, 77.8] |
| central_full / central_hub_loss | 57.7 [47.3, 67.8] | 18.6 [17.7, 19.6] | 7.0 [6.5, 7.4] | 0.8 [0.0, 1.9] | 0 | 0.0 |
| greedy_nearest | 51.5 [43.2, 60.0] | 19.5 [18.7, 20.6] | 7.6 [7.1, 8.0] | 0.5 [0.0, 1.2] | 0 | 0.0 |
| cbba_plain | 56.3 [47.0, 66.1] | 17.7 [16.7, 18.8] | 6.6 [6.0, 7.2] | 0.5 [0.1, 1.0] | 27 | 0.3 |

Other columns: zombie pickups 0 and loss of separation 0 in every bench cell; tick p95 (max over runs) 0.0-0.2 ms.
Backhaul copies/depot/min for pact: 142.6 (s0, s1), 142.4 (s6), 142.9 (s7).

Acceptance (verbatim from summary.md):
- **AT-05 PASS**: pact 72.5 -> 72.5 % (drop 0.0 %, gate <= 15 %); central_hub_loss 74.5 -> 44.7 % (drop 40.0 %, gate > 40 %).
- **Invariants I1/I3 PASS**: 720 runs; fenced systems 0 duplicates, 0 zombies; unfenced `cbba_plain` 86 duplicates
  in 120 runs (26 + 26 + 7 + 27).

Recovery after a carrier failure (`at06_drone_failure` on `coastal_testbed`: 8 drones, 3 pads per depot, 2 orders/min,
QUORUM; seeds 20240611..20240640; `results/recovery.json`):

| System | Runs | Detection median s | Recovery median s | Kill -> claimed median s | Not recovered |
|---|---|---|---|---|---|
| pact | 30 | 3.7 | 5.6 | 9.7 | 1 |
| pact_fixed_lease | 30 | 3.7 | 5.6 | 9.7 | 1 |
| central_full | 30 | 60.0 | 6.1 | 66.1 | 0 |
| central_hub_loss | 30 | 60.0 | 6.1 | 66.1 | 0 |
| greedy_nearest | 30 | 60.0 | 10.0 | 70.0 | 3 |
| cbba_plain | 26 | 60.0 | 11.5 | 71.6 | 2 |

From the raw rows: pact kill -> claimed min 4.2 s, max 42.4 s, not recovered seed 20240615; mean 13.3 [9.6, 17.3]
(radiomap table). central min 60.3 / max 180.4 s. greedy not recovered seeds 20240628, 20240629, 20240634. cbba_plain
has 30 rows but only 26 with a declaration (the other 4 never logged a reorder), 2 of those not recovered.
The baselines' 60.0 s detection is the configured stand-in `SIM.tFailed = 60`, not a measured detector.

### 6.2 AT-12 policy sweep: `results/sweep/sweep.md` (240 runs; pre-radio-map pact, see 5.2)

at03_split_brain_strict (`coastal_testbed`, 2 x 2 km, 6 drones, 6 orders/min, STRICT by default; partition
{D1, A01, A04} | {D2, D3, A02, A03, A05, A06} from 120 to 420 s; ~96.5 released / 9.1 due per run; seeds 20240611+):

| System | Policy | On-time % | Delivered | Dup / run | Zombie | Refusals | Pareto |
|---|---|---|---|---|---|---|---|
| pact | STRICT | 76.9 [70.2, 83.4] | 28.8 [26.4, 30.9] | 0.00 | 0.00 | 0.00 | |
| pact | QUORUM | 80.8 [75.9, 85.7] | 30.0 [28.3, 31.6] | 0.00 | 0.00 | 0.00 | |
| pact | OPTIMISTIC_BOUNDED | 80.9 [75.7, 86.0] | 31.4 [29.7, 33.1] | 0.00 | 0.00 | 0.00 | yes |
| cbba_plain | unfenced | 84.1 [78.9, 89.0] | 28.8 [27.1, 30.6] | **3.67 [3.13, 4.17]** | 0.00 | 0.00 | yes |

dm_canyon_partition (`dense_metro_core`, 8 drones, 3 orders/min, range 450 m, 5 % loss, canyon dead zones range x0.2
+30 % loss, QUORUM by default, map seed 31001 so seeds 31001..31030; split 300-600 s; blackout of RAD-01 600-900 s;
~51.7 released / 5.8 due per run):

| System | Policy | On-time % | Delivered | Dup / run | Pareto |
|---|---|---|---|---|---|
| pact | STRICT | 88.6 [83.7, 93.0] | 33.2 [31.9, 34.5] | 0.00 | yes |
| pact | QUORUM | 82.1 [75.9, 87.6] | 26.4 [25.0, 27.7] | 0.00 | |
| pact | OPTIMISTIC_BOUNDED | 82.1 [75.7, 88.5] | 34.6 [33.4, 35.8] | 0.00 | |
| cbba_plain | unfenced | 98.5 [96.6, 100.0] | 23.9 [22.9, 24.9] | **17.80 [17.10, 18.43]** | yes |

AT-12 PASS: 240/240 runs, fenced violations 0. Battery depleted 0 in every cell.
Hidden in the CSV (no LoS column in the md): `dm_canyon_partition` pact STRICT seeds 31002 and 31003 each logged
**1 loss of separation** (README caveat "two sweep runs ... logged one loss of separation each"). The same two seeds
show it in `sweep_nofence` (pact and pact_nofence) and `sweep_leader` (pact STRICT).

Policy meanings (from `POLICIES`):
- STRICT: claim only under a live shard lease held on my side (REQ-OWN-005).
- QUORUM: claim only while a strict majority of the fleet roster is reachable (roster = every configured drone minus
  those this node declared failed; Decision 19).
- OPTIMISTIC_BOUNDED: QUORUM, or at most 1 priority >= 2 claim without it; never priority 1.

### 6.3 Same sweep with the current code and the fence ablation: `results/sweep_nofence/sweep.md` (420 runs)

at03 rows are identical to 6.2 for pact and pact_nofence (STRICT 76.9 / 28.8, QUORUM 80.8 / 30.0, OPT 80.9 / 31.4;
msgs/drone/min 90.8 [87.5, 94.6] / 85.6 [84.0, 87.6] / 85.2 [83.4, 87.4]; cbba_plain 84.1 / 28.8 / 3.67 dup / 0.5 msgs).

dm_canyon_partition (post-Decision-22 pact; pact_nofence identical):

| System | Policy | On-time % | Delivered | Dup / run | Msgs/drone/min | Pareto |
|---|---|---|---|---|---|---|
| pact = pact_nofence | STRICT | 90.7 [85.4, 94.9] | 34.3 [33.0, 35.6] | 0.00 | 117.7 [115.2, 120.4] | yes |
| pact = pact_nofence | QUORUM | 82.1 [76.6, 87.5] | 29.3 [27.7, 30.9] | 0.00 | 105.5 [103.1, 107.9] | |
| pact = pact_nofence | OPTIMISTIC_BOUNDED | 82.8 [76.9, 88.5] | 37.0 [35.7, 38.2] | 0.00 | 111.6 [108.7, 114.7] | |
| cbba_plain | unfenced | 98.5 [96.6, 100.0] | 23.9 [22.9, 24.9] | 17.80 [17.10, 18.43] | 0.5 [0.4, 0.5] | yes |

AT-12 PASS 420/420, fenced violations 0. Every pact_nofence run had the same event hash as pact (180/180 sweep,
60/60 bench, 20/20 scale; Decision 25).

### 6.4 Fence ablation on the bench: `results/bench_nofence/summary.md` (180 runs)
s0 and s1: pact = pact_nofence = 72.5 [62.0, 82.0] on time, 19.0 delivered, 0 duplicates, 77.3 msgs/drone/min,
142.6 backhaul/depot/min; cbba_plain 73.1 / 18.9 / 26 duplicates per 30 runs (0.87 [0.50, 1.27] per run on s0+s1).
Invariant line: "unfenced (pact_nofence, cbba_plain; not gated): duplicate deliveries 52 in 120 runs" (all 52 are
cbba_plain's). AT-05 "not evaluated" (no central_hub_loss in that matrix).

### 6.5 Scale: `results/scale/summary.md` (120 runs, 10 seeds, hub dies at 180 s)

| Fleet | Depots x pads | System | On-time % | Delivered | Dup / run | Msgs/drone/min | Radio B/drone/s | Backhaul/depot/min | Tick p95 ms |
|---|---|---|---|---|---|---|---|---|---|
| 6 | 3 x 1 | pact | 63.2 [43.3, 81.0] | 9.6 [9.0, 10.3] | 0.00 | 74.4 [73.3, 75.7] | 1152 [1116, 1189] | 141.9 | 0.06 |
| 6 | 3 x 1 | cbba_plain | 63.2 [43.3, 81.0] | 9.5 [8.9, 10.2] | 0.30 [0.00, 0.80] | 0.3 | 0 | 0.0 | 0.02 |
| 6 | 3 x 1 | central_hub_loss | 46.1 [28.6, 64.3] | 4.1 [3.5, 4.6] | 0.00 | 0.0 | 0 | 0.0 | 0.02 |
| 12 | 6 x 1 | pact | 82.5 [72.3, 92.5] | 20.2 [18.7, 22.1] | 0.00 | 77.6 [75.9, 79.4] | 2225 [2156, 2305] | 355.0 | 0.31 |
| 12 | 6 x 1 | cbba_plain | 79.2 [69.2, 89.3] | 19.2 [17.7, 20.7] | 1.70 [0.90, 2.50] | 0.3 | 1 | 0.0 | 0.04 |
| 12 | 6 x 1 | central_hub_loss | 49.2 [41.7, 57.2] | 7.6 [7.1, 8.1] | 0.00 | 0.0 | 0 | 0.0 | 0.03 |
| 24 | 6 x 2 | pact | 82.4 [75.6, 88.9] | 39.3 [37.3, 41.6] | 0.00 | 80.8 [79.4, 82.6] | 3580 [3485, 3685] | 356.3 | 0.77 |
| 24 | 6 x 2 | cbba_plain | 77.8 [66.8, 87.0] | 36.9 [35.0, 38.8] | 3.60 [2.10, 5.40] | 0.4 | 1 | 0.0 | 0.12 |
| 24 | 6 x 2 | central_hub_loss | 40.4 [32.4, 48.6] | 15.3 [14.3, 16.4] | 0.00 | 0.0 | 0 | 0.0 | 0.08 |
| 48 | 8 x 3 | pact | 84.6 [80.5, 88.8] | 74.2 [68.4, 80.5] | 0.00 | 85.1 [84.0, 86.1] | 6576 [6411, 6758] | 500.7 | 4.07 [3.16, 5.21] |
| 48 | 8 x 3 | cbba_plain | 79.8 [72.9, 87.2] | 63.7 [60.1, 66.8] | 10.40 [8.70, 12.50] | 0.5 | 1 | 0.0 | 0.64 |
| 48 | 8 x 3 | central_hub_loss | 44.4 [37.2, 51.3] | 26.7 [24.9, 28.9] | 0.00 | 0.0 | 0 | 0.0 | 0.24 |

Read: msgs per drone nearly flat (74 -> 78 -> 81 -> 85) but **radio bytes per drone grow ~5.7x** (1.2 -> 6.6 KB/s)
because each gossip message carries more of the job board; Phase 1 target is delta gossip <= 2.5 KB/s at 48
(Decision 24 follow-up). cbba_plain duplicates grow with fleet size even WITHOUT any partition (0.3 -> 10.4 per run).
Due tasks per run: 3.3 / 5.0 / 9.6 / 15.8 (n = 6 / 12 / 24 / 48). Tick p95 for pact at 48: 4.07 ms (budget for 20 Hz
is 50 ms per tick).
`results/scale_nofence/summary.md` (40 runs, sizes 12 and 48): pact_nofence identical to pact on every metric except
wall-clock tick p95 (12: 0.34 vs 0.35; 48: 3.69 vs 2.53 ms).

### 6.6 Radio-shadow-aware ownership: `results/radiomap/summary.md` (300 runs + 60 recovery; paired)

| Scenario | Metric | pact_fixed_lease | pact | Δ paired (pact - fixed) |
|---|---|---|---|---|
| dm_canyon_shadow | On-time % | 95.5 [91.6, 98.4] | 96.6 [92.2, 100.0] | +1.1 [-4.1, +5.6] (n.s.) |
| | Delivered | 34.1 [32.9, 35.3] | 36.1 [34.8, 37.2] | +1.9 [+0.8, +3.2] |
| | Mean lateness s | 0.5 [0.2, 1.0] | 0.1 [0.0, 0.3] | -0.4 [-0.9, +0.0] |
| | Lease expiries = false re-opens | 14.33 [12.53, 16.17] | 6.33 [5.37, 7.40] | **-8.00 [-9.73, -6.33]** (-56 %) |
| | Expiries after 300 s | 9.23 [7.90, 10.63] | 2.60 [1.93, 3.30] | -6.63 [-8.13, -5.13] |
| | Planned silences | 0.0 | 14.1 [12.5, 15.8] | +14.1 |
| | Msgs/drone/min | 99.0 [97.3, 100.6] | 106.5 [104.5, 108.4] | +7.5 [+5.6, +9.5] |
| | Radio bytes/drone/s | 1879 [1841, 1918] | 2047 [2002, 2092] | +168 [+154, +183] |
| dm_canyon_partition | On-time % | 82.1 [75.9, 87.6] | 82.1 [76.6, 87.5] | +0.0 [-6.3, +6.0] |
| | Delivered | 26.4 [25.0, 27.7] | 29.3 [27.7, 30.9] | +2.9 [+1.6, +4.3] |
| | Lease expiries = false re-opens | 11.43 [10.00, 13.00] | 6.93 [6.03, 7.87] | -4.50 [-6.03, -3.00] |
| | Planned silences | 0.0 | 11.1 [9.8, 12.5] | +11.1 |
| | Msgs/drone/min | 100.7 | 105.5 | +4.8 [+2.9, +7.0] |
| | Bytes/drone/s | 1663 | 1838 | +175 [+156, +193] |
| dm_healthy | On-time % | 97.5 [95.0, 99.3] | 99.2 [98.0, 100.0] | +1.7 [-0.4, +4.0] (n.s.) |
| | Delivered | 37.3 [36.1, 38.5] | 38.1 [36.9, 39.4] | +0.8 [+0.3, +1.3] |
| | Lease expiries = false re-opens | 7.80 [6.43, 9.13] | 4.13 [3.47, 4.80] | -3.67 [-4.63, -2.77] (-47 %) |
| | Msgs/drone/min | 123.5 [119.5, 127.6] | 121.7 [118.1, 125.1] | -1.9 [-3.8, +0.1] |
| | Bytes/drone/s | 2312 | 2528 | +216 [+205, +227] |
| s0_healthy, s1_hub_loss | everything | identical (72.5 %, 19.0, 0 expiries, 77.3 msgs) | | 0.0, except bytes 1622 -> 1808 (+186 [+183, +188]) |

- All lease expiries in these scenarios are false (no drone is killed), hence "false re-opens" = "lease expiries".
- Recovery (AT-06) unchanged: both 30 runs, detection 3.7, recovery 5.6, kill -> claimed median 9.7, mean
  13.3 [9.6, 17.3], 1 not recovered.
- I1/I3 over all 300 runs: 0.
- Note `dm_healthy` pact_fixed_lease exceeds the AT-11 budget of 120 msgs/drone/min (123.5); pact is 121.7, also
  above 120. The dense downtown mesh (8 drones, many relays) is the cause (Decision 20: dm_healthy 112-139 with or
  without the backhaul).

### 6.7 Leader election competitor
`results/bench_leader/summary.md` (180 runs): s0: leader_elect = central_hub_loss = 74.5 [65.9, 83.0] / 19.3 (identical
rows while the hub lives). s1: pact 72.5 / 19.0 / after-fault 15.9 / 77.3 msgs; central_hub_loss 44.7 / 7.0 / 3.6 / 0;
**leader_elect 71.4 [61.4, 81.2] / 19.0 [18.2, 20.0] / 15.6 [14.9, 16.3] / 186.4 [180.7, 192.8] msgs/drone/min**,
backhaul 122.2 [95.0, 149.2] per depot per min, mean lateness 1.1 [0.1, 2.7]. AT-05 PASS (pact vs central_hub_loss).

`results/bench_leader/election_downtime.md` (30 seeds, kill at 180 s):

| Measure | Median s | Mean s [95 % CI] | n |
|---|---|---|---|
| kill -> first leader elected | 4.35 | 6.59 [5.02, 8.50] | 30/30 |
| kill -> first leader dispatch (ASSIGN) | 47.98 | 58.08 [44.20, 73.14] | 30/30 |
| kill -> first claim (leader_elect) | 52.80 | 61.45 [47.34, 76.43] | 30/30 |
| reference: kill -> next hub dispatch (central_full) | 47.00 | 53.73 [40.73, 67.87] | 30/30 |
| reference: kill -> next claim (central_full) | 47.10 | 53.83 [40.81, 67.96] | 30/30 |
Per run: elections started 5.8 [3.8, 7.9], leaders elected 1.2 [1.1, 1.5], step-downs 0.2 [0.1, 0.5], stale-leader
assignments 0.00.

`results/sweep_leader/sweep.md` (240 runs, hub killed at 60 s; pact rows identical to sweep_nofence):
- at03 hubless: leader_elect 86.0 [82.2, 89.7] on time, 25.4 [24.0, 26.6] delivered, 0 dup, 175.8 [171.6, 180.4]
  msgs/drone/min, Pareto yes (pact cells not Pareto here).
- canyon hubless: leader_elect 88.7 [83.7, 93.5], 27.7 [26.7, 28.5], 0 dup, 151.1 [147.8, 154.4] msgs; pact STRICT
  90.7 / 34.3 / 117.7 is the Pareto cell.
`results/sweep_leader/sides.md` (per side of the split):
- at03 (side 0 = A01 A04, minority; side 1 = A02 A03 A05 A06, majority): leader_elect claims in split 0.0 / 5.8,
  delivered in split 1.2 / 6.4, leader share 0.4 % / 99.1 %, elections 5.6 per run, stale assignments 0.
  pact STRICT claims 3.7 / 5.7, QUORUM 2.6 / 7.0, OPT 4.3 / 7.1.
- canyon (4 | 4, neither a majority): leader_elect claims 0.0 / 0.0, leader share 0.4 % each, **53.2 [47.1, 59.6]
  elections per run**. pact STRICT claims 8.0 / 7.5, QUORUM 0.6 / 1.8, OPT 8.0 / 7.9.

### 6.8 Faults beyond the lease assumptions: `results/faults_lock/summary.md` (240 runs; Decision 27)

| Variant | System | Dup / run | Runs with dup | Depot lock refusals / run | task_taken / run | On-time % | Delivered | Re-opens | Identical logs |
|---|---|---|---|---|---|---|---|---|---|
| fl_a_clock_skew | pact | 0.00 | 0/30 | 0.00 | 0.00 | 70.8 [63.9, 77.8] | 25.1 | 6.8 | - |
| fl_a_clock_skew | pact_nofence | 0.00 | 0/30 | 0.00 | 0.00 | 70.8 | 25.1 | 6.8 | 30/30 |
| fl_b_latency | pact | 0.00 | 0/30 | 0.23 [0.00, 0.57] | 0.43 [0.20, 0.70] | 27.9 [22.3, 33.2] | 9.8 | 11.8 | - |
| fl_b_latency | pact_nofence | 0.00 | 0/30 | 0.17 [0.00, 0.47] | 0.43 | 28.4 [22.8, 33.6] | 9.8 | 11.6 | 28/30 |
| fl_c_stall90 | pact | 0.00 | 0/30 | **4.23 [3.47, 5.00]** | 0.00 | 63.6 [56.1, 70.9] | 20.7 | 7.0 | - |
| fl_c_stall90 | pact_nofence | **0.20 [0.07, 0.33]** | **6/30** | 0.33 [0.17, 0.50] | 0.00 | 65.1 [57.9, 71.8] | 22.4 | 6.5 | 1/30 |
| fl_d_stall120 | pact | 0.00 | 0/30 | **4.63 [3.90, 5.37]** | 0.00 | 57.2 [51.1, 62.9] | 18.2 | 6.9 | - |
| fl_d_stall120 | pact_nofence | **0.20 [0.03, 0.40]** | **5/30** | 0.67 [0.37, 1.00] | 0.00 | 60.3 [54.0, 66.4] | 19.7 | 7.1 | 1/30 |

Zombie pickups 0 everywhere. Variants (all = at03 + extra faults, 900 s):
- (a) depots D1-D3 clocks +100000 ppm whole run; every 60 s one drone in turn isolated 40 s with clock -100000 ppm
  (20 % relative skew, 10x the 2 % lease drift margin).
- (b) every radio message latency U[200, 25000] ms (tail longer than the 20 s lease).
- (c) / (c') every 60 s from 60 s one drone in turn: `link_loss both` for 90 / 120 s with clock -900000 ppm (local
  lease clock advances only 9 / 12 s), then clock back to 0 and it resumes with a stale view.
Totals: without the fence 12 duplicate deliveries in 60 stall runs (11 runs with >= 1); with it 0. Example from
DECISIONS: fl_c_stall90, seed +1, task `D1:00006487:5ff0:r1`: A04 claimed at 242 s (2 s into its stall), A01 claimed at
the same epoch at 272 s, picked up at 296 s; A04 resumed at 330 s and was handed a second parcel at 330.6 s.

### 6.9 Plots in `results/plots/`
`bench_on_time.svg`, `message_load.svg`, `recovery_cdf.svg` (from the 30-seed bench, regenerated 2026-11-20) and
`sweep_pareto.svg` (from the stale `results/sweep/sweep.json`).

### 6.10 Stale numbers to watch for (do not quote)
- `docs/PACT_LLM_CONTEXT.md` section 7 and section 10/11 still quote the **5-seed** bench: "86.3 % on time", "central
  drops 34 % to 56.8 %", "AT-05 fails narrowly at 900 s", "391 unit tests". Decision 23 found the 5-seed figure was a
  favourable draw; the 30-seed number is 72.5 % [62.0, 82.0] and AT-05 now passes.
- `sim3d/src/app/demo.ts` captions still say "On-time rate falls from 86.3% to 56.8%" (hub_central scene) and "86.3% on
  time after hub loss" (hub_pact scene). The 60 s video uses post-edit overlays with 30-seed numbers (Decision 24).
- `video/README.md` says the voice is ElevenLabs "Daniel"; the user's current default voice is "Chris".
- README test counts (422) are older than the current 444.
- Decision 19's sweep numbers (QUORUM 0 / 0 on canyon) predate the depot backhaul (Decision 20).

---

## 7. Ablations: what each variant shows

1. **`pact_fixed_lease` vs `pact` (radio map / planned silence, Decision 22).** On radio-shadow maps the fixed 20 s
   lease made depots re-open jobs whose owners were alive but silent (false failovers). Planned silence cuts them by
   56 % (canyon shadow), 39 % (canyon partition, 11.43 -> 6.93), 47 % (dm_healthy) and adds deliveries (+1.9, +2.9,
   +0.8, all CIs above 0). On-time rate change is not significant (CIs include 0). Cost: about +9 % radio bytes
   (+168 to +216 B/s per drone, also on maps without shadows: s0 +186 B/s, the map piggybacks on gossip) and +4.8 /
   +7.5 msgs/drone/min in the canyon (probes, since drones stay in shadows instead of aborting). Trade-off: a drone
   that really dies inside a forecast shadow pre-pickup is re-opened after up to 90 x 1.02 + 2 s instead of 22.4 s.
   Remaining expiries cluster in the first 150 s while the map is learned. Map has no decay.
2. **`pact_nofence` vs `pact` (depot epoch fence, Decision 25).** In every shipped scenario (bench s0/s1, both sweep
   scenarios x 3 policies, scale 12/48) the two produce IDENTICAL event logs: the fence was never exercised. Upstream
   layers (single-writer claims on UNASSIGNED records, lease asymmetry with zombie-stop before the depot re-opens,
   partition policy, merge dropping a losing pre-pickup claim) stop every second claimant before the depot. pact
   never had a `task_taken` refusal in the 720-run bench or the scale run. Interpretation: the fence is defence in depth.
3. **Faults-lock (Decision 27).** Pushing beyond the lease assumptions: clock skew alone (10x margin) and 25 s
   reordered latency did NOT create duplicates even without the fence; a STALLED drone (lease clock nearly frozen
   while isolated, then resumes at the pad) did: 0.20 duplicates per run without the fence (11/60 runs), 0 with it
   (the depot refused 4.2-4.6 stale requests per run). So the fence is what keeps I1 once the owner clock-rate
   assumption (within 2 %) breaks. Cost: a few on-time points (63.6 vs 65.1, 57.2 vs 60.3; CIs overlap), because the
   refused drone flies away empty. Not modelled: frozen physical state, clock jumps, per-link latency, duplicated messages.
4. **`cbba_plain` (unfenced reference, different stack).** Shows what happens with none of the ownership layers:
   0.87 duplicates per run even with no partition on coastal_metro, 3.67 / 17.80 per run under splits, 10.4 per run at
   48 drones. Its high on-time rate in splits (84.1 %, 98.5 %) comes from flying the same parcels twice (fewer
   distinct parcels: 23.9 vs pact's 29.3-37.0 on the canyon).
5. **`leader_elect` (competitor).** Shows that "survives hub loss" alone does not separate PACT from a competent
   leader-election design (71.4 vs 72.5 % on s1, same 19.0 deliveries). What separates them: minority and even splits
   stall (0 claims for 300 s on the 4 | 4 canyon split), 10-25 % fewer parcels than pact's best policy in splits
   (25.4 vs 31.4; 27.7 vs 37.0), 1.3-2.4x messages, 53 elections per run on the degraded canyon radio.

---

## 8. Hypotheses H1-H4 (docs/05 section 5.5) against the results

| H | Pre-registered statement | Outcome |
|---|---|---|
| H1 | Under hub loss PACT retains >= 85 % of healthy on-time; central_hub_loss retains <= 60 % | Holds: PACT retains 100 % (72.5 -> 72.5); central_hub_loss retains 60.0 % (44.7 / 74.5): exactly at the edge. |
| H2 | pact_strict/quorum duplicate rate <= 0.5 %; cbba_plain and greedy_nearest materially higher under partitions | PACT 0. cbba_plain 3.67 / 17.80 per run: holds. greedy_nearest was never run in the partition sweep (it claims on the fenced global board, so it cannot double-deliver); that half is untested. |
| H3 | Healthy PACT within 10 % of central_full on total distance and on-time rate | On-time: 72.5 vs 74.5 (-2.7 % relative, CIs overlap): holds. Total distance is not reported anywhere: untested. |
| H4 | Ablating leases / fencing increases duplicates and zombies; ablating depot arbitration increases wasted sorties | Fence ablation: no increase in shipped scenarios (identical logs); increase only under stall faults (0 -> 0.20 / run). Zombie pickups 0 in all variants. Lease ablation never run on the P2P stack (only via cbba_plain). Partially supported, honestly reported in Decisions 25 / 27. |

---

## 9. Caveats and where PACT does not win

9.1 **Small denominator for the headline metric.** With default deadlines P1 240-480 s, P2 600-1200 s, P3 1200-2400 s
and 60 % P3 jobs, only 4.9 tasks per run fall due inside the 900 s window on s0/s1 (of 42.4 released), 9.1 on at03,
5.8 on the canyon, 3.3-15.8 in the scale run. That is why the on-time CIs span ~20 points ([62.0, 82.0]). "Delivered"
(distinct parcels) has much tighter CIs and is the better throughput measure. Decision 26 notes this explicitly for
leader_elect's on-time advantage.

9.2 **AT-05 margin is razor-thin on the central side**: drop 40.0 % against a gate of "> 40 %". At 5 seeds it failed
(34 %); at 1800 s it passed with 69 % (Decision 13). The gate was fixed before the runs and not tuned.

9.3 **Healthy efficiency gap**: central_full beats pact on on-time (74.5 vs 72.5) and delivered (19.3 vs 19.0) on s0,
s6 (47.0 vs 46.0) and s7 (57.7 vs 57.2); all CIs overlap. greedy_nearest delivers MORE parcels than pact in every bench
scenario (19.9 vs 19.0 on s0; 13.7 vs 11.6 on s6) but ignores deadlines (28.6 % on time on s6).

9.4 **Baselines pay no communication cost.** central_full / central_hub_loss / greedy_nearest have 0.0 msgs/drone/min
and cbba_plain 0.3 because they act on the global `TaskBoard` (an oracle shared object) and the hub has a global
dispatch channel with no radio; only `HEARTBEAT` beacons (excluded from the metric) and cbba CLAIM broadcasts go over
the radio. PACT's 77 msgs/drone/min is the price of real replication. Message comparisons are therefore only
meaningful PACT vs leader_elect (which does pay for its RPCs) and PACT variants among themselves.

9.5 **Baseline detection is a configured constant.** The "3.7 s vs 60 s" detection gap compares PACT's measured
failure detector with `SIM.tFailed = 60` s chosen by us for the baselines (README says "fixed 60 s timeout (our
setting)"). The fair like-for-like part is declaration -> claim: pact 5.6 s vs central 6.1, greedy 10.0, cbba 11.5.

9.6 **cbba_plain beats PACT on on-time rate in partition scenarios** (84.1 vs 76.9-80.9 at03; 98.5 vs 82-91 canyon)
and is Pareto-optimal in both, because it serves urgent jobs twice. Distinct parcels are lower on the canyon.

9.7 **leader_elect beats PACT on on-time in the hubless splits** (86.0 vs 80.9 at03; 88.7 vs 82.1-90.7 canyon) and is the
only Pareto cell on at03 hubless. It delivers fewer parcels overall.

9.8 **Radio bytes scale badly**: 1152 -> 6576 B/s per drone from 6 to 48 drones (full-board gossip). Messages stay
flat. Not yet fixed (delta gossip is the next item).

9.9 **QUORUM costs**: on the 4 | 4 canyon split pact QUORUM claims only 0.6 / 1.8 per side during the split and has the
lowest delivered count (29.3). Before the depot backhaul (Decision 20) QUORUM delivered 0 on coastal_metro.

9.10 **Message budget**: pact on dm_healthy is 121.7 msgs/drone/min (> AT-11 budget of 120); canyon STRICT 117.7.

9.11 **Two losses of separation** in the canyon sweep (pact STRICT seeds 31002, 31003), not shown in the md tables.

9.12 **Fleet cap**: one drone per pad, so "12-drone" scenarios s0/s1 run 6 drones and s6 runs 3.

9.13 **Simulation only** (threats to validity, docs/05 section 5.6): synthetic workloads, simplified kinematics and
energy, accelerated battery, disc radio with dead zones, idealised depot arbiter, no perception, 2.5D planning. The
depot backhaul (wired / cellular link between depots) is an assumption (T12). Nothing has flown.

9.14 **Stale artefacts**: `results/sweep/` and `sweep_pareto.svg` predate the radio map; demo captions and
PACT_LLM_CONTEXT quote 5-seed numbers (section 6.10).

9.15 **Wall-clock columns** (tick p95) are not reproducible; everything else is bit-exact for the same code.

---

## 10. Viewer: URL options and what the UI shows

URL parameters (read in `src/app/simContext.ts`, `uiStore.ts`, `demo.ts`, `offline.ts`):

| Param | Effect |
|---|---|
| `?map=<id>` | Map (8 YAMLs in `sim3d/maps/`: coastal_metro (default, `DEFAULT_MAP`), coastal_testbed, dense_metro_core, flatland_rural, harbour_metro_xl, industrial_port, island_archipelago, river_valley). Maps with `hidden: true` (only `coastal_testbed`, the AT-xx fixture map) are omitted from the picker but still load by URL (`?map=coastal_testbed` or `?scenario=at03_split_brain_strict`). If the scenario does not belong to the map, the map's first scenario is used. |
| `&scenario=<name>` | Scenario (35 YAMLs under `sim3d/scenarios/<map>/`). Without `map`, the scenario's own map is used. |
| `&system=<id>` | Any of the 8 `SYSTEM_IDS` (README lists only the 5 originals; the toolbar dropdown shows all 8 with labels such as "PACT, no depot fence (ablation)", "Hub + leader election (competitor)"). Invalid ids are ignored. |
| `&autostart` | `engine.start()` on load. |
| `?replay` | Opens the replay bar (`showReplay`). |
| `?demo` / `?demo=<sceneId>` | Scripted demo (`src/app/demo.ts`); `&once` stops after one scene (sets `window.__demoDone`); `&nocaption` hides captions (used to record split-screen hub scenes). |
| `?film` | Film mode: panels hidden (full-bleed 3D, captions, optional HUD scoreboard). |
| `?offline` | R3F `frameloop="never"`; `window.pactRender.step(dt)` advances a virtual clock and renders one frame (video recorder). |

Side-by-side hub demo (README): `/?scenario=s1_hub_loss&system=central_hub_loss&autostart` next to
`/?scenario=s1_hub_loss&autostart`.

Switching map / scenario / system reloads the page: world and engine are module singletons read inside `useFrame`.

### 10.1 Layout (`src/App.tsx`)
- Top bar: brand + `SimulationControls` toolbar: Map picker (name + tier), Scenario picker (name + tier), System
  picker, Start / Pause / Resume, Reset, Speed 0.5x / 1x / 2x / 4x / 8x, Drones - / count / + (remove selected or last;
  add at a free pad), Reset view, Focus, Replay toggle.
- Left: `LayerPanel` toggles: Buildings, Navigation grid (20 m grid + planner occupancy), Routes, Waypoints, No-fly
  zones, Obstacle volumes, Comm ranges (radio rings, depot masts, live links), Radio dead zones, Labels, Wind field
  (100 m grid), Shards (500 m hex shards by depot catchment), Network partitions (`showP2P`: radio components coloured,
  one-way links grey, task drop rings tinted by ledger owner). Plus a "Scope" note (kinematic sim, accelerated
  battery, not flight-ready).
- Centre: R3F canvas (`EnvironmentScene`), legend, film caption overlay, HUD (system name, sim clock, delivered,
  delivered since first fault, duplicates; via `deliveryCounts`), replay bar.
- Right column, top to bottom:
  - `TelemetryPanel`: Sim time (+ speed), Active drones (of fleet), Pending deliveries (+ unassigned), Completed,
    Avoidance events (active / total), Charging; footer: minimum separation so far, collisions (pairs inside contact
    distance), structure hits, messages per drone per minute (beacons excluded, red above the AT-11 budget 120), and
    the last `replica_converged` time after a heal.
  - `NetworkPanel` (when the Network partitions layer is on or a scripted partition is open): partition policy (or
    "<system> (no replicas)" for non-P2P systems), the scripted partition's groups and heal time with countdown,
    number of radio components, each component's colour, size and clickable members.
  - `InspectorPanel`: whatever is selected. Drone: state (avoiding / hold reason), task and task state (P, epoch, due),
    destination, battery, position, altitude + cruise layer, speed / heading, route progress, neighbours in radio
    range, radio component, reachable / known fleet and whether quorum holds, suspects, peer health, ledger record of
    its task (state, epoch, owner, renew, lease_s) and replica agreement (agree / behind / never saw / ahead), home
    pad, deliveries, distance flown; DroneMode badge. Task: state, priority, epoch, owner, route, shard, weight,
    deadline + ledger rows. Depot: pads, hand-off bays, catchment shards, drones based / charging, network node (mast
    +25 m), replica counters (grants, re-opens, replacements). Also buildings, drop points, districts, pads, no-fly
    zones (state, ceiling, source), roads, stations.
  - `TaskBoardPanel` ("Order board"): Unassigned (claimed / in flight), On time (% of delivered, delivered, late),
    Overdue open (re-ordered count or p95 lateness), per-priority counts, chips for pending faults, closed zones,
    partition, pad outages; list of up to 8 open tasks with priority, state, owner colour, time to deadline.
  - `FleetPanel` (drones with phase and battery) and `EventLog`.
- Snapshot: UI telemetry sampled at ~5 Hz (`setInterval(publish, 200)`, `src/app/hooks.ts`); the radio graph view is
  memoised and recomputed at most every 250 ms (`netView.ts`). Viewer code only reads engine state, so the event hash
  does not depend on whether the viewer is open (stated in `netGraph.ts`).

### 10.2 Replay (Decision 21, `src/app/replay.ts`, `src/ui/ReplayBar.tsx`)
- Replay is re-simulation (a run is a pure function of scenario + system + seed, AT-01): seeking back = `reset()` +
  `start()` + `advanceTo(t)`, sliced so the page stays responsive (~1 s per simulated 15 min on coastal_metro).
- Timeline with markers (fault, failure, recovery, delivery), back to start, -10 s, play/pause, +10 s, "next
  incident", Load log (verifies a saved `events.jsonl` line by line: "Verified: N events identical" or the first
  diverging event, with expected / actual), Save log (JSONL), close.
- The log has no `system` field (adding it would change every hash), so the system comes from the URL.
- Tests (`src/app/replay.test.ts`, 7): `advanceTo` equals the wall-clock driver step for step; seeking reproduces log,
  hash and poses; tampered line located; another seed rejected; markers.

### 10.3 Scripted demo (`src/app/demo.ts`, docs/05 section 5.7)
Six scenes, one page load each: `intro` (s0_healthy: bidding, comms layer, follows a drone), `hub_central`
(s1_hub_loss + central_hub_loss: hub dies at 180 s, skip to 830 s, play to 900 s), `hub_pact` (same for pact),
`partition` (at03_split_brain_strict with Network partitions layer and HUD, 100 -> 425 s), `failure`
(at06_drone_failure: follow A01, killed at 158.1 s), `outro` (s_scripted_demo: determinism + "Same protocol in ROS 2,
Gazebo and PX4 ... Not flight-ready"). Scenes use only what a person could do (seek, speed, camera, layers, selection,
captions). `window.pact` (`src/app/director.ts`) exposes the same API for recordings: `time, start, pause, resume,
speed, seek, skip, shot, caption, layer, follow, film, replay, depots, drones, counts, hud, hash, log`.

### 10.4 Render folder (one line each)
`EnvironmentScene.tsx` (ground / sea / river, top-level scene, `HOME_CAMERA`), `CityScene.tsx` (instanced buildings,
roads, props; terrain subdivision), `LogisticsScene.tsx` (depots, pads, drop-point markers by type: hospital H,
clinic C, office O, ...), `DroneLayer.tsx` (detailed quadcopter model, parcel when carrying), `RouteOverlay.tsx`
(planned / active in drone colour, completed grey-green `#7d9a86`, avoidance orange `#ea580c`), `NetworkOverlay.tsx`
(REQ-VIZ-001 links, halos, owner rings), `Overlays.tsx` (occupancy grid, no-fly, radio zones, wind, shards, labels),
`Instances.tsx` / `ChunkedInstances.tsx` (instanced meshes, chunked to bound draw calls), `materials.ts` (procedural
window facades in world space), `terrain.ts` (vertex-shader draping on the height field), `textures.ts` (seeded canvas
noise textures).

---

## 11. Video pipeline (`video/`, brief)

- `video/README.md`: rendered media not committed. `script/narration.json` (one entry per segment; every number from
  `results/`), `tools/tts.py` (ElevenLabs, keys from `~/.secrets/elevenlabs.key`, hash-cached segments in
  `audio/vo/*.mp3` + `.hash`), `tools/stt_check.py` (speech-to-text diff against the script), `tools/rec/rec.mjs`
  (offline recorder: drives `?offline` + `window.pactRender.step(dt)` and pipes frames to ffmpeg; needs `npm run dev`),
  `cards/cards.html` + `tools/render_cards.ps1` (title, problem, evidence, end cards), `gazebo/` (AeroPACT film-mode
  recordings: `gz_demo_pact.mp4`, `gz_px4.mp4`, their `.events.jsonl` / `.metrics.json`, `run_main.sh`, `run_px4.sh`),
  `tools/edit.py` (assembles: full ~3 min, `--short` ~1 min).
- Render order: `npm run dev` -> `node tools/rec/rec.mjs <scene> threejs/scene_<scene>.mp4` per scene (hub scenes again
  with `PACT_QUERY=&nocaption` as `threejs/split_<scene>.mp4`) -> Gazebo film jobs -> `python tools/tts.py` ->
  `tools/render_cards.ps1` -> `python tools/edit.py`.
- Outputs in `video/out/`: `pact_video.mp4` (+ .srt, timeline json), `pact_video_60s.mp4`, `pact_video_60s_share.mp4`,
  `PACT_pitch.mp4`. README links a ~3 min demo on Google Drive.
- Caveat: the 60 s video's partition caption is a post-edit overlay because the footage predates the demo.ts caption
  fix (Decision 24); re-record before a re-cut. The README names the voice "Daniel"; project default is now "Chris".

---

## 12. Tough judge questions with precise answers

**Q1. Why is your on-time CI so wide (72.5 % [62.0, 82.0])?**
Because the denominator is small: only tasks whose deadline falls inside the 900 s window count, about 4.9 per run on
s0/s1 (of 42.4 released), since P3 jobs (60 % of the mix) get 1200-2400 s deadlines. Each run's rate moves in ~20-point
steps. Delivered parcels (19.0 [18.1, 20.0]) is far tighter. The metric and gates were fixed in Decision 13 before the
runs; at 5 seeds the same cell read 86.3 % (Decision 23 calls that a favourable draw).

**Q2. Isn't 30 seeds arbitrary? Why percentile bootstrap?**
docs/05 section 5.5 pre-specified >= 30 seeds per cell and a 95 % bootstrap CI. Percentile bootstrap with 2000
resamples and a fixed seed (`bootstrapMean`, seed 1) makes every summary byte-reproducible and makes no normality
assumption for bounded / discrete per-run rates. Paired differences (radiomap) bootstrap per-seed deltas (seed 7).

**Q3. Are the comparisons paired?**
Yes. Run i of every system uses `scenario.seed + i` with identical world, workload and fault script
(bench, sweep, radiomap, faults_lock, leader). The radiomap report shows paired Δ CIs. Exception: the scale run uses
seeds 1..10 for every system (still paired across systems, just not scenario.seed-based).

**Q4. How do you know two runs are really identical?**
Each run's structured event log is hashed (`eventHash` in results.csv / bench.json). Fixed 20 Hz step, seeded RNG
(the network has its own stream `seed ^ NET_RNG_SALT`), ordered iteration. The README check reruns seed 42 of
s1_hub_loss and compares hashes. pact_nofence vs pact had identical hashes on 180/180 sweep, 60/60 bench, 20/20 scale
runs; pact vs pact_fixed_lease on 119/120 bench runs.

**Q5. Your central baseline drops only 40.0 % against a "> 40 %" gate. Isn't that marginal?**
Yes, and we say so. AT-05 failed at 5 seeds (34 %) and at 1800 s passed with a 69 % drop (Decision 13). The effect
that matters is not marginal: deliveries after the hub kill are 3.6 vs PACT's 15.9 per run, total 7.0 vs 19.0. The
on-time metric dilutes it because most due tasks were created (and often delivered) before t = 180 s.

**Q6. central_full is better than PACT in healthy conditions. What does decentralisation cost?**
On s0: 74.5 vs 72.5 % on time, 19.3 vs 19.0 delivered, all CIs overlapping (H3's on-time part holds, -2.7 %
relative). The cost shows up as radio traffic: 77.3 msgs/drone/min, ~1.6-1.8 KB/s per drone at 6 drones, plus 142.6
backhaul copies per depot per minute. Total distance (H3's other half) is not measured in the reports.

**Q7. Baselines show 0 messages. Isn't that comparing apples to oranges?**
Yes for messages: central_*, greedy_nearest and cbba_plain act on the global shared TaskBoard and the hub's global
dispatch channel, which cost nothing in the simulator (only heartbeats, excluded, and cbba CLAIM broadcasts at 0.3/min
go over the radio). That is generous to the baselines. For a fair message comparison use leader_elect, which carries
its Raft RPCs over the radio hop by hop: 186.4 vs PACT 77.3 on s1, even with routing overhead uncounted.

**Q8. cbba_plain has a higher on-time rate than PACT in partitions. Why isn't it better?**
It reaches 84.1 % (at03) and 98.5 % (canyon) by double-dispatching: 3.67 and 17.80 duplicate deliveries per run, and on
the canyon it delivers fewer distinct parcels (23.9 vs 29.3-37.0). It also double-delivers with no partition (0.87 per
run on s0/s1, 10.4 at 48 drones). Every duplicate is a wasted sortie and a confused customer; I1 is a hard invariant for
PACT. The Pareto analysis marks both cbba_plain and the best pact cell as non-dominated: it is a real trade-off axis.

**Q9. cbba_plain isn't a fair ablation: it lacks your whole P2P stack. What does the fence alone buy?**
Correct, a reviewer raised this; Decision 25 added `pact_nofence` (only the depot epoch fence removed, same stack). In
every shipped scenario it produced identical logs to pact: zero duplicates, the fence never fired. Decision 27 then
injected faults beyond the lease assumptions: under a stalled drone (lease clock at 10 % while isolated for 90 / 120 s)
pact_nofence made 0.20 duplicates per run (11 of 60 runs), pact 0 with 4.2-4.6 depot refusals per run. So the fence is
defence in depth that matters exactly when the clock-rate assumption breaks.

**Q10. Then is the fence worth its cost?**
In the stall variants it costs 1.5-3.1 on-time points (63.6 vs 65.1, 57.2 vs 60.3; CIs overlap) because a refused drone
flies away empty. In shipped scenarios it costs nothing measurable (identical logs). It is one epoch comparison at the
depot.

**Q11. How did you measure failure detection, and why is the baseline 60 s?**
`runRecovery`: kill the first carrier that picks up after 120 s, 10 s after its pickup. PACT detection = kill -> the
origin depot's `peer_failed` (quorum of 2 observers that expected to hear it, Decision 18): median 3.7 s. Baselines have
no detector; we model "declared lost" with a fixed `SIM.tFailed = 60` s stand-in, which we chose. So compare the
recovery part (declaration -> replacement claimed): pact 5.6, central 6.1, greedy 10.0, cbba 11.5 s. Kill -> claimed:
pact median 9.7 s (mean 13.3 [9.6, 17.3]), baselines 66.1-71.6 s.

**Q12. What about false failovers?**
`falseReopens` counts lease expiries whose owner was not killed / removed (ground truth from the log, never seen by the
protocol). In shadow scenarios no drone dies, so every expiry is false: fixed leases 14.33 per run on dm_canyon_shadow,
planned silence 6.33 (Δ -8.00 [-9.73, -6.33]). The failure detector itself made 0 false `peer_failed` declarations on
the healthy maps after Decision 18 (s0_healthy 69 -> 0, dm_healthy 172 -> 0).

**Q13. Does planned silence improve on-time rate?**
Not significantly: +1.1 [-4.1, +5.6] on canyon shadow, +0.0 [-6.3, +6.0] on canyon partition, +1.7 [-0.4, +4.0] on
dm_healthy. It does increase delivered parcels (+1.9, +2.9, +0.8 with CIs above 0) and halves false re-opens. It costs
~9 % radio bytes. It also weakens recovery for a pre-pickup owner that really dies in a forecast shadow (re-open after
up to 90 x 1.02 + 2 s instead of 22.4 s).

**Q14. Why not just elect a new leader when the hub dies?**
We built that competitor (`leader_elect`, Raft with PreVote, CheckQuorum, stickiness; ideal routing and a shared atomic
board in its favour). On a healthy radio it recovers nearly everything: s1 71.4 % on time, 19.0 delivered (pact 72.5 /
19.0), first leader in 4.35 s median. It loses on (1) minority / even splits: 0 claims on the 2-drone at03 side and 0
fleet-wide on the 4 | 4 canyon split for 300 s, where pact STRICT / OPTIMISTIC made ~8 per side; (2) throughput in
splits: 25.4 vs 31.4 and 27.7 vs 37.0 parcels; (3) radio: 1.3-2.4x messages; (4) stability: 53 elections per run on
the canyon map. It wins on on-time rate in the hubless splits (86.0 vs 80.9; 88.7 vs 82-91) by serving the few due
tasks first.

**Q15. Which partition policy should an operator pick?**
Data: at03 (majority / minority split) OPTIMISTIC_BOUNDED is the Pareto PACT cell (80.9 %, 31.4 parcels); on the 4 | 4
canyon split STRICT is best (90.7 %, 34.3) and QUORUM worst (82.1 %, 29.3, because neither side has a majority). QUORUM
is the strictest about split brain but stalls when no majority component exists. STRICT needs shard leases held on
your side. All three had 0 duplicates and 0 zombies in every PACT sweep run (180 per sweep file in sweep / sweep_nofence /
sweep_leader; the latter two share seeds and give identical pact rows, so they are re-runs, not independent samples).

**Q16. Does it scale?**
Correctness and messages yes, bytes not yet. 6 -> 48 drones (load per drone constant, 2 drones per pad): 0 duplicates
at every size, msgs/drone/min 74.4 -> 85.1, on-time 63.2 -> 84.6 %, tick p95 4.07 ms at 48. Radio payload per drone
1152 -> 6576 B/s because gossip carries the job board; delta gossip (target <= 2.5 KB/s at 48) is the next item. Only
10 seeds per size here, and the AT-11 1-hour N = 30 check is a separate acceptance test.

**Q17. Why a 900 s window when scenarios are 600-3600 s long?**
`runOne` steps exactly `windowS` regardless of `duration_s`, so all systems are scored on the same window. 900 s
matches the scenario suite. Consequence: at03 (duration_s 600) is run to 900 s in the sweep; P3 deadlines mostly fall
outside the window (see Q1). AT-05 was also checked at 1800 s (Decision 13).

**Q18. Did you tune the gates or the scenarios after seeing the results?**
The docs record the opposite: Decision 13 says "the gate and metric were fixed before these runs and not tuned"; when
QUORUM produced 0 deliveries (Decision 19) the failing gates were left failing until a modelling gap (depot backhaul,
Decision 20) was fixed, with before / after numbers logged. Decision 23 replaced a favourable 5-seed headline (86.3 %)
with the less flattering 30-seed one (72.5 %).

**Q19. Your scenarios say 12 drones but tables show ~19 deliveries. How many drones actually fly?**
6 on s0 / s1 (one drone per charging pad, 3 depots x 2 pads; the engine logs `fleet_capped`), 3 on s6 (1 pad per
depot), 6 on s7, 6 on at03, 8 on at06 and the canyon. The scale run sets pads to keep 2 drones per pad, so its fleet
sizes are real.

**Q20. What exactly is a "duplicate delivery" and could your metric miss one?**
A second `delivered` event for a task id already delivered within the window (`metrics.ts`). For `pact_nofence`
Decision 25 had to make the drone keep and deliver a physically handed parcel even if its replica names another owner
(`P2PNode.physical`), precisely so that a merge after the grant cannot hide a duplicate. Replacement parcels get a new
task id (`...:r1`), so a legitimate re-order is not a duplicate.

**Q21. How is "zombie pickup" detected?**
`zombie_stop` for (drone, task) marks it lost; a later `claimed` by that drone clears it; a `picked_up` while marked is
a zombie pickup (I3). 0 in every fenced and unfenced run published.

**Q22. Are there any safety violations in your results?**
Loss of separation is 0 in all 720 bench runs and all radiomap runs, but 2 canyon sweep runs (pact STRICT, seeds 31002
and 31003) logged 1 loss of separation each; they appear in the CSVs, not in the sweep md tables, and the README states
it. Battery depletions: greedy_nearest 1 run (s6) and cbba_plain 1 run (s7) in the bench; PACT 0.

**Q23. What runs in CI, and what doesn't?**
`sim3d.yml`: `npm ci`, `npm run typecheck`, `npm test` on Node 20 (444 tests now). The scenario acceptance suite
(~17 min), bench, sweep, scale, radiomap, faults_lock and leader runs are local only; their outputs are committed in
`results/` with run logs (`bench_run.log` 766 s, `scale_run.log` 581 s, `radiomap_run.log` 249 s).

**Q24. Which hypotheses failed or were not tested?**
H1 holds (central_hub_loss retains exactly 60.0 %). H2 holds for cbba_plain; greedy_nearest was not run under partitions.
H3 on-time holds, total distance not measured. H4: fence ablation shows no effect in shipped scenarios and an effect
only under stall faults; lease and depot-arbitration ablations on the same stack were not run. The ablation bar chart
(docs/05 plot 6) and throughput-over-time plot (plot 1) do not exist.

**Q25. How would I reproduce the headline numbers on my laptop?**
`cd sim3d && npm install`, then
`npm run bench -- --seeds=30 --recovery=30 --systems=pact,pact_fixed_lease,central_full,central_hub_loss,greedy_nearest,cbba_plain --out=../tmp_bench`
(~13 min) and diff `summary.md` against `results/summary.md` (only tick p95 may differ). Partition numbers with the
current code: `npm run sweep -- --systems=pact,pact_nofence --scenarios=dm_canyon_partition --out=../tmp_sweep`
compared with `results/sweep_nofence/dm_canyon_partition/sweep.md`. Radio map: `npm run radiomap -- --out=../tmp_rm`.

---

## 13. Quick reference: where each README headline number comes from

| README claim | Source file | Cell |
|---|---|---|
| Hub killed: PACT 72.5 % (no drop), central 74.5 -> 44.7 % | `results/summary.md` | s0 / s1 on-time |
| Deliveries after hub loss 19.0 vs 19.3 -> 7.0 | `results/summary.md` | s1 Delivered |
| 0 duplicates in 180 PACT split runs; plain auction 3.7-17.8 per run | `results/sweep/sweep.md` | 2 scenarios x 3 policies x 30 seeds; cbba_plain 3.67 / 17.80 |
| Failed carrier declared 3.7 s, claimed 9.7 s; baselines 60 s / 66.1-71.6 s | `results/summary.md` recovery table, `results/recovery.json` | medians |
| Radio shadows: 6.3 vs 14.3 false failovers | `results/radiomap/summary.md` | dm_canyon_shadow |
| TLA+: 0 violations in 201,334,513 states | `docs/formal/RESULTS.md` | (outside this scope) |
| Fleet 6 -> 48: 0 duplicates, 74 -> 85 msgs, 1.2 -> 6.6 KB/s; plain auction 0.3 -> 10.4 | `results/scale/summary.md` | |
| 86 cbba_plain duplicates in 120 runs | `results/summary.md` invariants line | 26 + 26 + 7 + 27 |
