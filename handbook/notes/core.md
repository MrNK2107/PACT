# sim3d core protocol: notes for teammates

Scope: `sim3d/src/{sim,p2p,net,world,map,scenario,integration}` plus `sim3d/README.md` and `docs/P2P_DESIGN.md`.
Out of scope (another agent covers them): `src/eval`, baselines' metrics, `src/ui`, `src/render`, `src/app`.
All paths are relative to `sim3d/` unless they start with `docs/`. Line numbers are as of branch `deck-final-kpit-sparkle`
(commit 870cb0a) and may drift a little.

Where I could not confirm something from the code, I say so. Where the docs and the code disagree, the code wins and I say so.

---

## 0. One-paragraph mental model

A fixed-step (20 Hz) kinematic simulator (`SimulationEngine`) moves drones and owns the "environment": the radio network
(`src/net/Network.ts`), the world, weather, pads and the fault script. Each drone has a pluggable decision controller
(`LocalAgentController`) that sees only its body, radio messages, on-board sensing and a `TaskBoardView`.
Under the P2P systems (`pact`, `pact_fixed_lease`, `pact_nofence`), every drone and every depot is a network node with
its own CRDT replica of the order board (`src/p2p/replica.ts`), synced by delta gossip plus digest anti-entropy
(`src/p2p/gossip.ts`). The controller's `TaskBoardView` is `ReplicaBoard`, backed by the drone's own `P2PNode`.
Ownership is epoch-fenced: a claim bumps the epoch and starts a lease. The owner renews it, and the origin depot
acknowledges renewals. An owner that cannot get acks stops ("zombie-stop") strictly before the depot can re-open the
task, because the observer's bound is longer (`lease*(1+0.02)+2 s`). Only the origin depot writes `PICKED_UP`, which
fences the hand-off. Partition policies (STRICT / QUORUM / OPTIMISTIC_BOUNDED) decide whether a node may make *new*
claims. Failure detection is evidence-based: phi-accrual suspicion, plus a DECLARED_FAILED that needs DISTRESS, or a
quorum of 2 observers that *expected* to hear the drone, or silence past the drone's endurance bound. Safety (separation)
uses on-board sensing and works with the radio off (I4). The global `TaskBoard` becomes a read-only ledger (the CRDT
merge of all writes) used only by the UI, stats and convergence checks.

---

## 1. Module map

### 1.1 `src/sim/` (engine, controller, auction, board, energy, baselines)
| File | What it does |
|---|---|
| `SimulationEngine.ts` (1386 lines) | Owns sim clock, fixed-step `tick()`, network, clocks, P2P nodes, ledger, fault hooks, physics integration, battery drain, safety metrics, event log + FNV hash. Does **not** decide what drones do. |
| `config.ts` | `SIM` constants (dt, kinematics, sensing, avoidance, bid weights, claim window); `claimWaitFor()`; `applyScenario()` copies scenario knobs into `SIM`. |
| `types.ts` | `DronePhase`, controller `Message` (HEARTBEAT, CLAIM), `TaskBoardView` interface, `Percept`, `Command`, `AgentController`, `BrainView`, `PickupVerdict`. |
| `systems.ts` | `SystemId` union (8 systems) + predicates `isP2P`, `usesRadioMap`, `isFenced`, `depotFence`, `allocationOf`, `dependsOnHub`. |
| `Task.ts` | `Task` record (PRD 9.1 names), `TaskState`, `STATE_RANK`, `makeTaskId`, `TASK_ID_RE`, `urgentReplacementTerms`. |
| `TaskBoard.ts` | Global board: atomic claims, leases, commit, depot arbitration, abort+replacement. Under P2P systems it is only a **ledger** (`applyLedger`). Unfenced mode for `cbba_plain` (co-claims). |
| `LocalAgentController.ts` | The drone brain: an FSM (idle, claiming, to_pickup, loading, to_delivery, unloading, returning, charging), zombie-stop check, heartbeat, site etiquette, watchdog, pad acquisition. |
| `AgentCoordinator.ts` | Neighbour table from heartbeats, CLAIM bookkeeping, `chooseTask` (auction), `chooseNearest` (greedy), `outbid`, `siteOccupied`, `beats`, and **`scoreTask`** (the bid function shared by every system). |
| `Battery.ts` | `EnergyModel` (power with speed / payload / wind terms), `drainPct`, `estimatePct` (pessimistic +15 %), `enduranceBoundS`. |
| `PathPlanner.ts` | 2.5D A* planner on lazily rasterised 2.5 m occupancy grids per altitude layer; `computeAvoidance` (the reactive safety layer). |
| `ObstacleManager.ts` | Static obstacles (spatial hash, 20 m cells), dynamic obstacles (parametric motion), no-fly zones (open/close/expire), ceilings (`capVersion`, `ceilingAt`). |
| `PadBook.ts` | Pad reservations (one holder per pad), outages, `nearestFree`. Stand-in for replicated pad state. |
| `Radio.ts` | `RadioModel`: dead zones as range factor + extra loss; `link(a,b)` = worse endpoint, losses combine; blackout windows. |
| `Faults.ts` | `FaultInjector`: fires scripted faults once, in time order, via engine hooks; logs `fault_<type>` / `fault_<type>_failed`. |
| `WorkloadGenerator.ts` | Poisson arrivals, clustered demand, priority mix, deadlines, log-normal weights, scripted tasks, urgent bursts. |
| `DroneAgent.ts` | Body (pos, vel, heading, battery) + controller; `airborne` = phase in {to_pickup, to_delivery, returning}; colours. |
| `CentralHub.ts` | Baseline hub: `assignGreedy` (global greedy over `scoreTask`), plans every `auction_period_s`, `kill()`. |
| `LeaderElection.ts`, `LeaderElectService.ts` | Evaluation-only `leader_elect` competitor (Decision 26): Raft-style election (PreVote + CheckQuorum), `RAFT_DEFAULTS = {electionMinS 1.5, electionMaxS 3.0, heartbeatS 0.5, checkQuorumS 3.0, assignTtlS 4.0}`, RPCs routed hop by hop. |
| tests | `sim.test`, `systems.test`, `taskboard.test`, `cbba.test`, `pads.test`, `radio.test`, `weather.test`, `workload.test`, `leaderElection.test`. |

### 1.2 `src/p2p/` (agent side of the replicated protocol; must not import engine, net internals or safety)
| File | What it does |
|---|---|
| `contracts.ts` | All shared P2P types: `MessageType`, `Envelope`, `NetworkPort`, `Clock`, `TaskRecord`, `TaskKey`, `DroneStatusRecord`, `ShardLeaseRecord`, deltas, digests, payloads, `PartitionPolicy`, `FleetView`, `RadioMapParams`, **`P2P_DEFAULTS`**. Changing it needs a `docs/DECISIONS.md` entry. |
| `node.ts` | `P2PConfig`, `defaultP2PConfig()` (integration defaults), `LinkExpectation`, `expectsToHear()`, `NodeEvent`, `WriteHook`, `byId`. |
| `replica.ts` | `Replica` (task map, status LWW, shard LWW, tombstones, seenAt, dirty sets), merge order (`compareTaskKey`, `compareTaskRecord`, `mergeTask`, `keyRank`), shape checks (`isTaskRecord` etc.), `recordFromTask`, `taskFromRecord`, digest/answer logic. |
| `gossip.ts` | `GossipEngine`: delta push, adaptive period, urgent push, digest anti-entropy with `ask` peers, settle window, piggyback hook. |
| `ownership.ts` | Pure ownership rules: record transitions, lease timing, `depotPickup` (+ `depotPickupUnfenced` ablation), `OwnerLeaseTracker`, partition policies, shard leases, `resolveAfterMerge`. |
| `failure.ts` | `PhiAccrual`, `FailureDetector` (SUSPECT/UNREACHABLE/DECLARED_FAILED, probes, quorum reports, endurance bound). |
| `radiomap.ts` | Decision 22: learned radio-shadow map (G-counter CRDT per cell x origin), `predictedDarkS`, `plannedLeaseS`, `radioPiggyback`. |
| `P2PNode.ts` | Drone node: replica + gossip + lease tracker + shard holder + failure detector + policy + `FleetView`; claim/pickup/complete/release API, status publication, health, shard leases. |
| `DepotNode.ts` | Depot node: intake, pickup arbitration (+ grant memory + fence), lease re-open, acks in status, shard-lease authority, failure declaration, abort + replacement. |
| `ReplicaBoard.ts` | `TaskBoardView` over a `P2PNode` (what the controller uses under P2P systems). |
| `testing/fakeNet.ts` | In-memory seeded test network for P2P unit tests (not used by the simulator). |
| tests | `replica.test`, `gossip.test`, `ownership.test` (property tests incl. I2/I3), `failure.test`, `nodes.test`, `integration.test`, `radiomap.test`. |

### 1.3 `src/net/` (environment side: no task/agent/safety knowledge)
| File | What it does |
|---|---|
| `Network.ts` | `Network`: envelopes, range + dead-zone factors, partitions, `link_loss`, loss/latency draws on its own RNG, depot backhaul, per-node stats (msgs, bytes, by type). |
| `Clock.ts` | `LocalClock`: per-node drifting clock `base + (tSim - tBase)*(1 + ppm*1e-6)`, rebased on `setDrift`. |
| tests | `network.test`, `clock.test`. |

### 1.4 `src/world/` (seeded, pure-data world generator; no Three.js)
| File | What it does |
|---|---|
| `buildWorld.ts` | `createWorld(config)`: pipeline layout -> terrain -> landmarks -> clusters -> depot siting -> block fillers -> no-fly -> radio zones -> wind + shards -> public pads -> drop points -> streetscape -> turbines/power lines -> moving obstacles -> obstacles + index. `DEFAULT_WORLD_CONFIG`, `inNoFly`. |
| `CityLayout.ts` | Macro layout: water, airport, road hierarchy, districts (super-blocks), jittered local street grids. `generateLayout(seed,size,features,mask)`. |
| `BlockFillers.ts` | ~45 block fillers (buildings, lots, props, drop-site candidates, local no-fly), `fillDepot`, `depotGeometry`, `airportNoFly`. |
| `BuildContext.ts` | Building specs, roof/ground site registries, `GROUND_Y = 0.32`, `FLOOR_H = 3.2`. |
| `Depots.ts` | Depot siting: k-centre weighted by centrality + 2 Lloyd iterations towards demand; layouts distributed / single_hub / hub_and_spoke / micro; keeps clear of landmark airspace (Decision 15); `assembleDepots`. |
| `DropPoints.ts` | Demand clusters per district (`hospital, clinic, office, retail, residential, industrial, campus, event, park`), `BASE_DEMAND`, `PRIORITY_AFFINITY`, `generateDropPoints`. |
| `NoFly.ts` | Circle/box/polygon geometry, signed distance, `pointInShape`, `isCap` (ceiling zones), `zoneFromSpec`. |
| `Radio.ts` | `radioEffectAt`, `radioSpecsFrom`, `radioZoneFromSpec`, `generateRadioZones` (urban canyons + crane clutter). |
| `Shards.ts` | 500 m pointy-top hex grid, ids `H-q-r` (axial +64 offset), `shardOf`, `createShardGrid` (each shard -> nearest depot). |
| `Terrain.ts` | Height field (`TERRAIN_PRESETS`, `heightAt`, `footprintGround`), own noise stream (seed+6). |
| `LandMask.ts` | Islands / lake masks, `labelLandmasses`. |
| `Wind.ts` | Wind field (mean + gusts on a 100 m grid), `retargetWind`, `blendWindParams`, `boostWind` (storm cells), `windAt`. Affects energy only (assumption T11). |
| `PublicPads.ts` | Public pads by deterministic maximin over ground sites (no RNG). |
| `Landmarks.ts`, `Streetscape.ts`, `palettes.ts`, `noise.ts`, `Obstacles.ts`, `features.ts` | Landmarks + old town; street furniture/vehicles; per-district palettes; value noise; collision volumes; generator feature flags (`featuresForSize`). |
| `rng.ts` | `Rng` = mulberry32. All world/sim randomness goes through it. |
| `worldHash.ts` | FNV-1a fingerprint of selected world fields (golden pins, TC-M0). |
| `types.ts` | World data model (Vec3, DepotData, PadData, DropPointData, RadioZone, NoFlyZone, WindField, WorldData...). |
| tests | `world.test`, `maps.test`, `golden.test` (pinned hashes), `terrain.test`, `islands.test`, `depotAirspace.test`. |

### 1.5 `src/map/`
| File | What it does |
|---|---|
| `types.ts` | `MapDef` (id, tier, size_m, geography, logistics, mechanics {wind, radio, weather}, no_fly, scenarios), `TIERS`, `WATER_MODES`, `DEPOT_LAYOUTS`. |
| `load.ts` | Parses + validates `maps/<id>.yaml`. |
| `registry.ts` | Bundles every `maps/*.yaml` via Vite `import.meta.glob`; `MAPS`, `DEFAULT_MAP = 'coastal_metro'`, `VISIBLE_MAP_IDS` (hidden fixtures excluded), `findMap`, `getMap`. |
| `features.ts` | `featuresFromMap(map, size)`: map flags over size-derived legacy defaults. |

### 1.6 `src/scenario/`
| File | What it does |
|---|---|
| `types.ts` | `Scenario` schema (PRD 9.1), `FaultDef` union (all 17 fault types), `ScriptedTaskSpec`, file specs. |
| `defaults.ts` | `SCENARIO_DEFAULTS` (PRD section 15 values; listed in section 11 below). |
| `load.ts` | `loadScenario`: defaults <- map defaults <- file; validation with ranges; map weather schedule prepended to faults; faults sorted by `t`; `worldConfigFrom`, `scenarioWith`, `groundToWorld` (file `{x,y}` -> world `{x,z}`). |
| `registry.ts` | Bundles `scenarios/**/*.yaml` (except `scenarios/tasks/`), `SCENARIOS`, `DEFAULT_SCENARIO = 's0_healthy'`, `scenariosForMap`, `tierOf`, `resolveSelection` (URL params). |
| `suite.scenarios.ts` | Tier gates + invariants over every scenario (900 s window), determinism check (120 s). Run by `npm run scenarios`. |
| `acceptance.scenarios.ts` | Machine checks AT-03, 04, 06, 09, 10, 11. |
| `scenario.test.ts` | Loader unit tests. |

### 1.7 `src/integration/ExternalBridge.ts`
Interface only (`ExternalBridge {period, onState(BridgeState)}`, `NullBridge`). A real bridge would stream
`engine.exportState()` frames and swap controllers with `engine.replaceController(id, controller)`. Nothing connects
to a network or robot. The engine calls attached bridges at the end of `tick()` every `period` sim seconds.

---

## 2. Simulation engine (`src/sim/SimulationEngine.ts`)

### 2.1 Time, clocks, RNG
- **Fixed step**: `SIM.dt = 0.05` s, so **20 Hz** (`config.ts`). `update(realDt)` accumulates `min(realDt, 0.1) * speed`
  and runs at most `SIM.maxStepsPerFrame = 12` ticks per frame. If it hits the cap, the accumulator is dropped (`acc = 0`).
  Headless runs call `update(0.05)` once per tick (suite/acceptance) or `advanceTo(t, maxTicks)` (replay).
- **Sim time** `engine.time` advances by `+= dt` at the end of each tick.
- **Local clocks**: one `LocalClock` per drone and depot (`clocks` map), reading `engine.time`. Only the P2P nodes
  (and envelope `t_send`) use them. The controller itself uses `Percept.time` = **sim time**. Clock drift therefore
  affects only the protocol layer (leases, gossip, failure detection), which is the part AT-09 tests.
- **RNG streams** (all `Rng` = mulberry32, `world/rng.ts`):
  - world: `seed+1` BuildContext, `seed+2` main generator rng, `seed+3..+5` noise fields, `seed+6` terrain noise,
    `seed+9101` wind farm (`buildWorld.ts`); radio zones, public pads and land masks use no shared RNG;
  - workload: `new Rng(world.seed + 11)` (`SimulationEngine.ts:253/263`);
  - network: `new Rng(seed ^ 0x6e657477)` ("netw", `NET_RNG_SALT`, `Network.ts`), so packet draws never perturb workload/world.
- **Determinism rules** (AGENTS.md rule 2): no wall clock, no global random, sorted / insertion-order iteration.
  The P2P code iterates maps only through sorted id lists (`byId`, cached `SortedIds` in Replica). Gossip phase offsets
  come from `idFraction(id)` (FNV-1a of the id), not randomness.

### 2.2 Tick order (`tick()`, lines ~908-1002)
1. `obstacles.step(time)` (moving obstacles), `radio.step(time)` (end of blackout windows).
2. `net.advance(time)`: flush leftover sends, close elapsed partition / link_loss / backhaul_cut windows. A partition
   end logs `partition_end` and (P2P) starts `convergeWatch`. A backhaul restore logs `backhaul_restored` and also starts it.
3. `pads.step`, `stepWeather` (ramps every 10 s `WIND_STEP_S`, storm drift every 30 s `STORM_STEP_S`), `obstacles.expireZones`.
4. `faults.step(time)`: fire due faults.
5. `workload.step(time)` -> `addTask` (board + ledger; under P2P the origin depot's `intake()`).
6. Non-P2P only: `board.step` (commit after `t_commit_s`, lease expiry -> `lease_expired`), and baseline re-orders
   (`reorders`, after `SIM.tFailed = 60` s).
7. Central hub `planCentral()` if due; `leader_elect` heartbeat while hub alive.
8. `net.deliver()`: move due copies into inboxes.
9. **Depots** in `world.depots` order: take inbox; HEARTBEAT -> `node.onBeacon(src,pos)`, others -> `node.onEnvelope`; `node.step()`.
10. **Drones** in `agents` order (spawn order A01, A02, ...): take HEARTBEAT/CLAIM envelopes (controller messages),
    feed beacons to the node, feed the remaining P2P envelopes to `node.onEnvelope`; `node.preStep(body)` (lease
    confirmations + zombie-stop expiry); `controller.update(percept)`; each outbox message -> `net.send` broadcast
    (`dst '*'`, `t_send` = drone's local time); `node.step()` (commit, renew, pickup resends, shard leases, health,
    status, gossip); agent events -> log; `integrate()` (kinematics + battery); trails.
11. `net.flush()`: resolve this tick's sends (receivers, partition, loss, latency).
12. `checkConvergence()` (AT-10 measurement), `updateSafety()` (conflicts, min separation, collisions, structure/terrain hits).
13. Board events -> structured events `board_<type>`; `time += dt`; bridges.

### 2.3 Event log and hash
- `note(kind, text, agent, type, data)` pushes a UI line (last 80 kept) **and** a `StructuredEvent {t, agent, type, data}`.
  P2P node events come through `onNodeEvent` (with or without UI text).
- `exportEventsJsonl()`: one JSON per line `{t (rounded to ms), agent, type, data}` (NFR-4).
- `eventHash()`: **FNV-1a 32-bit** over the JSONL (offset 2166136261, prime 16777619), 8 hex chars. AT-01: two runs with
  the same scenario + seed give the same hash. The suite checks it over 120 s (`DETERMINISM_S`).
- Key event names the metrics depend on: `task_created`, `claimed`, `picked_up`, `delivered`, `zombie_stop`,
  `lease_expired`, `task_taken`, `duplicate_resolved`, `task_reordered`, `peer_failed`, `replica_converged`,
  `fault_*`, `partition_end`, `loss_of_separation`, `structure_hit`, `battery_depleted`, `fleet_capped`, `planned_silence`.

### 2.4 Fleet spawn and roster
- `spawnDrone`: ids `A01, A02, ...`; one drone per free pad (`freePad` rotates over depots starting at
  `agents.length % depots.length`, public pads last). Asking for more drones than pads logs `fleet_capped`
  (Decision 5, e.g. `s0_healthy` asks 12 and runs 6). Cruise layer `SIM.layers[idx % 4]` = 28/37/46/55 m.
- **Roster** (`roster`): every launched drone id; the QUORUM denominator. A fault `kill_drone` leaves it unchanged
  (nobody is told). A UI removal (`reason === 'removed'`) takes the drone out (a reconfiguration).
- `removeDrone` under P2P: the drone just stops (net unregister, node deleted). The depot later re-opens a pre-pickup
  lease, or aborts + re-orders a carried parcel once the drone is **declared failed**. Baselines: a carried parcel is
  re-ordered after `SIM.tFailed = 60` s; a pre-pickup task is released at once.

### 2.5 Physics and battery integration (`integrate`)
- Velocity command limited by `SIM.maxAccel = 7` m/s^2 per step; position Euler-integrated; floor clamp (0.05 m on flat
  maps, `ground - 3 m` soft floor on hills); bounds clamp; heading eases towards the velocity.
- Battery <= 0: `depleted` ("limp mode", velocity x0.25), logged once as `battery_depleted`.
- Charging: `+SIM.chargeRate = 3` %/s. Flying: `drainPct(...)` (section 8). Ground phases (idle, claiming, loading,
  unloading): `0.03 * dt * drainFactor` %/s.

### 2.6 Ledger (P2P systems)
- Every successful node write calls `onWrite` -> `ledgerMerge(rec)`: keep the max under `compareTaskRecord`, mirror to
  `board.applyLedger` (fills sim-time stamps; emits no board events). So `engine.board` is >= every replica. UI,
  stats and convergence read it; **agents never read it under P2P**.
- `checkConvergence()` after a heal: logs `replica_converged {elapsed_s, replicas, tasks}` at the first tick where
  every live replica holds the ledger key of every task. It accepts the previous key for ledger changes younger than
  `CONVERGE_SETTLE_S = 3` s, and a missing terminal task once its tombstone is past `tombstoneTtlS = 120` s.
  It logs `replica_not_converged` once after `6 x convergeS = 60` s.

---

## 3. Drone agent state machine (`src/sim/LocalAgentController.ts`)

Phases (`DronePhase`): `idle | claiming | to_pickup | loading | to_delivery | unloading | returning | charging`.

Every tick, before the phase logic (`update`, line ~84):
- ingest radio messages; neighbours = heard drones (dead-reckoned) + sensed-but-unheard drones (same priority as mine);
- **avoidance priority** (line ~99): `0` if I held at a site within the last 4 s; else
  `(carrying ? 2 : 1) + (battery < 25 ? 3 : 0) + (task.priority === 1 ? 2 : 0)`;
- **zombie-stop (I3)** (line ~107): if I hold a task, am not carrying, and `tasks.holds(task, me)` is false -> event
  `zombie_stop`, drop the task, `backoffUntil = now + 2`, then return home (if to_pickup/loading) or go idle;
- **urgent re-auction**: when `tasks.urgentCounter` changes and I am idle, choose immediately (REQ-AUC-003).

Transitions:
| From | Condition | To |
|---|---|---|
| idle | at home pad and battery < 60 % | charging |
| idle | not home and battery < `SIM.returnThreshold = 45` % | returning (`planReturn`) |
| idle | every 0.3 s (after back-off): auction -> best feasible task; send CLAIM | claiming |
| idle | central: hub assignment -> `tasks.claim`; greedy: nearest feasible -> `tasks.claim` | to_pickup (`acceptClaim`) |
| idle | nothing feasible, at home, battery < 90 and open tasks exist | charging |
| idle | not home for > 1.5 s | returning |
| claiming | a better CLAIM heard (`outbid`) | idle, retry after `0.25 + (hash(id)%5)*0.06` s |
| claiming | claim window `SIM.claimWait` elapsed: `tasks.claim()` ok | to_pickup (route to depot hand-off bay) |
| claiming | claim refused | idle (retry in 0.2 s) |
| to_pickup | route end | loading (timer `SIM.loadTime = 2` s) |
| loading | timer done: `tasks.pickup()`: `PENDING` -> wait; `TASK_TAKEN` -> event `task_taken`, idle (back-off 1 s); `PICKUP_GRANT` -> carrying | to_delivery |
| to_delivery | route end | unloading (`SIM.unloadTime = 2` s) |
| unloading | timer done: `tasks.complete()`, event `delivered` (on time / late by X s) | idle |
| returning | landed; battery < 85 -> charging, else idle | charging / idle |
| charging | battery >= `SIM.chargeTarget = 95` -> `charged`; pad disabled -> idle | idle |
| any flying | destination enters closed airspace (checked every 1 s), no route under a new ceiling, or watchdog > 4 hits | abort: `release`, back-off 6 s, return |

- Progress watchdog: no progress for 12 s -> re-plan 9 m higher; after more than 4 hits -> abort "unreachable destination".
- Site etiquette: within 30 m of my destination, hold if `coord.siteOccupied` (someone in the column below my altitude,
  or landing/working there, or approaching with higher priority via `beats`); within 12 m back off radially.
- Heartbeat every `SIM.heartbeatPeriod = 0.1` s (10 Hz): `HEARTBEAT {from,pos,vel,intent,priority,phase,site,stage,t}`.
  It also calls `tasks.renew()` pre-pickup. That is a no-op on `ReplicaBoard`, where the node renews on its own cadence.
- `acceptClaim` releases the home pad in `PadBook` when leaving; a failed route -> `release` + back-off 4 s.

### Job lifecycle (task states)
`UNASSIGNED (rank 0) -> CLAIMED (1) -> COMMITTED (2) -> PICKED_UP (3) -> DELIVERED (4) | ABORTED (4)`
(`STATE_RANK`, `Task.ts`). In the merge key `DELIVERED` ranks 4.5 so it beats `ABORTED` on a tie (`keyRank`, `replica.ts`).
- CLAIMED -> COMMITTED after `t_commit_s` (default 3 s) on the owner's clock (P2P: `OwnerLeaseTracker.commitDue`).
- Pre-pickup re-open (lease expiry or release): `UNASSIGNED, epoch+1, owner null, bid null, renew 0`.
- PICKED_UP is the **point of no return**: the lease becomes sticky and never expires on silence.
- Replacement parcel: id `<id>:r<n>`, UNASSIGNED, epoch+1, `reorderOf = <id>`. If the carrier was declared failed it is
  urgent: priority 1, deadline `now + max(60, original deadline - created_at)` (`urgentReplacementTerms`).
- Task id format `D1:00001234:ab12` = origin depot : sim ms mod 1e8 (8 digits) : 4-hex nonce (`makeTaskId`).

---

## 4. Allocation / auction

### 4.1 Bid score (`scoreTask`, `AgentCoordinator.ts:206`); the same function for PACT, central hub and greedy feasibility
Hard constraints (return null = not eligible):
1. `weight_kg > capacityKg` (default capacity 2.0 kg);
2. pickup or drop inside an active no-fly zone (2 m margin);
3. **energy (I5)**: `battery < needPct + socReserve*100`, where `needPct = estimatePct` over three legs
   (pos -> pickup empty, pickup -> drop with payload, drop -> **home pad** empty), plus `loadTime + unloadTime + 10` s of hover.
   It is pessimistic: x(1 + sigma = 0.15). Default `soc_reserve = 0.2`, so 20 %.

Score (higher is better), weights `SIM.w = {pri 2.0, dist 1.0, late 1.5, energy 1.0, pad 0.5}`:
```
eta   = now + (leg1 + leg2)/cruiseSpeed + loadTime + 20
late  = max(0, eta - deadline) / 60                           (minutes)
score = 2.0*(4 - priority) - 1.0*(leg1+leg2)/1000 - 1.5*late - 1.0*(needPct/100) - 0.5*contention*0.25
        - connectivityCost (pact radio map only)
```
`contention` = neighbours whose heartbeat phase is `returning` or `charging` (`returningNeighbours`).
Connectivity term (Decision 22, `P2PNode.connectivityCost`): `w * forecastDarkS / 60`, with `w = 2` (priority 1) or `0.5`
(others), over the straight leg from the drone to the pickup.

### 4.2 Claim protocol (auction mode: `pact`, `pact_*`, `cbba_plain`)
- `chooseTask`: skip tasks claimed by a neighbour in a CLAIM heard within 1.5 s, unless that neighbour is **suspected**
  by my failure detector (`TaskBoardView.suspected`). Best = lowest `cost = -score`; ties go to the lower `task_id` (1e-6 tolerance).
- Broadcast `CLAIM {from, taskId, cost, t}`; phase `claiming`.
- `outbid`: a CLAIM for the same task with lower cost, or equal cost (1e-6) from a **lower id** -> I back off.
  Claims from suspected peers are ignored.
- Claim window `SIM.claimWait = claimWaitFor(latency_ms) = max(claimWindow 0.5, latency_hi/1000 + dt)`. With the
  default latency `[50, 800]` ms that is **0.85 s**. It is long enough that the later of two concurrent bidders always
  hears the earlier bid.
- After the window: `tasks.claim(taskId, me, cost)`. Under P2P that is `P2PNode.claim`: allowed only if the replica
  record is `UNASSIGNED`, the origin depot is in contact (its status seen within `reachWindowS = 3` s), and the
  partition policy allows it. Then write `CLAIMED(owner=me, epoch+1, bid, renew 0, lease_s = planned lease)`, track
  the lease, push gossip urgently, emit `board_claimed`.
- Concurrent claims in different partitions produce equal epochs; the merge keeps the **lower owner id**. The loser
  sees it in `resolveAfterMerge` -> `drop` -> event `duplicate_resolved {stage: pre_pickup, reason: outbid}`, and its
  controller zombie-stops it at the next tick because `holds` turns false.
- Bundle length: B = 1 in practice. `policy.bundle_len` (default 3) is in the schema but **not read anywhere in code**.

### 4.3 Other allocation modes
- `central` (`central_full`, `central_hub_loss`, `leader_elect`): the hub runs `assignGreedy` every `auction_period_s = 2` s:
  score every (idle drone, open task) pair, sort by score desc (ties: lower task id, then lower drone id), pick greedily.
- `greedy` (`greedy_nearest`): nearest feasible task by `(|pos-pickup| + |pickup-drop|)/1000`, ignoring priority,
  deadline and bids. It keeps the same hard constraints (so it is not handicapped on energy).
- `cbba`: same auction, but over `believedOpen(heard)`: open tasks plus pre-pickup tasks whose holder I cannot hear.
  The board is unfenced (co-claims, no leases, no depot arbitration), so I1/I3 are expected to break.

---

## 5. Fenced ownership (the core idea)

### 5.1 Constants (exact)
| Constant | Value | Where |
|---|---|---|
| Lease `lease_ttl_s` | 20 s (scenario default) | `SCENARIO_DEFAULTS.policy`, `DEFAULT_LEASE_PARAMS` |
| Renew cadence | `lease/4` = 5 s (fixed at base/4 even with planned silence) | `OwnerLeaseTracker.track`, `P2PNode.claim` |
| Commit delay `t_commit_s` | 3 s | same |
| Drift margin | 0.02 | `P2P_DEFAULTS.lease.driftMargin` |
| Grace | 2 s | `P2P_DEFAULTS.lease.graceS` |
| Observer re-open bound | `lease*(1+0.02)+2` = **22.4 s** for 20 s | `observerBoundS`, `ownership.ts:63` |
| Owner lapse (zombie-stop) | `now - write(r) > lease(r)` for every write r at or after the last confirmed renewal (= `lastAck + 20 s` with fixed leases) | `OwnerLeaseTracker.lapsed` |
| Planned lease (Decision 22) | `clamp(base, 1.25*darkS + base/4 + 5, 90)` s | `plannedLeaseS`, `P2PNode.planLease` |
| Max observer bound with planned lease | 90*1.02+2 = 93.8 s | |
| Pickup resend | every 2 s (`pickupRetryS`) | `P2P_DEFAULTS` |
| Pickup give-up | after `min(rec.lease_s, leaseTtlS)` without answer -> `pickup_timeout`, TASK_TAKEN | `P2PNode.pickup` |
| Reach window | 3 s | `reachWindowS` |
| Shard lease | 30 s, holder renews every 10 s (`/3`), depot observer bound 32.6 s | `shardLeaseS`, `ShardLeaseHolder` |
| Status publish period | 1 s (drones and depots) | `defaultP2PConfig.statusPeriodS` |

### 5.2 Single-writer rule (`docs/P2P_DESIGN.md` section 6; enforced by who calls what)
| Write | Writer |
|---|---|
| claim (`CLAIMED`, epoch+1) | a drone, only over a record it sees `UNASSIGNED` |
| commit, renew, pre-pickup release, `DELIVERED`, own `ABORTED` of a carried parcel given back | the owner |
| `PICKED_UP`, lease re-open after expiry, `ABORTED` + replacement after DECLARED_FAILED, shard-lease grant | the origin depot |

Drones never claim over CLAIMED/COMMITTED, even if the lease looks expired to them. They wait for the depot's re-open.
Reason: the merge compares epoch first, so a re-open at e+1 by a replica that never saw a pickup at e would out-rank
`PICKED_UP` and re-dispatch a parcel already in the air. With a single re-opener that saw every renewal it
acknowledged, owner-stops-first holds for every node. Property tests: 0 unsafe in 6 000 trials at up to 2 % drift;
the naive symmetric rule broke in 673 of 2 000 (`P2P_DESIGN.md` section 6, `ownership.test.ts:471-540`).

### 5.3 Heartbeats, renewals and acks
- Renewal = `renewRecord`: `renew + 1`, optional new `lease_s`, pre-pickup only, owner only. It is a strictly greater
  record (wins any merge whatever its `lease_s`).
- The owner counts a renewal **confirmed only from the origin depot's status** record: depot status carries
  `acks: {taskId: [epoch, renew]}` for every live pre-pickup task of that depot (`DepotNode.publishStatus`).
  `P2PNode.preStep` reads it and calls `tracker.confirm(id, epoch, renew)`. The confirmed write's **write time**
  (not the ack's arrival time) becomes the new ack base. That is the conservative end.
- The radio HEARTBEAT (10 Hz) is a separate thing: beacons for neighbour discovery, avoidance intent and phi-accrual.
  Lease renewal under P2P does **not** ride on it; the controller's `renew()` call is a no-op on `ReplicaBoard`.
  (On the global board for baselines, `renew` on every heartbeat extends `lease_ttl = now + lease`.)

### 5.4 Zombie-stop (I3)
- Owner side: `P2PNode.preStep` -> `tracker.expire(nowLocal)` returns lapsed ids. They are forgotten (`own`,
  `optimistic`, `pickups`) and the node emits `lease_lapsed`. `holds()` turns false; the controller emits `zombie_stop`
  and stops. The drone never picks up after that unless it claims again.
- Depot (observer) side: `DepotNode.step` re-opens its own pre-pickup task when
  `now - replica.seenAt(task) > lease_s*(1.02) + 2` (the record's own `lease_s`), unless it has a grant memory for it.
  It writes `reopenRecord`, pushes urgently, and emits `lease_expired` (warn) + `board_lease_expired`.
- `seenAt` = local time this replica first saw the current `(epoch, renew, owner)`. Because the observer can only see a
  write after it was made, and its bound is strictly longer than the owner's lapse, the owner stops first even with
  1-2 % drift on either side (AT-09).
- Variable leases (planned silence): the owner lapses at the **earliest** `write + lease` over writes at or after its
  last confirmed renewal. Lapsing on the newest lease only breaks I3 when a lease goes down (property test
  `ownership.test.ts:512`). A renewal never announces less than the residual of the owner's newest write.

### 5.5 Depot pickup arbitration (`depotPickup`, `ownership.ts:206`; `DepotNode.onPickupReq`)
Drone at the hand-off bay sends unicast `PICKUP_REQ {task: its record, epoch}` to the origin depot. The depot:
1. merges the carried record if it is the origin depot;
2. refusal reasons, in order: `unknown_task`, `wrong_depot`, `terminal`; then grant memory (`granted`): same owner+epoch
   -> **regrant** (idempotent resend), else `already_picked_up` with a **fence record**; `PICKED_UP` held by someone else
   -> `already_picked_up`; `UNASSIGNED` -> `not_claimed`; `epoch < merged.epoch` -> `stale_epoch`; owner differs ->
   `not_owner`; epoch unknown -> `stale_epoch`;
3. otherwise **grant**: write `PICKED_UP` (same epoch, same owner), remember `grants[task] = {owner, epoch}`, push
   urgently, unicast `PICKUP_GRANT {task_id, epoch, record}`. A refusal sends `TASK_TAKEN {..., reason}`.
- Fence (belt and braces): each `DepotNode.step`, if a task with a grant memory shows UNASSIGNED/CLAIMED/COMMITTED in
  the depot's replica (something out-ranked the grant), the depot writes `PICKED_UP, owner = grantee` at the higher
  epoch (`grant_fenced` event, counter `fences`). A carrier that sees a stale pre-pickup record out-rank its pickup
  **re-asserts** its own state at the merged epoch (`resolveAfterMerge` -> `reassert`).
- Post-pickup duplicate resolution (`divert`) exists in code, but it is impossible by construction (one depot grants
  each task once). In `P2PNode.onMerged` a `divert` is only logged; the drone keeps carrying.
- Ablation `pact_nofence` (Decision 25): `depotPickupUnfenced` hands the parcel to any requester while the task is not
  terminal, never re-fences, and a drone handed a parcel delivers it (`physical` set). Never a real configuration.

### 5.6 Depot re-open, abort and replacement
- Re-open: only the origin depot, only pre-pickup, only without a grant (section 5.4).
- Carried parcel of a drone the depot has **DECLARED_FAILED**: `abortAndReplace` -> `ABORTED` (same epoch) + **one**
  urgent replacement (`replaced` map guards exactly-once), event `task_reordered {cause: declared_failed, peer, declared}`.
- A carrier that gives a parcel back (unreachable drop) writes `ABORTED` itself (`P2PNode.release` on PICKED_UP); the
  origin depot sees the terminal record and orders a non-urgent replacement (`cause: carrier_abort`).
- Replacement cancelled: if a replacement is still pre-pickup/UNASSIGNED and its original (walking the `reorderOf`
  chain, up to 16) turns up DELIVERED, the depot aborts the replacement (`replacement_cancelled`). This covers a carrier
  that was out of contact, not dead.

### 5.7 Handoff rule summary
"The depot hands the parcel only to the owner of the current (highest) epoch of a CLAIMED/COMMITTED record, and only
once per task." After the grant, ownership is sticky: no lease expiry, only DELIVERED (owner) or ABORTED (depot after
DECLARED_FAILED, or the carrier).

---

## 6. CRDT order board (`src/p2p/replica.ts`)

### 6.1 Data types
- **Task records** (`TaskRecord`): PRD 9.1 fields + `renew` + `lease_s` (a duration; absolute times do not travel
  because clocks differ) + immutable payload (`dropId, type, scripted, reorderOf`). Merge = **max under a total order**
  (join-semilattice), so it is commutative, associative and idempotent.
- **Merge key** `TaskKey = (epoch, rank, owner, renew)`, compared lexicographically (`compareTaskKey`):
  1. epoch: higher wins;
  2. rank: `keyRank` (UNASSIGNED 0, CLAIMED 1, COMMITTED 2, PICKED_UP 3, ABORTED 4, DELIVERED 4.5); higher wins;
  3. owner: **lower id wins**, `null` sorts after every id (loses);
  4. renew: higher wins;
  5. tie-break on content (`cmpRecContent`): bid (null loses, higher wins), then `lease_s`. This should not happen with
     honest writers; it keeps the join well defined.
- Local writes (`writeTask`) must be **strictly greater on the merge key** (`cmpRecKey`), otherwise rejected.
  Remote merges use the full record order.
- **Drone status** (`DroneStatusRecord`): LWW by `seq`, then `t_local`, then canonical JSON. Fields: `drone_id, seq,
  pos, soc, mode (CONNECTED|DEGRADED|PARTITIONED|SOLO), bundle, t_local`, optional `acks` (depots), `suspects`
  (drones), `endurance_s` (drones). Depots publish a status too (`soc 100`, `mode CONNECTED`, `pos` = mast).
- **Shard leases** (`ShardLeaseRecord {shard, depot, epoch, holder, renew, lease_s}`): LWW by `(epoch, renew)`, then
  holder (lower id, null last), `lease_s`, depot.
- **Tombstones**: G-set of terminal task id -> local time it became terminal. Records terminal for longer than
  `tombstoneTtlS = 120` s are **pruned from gossip deltas and digests** but kept in the replica, so late gossip cannot
  resurrect them. A pruned record is still sent if a peer names it with an older key.
- Per-replica, not gossiped: `seen[task]` (lease expiry clock), `taskChanged`/`taskPrev` (settle window), status/shard seenAt.
- Received records are shape-checked (`isTaskRecord`, `isStatusRecord`, `isShardLeaseRecord`) and normalised
  (`normTask`): unknown fields are dropped (NFR-3).

### 6.2 Gossip (`src/p2p/gossip.ts`, config in `node.ts defaultP2PConfig`)
| Knob | TC-04 default | Integration value (used by the engine) |
|---|---|---|
| base period | `gossip_period_s` = 1 s | 1 s |
| min period | 0.25 s (`gossipMinPeriodS`) | **1 s** (= base; 0.25 s allowed 240 pushes/min, AT-11 budget is 120) |
| max period | 4 x base | 4 s |
| quiet periods before doubling | 3 | 3 |
| digest every | 5 x base = 5 s | 5 s; fast cadence (every base period) for the next 5 s after divergence |
| settle window | 0 | 1.5 s (records changed < 1.5 s ago reported with their previous key; not sent in answers) |
| status in digests | yes | **no** (statuses refresh by push every 1 s) |
| ask peers | 0 (everyone answers) | **2** named answerers per digest (peers that (re)appeared first, then round-robin) |
| accelerate on answer | yes | no (only when I am behind) |

- **Delta push**: when the push timer fires, broadcast `GOSSIP_DELTA` with every dirty record (own writes **and**
  relayed ones: epidemic relay across hops). Empty deltas are not sent. Non-empty -> period halves (floor min);
  3 quiet periods -> period doubles (cap 4 x base).
- `urgent()` pushes at the next `step()`. It is called for claims, pickups/grants, re-opens, aborts, replacements,
  DELIVERED, and priority-1 intake.
- A received delta that changed the replica pulls the next push forward to `now + minPeriod` (relay soon).
- **Digest pull**: `GOSSIP_DIGEST {tasks: {id: key}, shards: {id: [epoch, renew]}, ask?}`. A named receiver answers
  with unicast `GOSSIP_DELTA` = records the sender lacks or holds older, plus `want` (ids it lacks); the sender
  answers `want` with another unicast delta. One round trip converges a pair.
- Radio is broadcast, so the PRD's "fan-out 3" becomes "every neighbour in range".
- Per-node phase offset = `idFraction(id) * base` (FNV-1a), which de-synchronises nodes deterministically.
- Piggyback: up to 12 radio-map entries (changed first, then a rotating sweep of 3) ride on broadcast pushes as the
  optional `radio` field. This never adds a message.

### 6.3 Depot backhaul (Decision 20; `Network.ts`)
- Depot<->depot copies go over a wired/cellular link when `network.backhaul.enabled` (default **true**,
  `latency_ms [10, 40]`, `loss 0`): no range limit, no radio zones, no radio `link_loss`; one loss draw then one latency draw.
- Cut by a `partition` that puts the two depots in different groups, or by `backhaul_cut {depots?, until?}`. Then the
  pair falls back to the radio.
- Drones never use it. Drone statuses and task records cross radio islands through the depots' ordinary epidemic
  relay, so `reachable` spans islands joined by depots. It is a transport, not a coordinator.
- Why it exists: without it, a map whose depots are farther apart than radio range has no majority component, so
  QUORUM can never claim (AT-11 on `s10_scale`, Decision 19/20).
- Stats: `Network.backhaulStats(id)` -> `{copies, bytes, delivered, lost}`.

### 6.4 ReplicaBoard (`TaskBoardView` over P2PNode)
`open()` = UNASSIGNED records that `node.claimable` (policy + origin depot in contact), cached per (local time, replica
version). `claim` -> `node.claim`. `renew` = no-op. `pickup` is async (`PENDING` until answered). `complete` writes
DELIVERED. `release` = pre-pickup re-open, or ABORTED for a carried parcel. `holds` = owner and lease not lapsed (or
post-pickup). `believedOpen` = `open()`. `suspected(peer)`, `connectivityCost(task, from)`. Task objects are stable per
id and refreshed in place (`Object.assign`).

---

## 7. Partition policies (`ownership.ts:423-488`; evaluated only for **new** claims)

Definitions (`P2PNode.makeView`):
- `reachable()` = me + drones (not depots) whose `DroneStatus` with a newer `seq` reached my replica (directly or
  relayed) within `REACH_WINDOW_S = 3` local seconds. Sorted, cached per local time.
- `knownFleet()` = configured **roster** (every drone the scenario launches; without a roster in unit tests, every
  drone ever seen) **minus drones I have DECLARED_FAILED**, plus me. No recency horizon (Decision 19 removed Decision
  18's 60 s horizon, because it let a minority count itself a majority).

| Policy | `mayClaimNew(task, view)` |
|---|---|
| `QUORUM` (default everywhere except AT-03) | `quorumHolds`: `|reachable ∩ knownFleet| * 2 > |knownFleet|` (strict majority, me included) |
| `STRICT` | `shardHeldByReachable`: my replica has a lease for `task.shard` with a non-null holder, live in my view (`now - shardSeenAt <= 30*1.02+2`), and the holder is in `reachable()` |
| `OPTIMISTIC_BOUNDED` | QUORUM holds; **or** `task.priority >= 2` (not urgent) and I hold fewer than `MAX_OPTIMISTIC = 1` claims made without quorum. Priority-1 tasks are never claimed optimistically. |

- `claimDecision` also returns `optimistic = allowed && policy is OPTIMISTIC_BOUNDED && !quorumHolds`. Optimistic claim
  ids are tracked in `P2PNode.optimistic` (cleared on forget/lapse).
- Every policy also requires (in `claimable`/`claim`) that the **origin depot's status** reached me within 3 s
  (otherwise nobody could arbitrate the pickup or acknowledge the lease).
- Drone `mode` in status: `SOLO` if `reachable <= 1` and fleet > 1; `PARTITIONED` if no quorum; `DEGRADED` if I report
  suspects; else `CONNECTED`.

### Shard leases (STRICT only; `P2PNode.stepShardLeases`, `DepotNode.onShardLease`)
- Shards: 500 m hex cells; each shard's authority is its **catchment depot** (nearest depot to the shard centre).
  `policy.shard_m` (500) is in the schema but `createShardGrid` uses its own default `size = 500`. **`shard_m` is not read.**
- A drone requests every shard of its **home depot's** catchment with unicast `SHARD_LEASE {shards}` every 10 s.
- Depot (`depotShardLeaseDecision`): live holder renewing -> `renew+1`; free or expired in the depot's view
  (`now - lastGrant > 30*1.02+2`) -> grant `epoch+1` to the requester; else refuse (`held_by_other`). It answers with
  `{leases, t_req}`. The holder times its lease from its **own send time** (`t_req` echo), so a side cut off from the
  depot loses the lease on its own clock before the depot can re-grant.
- Delegation: while charging or outside its home catchment, the holder hands its leases back
  (`SHARD_LEASE {handBack}`, `holder = null`, `renew+1`, accepted by `depotAcceptHandBack`) and requests nothing.
  Answers to requests sent before the hand-back do not re-hold the lease (`handedBackAt`).
- Events: `shard_lease_granted`, `shard_lease_lost`, `shard_lease_handed_back`, `shard_lease_released`.

---

## 8. Failure detection (`src/p2p/failure.ts`, wiring in P2PNode/DepotNode)

### 8.1 Parameters (`P2P_DEFAULTS.failure` + `defaultP2PConfig`)
`phiSuspect 5`, `phiUnreachable 9`, `windowSize 100`, `minStdS 0.1`, `probeFanout 3`, `quorum 2`, `tFailedS 60`.
Detector options in the engine: `expectedIntervalS 0.1` (beacon period), **`acceptablePauseS 0.5`**,
**`probeIntervalS 5`**, `reportTtlS 10`, `maxEnduranceS = enduranceBoundS(energy, 100 %)`.

### 8.2 Phi-accrual
- `phiOf(elapsed, mean, std)` uses Akka's logistic approximation: `y=(elapsed-mean)/std`,
  `z = y*(1.5976 + 0.070566*y^2)`, `phi = softplus(z)/ln 10` (numerically stable).
- The window is seeded at the first beacon with two synthetic intervals (`0.075` and `0.125` s). The mean gets
  `+acceptablePauseS` added.
- My estimate (not stated in code): with 10 Hz beacons (mean ~0.1, std at the 0.1 floor, +0.5 pause), phi reaches 5 after
  roughly 1.0 s of beacon silence and 9 after roughly 1.15 s. Treat these numbers as approximate.

### 8.3 Health states
`ALIVE`, `SUSPECT` (phi >= 5), `UNREACHABLE` (phi >= 9), `DECLARED_FAILED` (latched).
- **Integrated health** (`P2PNode.integrated`): DECLARED_FAILED wins; otherwise ALIVE if phi says ALIVE **or the
  peer's gossiped status is fresh** (seen within 3 s). So radio-silent-but-relayed peers stay ALIVE.
- Health changes emit `peer_suspect`, `peer_unreachable`, `peer_failed {reason, observers?}`, `peer_alive`.
- `SUSPECT` (non-ALIVE) peers get **no new work**: their CLAIMs neither outbid me nor reserve a task
  (`TaskBoardView.suspected`).
- **Indirect probe**: for a SUSPECT/UNREACHABLE peer, at most every 5 s, send `PROBE {target}` to up to 3 ALIVE peers
  heard most recently. The helper answers `PROBE_ACK {target, alive, sinceS}` from its **own direct** beacon evidence
  (no hearsay chains). An alive ack resets suspicion (alive evidence), voids older quorum reports, but does not
  resurrect a declared peer.

### 8.4 DECLARED_FAILED requires physical evidence (`FailureDetector.declared`)
1. **DISTRESS**: the peer's own `DISTRESS {reason}` broadcast -> immediate and sticky (beacons do not lift it).
   Note: `P2PNode.distress()` exists and is unit-tested, but **nothing in the engine calls it**. `kill_drone` makes the
   drone vanish silently, so in simulation runs the declaration comes from the quorum (or silence).
2. **Quorum**: at least `quorum = 2` distinct observers (depots vote too; my own vote counts) reported UNREACHABLE within
   `reportTtlS = 10` s, with no alive evidence (beacon, alive ack, newer gossiped status) since those reports.
   An observer votes only if it **expected to hear** the peer (`expectsToHear`):
   `dist(obs, lastKnownPos) + 1.5*cruise*age <= 0.8 * rangeM(obs, last, r)`. Here `rangeM` = nominal `range_m` x the worst
   **static map** radio-zone factor touching either end (never live link state or fault windows: `staticRadioZones`
   excludes `source === 'fault'`). A drone that flew out of range or into a mapped shadow gets no vote; a drone that
   goes silent well inside coverage (a crash) gets votes from everyone around it.
   Votes reach others through `suspects` in drone status; a receiver counts them only while the target's status is
   stale in its own replica.
3. **Silence**: no evidence for `tFailedS = 60` s **and** past the endurance bound. Drones publish `endurance_s =
   SOC / minimum power draw`; a never-heard drone uses the full-battery bound. With the default energy model
   (`pBaseW 60 W, batteryWh 120, demoScale 3`) the drain floor is 0.0417 %/s, so **100 % ≈ 2400 s** and 50 % ≈ 1200 s.
   In practice the silence path rarely fires inside a 900 s run; the quorum path is the one that declares killed carriers (AT-06).
- Hearing the peer again lifts a quorum/silence declaration (`peer_alive`, `resurrected`).
- Only the **origin depot** acts on a declaration (abort + one urgent replacement). Elsewhere a declaration only
  shrinks `knownFleet`.
- AT-06 measured recovery (claim of the replacement minus the depot's declaration): median <= 30 s required; Decision 22
  reports a kill -> claimed median of 9.7 s.

### 8.5 Radio-shadow-aware ownership / adaptive leases (Decision 22, `radiomap.ts`; on for `pact` and `pact_nofence`, off for `pact_fixed_lease`)
- Observation: every `samplePeriodS = 0.5` s (local) each drone records a sample in its 100 m cell (`cellKey =
  floor(x/100),floor(z/100)`). The sample is dark if **no depot status reached it** (directly or relayed) within
  `darkWindowS = 3` s. No sample is taken before the drone has heard any depot.
- CRDT: per (cell, origin) two G-counters `[samples, dark]`; join = per-component max. A cell is dark at dark fraction
  >= 0.5 with >= 4 samples. A cell with fewer samples pools its 3x3 neighbourhood. Memory cap 20 000 entries (new keys
  ignored past it). Depots merge and relay, never observe. No decay: the map is cumulative.
- Forecast `predictedDarkS(path, speed, map, bridgeM=100)`: walk the path in steps of `cellM/4`; the longest contiguous
  dark run, bridging lit gaps <= 100 m. The path is my remaining planned route to the pickup if I fly one, else the
  straight line. Speed = fleet cruise speed.
- Planned lease = `clamp(base 20, 1.25*dark + 5 + 5, 90)`; event `planned_silence` when a lease above base is first written.
- Trade-off: a pre-pickup owner that really dies inside a forecast shadow is re-opened after up to 93.8 s instead of 22.4 s.
- Decision 22 results (30 seeds): dm_canyon_shadow lease expiries 14.33 -> 6.33 (-56 %), deliveries +1.9; 0 duplicates.

---

## 9. Safety layer (separation; I4)

- **Where**: `computeAvoidance` (`PathPlanner.ts:442`), called each tick by the controller in `doFly`. It uses the
  controller's neighbour list = radio-heard neighbours (dead-reckoned from heartbeats, with `vel = intent`) **plus**
  `Percept.sensed` drones (on-board sensing, `SIM.senseRange = 45` m, computed by the engine from true positions,
  independent of the radio; Decision 10). Unheard sensed drones are given my own priority, so the id tie-break gives
  complementary roles without a message.
- **Independence**: the safety code imports nothing from `src/p2p` or `src/net` (AGENTS.md rule 3). `RadioModel` and
  `Network` state that safety never reads them. The engine's `sense()` uses true state, no radio.
- **Conflict test**: closest point of approach within `SIM.horizon = 6` s on relative velocity (vertical axis weighted
  x1.6). Conflict if predicted miss `dmin < SIM.separation = 10` m, or current distance `< 8` m.
- **Give-way order** (`priorityBeats` / `beats`): higher avoidance priority has right of way; **equal priority -> lower
  id has right of way**. Both ends evaluate the same total order, so roles are complementary.
  - The yielder: steps perpendicular off the other's track (0.9 V x urgency), retreats (0.35), separates vertically if
    stacked (horizontal < 7 m and vertical < 9 m), and slows (`speedScale >= 1 - 0.6*urgency`).
  - The holder keeps course, but sidesteps 0.4 V if `dmin < 7` m, and retreats if `d < 6` m.
  - Priority formula: see section 3 (carrying +1, battery < 25 % +3, priority-1 task +2, site-holding = 0).
- **Intent sharing**: HEARTBEAT carries `intent` (pre-avoidance desired velocity, "like ADS-B intent"), `site` and
  `stage` (approach/land/work) for pad/site etiquette (`siteOccupied`).
- Other reflexes in `computeAvoidance`: moving obstacles always have right of way (clearance radius + 10 m);
  no-fly repulsion within `SIM.noFlyRange = 8` m; terrain climb below 6 m AGL; ceiling descent (`ceil - 3` m);
  static-obstacle velocity barrier (closing speed <= `(d - 3.5)*1.2` within 14 m); horizontal speed cap 1.15 x V; `|vy| <= SIM.maxVz = 5`.
- **Metrics** (`updateSafety`): `conflict` events, `minSeparation`, `loss_of_separation` if distance < `SIM.hardCollisionDist = 3` m
  (counted once per pair until > 6 m apart), `structure_hit` (inside a building, except climb/land waypoints), `terrain_hit`.
- Known issue (Decision 10): drones occasionally clip building corners (planner corners 3.5 m from buildings vs a
  turning radius of tens of metres at 15 m/s, 7 m/s^2). Structure hits are gated only in the tutorial tier.

---

## 10. Energy, charging pads, reservations

### 10.1 Energy model (`Battery.ts`, REQ-ENG-001; a toy model, accelerated for demos)
`makeEnergyModel(s)` = `{batteryWh: fleet.battery_wh (120), cruiseSpeed: fleet.speed_mps (15), pBaseW 60, pVelW 170,
pPayloadWPerKg 60, hoverW 240, demoScale 3, sigma 0.15}`.
- `powerW`: hovering -> `240 + 60*payload`; otherwise `60 + 170*(airspeed/cruise)^2 + 60*payload` W.
- `airspeed` = ground speed + headwind component (tailwind subtracts), wind from `windAt` (energy only; kinematics ignore wind).
- `drainPct` per tick = `P*dt/3600 / batteryWh * 100 * demoScale * drainFactor`. Hovering when ground speed < 1 and |vy| < 0.5.
- `estimatePct` (bids): straight legs at cruise, wind sampled every 100 m, plus 14 s hover per leg (climb/descent),
  plus `extraHoverS`, times `(1 + sigma)` = +15 %.
- `enduranceBoundS(m, soc)` = `soc / (pBaseW/3600/batteryWh*100*demoScale)`. It feeds the failure detector.
- Legacy `SIM.drainFlying/drainHover/reserve/commRange/orderInterval/maxOpenOrders` are **unused** in the code (grep finds 0 uses).
- `battery_drain` fault sets `drainFactor` on one drone or `all`.

### 10.2 Charging thresholds (controller)
Return when not home and < 45 %; charge at home if < 60 %; on landing from a return charge if < 85 %; charge until 95 %;
rate 3 %/s; top up while idle at home if < 90 % and work exists.

### 10.3 Pads (`PadBook.ts`, Decision 7)
- One holder per pad. Drones start reserved on their spawn pad; leaving on a task releases it.
- `planReturn` -> `acquirePad`: current pad if enabled and free, else `nearestFree` (horizontal distance, then id).
  None free -> `pad_unavailable`, retry in 3 s. A switch logs `pad_changed`.
- `pad_outage {id}` / `depot_outage {id}` disable pads until `until` (or forever). A charging drone whose pad goes out
  stops and relocates.
- Public pads: `world.public_pads` standalone pads (depotId `''`), sited by maximin (`PublicPads.ts`).
- Pad ids `PAD-D1-1`, chargers `CHG-D1-1`. PadBook is a stand-in for replicated pad state; it is **not** in the P2P
  replica. Every system uses it the same way (a global, depot-arbitrated book).

---

## 11. Radio / network model (`src/net/Network.ts`)

- **Nodes**: drones (position = body) and depots (position = depot pos raised by `depotMastM = 25` m).
- **Envelope** (PRD 9.1): `{v: 1, type, src, dst ('*' or id), seq (per sender, survives unregister), t_send (sender's
  local clock), payload}`. Unknown fields are not carried; receivers ignore unknown types/fields (NFR-3).
- **Reachability a -> b** (resolved at flush): 3D distance <= `range_m`, and <= `range_m * rangeFactor` where
  `rangeFactor` = the worse endpoint's dead-zone factor (`RadioModel.link`); not cut by a partition. Sender position is
  captured at `send()`, receiver position at `flush()`.
- **Loss** per (message, receiver): `1 - (1-network.loss)(1-zoneLoss)(1-txLoss(src))(1-rxLoss(dst))`. One draw per
  candidate, messages in send order, receivers sorted by id.
- **Latency**: queued traffic `U(latency_ms[0], latency_ms[1])` (default 50-800 ms), drawn right after the loss draw.
  **HEARTBEAT beacons use the lower bound with no draw** (link-layer broadcast like Remote ID/ADS-B). A copy is
  delivered at the first tick with time >= `t_send_sim + lat`. Queue order `(deliverAt, sendSeq, receiver)`.
- **Partition** `{groups, until?}`: unlisted nodes join group 0; cuts links between groups (including the backhaul);
  a newer partition replaces an open one; an unknown id fails the fault.
- **link_loss** `{id, loss=1, dir='both'|'tx'|'rx', until?}`: asymmetric per-node loss; on a depot it affects only its
  radio, not its backhaul.
- **Dead zones** (`world/Radio.ts`, `sim/Radio.ts`): `rangeFactor` (0 = dark) + `lossAdd`, active at or below `maxY`.
  Auto zones: urban canyons (CBD/commercial districts with >= 3 buildings >= 60 m; top 3; circle r 80-220 m;
  **factor 0.2, loss 0.3**, maxY min(110, 0.9 x top)) and industrial crane clutter (top 2 districts; r 80-180 m;
  **factor 0.45, loss 0.15**, maxY 70). Maps/scenarios add explicit zones; `radio_blackout` switches a zone on or
  creates a temporary one.
- **Message size**: bytes = `JSON.stringify(payload).length` (a size proxy). Stats per node and per type:
  `sent, bytesSent, delivered, lost, received, bytesReceived, byType`. Decision 22 reports the radio map added about 9 %
  (+168 / +216 B/s per drone), which puts the baseline at roughly 2 kB/s per drone (derived, approximate).
- Viewer helper `linkUp(a,b)` and `engine.links()`.

### Message types (`contracts.ts MessageType`)
| Type | Dir | Payload fields | Sent by |
|---|---|---|---|
| `HEARTBEAT` | broadcast, 10 Hz | `from, pos, vel, intent, priority, phase, site, stage, t` | controller (all systems) |
| `CLAIM` | broadcast | `from, taskId, cost (= -score), t` | controller auction |
| `GOSSIP_DELTA` | broadcast push / unicast reply | `tasks[], status[], shards[]`, optional `want {tasks,status,shards}`, optional `radio [[cell, origin, samples, dark]]` | gossip engine (drones + depots) |
| `GOSSIP_DIGEST` | broadcast | `tasks {id: TaskKey}`, `shards {id: [epoch,renew]}`, optional `status`, optional `ask[]` | gossip engine |
| `PICKUP_REQ` | drone -> origin depot | `task (TaskRecord), epoch` | P2PNode |
| `PICKUP_GRANT` / `TASK_TAKEN` | depot -> drone | `task_id, epoch, record, reason?` | DepotNode |
| `SHARD_LEASE` | drone <-> catchment depot | request `shards?, handBack?`; answer `leases, t_req` | P2PNode / DepotNode (STRICT) |
| `PROBE` / `PROBE_ACK` | unicast | `target` / `target, alive, sinceS` | failure detector |
| `DISTRESS` | broadcast | `reason` | P2PNode.distress (not called by the engine) |
| `ELECT_REQ, ELECT_VOTE, LEADER_HB, LEADER_ACK, ASSIGN` | routed | Raft RPCs | `leader_elect` competitor only |

Message budget: AT-11 requires <= 120 msgs/drone/min (beacons excluded) at N = 30 for 1 h, and per-tick p95 <= 50 ms.
The PACT_LLM_CONTEXT doc reports 74-76 msgs/drone/min in the bench.

---

## 12. Invariants I1-I6 (PRD `docs/04_agent_first_PRD.md` line ~136)

| ID | Meaning | Enforced by | Checked by |
|---|---|---|---|
| I1 | No double delivery (except logged resolved duplicates) | depot single grant + grant memory + fence (`depotPickup`, `DepotNode.grants`); single-writer rule; zombie-stop; global board atomic claim for baselines | `invariantProblems` in `suite.scenarios.ts` / `acceptance.scenarios.ts` (task `delivered` twice); `duplicateDeliveries` metric; ownership property "at most one grant per task under random interleavings" |
| I2 | Epoch monotonic per task per replica | every transition yields a strictly greater record (`ownership.ts` header); `writeTask` requires a strictly greater key; merge = max | `ownership.test.ts:131` random walks; acceptance runs sample every replica every 10 ticks (`epochDrops`) in AT-03/09/10 |
| I3 | Zombie-stop: an expired owner never picks up | owner lapse < observer bound (`OwnerLeaseTracker`, `observerLeaseExpired`); controller check `!holds -> zombie_stop`; depot refuses stale epochs | event-log check: `picked_up` after the same drone's `zombie_stop` without a new `claimed`; `zombiePickups` metric; property tests `ownership.test.ts:471+` (drift <= 2 %) |
| I4 | Safety works with the network off | on-board sensing (`Percept.sensed`), `computeAvoidance` imports nothing from p2p/net | Decision 10 tests; collisions gated per tier; PRD AT-08 (I could not find an explicit AT-08 machine check in `acceptance.scenarios.ts`) |
| I5 | Energy reserve respected | hard constraint in `scoreTask` (`battery >= needPct + soc_reserve*100`, with a return-to-home-pad leg and +15 % margin) | tier gate "drained batteries" (`battery_depleted` count): 0 tutorial/standard, <= 2 hard, <= 10 stress |
| I6 | Replicas converge after a heal | CRDT join + delta gossip + digest anti-entropy | AT-10: `replica_converged` within `convergeS = 10` s of `partition_end`, never `replica_not_converged`; gossip unit test "AT-10 shape" (`gossip.test.ts:236`) |

Note: `docs/PACT_LLM_CONTEXT.md` section 4 still says I6 is "Not yet". That is out of date: the replicated board and
AT-10 exist in code.

---

## 13. World, maps, scenarios

### 13.1 World generation
`createWorld(worldConfigFrom(scenario))` is a deterministic function of `(seed, size, depots, pads_per_depot, map
features, ...)`. Coordinates: metres, +X east, **+Z south**, +Y up. Scenario files use ground `{x, y}` and the loader
maps `y -> z` (`groundToWorld`). Stable ids: depots `D1..D8`, pads `PAD-D1-1`, chargers `CHG-D1-1`, drop points
`DP-0001`, clusters `CL-001`, districts `DIST-001`, blocks `BK-00001`, buildings `B-000001`, zones `NFZ-*`, radio zones
`RAD-*`, drones `A01..`, shards `H-q-r`. Golden pins in `world/golden.test.ts` (via `worldHash`) lock generation.
Depot catchment: `d.catchmentShards` = shards whose nearest depot is d (`buildWorld.ts`).
Task origin: the drop's nearest depot with probability 0.85, else a random depot (cross-town traffic). Pickup = a random
hand-off bay of that depot. Weight = `clamp(exp(ln(median)+sigma*N(0,1)), 0.2, capacity)`, default median 0.8 kg,
sigma 0.45. Deadline = `now + U(deadline_s[priority])`. Five initial orders at t = 0 (`SIM.initialOrders`).

### 13.2 Maps (8, `sim3d/maps/*.yaml`)
| Map | Size | Tier | Depots (layout x count x pads) | Notes |
|---|---|---|---|---|
| `coastal_metro` | 4 km | standard | distributed 3 x 2 | PRD reference world (default map) |
| `coastal_testbed` | 2 km | tutorial (hidden fixture) | distributed 3 x 2 | test + P2P acceptance scenarios |
| `dense_metro_core` | 2.5 km | hard | distributed 4 x 2 | towers, rooftop-only drops, auto radio dead zones |
| `industrial_port` | 3 km | standard | hub_and_spoke 4 x 3 (hub 3 pads, spokes 1) | cranes, auto clutter zones |
| `flatland_rural` | 8 km | standard | micro 8 x 1 | farmland, wind farm, long hauls, radio 3000 m |
| `island_archipelago` | 6 km | hard | distributed 4 x 2 (a depot per island) | over-water legs, radio 2500 m |
| `river_valley` | 5 km | hard | single_hub 1 x 5 | hills (closes 28 m layer), valley radio shadow `RAD-VALLEY` |
| `harbour_metro_xl` | 12 km | stress | distributed 8 x 3 | airport/port/rail; scalability (AT-11) |

### 13.3 Scenario YAML schema (`scenario/types.ts`, defaults in `scenario/defaults.ts`)
```
name, description, map, tier?, tags[], system? (pact default), seed (42), duration_s (3600)
fleet:   n_drones 12 [1..50], capacity_kg 2.0, speed_mps 15, battery_wh 120, max_drones 50
world:   size_m [=map size, square], depots 3 [1..8], pads_per_depot 2 [1..3, 6 for single_hub], public_pads 0 [0..8],
         no_fly ['auto' | specs], radio_zones [], wind {mean_mps 4, dir_deg?, gust_mps?}, drop_points_per_km2 35
workload: arrival_rate_per_min 2.5, priority_mix [0.1, 0.3, 0.6] (sum 1),
         deadline_s {1: [240,480], 2: [600,1200], 3: [1200,2400]}, weight_kg {median 0.8, sigma 0.45},
         tasks [inline list | "tasks/<file>.yaml"]
network: loss 0, latency_ms [50, 800], range_m 1500, backhaul {enabled true, latency_ms [10,40], loss 0}
policy:  partition QUORUM|STRICT|OPTIMISTIC_BOUNDED, bundle_len 3 (unused), lease_ttl_s 20, gossip_period_s 1.0,
         auction_period_s 2.0, t_commit_s 3, soc_reserve 0.2, shard_m 500 (unused)
faults:  list of FaultDef (sorted by t at load; the map's weather schedule is prepended)
```
Merge order: `SCENARIO_DEFAULTS` <- map defaults (`mapDefaults`) <- file. `size_m` belongs to the map (a conflict throws).
A scripted task is `{t, task_id?, origin_depot?, drop_id | drop {x,y} | cluster_type, priority?, deadline_offset_s?,
weight_kg?}`; missing fields come from the generator distributions.

### 13.4 Fault types (17; `FaultInjector`, engine `faultHooks`)
`kill_drone {id}`, `kill_service {name: central_hub}` (affects only `central_hub_loss` and `leader_elect`),
`battery_drain {id|all, factor}`, `urgent_job_burst {n=10, window_s=60, priority=1, cluster_type?}`,
`close_zone {id (loose match on closable ids, e.g. "stadium") | polygon | circle, until?}`,
`weather_front {mean_mps?, dir_deg?, gust_mps?, ramp_s?, until?}`,
`storm_cell {circle, to?, duration_s (600 if drifting), wind_mps?, ceiling_m?, until?}` (closed circle + wind boost r x 1.6),
`altitude_cap {cap_m, circle|box|polygon? (else whole map), until?}`, `pad_outage {id, until?}`, `depot_outage {id, until?}`,
`radio_blackout {id (switch a zone on) | circle|box|polygon, range_factor?, loss?, max_alt_m?, until?}`,
`partition {groups, until?}`, `link_loss {id, until?, loss=1, dir=both}`, `clock_drift {id, ppm}` (rebased, no jump;
the validator accepts ppm down to -990000, Decision 27), `backhaul_cut {depots? (all), until?}`.
An unknown type logs `fault_unsupported`. A hook returning false logs `fault_<type>_failed`.

### 13.5 The 35 scenarios (`sim3d/scenarios/<map>/*.yaml`; policy QUORUM unless stated)
coastal_metro (6):
- `s0_healthy` (tutorial): healthy reference; 4 km, 3 depots x 2 pads, 12 requested / 6 fly; 2.5 orders/min; no faults.
- `s1_hub_loss` (tutorial): S0 + `kill_service(central_hub)` at 180 s (no-op for PACT; stalls `central_hub_loss`). AT-05.
- `s6_battery_crunch` (hard): 1 pad per depot, 4 orders/min, `battery_drain x1.5` (all) from 120 s.
- `s7_urgent_burst` (hard): 10 priority-1 hospital jobs within 60 s at 600 s.
- `s_close_zone` (hard): stadium closed 300-1500 s; incident polygon closed at 400 s for 600 s.
- `s_scripted_demo` (standard): 6 drones, slow background workload + `tasks/demo_tasks.yaml`.

coastal_testbed (6, 2 km fixture):
- `at03_split_brain_strict` (standard, **STRICT**): 6 drones, 6 orders/min; partition `{D1,A01,A04} | {D2,D3,A02,A03,A05,A06}` 120-420 s. AT-03.
- `at04_zombie_stop` (standard): `link_loss A06` 117.5-207.5 s on a pre-pickup owner. AT-04.
- `at06_drone_failure` (standard): 8 drones on 3 pads/depot, 2 orders/min; `kill_drone A01` at 158.1 s (a carrier). AT-06.
- `at09_clock_drift` (standard): `clock_drift A01 +10000 ppm` at 0 s; `link_loss A01` 200-260 s. AT-09.
- `at10_heal_converge` (standard): loss 0.05; partition `{D1,A01,A04} | rest` 120-240 s, then heal. AT-10.
- `test_small`: 2 x 2 km, 3 depots x 2 pads, 5 drones (unit-test fixture).

dense_metro_core (4):
- `dm_healthy` (standard): 8 drones, rooftop-only drops, no faults.
- `dm_canyon_shadow` (hard): range 450 m, loss 0.05, canyon zones (x0.2, +30 %); `RAD-01` fully dark 600-900 s.
- `dm_event_closures` (hard): stadium closed at 200 s, 6 hospital P1 jobs at 400 s, incident cordon at 500 s.
- `dm_low_ceiling` (hard): 55 m ceiling 300-1500 s.

flatland_rural (5, radio 3000 m):
- `fr_healthy` (standard): 8 drones (one per micro depot), long hauls, steady wind.
- `fr_battery_crunch` (hard): drain x1.5 from 300 s, one pad per depot.
- `fr_gale` (hard): wind ramps to 16 m/s from the west, 600-900 s, held until 2400 s.
- `fr_pad_outage` (hard): 10 drones on 8 pads + 3 public pads; `PAD-D1-1` out 300-1500 s, depot D3 out 600-1800 s.
- `fr_public_pads` (stress): D2, D4, D6 lose charging at 200 s for good.

harbour_metro_xl (1):
- `s10_scale`: 12 km, 8 depots, 30 drones (`max_drones 50`). AT-11 adds 6 public pads (24 depot pads) and runs QUORUM and STRICT. Tagged heavy (`RUN_HEAVY=1`).

industrial_port (6):
- `ip_healthy` (standard): 6 drones, 3-pad hub + three 1-pad spokes.
- `ip_radio_clutter` (hard): range 500 m, loss 0.02, crane clutter zones (x0.45, +15 %).
- `ip_urgent_burst` (hard): 10 P1 hospital jobs within 60 s at 400 s.
- `ip_hub_outage` (hard): hub D1 loses charging 500-1400 s.
- `ip_storm_front` (hard): wind to 11 m/s west (100-1400 s); drifting storm cell (+8 m/s) 300-1500 s.
- `ip_ceiling_60m` (hard): 60 m ceiling 200-1200 s.

island_archipelago (3, radio 2500 m):
- `ia_healthy` (standard): 8 drones, over-water legs, 8 m/s SW wind.
- `ia_ferry_ceiling` (hard): 50 m sea-fog ceiling 300-1500 s.
- `ia_gale` (stress): wind ramps to 16 m/s from 400 s; storm cell crosses from 800 s.

river_valley (4):
- `rv_healthy` (standard): 5 drones, one 5-pad hub, hills close the 28 m layer.
- `rv_radio_shadow` (hard): range 600 m, loss 0.02; valley-floor zone x0.35 +12 %, fully dark 600-900 s.
- `rv_ridge_storm` (hard): storm cell with a 45 m base drifts from 300 s; 12 m/s south wind from 200 s.
- `rv_hub_outage` (stress): `PAD-D1-1` and `PAD-D1-2` out 400-1300 s.

Outside the registry: `sim3d/eval_scenarios/faults_lock/fl_{a_clock_skew,b_latency,c_stall90,d_stall120}.yaml`
(Decision 27, run by `scripts/faults_lock.ts`). The AT-12 sweep scenario `dm_canyon_partition` is built in `src/eval`
(other agent's scope). Task files: `scenarios/tasks/{demo_tasks,burst_medical}.yaml`.

### 13.6 Tier gates (`suite.scenarios.ts`, 900 s window, `WINDOW_S`)
| Tier | Delivered | On time | Collisions | Structure hits | Drained | Tick p95 |
|---|---|---|---|---|---|---|
| tutorial | >= 5 | >= 95 % | 0 | 0 | 0 | <= 50 ms |
| standard | >= 5 | >= 80 % | 0 | not gated | 0 | <= 50 ms |
| hard | >= 3 | >= 50 % | <= 3 | not gated | <= 2 | <= 50 ms |
| stress | none | none | <= 10 | not gated | <= 10 | <= 50 ms |
In every tier: I1, I3, valid scripted ids / fault targets, every due fault fires without a `_failed` event, the same
event hash on two runs. The suite also asserts 3 to 6 scenarios per map (harbour_metro_xl exempt).

### 13.7 Acceptance checks (`acceptance.scenarios.ts`)
- AT-03: STRICT, partition >= 300 s, >= 20 jobs created during it, 0 duplicate deliveries, I1/I2/I3.
- AT-04: the isolated owner `zombie_stop`s **before** the origin depot's `lease_expired` (re-open by depot = task id
  prefix); a different drone claims next; the old owner never picks up.
- AT-06: over 8 seeds, kill the first carrier after 120 s, 10 s after its pickup; the origin depot logs `peer_failed`;
  exactly one `task_reordered`, not before the declaration; recovery median <= 30 s.
- AT-09: |drift| >= 10 000 ppm; no I1/I2/I3 break; 0 zombie pickups; > 5 delivered.
- AT-10: `replica_converged` <= 10 s after the heal; no `replica_not_converged`.
- AT-11: N = 30 for 1 h, QUORUM and STRICT: <= 120 msgs/drone/min (beacons excluded); tick p95 <= 50 ms.

---

## 14. Systems under test (`systems.ts`), short
`pact` (default; radio map on), `pact_fixed_lease` (P2P, radio map off: the pre-Decision-22 PACT), `pact_nofence`
(P2P minus the depot epoch fence; eval only), `central_full` (hub never fails), `central_hub_loss` (hub killed by
`kill_service`), `greedy_nearest`, `cbba_plain` (auction without fencing), `leader_elect` (Raft hub replacement; eval only).
`isP2P`: pact, pact_fixed_lease, pact_nofence. `isFenced`: all but cbba_plain and pact_nofence (I1/I3 gated only for these).
Baselines run on the same `Network` (latency/partitions apply to their HEARTBEAT/CLAIM), but read/write the global `TaskBoard`.

---

## 15. Tough Q&A (with precise answers)

**Q1. What is the tick rate and what drives time?**
20 Hz: `SIM.dt = 0.05` s. `engine.time` advances by dt per tick. Nothing reads the wall clock in sim/agent logic. Each node
also has a `LocalClock` (drift in ppm) used by the P2P layer.

**Q2. How do you prove determinism?**
The run is a pure function of scenario + seed: seeded mulberry32 streams (world seed+1..+6, workload seed+11, network
`seed ^ 0x6e657477`), fixed step, sorted iteration, gossip phases from an FNV hash of the id. AT-01 / the suite hashes
the JSONL event log (FNV-1a 32-bit) twice and requires equality. World generation is pinned by `golden.test.ts`.

**Q3. Why can a stale owner never pick up a parcel (I3)?**
Two independent fences. (a) Timing: the owner stops at `lastConfirmedWrite + lease` (20 s) on its own clock; the
origin depot re-opens only after `seenAt + lease*1.02 + 2` (22.4 s). It cannot have seen the write before it was made,
and 2 % plus 2 s covers drift (AT-09 runs 1 %). (b) Arbitration: only the depot writes PICKED_UP, and only for the owner
of the current epoch; a stale epoch gets `TASK_TAKEN stale_epoch`, and a second request after a grant gets `already_picked_up`.

**Q4. Why only the depot re-opens? Couldn't any observer do it?**
The merge compares epoch first. A re-open at e+1 by a replica that never saw the pickup at e would out-rank PICKED_UP
and re-dispatch an airborne parcel. One re-opener that acknowledged every renewal it saw keeps owner-stops-first sound.
The symmetric rule broke I3 in 673 of 2 000 property trials; the single-writer rule had 0 unsafe in 6 000.

**Q5. Who confirms a lease renewal?**
Only the origin depot, through `acks {task: [epoch, renew]}` in its status record (published every 1 s and gossiped).
The owner's lease clock restarts from the time it **wrote** the newest acknowledged renewal.

**Q6. Two drones on opposite sides of a partition claim the same task. What happens?**
Both write CLAIMED at the same epoch e+1. After the heal the merge keeps the lower owner id; the other drone logs
`duplicate_resolved {stage: pre_pickup, reason: outbid}` and drops it. If the loser reached the depot first, the depot
(which merges the carried record) refuses it as `not_owner` once it knows the winner, or grants it if it only knew the
loser. Then the winner is refused (`already_picked_up`), and the grant memory plus fence keep the grant. Under STRICT/QUORUM
the minority side usually cannot claim at all.

**Q7. Exactly what does QUORUM count?**
`|reachable ∩ knownFleet| * 2 > |knownFleet|`. `reachable` = me + drones whose gossiped status with a newer seq arrived
within 3 s (relays count, depots excluded). `knownFleet` = the configured roster minus drones I declared failed. There is
no recency horizon, so a side partitioned at boot is still a minority.

**Q8. What does STRICT require?**
A live lease for the task's 500 m hex shard (`now - shardSeenAt <= 32.6 s`, holder not null), held by a drone in my
`reachable` set. Shard leases are granted by the shard's catchment depot to drones of that depot (30 s, renewed every 10 s).

**Q9. What is OPTIMISTIC_BOUNDED's bound?**
Without quorum, a drone may hold at most `MAX_OPTIMISTIC = 1` claim made without quorum, and only for priority >= 2
tasks. Priority-1 tasks need quorum.

**Q10. Can a drone claim a task if its depot is unreachable?**
No. `claimable`/`claim` require the origin depot's status within 3 s (direct or relayed), for every policy.

**Q11. How is a drone declared failed? Isn't silence ambiguous?**
Silence alone is not enough within the endurance bound. DECLARED_FAILED needs DISTRESS, or >= 2 observers (depots
included) that each *expected* to hear it (all its possible positions within 0.8 x the static-map expected range),
reporting UNREACHABLE within 10 s with no alive evidence since; or 60 s of silence **and** past its published endurance
(about 2400 s at full battery). A drone that flew out of range or into a mapped shadow gets no votes.

**Q12. What happens to the parcel of a killed carrier?**
The origin depot, on its own declaration, writes ABORTED (same epoch) and exactly one replacement `<id>:r1`:
UNASSIGNED, epoch+1, priority 1, fresh deadline `now + max(60, original window)`, pushed urgently. If the original later
shows DELIVERED (the carrier was alive), the replacement is cancelled. Baselines do the same after `SIM.tFailed = 60` s.

**Q13. Do the drones depend on the depots? Isn't that centralised?**
Depots are local resources and single writers for their own tasks only: intake, pickup arbitration, re-open,
abort/replace, shard leases for their catchment. No node assigns work; drones pick tasks by auction. The backhaul is a
transport between depots, not a coordinator. A depot outage blocks only that depot's tasks (no claims without its status).

**Q14. What are the message types and their rough cost?**
HEARTBEAT (10 Hz beacon), CLAIM, GOSSIP_DELTA, GOSSIP_DIGEST, PICKUP_REQ, PICKUP_GRANT, TASK_TAKEN, SHARD_LEASE,
PROBE, PROBE_ACK, DISTRESS (+5 Raft types for leader_elect). Size proxy = JSON payload length. Budget 120 msgs/drone/min
excluding beacons (AT-11). Gossip min period was raised to 1 s for that budget.

**Q15. How does the CRDT merge work and why does it converge?**
A task record is the max under a total order `(epoch, rank, owner asc with null last, renew)`, so merge is a join:
commutative, associative, idempotent. Status is LWW by seq, shard leases LWW by (epoch, renew), tombstones a G-set.
Delta push (epidemic relay) plus digest anti-entropy (5 s cadence, 1 s while diverged, 2 named answerers) converges
after heal. AT-10 requires <= 10 s.

**Q16. Why does DELIVERED beat ABORTED?**
Both are terminal (rank 4). The merge key uses 4.5 for DELIVERED so a real delivery wins a race with an abort of the
same epoch (e.g. a carrier declared failed that actually delivered).

**Q17. How is safety independent of the network (I4)?**
`computeAvoidance` uses radio neighbours **plus** `Percept.sensed` (true positions within 45 m from on-board sensing).
It imports nothing from `src/p2p` or `src/net`. Give-way: higher avoidance priority keeps course; ties go to the lower
id; unheard-but-sensed drones get my own priority so the id tie-break decides. Conflict = CPA within 6 s closer than 10 m.

**Q18. What guarantees the energy reserve (I5)?**
`scoreTask` rejects a task unless `battery >= pessimisticNeed + soc_reserve*100`. The need covers pickup, delivery and
the return to the home pad, plus hover margins, all x1.15. The same function filters for central and greedy baselines.
Checked by the "drained batteries" tier gate.

**Q19. What's "planned silence"?**
Decision 22. Drones learn a CRDT radio-shadow map (dark = no depot status within 3 s). An owner about to fly through a
forecast shadow announces a longer lease (up to 90 s) in its claim/renewal, so the depot does not re-open a job whose
owner is alive but shadowed. False re-opens fell 56 % on dm_canyon_shadow. The cost: a real death in a shadow is detected
later (up to 93.8 s). `pact_fixed_lease` is the ablation without it.

**Q20. What happens on a clock-drift fault?**
`LocalClock.setDrift(ppm, now)` rebases: local time stays continuous and monotonic, and the rate becomes `1 + ppm*1e-6`.
Only protocol timers (lease, gossip, detector) use it. AT-09 runs +10 000 ppm (1 %) with a 60 s link loss and checks I1/I2/I3.

**Q21. Do latency and loss affect the baselines too?**
Yes. Every system runs on the same `Network`. Baselines' HEARTBEAT/CLAIM travel with latency/loss/partitions; only the
board is global (atomic) for them.

**Q22. What's the claim window and why that value?**
`max(0.5, latency_hi + dt)` = 0.85 s with [50, 800] ms latency. The later of two concurrent bidders always hears the
earlier CLAIM inside its window.

**Q23. Which policy knobs in the YAML are ignored?**
`policy.bundle_len` and `policy.shard_m` are in the schema and defaults but not read (the shard grid hard-codes 500 m;
bundles are B = 1). Several legacy `SIM` constants (`drainFlying`, `drainHover`, `reserve`, `commRange`, `orderInterval`,
`maxOpenOrders`) are unused or overwritten.

**Q24. Is DISTRESS used?**
It is implemented and unit-tested (`onDistress` -> immediate, sticky DECLARED_FAILED), but the engine never makes a
drone send it. `kill_drone` is a silent disappearance, so declarations in sims come from the quorum path.

**Q25. What if a depot never answers a PICKUP_REQ?**
Resend every 2 s. After `min(lease_s, 20 s)` without an answer the drone gives up (`pickup_timeout`, treated as
TASK_TAKEN). A late grant is then ignored, and zombie-stop rules apply.

**Q26. Is the fleet size what the scenario says?**
It is at most one drone per pad. `s0_healthy` asks for 12 drones on 6 pads and flies 6 (`fleet_capped`, Decision 5).

---

## 16. Pointers for "where is X?"
- Bid weights: `src/sim/config.ts` `SIM.w`; score: `AgentCoordinator.ts:206`.
- Lease constants: `src/p2p/ownership.ts:33` (`DEFAULT_LEASE_PARAMS`), `src/p2p/contracts.ts` (`P2P_DEFAULTS`).
- Merge order: `src/p2p/replica.ts` (`keyRank`, `compareTaskKey`, `compareTaskRecord`).
- Depot arbitration: `ownership.ts:206 depotPickup`, `DepotNode.ts:280 onPickupReq`.
- Zombie-stop: owner `P2PNode.ts:247 preStep`; controller `LocalAgentController.ts:107`; depot re-open `DepotNode.ts:231-242`.
- Policies: `ownership.ts:426-488`; FleetView `P2PNode.ts:753`.
- Failure detector: `failure.ts`; votes `P2PNode.ts:641 stepHealth`, `DepotNode.ts:353 stepFailures`; expectation `node.ts expectsToHear`, engine `SimulationEngine.ts:344`.
- Network: `src/net/Network.ts flush()` (loss/latency/backhaul), `advance()` (windows).
- Tick order: `SimulationEngine.ts:908`. Safety metrics: `:1185`. Event hash: `:1279`.
- Avoidance: `PathPlanner.ts:442 computeAvoidance`.
- Scenario defaults/validation: `src/scenario/defaults.ts`, `src/scenario/load.ts:81`.
- Acceptance checks: `src/scenario/acceptance.scenarios.ts`; tier gates: `src/scenario/suite.scenarios.ts`.
- Design doc: `docs/P2P_DESIGN.md`; decisions: `docs/DECISIONS.md` (10 sensing, 19 roster/QUORUM, 20 backhaul, 22 planned silence, 25 nofence, 26 leader_elect, 27 faults_lock).
