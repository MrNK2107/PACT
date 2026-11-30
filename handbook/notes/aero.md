# AeroPACT (aeropact/) — teammate onboarding notes

Scope: the ROS 2 Jazzy + Gazebo Harmonic + PX4 v1.16 SITL implementation of PACT, in `aeropact/` of the
PACT repo. All paths below are relative to `aeropact/` unless they start with `PACT/` (the repo root).
Everything here was read from the code and docs on branch `deck-final-kpit-sparkle`; where a number comes
from a notes file rather than code, the source is named.

> Status line to repeat to anyone: **simulation only.** AeroPACT runs real PX4 autopilot firmware, but in
> SITL. Nothing has flown. Every doc says "not certified for flight" (`README.md`, `AGENTS.md` rule 8,
> `docs/HARDWARE_DEPLOYMENT.md`).

---

## 0. One-paragraph summary

A fleet of delivery drones shares out jobs, charges, and recovers from failures with **no central
controller**, and stays correct when the radio partitions. Each drone runs a *coordinator* (CRDT replica +
gossip, phi-accrual failure detector, fenced leases with acknowledged renewals, partition policy, CBBA-style
bundle auction, mission state machine), a *flight manager* (`FlyRoute` action server), and an independent
*safety supervisor*, all as `rclcpp` lifecycle components in one component container per drone (its
"companion computer"). Depots are peers that also hold replicas and physically arbitrate parcels (fencing
token check). The algorithms live in a ROS-free C++ library (`aeropact_core`). Physics: Gazebo Harmonic
(MulticopterMotorModel + MulticopterVelocityControl), a fast point-mass "kinematic" backend, or PX4 SITL x500
airframes over uXRCE-DDS. Transport: a simulated radio medium, or real UDP multicast through
`aeropact_radio` bridges with HMAC-SHA256 (or per-node Ed25519) authentication and a replay window.

---

## 1. Repository map

```
aeropact/
  README.md  AGENTS.md  Makefile  LICENSE (Apache-2.0)  ruff.toml  mypy.ini  requirements-dev.txt
  NIGHT_RUN_NOTES.md  SESSION_NOTES_2026-10-23.md      # status logs
  docs/  ARCHITECTURE.md DECISIONS.md (D-1..D-33) EVALUATION.md SCENARIOS.md PX4_SITL.md
         OPERATIONS.md HARDWARE_DEPLOYMENT.md  img/ (3 plots)
  docker/Dockerfile   .devcontainer/devcontainer.json
  ci/core/CMakeLists.txt  ci/core/merge_oracle.cpp      # ROS-free build of core + px4 logic + codec
  tests/  conftest.py  test_crdt_merge_hypothesis.py (8)  test_eval_properties.py (10)
  tools/  plot_results.py   px4/ (fetch/build/smoke/distributed_sitl/versions.env)   wsl/ (job scripts)
  results/ summary.md results.csv (90 rows) pareto.png recovery_cdf.png messages.png
  src/ 12 colcon packages:
    aeropact_interfaces  aeropact_geometry  aeropact_core  aeropact_safety  aeropact_agent
    aeropact_depot  aeropact_baselines  aeropact_sim  aeropact_eval  aeropact_px4  aeropact_radio
    aeropact_bringup
```

Root integration: `PACT/Makefile` has `gz-build / gz-test / gz-scenarios / gz-scenarios-px4 / gz-demo /
gz-bench` that forward to `aeropact/Makefile` (root `AGENTS.md`). CI lives at the root:
`PACT/.github/workflows/aeropact.yml`. AeroPACT was merged into the PACT repo with full history via
`git subtree` (`PACT/NIGHT_NOTES_2026-10-31.md`); the old standalone `projects/aeropact` is a stale copy.

Rough size: ~16.5k lines of C++/Python in `src/` (`wc -l`); the largest file is
`src/aeropact_agent/src/coordinator_node.cpp` (2084 lines).

---

## 2. Package by package

Dependency direction (simplified): `interfaces`, `geometry` ← `core` ← `agent` (conversions) ← `depot`,
`baselines`; `safety` depends only on `geometry` + `interfaces` (+ ROS msgs, yaml-cpp); `px4` depends on
`px4_msgs` (optional); `radio` on OpenSSL; `sim` on core/geometry; `eval` is Python; `bringup` is launch/YAML.

### 2.1 aeropact_interfaces (IDL)

`src/aeropact_interfaces/{msg,srv,action}`. 26 messages, 4 services, 1 action (`CMakeLists.txt`).

Messages that travel on the radio (inside `RadioFrame`):
| msg | key fields |
|---|---|
| `RadioFrame` | `VERSION=1`; `TYPE_GOSSIP_DELTA=1, HEARTBEAT=2, PROBE=3, PROBE_ACK=4, DISTRESS=5, SUSPICION=6, PAD_REQUEST=7, PAD_RESPONSE=8`; `version, type, src, dst ("*" broadcast), seq, sig` (stub string, "assumption T6") and one bounded `[<=1]` array per payload type; exactly one populated. Receivers drop newer major versions and ignore unknown types (NFR-3). |
| `GossipDelta` | `replica_version, full_sync, tasks[], drones[], pad_adds[], pad_removes[] (tags), shard_leases[]` |
| `Heartbeat` | `node_id, seq, is_depot, position, soc, health, max_endurance_s` + parallel ack arrays `ack_task_ids/ack_epochs/ack_lease_seqs` and `ack_shard_ids/ack_shard_epochs/ack_shard_lease_seqs` (lease-renewal acknowledgements, I3) |
| `Probe` / `ProbeAck` | indirect probing: `requester, target, nonce` / `responder, heard_recently, last_heard_age_s` |
| `Distress` | `drone_id, reason, position, carrying_task_id` |
| `Suspicion` | `observer, target, level (SUSPECT=1, UNREACHABLE=2), last_heard_age_s, last_position, last_soc, physical_evidence` |
| `PadRequest` / `PadResponse` | `OP_RESERVE=0 / OP_RELEASE=1, request_id, eta, duration_s, pad_id` / `granted, pad_id, pad_position, retry_after_s, reason` |

Replicated state:
| msg | notes |
|---|---|
| `TaskRecord` | `task_id "<depot>:<hlc>:<nonce>"`, `origin_depot, pickup, drop, priority (1 urgent..3), deadline, weight_kg, shard "H-q-r"`, `state` (UNASSIGNED 0, CLAIMED 1, COMMITTED 2, PICKED_UP 3, ABORTED 4, DELIVERED 5), **`epoch`** (fencing high-water mark, max-merged, I2), **`claim_epoch`** (fencing token of this version), `owner, bid, lease_ttl, lease_seq, created_at, replaces, abort_reason` |
| `DroneState` | LWW by `(drone_id, seq)`; HEALTH_*, MODE_* (CONNECTED/DEGRADED/PARTITIONED/SOLO), ACTIVITY_* (IDLE..LANDED, 10 values) |
| `PadReservation` | OR-set element: `tag "<drone_id>:<seq>"`, pad, depot, drone, window, epoch |
| `ShardLease` | `shard_id, holder, epoch, lease_seq, lease_ttl` |

Local/observability: `SafetyStatus` (ACTION_NOMINAL 0, AVOID 1, HOLD 2, RTL 3, LAND_NEAREST 4, LAND_NOW 5,
DISARMED 6, AUTOPILOT 7; `veto_active, armed, soc, min_separation_m, geofence_ok, command_fresh`),
`CoordinatorStatus` (mode, activity, policy, bundle, `task_digest` for I6, peers `PeerInfo[]`,
reachable/known members, frame counters, `local_clock`, `clock_drift_ppm`), `PeerInfo` (ALIVE/SUSPECT/
UNREACHABLE/DECLARED_FAILED, phi, age), `FleetEvent` (`stamp` sim time, `agent`, `type`, `data` JSON
string), `ProximityContact`/`ProximityArray` (relative pos/vel, "transponder/ranging, independent of the
mesh"), `AutopilotStatus` (LINK_DISCONNECTED 0, STANDBY 1, ARMING 2, OFFBOARD 3, AUTOPILOT_OVERRIDE 4,
DISARMING 5, TERMINATED 6; armed, landed, failsafe, preflight_ok, nav_state, eph/epv, autopilot_battery,
arm_attempts, commands_rejected), `PadOccupancy` (D-31), `PayloadEvent`, `AirspaceRestriction(Array)`,
`Assignment(Array)` (central baseline uplink).

Services: `RequestPickup` (req `task_id, drone_id, epoch` = requester's claim_epoch; resp `RESULT_GRANT 0,
TASK_TAKEN 1, STALE_EPOCH 2, NOT_AT_BAY 3, UNKNOWN_TASK 4, DEPOT_OFFLINE 5`, `record`), `ReserveBay`
(`granted, bay_id, position, retry_after_s`), `SubmitOrder` (drop or drop_id, priority, deadline_offset_s,
weight, optional task_id → accepted, task_id), `InjectFault` (`type`, JSON `args`).

Action: `FlyRoute` goal `waypoints[], cruise_speed, acceptance_radius, terminal (HOVER 0 / LAND 1),
purpose`; result `success, code (REACHED 0, CANCELED 1, TIMEOUT 2, SAFETY_ABORT 3, INVALID 4),
final_error_m`; feedback `waypoint_index, distance_remaining_m, eta_s`.

### 2.2 aeropact_geometry (header-only C++)

`include/aeropact_geometry/geometry.hpp`: Vec2/Vec3, polygons, bounds, `dist_xy`, `segment_intersects_polygon`,
`clamp_xy`. Shared by core and safety (so safety does not need core). 5 gtests.

### 2.3 aeropact_core (C++, no ROS headers)

Rule (`AGENTS.md` 2): no ROS headers, deterministic, seeded RNG, ordered containers (`std::map`), no wall
clock. Built standalone by `ci/core/CMakeLists.txt`.

| File | What it does |
|---|---|
| `types.hpp` | `Task`, `TaskState`, `state_rank`, `progress_class` (0 pre-pickup, 1 picked up, 2 aborted, 3 delivered), `DroneInfo`, `PadReservation`, `ShardLease`, `PartitionPolicyKind {kStrict, kQuorum, kOptimisticBounded}` |
| `merge.hpp/.cpp` | `compare_task_versions`: lexicographic on (progress class, claim_epoch, state rank, bid, **lower owner id wins**, lease_seq, state code, lease_ttl, abort_reason, then immutable intake fields so the order is total). `merge_task` = winner with `epoch = max(a.epoch, b.epoch, out.claim_epoch)`. `drone_newer` = higher seq. `compare_shard_leases` = (epoch, lease_seq, lower holder, ttl). |
| `replica.hpp/.cpp` | `FleetReplica`: tasks (join), drones (LWW seq), pad reservations (OR-set by tag), shard leases (LWW order above), tombstones (G-set of pruned ids). Per-entry `changed_at` version gives O(entries) `delta_since(v)`; `full_state()` for anti-entropy; `prune()` (terminal retention 300 s, tombstones 3600 s); `task_digest()` over id/state/epochs/owner/bid (excludes lease_seq, D-20). `TaskEntry.observed_local` = local time the lease identity last changed (used for observer timeout). |
| `ownership.hpp/.cpp` | `OwnershipManager` (fenced leases). Defaults: `lease_ttl 20 s, renew_period 5 s, drift_margin 0.02, grace 2 s, t_commit 3 s, use_leases true`. `claim()` takes a new `claim_epoch = max(epoch, claim_epoch)+1` **unless outbidding a CLAIMED task of another owner** (then the epoch is kept and the higher bid wins at equal claim_epoch). `due_renewals()` bumps `lease_seq` every renew period (pre-pickup, non-sticky only), keeps ≤ 8 pending. `on_ack()` (ack for seq k acks all ≤ k). `evaluate()` advances `valid_from` to the send time of the newest renewal whose ackers satisfy the policy. `lease_valid(now) = now < valid_from + ttl` (or sticky / leases disabled). `lapsed()`, `lost()` (replica shows another owner or claim_epoch), `commit_ready()` (CLAIMED ≥ t_commit, confirmed once, valid). `mark_sticky()` after pickup. `foreign_expired()` → `reopen()` records for others' CLAIMED/COMMITTED tasks unseen for `ttl*(1+margin)+grace`. `reopen()` = UNASSIGNED with new epoch. `adopt()` for hub-assigned tasks (central baseline, no new token). |
| `partition_policy.hpp/.cpp` | `MembershipView {self, known, reachable, shard_holders}`, `majority() = known/2+1`. `StrictPolicy`: claim new only if the task's shard holder is reachable; lease confirmed by majority **or** the shard holder's ack (or self is holder). `QuorumPolicy`: claim new iff reachable ≥ majority; confirmed by majority. `OptimisticBoundedPolicy(max)`: claim if majority, or reachable shard holder, or (priority > 1 and optimistic_in_flight < max); `lease_confirmed` always true; `is_optimistic_claim` when neither majority nor reachable shard holder. |
| `failure_detector.hpp/.cpp` | Phi-accrual. Config: `phi_suspect 5, phi_unreachable 9, window 32, min_std 0.5 s, acceptable_pause 1 s, failure_quorum 2 (incl. self), quorum_min_age 60 s, probe_fanout 2, probe_interval 3 s, probe_interval_unreachable 20 s, indirect_alive 6 s, endurance_margin 30 s, use_indirect_probing, partition_aware true, naive_timeout 30 s`. `phi = -log10(0.5*erfc((t-mean)/(std*sqrt2)))` with `t = now - last - acceptable_pause`. Transitions in `update(now, probes, majority_view)`: SUSPECT if phi>5; UNREACHABLE if phi>9 and no indirect "heard recently" in the last 6 s; DECLARED_FAILED on distress, or `endurance_bound` (silence > peer's advertised max_endurance + 30 s), or (partition-aware) quorum of ≥2 observers' UNREACHABLE votes (<60 s old) **and majority_view** **and** (physical evidence or silence ≥ 60 s); non-partition-aware ablation: own 30 s timeout. Depots are never declared by quorum/timeout. Evidence = health FAILED, soc < 0.08, or vertical speed < −3 m/s. A heartbeat after declaration revives (`"revived"`). `reachable()` = ALIVE or SUSPECT peers + self. |
| `auction.hpp/.cpp` | CBBA bundle phase. Weights: priority 120, distance 0.06/m, energy 150/SOC, lateness 1/s, risk 40 per NFZ crossing, pad_contention 25. `bundle_len 3`, `handling_time 15 s`. `score_insertion` = `w_pri(4−prio) − w_dist·Δdist − w_energy·ΔSOC − w_late·Δlateness − w_risk·crossings − w_pad·contention`; infeasible if over payload or the pessimistic energy rule fails. `build_bundle` greedy insertion; the bundle head (task being flown) never moves; a CLAIMED task by someone else is only bid on if `s > c.bid` strictly; ties by lower task_id. Estimates use straight lines with a 1.25× detour per NFZ crossing. |
| `energy.hpp/.cpp` | `P = hover 230 W + 1.2·v² + 55 W/kg·payload` (+90 W climbing); `battery_wh 60, cruise 10 m/s, climb 2.5 m/s, reserve_soc 0.20, pessimism 0.15, soc_sigma 0.05, consumption_factor` (online calibration). `feasible(soc, req, to_pad)`: `soc − 0.05 − 1.15·(req+to_pad) ≥ 0.20` (I5). `max_endurance_s` = hover at 90 % power until empty. Wind changes airspeed / ground speed. |
| `route_planner.hpp/.cpp` | 2.5-D: 8-connected A* on a 10 m raster per cruise altitude, obstacles = active NFZs covering the layer + buildings taller than layer − 8 m clearance, inflated 12 m, 15 m boundary margin, line-of-sight shortcutting, rasters cached per (alt, airspace_version), ties by cell index. |
| `world_model.hpp/.cpp` | Loads `world.yaml` (depots with bays & pads, drop points, NFZs, buildings, bounds, `shard_size_m` default 150, wind); `set_restriction()` for dynamic NOTAMs bumps `airspace_version`. |
| `hexgrid.hpp` | Pointy-top axial hex grid, shard id `H-q-r`. |
| `task_ids.hpp` | `HybridLogicalClock` (ms of local clock + logical), `make_task_id(depot, hlc, nonce)`. |
| `clock.hpp` | `LocalClock(drift_ppm)`: `local = anchor + (1+ppm·1e-6)·(ref − anchor_ref)`; re-anchors on drift change; monotonic. Only lease logic uses it ("PRD 9.2 Clock.now_local"). |
| `json.hpp` | tiny JSON builder for event payloads. |

Tests (`src/aeropact_core/test`, gtest): merge_properties 6 (JoinLaws on 20k random triples, EpochMonotonic,
PickedUpBeatsConcurrentReopen, DeliveredIsAbsorbing, HigherBidWinsWithinEpochThenLowerId,
ReplicasConvergeUnderPermutationAndDuplication), ownership 8 (incl. `MinorityOwnerStopsBeforeMajorityReassigns`,
`ZombieStopHoldsUnderDriftProperty` = 300 random timelines with ±1 % drift), replica 8, failure_detector 11,
auction 6, route_planner 6, energy 5, partition_policy 3, clock 3, hexgrid 2, world_model 2.

### 2.4 aeropact_agent (C++ lifecycle components)

Three components registered with `rclcpp_components_register_node` (`CMakeLists.txt`):
`aeropact::agent::CoordinatorNode` (exe `coordinator`), `FlightManagerNode` (`flight_manager`),
`LifecycleManagerNode` (`lifecycle_manager`; plain `rclcpp::Node`, not lifecycle). Plus shared library
`aeropact_conversions` (`conversions.hpp/.cpp`: core ⇄ msg) used by depot and baselines, and `mission.cpp`
(`build_leg`: climb to layer → planner route → vertical end; `cruise_layer = base + (index mod layers)·spacing`).

**CoordinatorNode** (`coordinator_node.cpp`). Node name `coordinator`, in namespace `/<id>`.

Parameters (defaults): `drone_id A01, world_file, fleet_roster[], depot_ids[], home_pad,
allocation_mode pact (pact|cbba_plain|greedy_nearest|central), partition_policy QUORUM, bundle_len 3,
tick_hz 10, auction_period_s 2, gossip_period_s 1, full_sync_period_s 10, heartbeat_period_s 1,
lease_ttl_s 20, renew_period_s 5, drift_margin 0.02, grace_s 2, t_commit_s 3, shard_lease_ttl_s 30,
max_optimistic_claims 2, use_shard_leases, use_charging_penalty, use_indirect_probing, clock_drift_ppm 0,
capacity_kg 2, cruise_speed_mps 9, cruise_alt_base_m 32, cruise_alt_spacing_m 6, cruise_layers 4
(→ layers 32/38/44/50 m, D-7), handoff_hover_agl_m 3, drop_hover_agl_m 4, drop_dwell_s 3,
min_takeoff_soc 0.35, park_soc 0.97, battery_wh 60, hub_timeout_s 5, phi_suspect 5, phi_unreachable 9,
failure_quorum 2, naive_failure_timeout_s 30, seed 1`. `clock_drift_ppm` can be changed live (parameter
callback re-anchors the clock).

Mode switches in `on_configure`: `use_leases` only for `pact`; `partition_aware` FD for `pact` and
`central` (D-22: cbba_plain / greedy use naive 30 s timeout); shard leases only for `pact`;
`greedy_nearest` forces bundle_len 1.

Topics / services (relative names resolve under `/<id>`):
| Direction | Name | Type | QoS |
|---|---|---|---|
| pub | `radio/tx` | RadioFrame | depth 200, best effort |
| sub | `radio/rx` | RadioFrame | depth 200, best effort (pushed to an inbox deque, processed in tick) |
| sub | `odom` | nav_msgs/Odometry | SensorDataQoS |
| sub | `battery` | sensor_msgs/BatteryState | 5 |
| sub | `safety/status` | SafetyStatus | 10 |
| sub | `/airspace/restrictions` | AirspaceRestrictionArray | 1, reliable, transient_local |
| pub | `status` | CoordinatorStatus | 5 (1 Hz) |
| pub | `/fleet/events` | FleetEvent | 500, reliable |
| pub | `/sim/payload` | PayloadEvent | 50, reliable |
| action client | `flight/fly_route` | FlyRoute | |
| srv clients | `/depots/<D>/request_pickup`, `/depots/<D>/reserve_bay` | | |
| srv | `~/inject_fault` (= `/<id>/coordinator/inject_fault`) | InjectFault: `clock_drift {ppm}`, `distress`, `radio_silence` | |
| central only | sub `/hub/assignments`; pub `/hub/telemetry` (DroneState), `/hub/task_updates` (TaskRecord) | | |

`tick()` at 10 Hz on simulation time (`rclcpp::create_timer` with node clock): `fleet_now = now()`,
`local_now = clock_.now(fleet_now)`, then:
1. `process_inbox()` — drop own/newer-version/not-for-me frames; dispatch gossip → `replica_.apply`
   (records acks for leased foreign tasks & shard changes, sets `urgent_` on a new priority-1 open task),
   heartbeat → `fd_->heartbeat` + `own_->on_ack` + shard ack bookkeeping, probe → reply ProbeAck
   (`heard_recently` if < 3 s), probe_ack, distress, suspicion (UNREACHABLE votes), pad_response.
2. `update_membership()` — FD update with `majority_view = view_.has_majority()`, emit `PEER_STATE`,
   broadcast `Suspicion` on UNREACHABLE, `on_declared_failed` (owner's PICKED_UP tasks → ABORTED
   `lost_in_flight`; CLAIMED/COMMITTED → reopen). Rebuild `MembershipView`: **known = roster drones not
   declared failed + all depot ids + self**; reachable = FD reachable ∩ known. Link mode CONNECTED (all) /
   DEGRADED (majority) / PARTITIONED (minority, >1) / SOLO.
3. `ownership_step()` — evaluate confirmations; lost tasks → `TASK_LOST` + bundle repair (or
   `DUPLICATE_RESOLVED` + return parcel if carrying it); **zombie stop**: lapsed leases → `LEASE_LAPSED`,
   forget, abort if active; `reconcile_replacements()`; renewals; commits (`COMMIT`); in pact mode re-open
   foreign expired leases **only if `may_claim_new`** (D-5) → `LEASE_EXPIRED_REOPEN`.
4. `shard_step()` — renew/confirm (majority) held shard leases, drop lapsed (`SHARD_LEASE_LAPSED`); every
   2 s, only with a majority and only if this is the lowest-id reachable roster drone, acquire leases for
   shards with UNASSIGNED tasks and no valid holder (`SHARD_LEASE_ACQUIRED`).
5. `allocation_step()` — every `auction_period_s` or immediately when `urgent_` (REQ-AUC-003), if
   `can_take_work()` (health OK, not override/landed/divert, battery ≥ 0.35). Candidates = UNASSIGNED or
   contestable CLAIMED, gated by `policy_->may_claim_new` in pact mode, skipping replacements whose original
   was delivered. Greedy mode picks nearest. Otherwise `auction_->build_bundle` and `claim()` each bid
   (`CLAIM` event; baselines write COMMITTED immediately).
6. `mission_step()` — `handle_safety()` (contingency actions RTL/LAND_NEAREST/LAND_NOW/AUTOPILOT →
   `SAFETY_OVERRIDE`, release pre-pickup work, parcel on board → ABORTED `safety_landing`, D-8),
   `calibrate_energy()` (consumption factor = 0.5·old + 0.5·clamp(observed/modelled, 0.5, 8)),
   `ENERGY_DIVERT` if SOC after reaching the divert pad (pessimistic) would be < 0.12 (pad = nearest not
   reserved by others, D-27), then the activity state machine.
7. `radio_step()` — heartbeat every 1 s (with all pending acks, then cleared); gossip every 1 s:
   `delta_since(last)` or full state every 10 s, sent only if non-empty; self status upserted only on
   meaningful change (moved > 10 m, activity/bundle/mode/health change, SOC Δ ≥ 0.02) or every 5 s.

Mission sequence (ARCHITECTURE §9, code `begin_task`/`on_leg_done`): release pad → fly to own **staging
point** (45 m from depot hand-off on a bearing from the id digits mod 8, on cruise layer) → `reserve_bay`
until granted (retry; release after 120 s of depot unavailable) → fly to bay + 3 m → **re-check lease**
(`ZOMBIE_STOP` if lapsed) → `request_pickup` with `epoch = claim_epoch` → on GRANT write PICKED_UP, mark
sticky → fly to drop + 4 m hover → dwell 3 s → write DELIVERED, publish payload release → next task or
park (radio `PadRequest` to nearest depots in turn, 900 s window).

`RadioFrame.sig` is filled with the literal `"stub"` by the coordinator (`frame()`); authentication is the
mesh bridge's job, not the coordinator's.

**FlightManagerNode** (`flight_manager_node.cpp`). Params: `rate_hz 20, max_accel_mps2 1.8,
max_climb_mps 2.5, max_descent_mps 2.5, final_descent_mps 0.5, lookahead_m 6, waypoint_radius_m 4,
position_gain 0.6, timeout_margin_s 90`. Subs `odom` (converts body twist to world using yaw),
`safety/status`, `autopilot/status` (land detector). Pubs `flight/cmd_vel_request` (TwistStamped, world
frame), `flight/arm_request` (Bool, transient_local). Action server `flight/fly_route`: one goal at a time,
new goal preempts; rejects empty waypoints / non-positive speed. Look-ahead tracking, speed limited by
stopping distance and corner angle, touchdown detection (from land detector when an autopilot is present,
D-23). Holds position between goals so the safety watchdog stays fed; after a cancelled goal holds where it
is, not at the cancelled end point (D-14); withdraws arm request during a contingency.

**LifecycleManagerNode** (`lifecycle_manager_node.cpp`). Params `node_names[], autostart true,
retry_period_s 2, on_ready_command ""`. Configures then activates every listed node **strictly in order**
via `<node>/change_state` clients, retries failed configures every 2 s, logs `LIFECYCLE` events, then
publishes latched `/system/ready = true` and runs `on_ready_command` (used to un-pause Gazebo with
`gz service -s /world/<w>/control ... pause: false`, D-16). Uses a **wall timer** on purpose (bring-up
before sim time flows). Services `~/startup`, `~/shutdown`.

Tests: `test_conversions` 3, `test_mission` 2.

### 2.5 aeropact_safety (C++, independent)

Component `aeropact::safety::SafetySupervisorNode` (`safety_supervisor_node.cpp`), logic in
`SafetySupervisor` (`supervisor.hpp/.cpp`), static fence in `Geofence` (`geofence.hpp/.cpp`, loads bounds,
static NFZs and safe landing sites from the world YAML once at configure; "never updated over the network").

Params: `drone_id, world_file, policy_file, home [x,y,z], rate_hz 20, ground_z 0`.
Subs: `odom` (SensorDataQoS), `battery`, `sensing/contacts` (ProximityArray), `flight/cmd_vel_request`,
`flight/arm_request` (transient_local), `autopilot/status`. Pubs: `cmd_vel` (geometry_msgs/Twist),
`enable` (Bool), `safety/status`, `/fleet/events` (`SAFETY_ACTION`, `ARMED`, `DISARMED`).

Policy (`config/safety_policy.yaml`, "pre-authorised contingency configuration", REQ-SAF-003):
geofence_breach RTL; soc_low (< 0.10) LAND_NEAREST; soc_critical (< 0.05) LAND_NOW; command_timeout HOLD,
escalating to RTL after 20 s; `link_loss: CONTINUE_COMMITTED` (informational, "the supervisor never reads
the radio"); max altitude 110 m, geofence margin 10 m, lookahead 2 s, max speed 14, climb/descent 3 m/s;
separation radius 9 m, vertical 5 m, horizon 6 s, consider range 70 m, landing_clearance 3 m; command
timeout 1 s; RTL altitude 60 m, speed 8 m/s.

`step()` precedence (latched by enum value; higher wins; contingencies latch until touchdown):
`AUTOPILOT (7)` (autopilot override, never contested) > `LAND_NOW` (endurance critical: time-to-empty from
the **measured discharge rate** < 1.3·time-to-land-here + 3 s; or SOC < 5 %) > `LAND_NEAREST` (time-to-empty
< 1.5·time to nearest safe site, or SOC < 10 %) > `RTL` (predicted geofence / static NFZ breach 2 s ahead,
or altitude > max; or watchdog escalation) > HOLD (mission command older than 1 s) > mission command.
Then envelope clamps; then "occupied landing spot" rule in every mode (no descent within 3 m above a parked
aircraft, D-27); then the **separation reflex** filters the result while airborne: deterministic search over
heading changes (0, ±0.35 … ±2.2 rad, π; right turns first), speed scales 1/0.6/0.3, and vertical escapes;
the **id tie-break** (lower id climbs, higher id descends; never descend below 6 m AGL) gives complementary
manoeuvres without communication. Contingency landings choose the nearest safe site no sensed aircraft
occupies, re-select at most every 5 s, reposition level within 40 m (D-28). Touchdown >1 s ends a
contingency and disarms; re-arm only on a fresh false→true request (D-14).

**Independence (I4)** is enforced by `test/test_independence.cpp`: scans `package.xml`, `CMakeLists.txt`,
`src/`, `include/` for the strings `aeropact_core`, `aeropact_agent`, `aeropact_depot`, `radio/rx`,
`radio/tx`, `RadioFrame`, `GossipDelta`, `CoordinatorStatus` (package.xml may name `aeropact_*` in prose
but not as `<depend>`). Its `package.xml` depends only on `aeropact_geometry`, `aeropact_interfaces`,
`geometry_msgs`, `nav_msgs`, `sensor_msgs`, `std_msgs`, `rclcpp*`, `yaml_cpp_vendor`. Inputs are all local:
odometry, battery, on-board proximity sensing (a sim stand-in for transponder/ranging, `aeropact_sim`
`ProximitySensorNode`, independent of the mesh radio), and the flight manager's requests. Dynamic airspace
restrictions are deliberately NOT in the safety fence (test `DynamicZonesAreNotPartOfTheStaticFence`);
they are a planning concern.

Tests: `test_supervisor` 16 (incl. `HeadOnConflictResolvedFromSensingOnly`,
`AutopilotTakeoverLatchesAboveEverythingAndDisarmsOnlyAfterLanding`,
`NeverDescendsOntoAParkedAircraftInAMissionLanding`, two closed-loop D-28 regressions
`EmergencyLandingAvoidsAPadAnotherVehicleIsLandingOn`, `EmergencyLandingSkipsAnOccupiedPad`),
`test_independence` 1.

### 2.6 aeropact_depot (C++)

Component `aeropact::depot::DepotNode` (node `depot`, namespace `/depots/<D>`). "Holds a replica, gossips
and heartbeats like a drone (so it relays state and acknowledges leases), and owns the depot's physical
resources ... It never assigns work." Timer 10 Hz.

Params: `depot_id D1, world_file, fleet_roster[], initial_assignments[] ("A01:D1-P1"), arbitration true,
handoff_radius_m 8, handoff_max_agl_m 8, gossip_period_s 1, full_sync_period_s 10, heartbeat_period_s 1,
forward_to_hub false, position_source odom|radio (D-25), pad_sensor_topic "" (D-31)`.

Interfaces: `radio/tx|rx`, `/fleet/events`, `/sim/payload` (hand-off attaches parcel), `/hub/orders` when
central, odom subscriptions per drone (position_source=odom) or positions from authenticated heartbeats
(radio), optional PadOccupancy sub; services `submit_order`, `reserve_bay`, `request_pickup`,
`inject_fault` (depot_outage, pad_outage).

Arbiters (`arbiter.hpp/.cpp`, unit-tested, 11 tests):
- `ParcelArbiter::request(known, task, drone, epoch)`: with arbitration off → always grant (models
  "whoever shows up gets a parcel"). Otherwise: unknown → UNKNOWN_TASK; already handed or not pre-pickup →
  TASK_TAKEN; `epoch < known->epoch` → **STALE_EPOCH**; grant only if (owner matches and claim_epoch
  matches) or the request's epoch is newer than the depot's known claim_epoch (the depot may lag gossip).
  One parcel per task id, ever.
- Before that, `on_pickup` requires the drone **physically at a bay** (within 8 m horizontally, ≤ 8 m above,
  and the bay free or held by it) → else NOT_AT_BAY.
- `PadArbiter`: one holder per pad, keep own pad, else first free powered unsensed-occupied pad (by id);
  freed from ground truth when the holder used it and left or never came within 300 s (D-18); sensor
  reports (D-31).
- `BayArbiter`: default 3 bays per depot (D-13); freed when the holder leaves after visiting or never uses
  it within 120 s.

Re-orders (REQ-FAIL-004): on merging an ABORTED task of its own origin (any reason except
`original_delivered`) the depot creates once `<id>-R` with `replaces`, epoch 0, same deadline, priority
`min(p, 2)`; if the original later shows DELIVERED, a pre-pickup replacement is aborted with
`original_delivered`.

### 2.7 aeropact_baselines (C++)

`aeropact::baselines::CentralPlannerNode` (node `central_planner`, ns `/hub`). Params `world_file,
period_s 2, cruise_alt_m 38, battery_wh 60, min_soc 0.35, stale_s 30`. Subs `/hub/orders`,
`/hub/task_updates` (same join as replicas), `/hub/telemetry`; publishes `/hub/assignments` (also its
liveness beacon). `assign_greedy()` (`global_assignment.cpp`): repeatedly the cheapest feasible
(drone, task) pair, same pessimistic energy rule. `kill_service: central_hub` = lifecycle deactivate →
`central_hub_loss`; drones finish what they hold and park. Drones in central mode `adopt()` assignments,
decline infeasible ones (`HUB_ASSIGNMENT_DECLINED`). 2 gtests.

### 2.8 aeropact_sim (C++ + Python)

Components (all in `/sim/sim_container` in scenario runs):
| Component | Role / key params |
|---|---|
| `RadioMediumNode` | The simulated mesh: subscribes every endpoint's `radio/tx` **as SerializedMessage** and republishes to every other endpoint's `radio/rx` without deserialising, subject to `ChannelModel`. Params `drone_ids, depot_ids, world_file, range_m 1500, base_loss 0.02, latency_min_s 0.05, latency_max_s 0.25, seed, stats_period_s 10, max_queue 50000`. Positions are ground truth. Service `/sim/radio/inject_fault` (partition, heal, link_loss, loss, asymmetric_link). Emits `RADIO_STATS`, `/diagnostics`. |
| `ChannelModel` (`channel_model.hpp/.cpp`) | **Range model**: drop beyond `range_m`; keep probability `(1−base_loss)`, multiplied beyond `0.7·range` by a linear fall-off to 0 at range; × (1−global loss) × (1−node loss) for src and dst. Uniform latency in [min,max]. Partitions by node groups (unlisted nodes isolated from listed groups), asymmetric one-way blocks, all with optional end time. `std::mt19937_64` seeded, always two draws per decision so a fault on one link does not shift other links' random streams. Single-hop (D-6); multi-hop state propagation comes from re-gossip. |
| `VehiclePlantNode` | Ground-truth battery (`BatteryModel`: hover 240 W, 1.3·v², 60 W/kg, climb 100 W, idle 4 W — deliberately different from the planner's 230/1.2/55/90), charging on powered pads (`charge_time_s 240`), payload mass from `/sim/payload`, motor cut on depletion or `kill_drone` (`/<id>/enable=false`, or on px4 `sim/motor_cut` → PX4 flight termination), ground-truth audit: COLLISION (`collision_radius_m 1`), NFZ_VIOLATION, GEOFENCE_VIOLATION, BATTERY_DEPLETED (with `airborne`), CRASH; publishes `/<id>/battery`, `/sim/pad_occupancy`. Service `/sim/plant/inject_fault`. |
| `ProximitySensorNode` | Every drone gets relative pos/vel of aircraft within 70 m at 10 Hz with 0.3 m / 0.2 m/s noise → `/<id>/sensing/contacts`. Independent of radio (I4). |
| `WorkloadGeneratorNode` | Poisson arrivals over demand-weighted drop points, priority mix, per-priority deadlines, scripted orders; calls the catchment depot's `submit_order` (falls back to any live depot, D-11). `urgent_job_burst` fault. |
| `FaultInjectorNode` | Fires the scenario `faults:` list at sim times by calling component services; `any_carrying` waits for a drone flying a parcel; `kill_drone` = plant motor cut + lifecycle deactivate of the coordinator (companion stops); airspace authority for `close_zone` (`/airspace/restrictions`, transient local); retries unavailable targets for 30 s then `FAULT_FAILED` (D-16). |
| `KinematicWorldNode` (separate process) | Same ROS interface as Gazebo (`/<id>/cmd_vel` body frame, `/<id>/enable` → `/<id>/odom`), point masses with first-order lag `tau 0.35 s`, accel ≤ 3 m/s², disabled airborne vehicles fall, `rate_hz 50`, `time_scale`, publishes `/clock`, waits for `/system/ready` (D-16). No building collisions (plant reports them). |

`scripts/generate_world.py` (748 lines, deterministic, seeded; `test_world_generator.py` 5 tests incl.
byte-identical output): builds a city on a road grid from `maps/{metro_district,compact_town,test_field}.yaml`,
writes per run `world/world.yaml` (planning map + `geodetic_origin`), `world.sdf`, `bridge.yaml`, roster,
resolved `scenario.yaml`. Gazebo quad = 4 `MulticopterMotorModel` + `MulticopterVelocityControl` +
`OdometryPublisher`, physics step 4 ms. `--backend px4` adds PX4 sensor systems, `spherical_coordinates`,
and `aeropact_x500` models (PX4 x500 + ground-truth odometry publisher). Film mode adds a camera model.
Models: `models/aeropact_quad`, `models/aeropact_x500`.

`bridge.yaml` (one `ros_gz_bridge parameter_bridge` for all vehicles): `/clock` GZ→ROS; gazebo backend:
`/<id>/odom` ← `/model/<id>/odometry`, `/<id>/cmd_vel` → `/<id>/gazebo/command/twist`, `/<id>/enable` →
`/<id>/enable`; px4 backend: only `/<id>/ground_truth/odom` ← `/model/<id>/odometry` (+ `/clock`); film:
`/film/image` and `/world/<w>/set_pose` (SetEntityPose).

Maps (`docs/SCENARIOS.md`): metro_district 1.2 km, 2 depots × 3 pads, tall core to 72 m, hospital helipad
zone, substation, closable stadium; compact_town 0.8 km, 2×2; test_field 0.7 km, 2×3 (acceptance tests).

Tests: `test_channel_model` 6, `test_battery_model` 3, `test_world_generator.py` 5.

### 2.9 aeropact_eval (Python)

Console scripts (`setup.py`): `event_recorder` (recorder.py: streams `/fleet/events` + `STATUS` samples of
each coordinator's digest/membership/bundle to `events.jsonl`; at `duration_s` sim time computes
`metrics.json` and exits, which shuts the launch down), `fleet_monitor` (RViz markers: drones coloured by
link mode, tasks by state, ownership lines, NFZs), `metrics <run_dir>`, `bench`, `film_director`.
Only `recorder.py` and `monitor.py` (and film) import `rclpy`; `eventlog`, `metrics`, `invariants`, `bench`,
`shots` are ROS-free.

Event schema: `{"t": sim s, "agent", "type", "data"}`. Metrics (`metrics.py`, `docs/EVALUATION.md`):
`on_time_rate` (eligible = deadline before run end; re-orders count toward the original job),
`completion_rate`, `duplicate_rate`, `duplicate_dispatches`, `median_redispatch_s`, `median_recovery_s`,
`failure_detection_s`, `msgs_per_drone_min`, `bytes_per_drone_min`, ground-truth safety counts,
`replacements_before_declaration`.

Invariants checked on every run (`invariants.py`): **I1** no job (root id, following `replaces`) delivered
twice unless `DUPLICATE_RESOLVED` logged; **I3** no `PICKUP_GRANT` to a drone after its own `LEASE_LAPSED`
for the same task and epoch; **I5** no `BATTERY_DEPLETED` with `airborne`; **M5** no COLLISION /
NFZ_VIOLATION / GEOFENCE_VIOLATION. I2 and I6 are replica properties covered by core property tests and
AT-10.

`bench.py`: scenario × system × seed one at a time, caches runs (an interrupted run is wiped and rerun, not
appended — a harness bug found by the first sweep, D-27), writes `results.csv`, `summary.md` (mean ± 95 % CI),
plots. Tests: `test_metrics` 6, `test_shots` 4, plus ament copyright/flake8/pep257.

### 2.10 aeropact_px4 (C++)

Builds full node only when the `px4_msgs` underlay exists (`~/.cache/aeropact/px4/ws`); otherwise builds
only logic + tests (CI does this with `--skip-keys px4_msgs`).

`aeropact::px4::Px4VehicleInterfaceNode` (node `vehicle_interface`, ns `/<id>`). Params: `drone_id,
geodetic_origin [lat, lon, alt], fmu_prefix fmu, status_topic_suffix _v1, setpoint_rate_hz 20,
link_timeout_s 1, command_timeout_s 0.5, stream_before_switch_s 1, retry_period_s 1, max_arm_attempts 15,
publish_battery false, termination_topic sim/motor_cut, frame_id map, payload_mechanism gripper,
payload_topic /sim/payload`.

PX4 side (uXRCE-DDS, QoS best effort / volatile / keep-last 5 on `out`): subs
`fmu/out/vehicle_status_v1`, `vehicle_global_position`, `vehicle_local_position`, `vehicle_attitude`,
`vehicle_land_detected`, `vehicle_command_ack`, `battery_status`; pubs `fmu/in/offboard_control_mode`,
`fmu/in/trajectory_setpoint`, `fmu/in/vehicle_command`. Fleet side: subs `cmd_vel` (heading frame) and
`enable` from the safety supervisor, termination topic, `/sim/payload`; pubs `odom`, `autopilot/status`,
optional `battery`, `/fleet/events` (`AUTOPILOT_LINK`, `PAYLOAD_COMMANDED/ACTUATED/FAULT`, rejections).

- Commands: `cmd_vel` → NED velocity `TrajectorySetpoint` + `OffboardControlMode` at 20 Hz; zeros when the
  fleet does not control the vehicle.
- **Odometry**: position from PX4's **global** estimate projected on the site WGS84 local tangent plane
  (ENU, `frames.hpp`, ECEF math), not PX4's local NED (spherical projection ~0.3 % east-scale error and a
  per-vehicle EKF origin); velocity from `vehicle_local_position` (NED→ENU); attitude FRD/NED→FLU/ENU. The
  fleet stack never sees ground truth on this backend.
- **`OffboardArbiter`** (`offboard_arbiter.hpp/.cpp`, ROS-free): `enable` is a request; stream setpoints
  for 1 s, then request OFFBOARD and ARM, retry every 1 s, report rejection after 15 attempts. If the
  autopilot leaves OFFBOARD on its own (failsafe, RC pilot, GCS RTL) → latch `AUTOPILOT_OVERRIDE`, never
  switch back; only a fresh enable after stand-down clears it. Disarm request while airborne → LAND (after
  3 s land-detect grace). An autopilot-made disarm (land detector `COM_DISARM_LAND`) is never undone without
  a fresh false→true enable (D-29). Motors cut only on explicit termination request (`kill_drone` →
  `VEHICLE_CMD_DO_FLIGHTTERMINATION` path), which wins. Velocity forwarded only in OFFBOARD.
- Payload (D-32): `VEHICLE_CMD_DO_GRIPPER` or `DO_WINCH` per airframe; PX4 `payload_deliverer` acks.

Config `config/px4_sitl.params` (becomes airframe `4901_gz_aeropact_x500`, which sources stock
`4001_gz_x500` then `param set-default`s the fleet values because PX4 drops a `param set` equal to the
firmware default): `COM_RC_IN_MODE 4` (no RC in SITL; SITE: keep RC on hardware), `NAV_DLL_ACT 0`,
`COM_OF_LOSS_T 1.0`, `COM_OBL_RC_ACT 3` (offboard loss → Return), `RTL_RETURN_ALT 60` (+4 m per instance),
`RTL_DESCEND_ALT 20`, `MPC_XY_VEL_MAX 12`, `MPC_Z_VEL_MAX_UP/DN 3`, `CBRK_FLIGHTTERM 0` (termination
allowed), `SIM_BAT_MIN_PCT 50`, `SIM_BAT_DRAIN 1800` (D-26).

`scripts/px4_sitl_instance.sh <inst> <id> <world> <dir> [params]`: starts PX4 instance `inst` attached to
the existing Gazebo model `<id>`, namespace `<id>` (topics `/<id>/fmu/...`), XRCE agent on UDP 8888,
ULogs in `<run_dir>/px4/<id>/log`. No root, no PX4 `make`.

Tests: `test_frames` 7, `test_offboard_arbiter` 10 (incl. `RandomisedSafetyProperties`,
`AutopilotDisarmIsNeverUndoneWithoutAFreshRequest`).

### 2.11 aeropact_radio (C++)

`aeropact::radio::MeshRadioBridgeNode` (lifecycle component, node `mesh_radio_bridge`), header-only node
in `include/aeropact_radio/mesh_radio_bridge_node.hpp`; codec in `frame_codec.hpp/.cpp`; tool
`fleet_keygen` (`src/fleet_keygen.cpp`).

Params: `node_id` (required, ≤ 64 chars), `auth hmac|ed25519`, `key_file`, `tx_key_id -1` (first key),
`private_key_file`, `public_keys_file`, `mode multicast|unicast`, `multicast_group 239.255.70.1`,
`port 47000`, `interface_address 0.0.0.0`, `multicast_ttl 1`, `multicast_loopback false`,
`peers ["host:port"]`, `diagnostics_period_s 1`.

How it works:
- Sub `radio/tx` (best effort 200): **only frames whose `src == node_id` leave** (`tx_foreign_src`
  counter otherwise). Serialise the RadioFrame to CDR (`rclcpp::Serialization`), wrap in an envelope,
  `sendto` the multicast group or each unicast peer.
- **HMAC mode** (D-24), datagram `"APF1" | key_id u16 | sender_len u8 | sender | counter u64 |
  payload_len u32 | payload | HMAC-SHA256(key, all before mac)[32]`, big-endian. 256-bit fleet key
  (`kMinKeySize 32`), key file lines `key_id:hex_secret`; two keys may be in service (rotation: deploy new
  id everywhere, switch `tx_key_id`, remove old). OpenSSL HMAC, constant-time compare.
- **Ed25519 mode** (D-30), `"APF2" | sender_len | sender | counter | payload_len | payload | sig[64]`,
  each computer signs with its own private key (`fleet_keygen --ed25519 <node> <file>`, mode 600) and
  verifies against the site roster `node_id:hex_public_key`; the bridge refuses to configure if its own
  roster entry doesn't match its private key. Modes don't cross-decode.
- **Counter / replay**: counter = wall-clock nanoseconds, strictly increasing (`CounterSource` bumps on
  ties / clock step-back), so no persistent state across reboots. `ReplayWindow`: per sender highest
  counter + 64-bit bitmap (IPsec-ESP style): accept each counter once, tolerate reordering within 64,
  reject older. Only authenticated envelopes reach the window.
- Receive thread (`poll` 100 ms) → decode/verify → skip own loopback → replay check → deserialise →
  **reject if `frame.src != envelope sender`** → publish on `radio/rx`.
- Counters on `/diagnostics` (`aeropact_radio/<id>`): `tx_ok, rx_ok, rx_bad_mac, rx_unknown_key,
  rx_replay, rx_malformed, tx_foreign_src, ...`; any rejection → WARN and `RADIO_AUTH_REJECT` event
  (rate-limited to one per 5 s).
- Trust model: HMAC = fleet membership only (a compromised member can impersonate others); Ed25519 = a
  compromised node speaks only as itself, revoked by deleting one roster line. Counter uses wall clock —
  explicitly outside the determinism rule (transport, not decision logic).
- `config/test_fleet.key`: **public TEST key** committed for `radio:=mesh` scenarios; header says never use
  on a real fleet.

Tests: `test_frame_codec` 15 (RFC 4231 HMAC vector, round trip, every single-bit flip rejected,
truncation/garbage, wrong/unknown key id, rotation, key file parsing, replay window incl. randomised
reorder+dup, counter monotonic when clock stalls/steps back, RFC 8032 key derivation, signed bit flips,
compromised node cannot impersonate, schemes don't cross-decode, roster parsing), `test_bridge_loopback` 3
(two real bridges on loopback vs an attacker; only own frames leave; per-node keys stop impersonation).
The radio tests also pass under AddressSanitizer (`SESSION_NOTES_2026-10-23.md`).

### 2.12 aeropact_bringup (launch / YAML)

Launch files (`launch/`):
| File | Purpose |
|---|---|
| `scenario.launch.py` | One complete simulated run from a scenario file |
| `demo.launch.py` | `demo_hub_loss_partition` with RViz; args `system (pact_quorum)`, `backend (gazebo)`, `gui false`, `rviz true` |
| `vehicle.launch.py` | Deployment: one vehicle's companion computer from a site file |
| `depot.launch.py` | Deployment: one depot computer |
| `site_config.py` | Site file loader/validator (`SiteConfigError`): roster vehicles present, home pads on the map, depots on the map, `geodetic_origin` present, key files exist, `mesh.auth` valid; `mesh_parameters()` |

`scenario.launch.py` arguments (`ARGS` dict): `scenario (s0_healthy)` name or path; `system ('')`
preset from `config/systems.yaml`; `seed`; `backend gazebo|kinematic|px4`; `time_scale 1.0`; `gui false`;
`rviz false`; `run_dir` (default `~/.aeropact/runs/<scenario>__<system>__s<seed>`); `duration`; `drones`;
`drone_isolation process|shared`; `record_bag false`; `radio sim|mesh`; `fleet_key` (default the TEST
key); `log_level info`; `film` (shot list YAML); `film_output`; `ffmpeg`.

What it starts (process layout in its docstring):
- physics: `gz sim -s` (+ `gz sim -g` if gui) + one `parameter_bridge` named `gz_bridge`; or `kinematic_world`.
- px4: one `MicroXRCEAgent udp4 -p 8888` + one `px4_sitl_instance.sh` per vehicle.
- `/sim/sim_container`: radio_medium (omitted when `radio:=mesh`), vehicle_plant, proximity_sensor,
  workload_generator (seed+2), fault_injector. Plant/proximity use `ground_truth/odom` on px4.
- `/depots/depot_container`: one `DepotNode` per depot (+ a mesh bridge each with `radio:=mesh`).
- `/hub/hub_container` with `central_planner` (central system only).
- per drone `/<id>/computer` container: [vehicle_interface (px4)], safety_supervisor, flight_manager,
  coordinator, [mesh_radio_bridge]. `drone_isolation:=shared` puts all vehicles in `/fleet/fleet_container`.
- `lifecycle_manager` with managed order: depots → depot bridges → hub → per drone (vehicle_interface,
  safety_supervisor, flight_manager, coordinator, mesh bridge); `on_ready_command` un-pauses Gazebo.
- `event_recorder` (its exit emits `Shutdown`), optional `fleet_monitor` + `rviz2`, `film_director`, bag.
- With `radio:=mesh` (sim): bridges use multicast on `127.0.0.1` with loopback on, port
  `47000 + ROS_DOMAIN_ID`.

`vehicle.launch.py` args: `site, vehicle, world_file, use_sim_time false, agent MicroXRCEAgent,
start_agent true, record false, log_dir, log_level`. One container `/<id>/computer` with
vehicle_interface (`publish_battery: True`, no termination topic, payload from site), safety_supervisor,
flight_manager, coordinator, mesh_radio_bridge; XRCE agent `serial --dev /dev/ttyTHS1 -b 921600` or
`udp4 -p <port>`, `respawn=True`; own lifecycle manager; optional black-box MCAP with 600 s segments.
`depot.launch.py` args: `site, depot, world_file, use_sim_time, log_level`; DepotNode with
`arbitration: True, position_source: 'radio'` + mesh bridge + lifecycle manager.

Config: `systems.yaml` presets (`pact_quorum|pact_strict|pact_optimistic` set partition;
`cbba_plain` and `greedy_nearest` also set `use_shard_leases: false, depot_arbitration: false`; `central`);
`bench_matrix.yaml` (scenarios s0_healthy, s1_hub_loss, s3_split_brain × 6 systems, `time_scale 6.0`;
"~4-5 min wall per run"), `bench_shard_{1,2,3}.yaml` (parallel shards), `site_example.yaml`,
`film/*.yaml` shot lists, `rviz/aeropact.rviz`.

Scenarios (`scenarios/`): s0..s11, `demo_hub_loss_partition`, `at_*` acceptance scenarios, `px4_*`.
Scenario schema and defaults in `docs/SCENARIOS.md` (policy defaults = PRD §15: QUORUM, bundle 3, lease 20 s,
renew 5 s, gossip 1 s, auction 2 s, t_commit 3 s, max_optimistic 2; network range 1500 m, loss 0.02,
latency 50–250 ms). Fault catalogue: partition, heal, link_loss, loss, asymmetric_link, kill_drone,
battery_drain, set_soc, clock_drift, radio_silence, kill_service, depot_outage, pad_outage, close_zone,
urgent_job_burst.

Tests: 9 kinematic acceptance (`LABELS "scenario"`) + 4 PX4 (`LABELS "scenario_px4"`), each an
`ament_add_pytest_test` with TIMEOUT 1500 s, driven by `test/acceptance.py::run_scenario` (headless
`ros2 launch`, kinematic backend at `AEROPACT_TIME_SCALE` default 3.0 with `drone_isolation:=shared`,
`ROS_DOMAIN_ID` default 77, asserts on `metrics.json` + events).

---

## 3. Node graph

### 3.1 Per drone (one component container = "companion computer")

```
                      /<id>/radio/rx  (from radio medium or mesh bridge)
                               │
   /airspace/restrictions ──►  coordinator  ──► /<id>/radio/tx, /<id>/status, /fleet/events, /sim/payload
   /<id>/odom, battery ─────►      │ FlyRoute action  /<id>/flight/fly_route
   /<id>/safety/status ─────►      │ srv clients /depots/<D>/reserve_bay, request_pickup
                                   ▼
                           flight_manager ──► /<id>/flight/cmd_vel_request (TwistStamped, world)
                                   │          /<id>/flight/arm_request (Bool, latched)
                                   ▼
   /<id>/sensing/contacts ──► safety_supervisor ──► /<id>/cmd_vel (Twist, body), /<id>/enable (Bool)
   /<id>/odom, battery              │                /<id>/safety/status
   /<id>/autopilot/status ──►       ▼
                     gazebo: ros_gz_bridge → MulticopterVelocityControl
                     kinematic: kinematic_world
                     px4: vehicle_interface ══uXRCE-DDS══► PX4 SITL (/<id>/fmu/in|out/*)
                          vehicle_interface publishes /<id>/odom (EKF2 global → site ENU) and
                          /<id>/autopilot/status
   (+ mesh_radio_bridge when radio:=mesh or deployed)
```

The safety supervisor is the only component that commands the vehicle; it never subscribes to radio or
coordinator topics.

### 3.2 Depots

`/depots/<D>/depot` in `/depots/depot_container` (sim) or its own computer (deployed): radio rx/tx
(gossips, heartbeats `is_depot=true`, acks lease renewals, answers PadRequests), services `submit_order`,
`reserve_bay`, `request_pickup`, `inject_fault`. Depots count as **members** in every drone's
`MembershipView.known` (so in a 6-drone/2-depot fleet, known = 8 and majority = 5; a 3+1 / 3+1 split
leaves no side with a majority, which is why `pact_quorum` stops claiming new work during `s3_split_brain`).
Pickup/bay services are a "short-range hand-off link" modelled as ROS services, not radio frames.

### 3.3 Radio transport

- Simulation (`radio:=sim`): `/sim/radio_medium` forwards serialized frames between every endpoint pair
  through `ChannelModel` (range 1500 m default, knee at 70 %, base loss 2 %, latency 50–250 ms, partitions).
- Real transport (`radio:=mesh`, deployment): one `mesh_radio_bridge` per computer, UDP multicast/unicast,
  HMAC-SHA256 or Ed25519, replay window, src binding (§2.11). Coordinator and depot code are identical in
  both cases. Partitions/loss/drift faults need the sim medium; with mesh they would need netem/iptables
  (`docs/PX4_SITL.md` Limits).

### 3.4 Gazebo and PX4 wiring

- `backend:=gazebo`: one `gz sim -s` process (headless, starts paused, 4 ms step), one `parameter_bridge`
  for `/clock`, `/<id>/odom`, `/<id>/cmd_vel` → `/<id>/gazebo/command/twist`, `/<id>/enable`. The Gazebo
  quad has `MulticopterVelocityControl`, so `cmd_vel` is a body-frame velocity command.
- `backend:=px4`: world generated with PX4 sensor systems (IMU, baro, mag, NavSat), `spherical_coordinates`,
  `aeropact_x500` per vehicle. Each PX4 SITL instance attaches to its model via gz-transport (sensors,
  motors). One Micro XRCE-DDS Agent (UDP 8888) bridges all PX4 uORB-over-uXRCE topics into ROS 2 under
  `/<id>/fmu/...` (PX4 copies `ROS_DOMAIN_ID` into `UXRCE_DDS_DOM_ID`). The ros_gz bridge carries only
  `/clock` and `/<id>/ground_truth/odom` (for plant, proximity, audit, film). PX4 runs at real time only;
  `time_scale` does not apply. Offboard control via `OffboardControlMode` + `TrajectorySetpoint`,
  commands via `VehicleCommand` (`VEHICLE_CMD_DO_SET_MODE`, `COMPONENT_ARM_DISARM`, `NAV_LAND`,
`DO_FLIGHTTERMINATION`, `DO_GRIPPER`, `DO_WINCH`). The plant's motor cut on
  px4 becomes a flight-termination request on `/<id>/sim/motor_cut`.
- Deployed: XRCE agent over serial (TELEM2, 921600 baud) or Ethernet to the flight controller
  (`docs/HARDWARE_DEPLOYMENT.md`).

---

## 4. ROS-free core vs sim3d (TypeScript)

Same protocol, two implementations (root `AGENTS.md`: "A protocol change made in one should be checked
against the other"). Shared semantics:
- CRDT replica: task join, drone LWW by seq, shard leases LWW, tombstones; delta gossip + anti-entropy.
- Fenced leases with PRD §15 defaults: lease 20 s, renew 5 s, T_commit 3 s, drift margin 0.02 + grace 2 s;
  observer bound `lease·(1+margin)+grace` from first observation (`sim3d/src/p2p/ownership.ts`
  `observerBoundS` = `aeropact_core` `observer_timeout()`).
- Partition policies STRICT / QUORUM / OPTIMISTIC_BOUNDED; phi-accrual 5/9; indirect probing; failure
  quorum; endurance bound; depot fencing; point of no return.

Differences (verified in code):
| Topic | sim3d | AeroPACT |
|---|---|---|
| Task merge key | `(epoch, rank, owner, renew)`, DELIVERED rank 4.5 (`sim3d/src/p2p/replica.ts` `compareTaskKey`) | `(progress class, claim_epoch, rank, bid, lower owner, lease_seq, …)` with `epoch` merged separately by max — a product lattice (D-2), so a pickup at epoch e beats a concurrent re-open at e+1 while epoch never decreases |
| Bid in merge | not in key | bid in key (CBBA consensus = the merge: higher bid wins within a claim_epoch) |
| Quorum membership | "reachable known drones … strict majority of the known fleet" (`quorumHolds`) | known = roster drones not declared failed **+ depots** + self; `known/2+1` |
| Determinism | single-threaded deterministic engine, event-log hashes reproducible | core deterministic (exact tests); full ROS graph not byte-reproducible → statistical acceptance (D-3; AT-01 replaced) |
| Failure detector defaults | acceptable pause 0, UNREACHABLE report valid 10 s | acceptable pause 1 s, min std 0.5 s (D-9), votes valid 60 s, quorum min age 60 s (D-17) |
| Physics/time | simplified kinematics, accelerated battery | Gazebo / kinematic / PX4 SITL; sim time from `/clock` |
| Safety | separate module in TS | separate colcon package with a build-time independence test |
| Transport | simulated network | simulated medium or authenticated UDP mesh |
| Language | TS, Node, browser viewer | C++17 components, Python launch/eval |

PRD mapping (D-1): `FlightAdapter` → `FlyRoute` action + `flight/*` topics; `AllocationPolicy` →
`core::Auction`; `PartitionPolicy` → `core::PartitionPolicy`; `Clock.now_local` → `core::LocalClock`.
PRD Python module paths `pact/agent/*.py` map to `aeropact_core` + `aeropact_agent`.

---

## 5. Decisions you will be asked about (docs/DECISIONS.md)

D-1 ROS 2 Jazzy + Gazebo, C++ lifecycle components · D-2 product-lattice merge with `claim_epoch` ·
D-3 statistical acceptance instead of log hashes · D-4 lease renewals confirmed by acks (owner measures
from send time of the latest confirmed renewal) · D-5 re-open gated by policy · D-6 single-hop radio,
multi-hop gossip, range 1500 m · D-7 cruise layers 32/38/44/50 m · D-8 safety landing is not failure ·
D-9 FD tuning (min std 0.5, pause 1 s) · D-10 deadlines 6/10/14 min district, 200/300/400 s test field ·
D-11 shard 150 m, intake by catchment depot with fallback · D-12 kinematic backend · D-13 managed bays &
staging points (found by AT-04) · D-14 hold in place after abandoned route · D-15 time-based battery
failsafe + online energy calibration (found by AT-07) · D-16 sim time held until bring-up, Gazebo paused ·
D-17 quorum declarations need majority view, 60 s silence window; reconciliation (found by AT-09) ·
D-18 pad GC from ground truth · D-19 probe backoff 20 s, ~120 frames/drone/min · D-20 convergence defined
on ownership digest · D-21 YAML::Node never in STL containers · D-22 decentralised baselines are
partition-unaware · D-23 PX4 in the loop (interface, frames, authority) · D-24 HMAC mesh transport ·
D-25 deployed depots locate vehicles from authenticated heartbeats · D-26 `SIM_BAT_DRAIN 1800` ·
D-27 no descent onto a parked aircraft; diverts avoid reserved pads · D-28 contingency landings choose a
clear site (livelock fix) · D-29 autopilot disarm never undone · D-30 Ed25519 per-node signatures ·
D-31 pad occupancy sensors · D-32 payload release through the autopilot · D-33 film mode.

Defects found by end-to-end runs and fixed (SESSION_NOTES_2026-10-23.md): baseline inherited PACT's
majority-gated FD (D-22); PX4 battery drained in 60 s (D-26); harness resumed on a partial log;
energy divert onto a used pad / landing on a parked vehicle (D-27, near-collision 0.99 m then 0.54 m in
s1/pact_strict/seed 5); contingency landing livelock → airborne depletion at 42 m (D-28, s1/pact_quorum/
seed 1); arbiter re-armed a vehicle PX4 just auto-disarmed (D-29). All regression-tested, benchmark rerun.

---

## 6. Tests

### 6.1 Counts (as claimed, with sources)

- `colcon test` (`make test`): **692 tests, 0 failures, 92 skipped** — from `PACT/NIGHT_NOTES_2026-10-31.md`
  (run from the new repo path); `PACT/docs/PACT_LLM_CONTEXT.md` phrases it as "600 passing tests in AeroPACT
  (692 including 92 skipped)". Earlier session: 686 tests, 0 failures (`SESSION_NOTES_2026-10-23.md`).
  These are `colcon test-result` totals: every gtest case **plus every ament linter result** (uncrustify,
  cpplint, cppcheck, lint_cmake, xmllint, copyright, flake8, pep257 report per-file cases). Hand count of
  gtest `TEST/TEST_F` macros across `src/*/test/*.cpp` is **144**; Python unit tests ~15 (+ linters). The
  notes do not say which 92 are skipped; don't guess in front of a judge — say "skips reported by
  colcon test-result; scenario suites are excluded from `make test` by label".
- Kinematic acceptance (`make scenarios`): **9/9** (AT-03…AT-10 + s0 healthy), ~35 min.
- PX4 SITL acceptance (`make scenarios-px4`): **4/4** (healthy, drone failure via PX4 flight termination,
  authenticated mesh transport, split brain), ~45 min (NIGHT_NOTES_2026-10-31). Note: README "Verification"
  and SESSION_NOTES (10-23) say 3/3 — `test_px4_s3_split_brain` was added later; the root README says 4/4.
- ROS-free `ci/core`: 15 ctest suites (12 core/geometry + frames + offboard_arbiter + frame_codec).
- Python ROS-free: `tests/` 18 (8 CRDT hypothesis, 10 eval properties) + metrics 6 + shots 4 + world
  generator 5. NIGHT_RUN_NOTES (10-20): Windows run 23 passed / 8 skipped (the 8 oracle tests skip
  without `AEROPACT_MERGE_ORACLE`); Docker: ctest 12/12 and 18/18 with the oracle.

### 6.2 Test types

| Type | Where | What |
|---|---|---|
| Unit (gtest) | `src/*/test/*.cpp` | algorithms, arbiters, frames, codec, supervisor, channel, battery |
| Property (gtest, randomized, seeded) | `test_merge_properties` (20k triples, convergence under permutation+duplication), `test_ownership` (300 random drift timelines), `test_offboard_arbiter` (randomised safety properties), `test_frame_codec` (random reorder/dup) | join laws, I2, I3, arbitration safety |
| Property (hypothesis) | `tests/test_crdt_merge_hypothesis.py` via `ci/core/merge_oracle` (stdin/stdout harness over the **compiled** `merge_task`, `compare_task_versions`, `compare_shard_leases`) | idempotence, commutativity, associativity, convergence under any order with duplicates, join as upper bound + epoch monotonic, antisymmetry, absorbing states, shard-lease total order; shrinks to a minimal pair |
| Property (hypothesis) | `tests/test_eval_properties.py` | event-log round trip, I1/I3 checker soundness, metric bounds, order independence |
| Build-time rule | `aeropact_safety/test/test_independence.cpp` | I4 |
| Loopback integration | `aeropact_radio/test/test_bridge_loopback.cpp` | two real bridges + attacker over UDP |
| Static | ament_lint_auto (uncrustify, cpplint, cppcheck, lint_cmake, xmllint, copyright, flake8, pep257) | style + rules |
| Acceptance | `aeropact_bringup/test/test_*.py` | full ROS 2 graph, metrics + invariants |
| Benchmark | `make bench` | 3 scenarios × 6 systems × 5 seeds |
| Rehearsal | `tools/px4/distributed_sitl.sh` (`make rehearsal`) | deployment launch files unchanged against PX4 SITL over mesh |

### 6.3 How to run

```bash
make build                    # colcon into ~/.cache/aeropact (out of tree), JOBS=3 WORKERS=2, RelWithDebInfo
make test                     # colcon test -LE scenario (unit/property + linters) + test-result
make test-py                  # ROS-free Python (any OS)
make test-core                # cmake ci/core → build-core, ctest, hypothesis on merge_oracle
make scenarios                # colcon test --packages-select aeropact_bringup -L ^scenario$ (one worker)
make scenarios-px4            # -L ^scenario_px4$ (needs make px4-toolchain)
make rehearsal                # tools/px4/distributed_sitl.sh
make bench SEEDS=5            # ros2 run aeropact_eval bench --matrix config/bench_matrix.yaml
make lint / make format       # ament linters + ruff + mypy / uncrustify + ruff format
```

### 6.4 CI (`PACT/.github/workflows/aeropact.yml`)

Triggers on pushes/PRs touching `aeropact/**`. Jobs: **python** (ubuntu-24.04, Python 3.12, ruff on
`tests`, pytest on `tests` + metrics + shots + world generator, `HYPOTHESIS_PROFILE=ci`); **core** (apt g++,
cmake, libyaml-cpp-dev, libgtest-dev, libssl-dev; standalone CMake build; ctest; hypothesis against
`build-core/merge_oracle`); **ros** (container `ros:jazzy-ros-base`, rosdep with `--skip-keys px4_msgs`,
colcon build, `colcon test --ctest-args -LE scenario`). No scenario, Gazebo or PX4 job runs in CI.

---

## 7. Scenarios and results

### 7.1 Acceptance scenarios (kinematic, test_field map, `src/aeropact_bringup/scenarios/at*.yaml`)

| Test | Scenario setup | Pass condition (code) |
|---|---|---|
| s0 healthy | `at_s0_healthy`: 4 drones, 1.5 orders/min 10–140 s, 560 s, seed 3 | ≥ 4 eligible, on-time ≥ 0.8, invariants ok, msgs/drone/min ≤ 120 |
| AT-03 | `at03_split_brain` (pact_strict): 6 drones, 3/min, partition at 80 s for 300 s `[[A01,A03,A05,D1],[A02,A04,A06,D2]]` | ≥ 12 jobs during partition, 0 duplicate deliveries, 0 duplicate dispatches, no I1, ≥ 10 delivered |
| AT-04 | `at04_zombie_stop` (QUORUM): 3 drones homed at D2, 3 scripted D1 orders at 12–14 s, full isolation at 32 s for 120 s (every node alone) | LEASE_LAPSED events all in 32–160 s, no I3, no PICKUP_GRANT in (32,152), ≥ 2 delivered after heal |
| AT-05 | `at05_hub_kill`: hub killed at 100 s; run twice (central, pact_quorum) | central: HUB_DOWN, deliveries; PACT invariants ok, on-time ≥ 0.70 and ≥ 25 points above central |
| AT-06 | `at06_drone_failure`: kill `any_carrying` at 90 s | DECLARED_FAILED, re-order only after declaration (`replacements_before_declaration == 0`), median redispatch ≤ 30 s, invariants ok |
| AT-07 | `at07_energy`: 3 drones, 40 Wh, A01 drain ×4 at 40 s | no I5; A01 recharged or landed; ≥ 3 delivered |
| AT-08 | `at08_safety_isolation`: network off (loss 1.0) at 70 s for 400 s, carrier SOC set to 0.08 at 75 s | safety lands it with network down; 0 collisions/NFZ/geofence; no I5 |
| AT-09 | `at09_clock_drift`: A01 +10000 ppm, A02 −10000 ppm (±1 %), partitions at 60 s (120 s) and 240 s (90 s) with different groups | 2 drift faults applied, no I3, no I1, ≥ 5 eligible, completion ≥ 0.85 |
| AT-10 | `at10_heal_converge`: partition 60–200 s | a common 5 s STATUS round where all 6 digests agree within 60 s of heal (T_converge), invariants ok |

AT-01 (byte-identical logs) replaced by core/generator determinism (D-3); AT-02 = merge property test;
AT-11 = `s10_scale` (12 drones) in benchmark; AT-12 = `make bench` (`docs/EVALUATION.md`).

PX4 acceptance (test_field, 4 vehicles, workload from 40 s so EKF2 converges):
`test_px4_s0_healthy` (≥ 4 eligible, on-time ≥ 0.8, invariants, armed only via offboard, no unexpected
`AUTOPILOT_LINK` overrides, acknowledged payload release for every delivery, ULogs present);
`test_px4_s5_drone_failure` (kill at 150 s → AUTOPILOT_LINK termination, DECLARED_FAILED before re-order);
`test_px4_mesh` (`radio:=mesh`, on-time ≥ 0.8, 0 `RADIO_AUTH_REJECT`, reachable ≥ 6 = 4 drones + 2 depots);
`test_px4_s3_split_brain` (pact_strict, partition 120–360 s, 0 duplicates, on-time ≥ 0.6, deliveries during
the partition, no unexpected overrides).

Reported PX4 results (README): `px4_s0_healthy` 600 s real time: 6/6 delivered, 100 % on time, invariants
held, ULogs; `px4_s5_drone_failure`: motor cut as PX4 flight termination, DECLARED_FAILED before re-order;
mesh: 6 delivered, 0 rejected frames; distributed rehearsal (2 × vehicle.launch, 2 × depot.launch, 600 s):
4/4 SubmitOrder orders delivered on time, 0 safety actions, 0 overrides, 0 rejected frames.

### 7.2 Benchmark (`results/summary.md`, `results/results.csv`, 90 rows)

6 drones, metro_district 1.2 km, 1500 s runs at 6× real time on the kinematic backend, ~30 jobs/run,
3 scenarios × 6 systems × 5 seeds. Mean ± 95 % CI.

| scenario | system | on-time | completion | dup rate | median recovery | msgs/drone/min | inv. |
|---|---|---|---|---|---|---|---|
| s0_healthy | pact_quorum | 69.7 ± 9.5 | 81.5 ± 9.8 | 0 | n/a | 119.2 | 5/5 |
| s0_healthy | pact_strict | 70.9 ± 9.6 | 81.9 ± 8.5 | 0 | n/a | 119.3 | 5/5 |
| s0_healthy | pact_optimistic | 66.7 ± 6.6 | 79.6 ± 7.7 | 0 | n/a | 119.3 | 5/5 |
| s0_healthy | cbba_plain | 65.6 ± 12.0 | 80.4 ± 10.8 | 0 | n/a | 116.1 | 5/5 |
| s0_healthy | central | 59.3 ± 5.3 | 73.8 ± 5.3 | 0 | n/a | 115.6 | 5/5 |
| s0_healthy | greedy_nearest | 26.4 ± 7.6 | 31.9 ± 9.6 | 3.2 % | n/a | 113.6 | 0/5 |
| s1_hub_loss (hub dies 240 s) | pact_quorum | 66.8 ± 5.8 | 76.9 ± 9.3 | 0 | n/a | 119.1 | 5/5 |
| s1 | pact_strict | 67.0 ± 1.7 | 78.1 ± 5.3 | 0 | | 119.5 | 5/5 |
| s1 | pact_optimistic | 68.5 ± 5.0 | 79.2 ± 7.0 | 0 | | 119.1 | 5/5 |
| s1 | cbba_plain | 65.6 ± 5.9 | 77.9 ± 9.1 | 0 | | 115.8 | 5/5 |
| s1 | **central** | **20.2 ± 2.1** | 20.2 ± 2.1 | 0 | | 107.5 | 5/5 |
| s1 | greedy_nearest | 30.4 ± 13.9 | 45.1 ± 18.8 | 4.7 % | | 114.7 | 0/5 |
| s3_split_brain (300–600 s, 3+D1 / 3+D2) | pact_quorum | 67.4 ± 13.3 | 82.0 ± 8.6 | 0 | n/a | 123.6 | 5/5 |
| s3 | pact_strict | 65.0 ± 11.4 | 76.5 ± 13.5 | 0 | | 124.4 | 5/5 |
| s3 | pact_optimistic | 68.6 ± 9.6 | 81.1 ± 9.5 | 0 | | 125.4 | 5/5 |
| s3 | **cbba_plain** | **55.4 ± 6.7** | 64.4 ± 11.2 | 0 | **674.0 ± 271.5** | 116.7 | 5/5 |
| s3 | central | 63.0 ± 11.5 | 75.2 ± 12.6 | 0 | | 123.7 | 5/5 |
| s3 | greedy_nearest | 31.8 ± 7.9 | 48.5 ± 12.1 | 4.4 % | 716.6 ± 143.5 | 116.3 | 0/5 |

Readings (README): hub loss → PACT keeps ~67–69 %, about 47 points above central (target +40); with the
hub alive PACT matches or beats central (M2). Partition: plain CBBA (naive 30 s timeout, D-22) recovers
slowly (55 %, median 674 s); PACT 65–69 % with 0 duplicates. 45/45 PACT runs held every invariant;
greedy_nearest violates I1 by design (0/15). Honest caveats: CIs overlap for many PACT-vs-CBBA cells
("differences inside the intervals are noise"); `cbba_plain` shows 0 duplicates in this benchmark (it
lacks depot arbitration but the 3/3 split with pre-claimed work did not produce duplicates here);
PACT msgs/drone/min is ~123–125 under partition, slightly above the 120 target that the healthy acceptance
test gates on (D-19 says "about 120").

Figures: `docs/img/on_time_by_scenario.png`, `timeline_s1_hub_loss.png`, `timeline_s3_split_brain.png`,
`results/pareto.png`, `recovery_cdf.png`, `messages.png`; regenerate with `make plots`
(`tools/plot_results.py`, matplotlib only; per-run `results/runs/*/events.jsonl` are git-ignored).

Do not confuse with sim3d headline numbers in the root README (72.5 % vs 44.7 %, 0 duplicates in 180 runs,
TLA+ 201M states) — those are sim3d, not AeroPACT.

---

## 8. Build / run

### 8.1 Requirements

Ubuntu 24.04 + ROS 2 Jazzy desktop + `ros-jazzy-ros-gz` (Gazebo Harmonic), natively, under WSL2, or in
`docker/Dockerfile` (base `osrf/ros:jazzy-desktop-full` + ros-gz, rosbag2 mcap, python3 yaml/matplotlib/
pytest; builds into `/opt/aeropact_build` with JOBS=4) / `.devcontainer` (`ROS_DOMAIN_ID=42`,
`--shm-size=1g`). ~6 GB free RAM to build with `JOBS=3`, ~2 GB to run a 6-drone Gazebo scenario
(`docs/OPERATIONS.md`).

### 8.2 Makefile specifics (`Makefile`)

`BUILD_ROOT ?= ~/.cache/aeropact` (out of tree so a checkout on `/mnt/c` stays fast and clean),
`JOBS 3`, `WORKERS 2`, `BUILD_TYPE RelWithDebInfo`, `ROS_PYTHON /usr/bin/python3` (pinned: a fresh configure
picked up `~/.local/bin/python3.13` without `catkin_pkg`), `PX4_ROOT ~/.cache/aeropact/px4`; `ROS_SETUP`
also sources the px4_msgs underlay if present. `colcon build --symlink-install` with
`--base-paths src --build-base/--install-base` under BUILD_ROOT. Source the overlay:
`source ~/.cache/aeropact/install/setup.bash`.

### 8.3 Typical commands

```bash
ros2 launch aeropact_bringup scenario.launch.py scenario:=s3_split_brain system:=pact_strict backend:=gazebo rviz:=true
ros2 launch aeropact_bringup scenario.launch.py scenario:=s1_hub_loss system:=central backend:=kinematic time_scale:=4
ros2 launch aeropact_bringup scenario.launch.py scenario:=px4_s0_healthy backend:=px4 radio:=mesh
ros2 launch aeropact_bringup demo.launch.py
ros2 launch aeropact_bringup vehicle.launch.py site:=/etc/aeropact/site.yaml vehicle:=A01
ros2 launch aeropact_bringup depot.launch.py  site:=/etc/aeropact/site.yaml depot:=D1
ros2 run aeropact_eval metrics ~/.aeropact/runs/s1_hub_loss__central__s42
ros2 service call /sim/radio/inject_fault aeropact_interfaces/srv/InjectFault \
  "{type: partition, args: '{\"groups\": [[\"A01\",\"A02\"],[\"A03\"]], \"until\": 600}'}"
ros2 lifecycle set /hub/central_planner deactivate     # hub loss by hand
```

### 8.4 PX4 toolchain (`tools/px4/`, `docs/PX4_SITL.md`)

Pinned in `tools/px4/versions.env`: PX4 `v1.16.2`, px4_msgs `release/1.16`, Micro-XRCE-DDS-Agent `v2.4.3`.
`fetch_px4.sh` (~800 MB with submodules) → `setup_python.sh` (venv + ninja) → `build_px4.sh` (PX4 SITL,
agent, px4_msgs underlay, ~20 min at JOBS=8) → `make build` → `smoke_px4.sh 1 40`. `make px4-toolchain`
does it all (~25 min, once). No root needed; Gazebo dev libs come from ROS Jazzy `gz_*_vendor`.

### 8.5 Times and memory (measured, WSL2, 16 cores, 7.8 GB)

- `px4_s0_healthy`: 600 s sim took 622 s wall; ~150 MB per PX4 process, ~30 MB XRCE agent.
- 4-drone Gazebo `at_s0_healthy`: gz server ~270 MB, bridge ~56 MB, each vehicle container ~52 MB,
  sim/depot containers 44–54 MB, recorder ~76 MB, lifecycle manager ~35 MB, ~1.6 GB system-wide.
- Full demo (6 quads, ~230 buildings): gz server ~660 MB, ~2.2 GB system-wide, ~real time.
- 6-drone kinematic `shared`: well under 1 GB.
- `make scenarios` ~35 min; PX4 acceptance ~45 min; bench ~4–5 min wall per run at time_scale 6 (90 runs
  → run the three shards in parallel).

### 8.6 WSL specifics

- Keep BUILD_ROOT on the Linux filesystem (default) — slow builds otherwise.
- WSL stops its VM when no `wsl.exe` client is attached, and Claude Code may reap idle background shells:
  long jobs run detached via `tools/wsl/start_job.sh <script> <name>` (`setsid nohup`, logs in
  `~/.cache/aeropact/logs/<name>.log`, exit code in `<name>.done`) with `tools/wsl/hold*.sh` keeping the
  session attached, or set `vmIdleTimeout=-1` in `.wslconfig` (SESSION_NOTES). Job scripts:
  `job_build.sh`, `job_scenarios.sh` (AT suite via `acceptance.sh '^test_(at|s0)'`), `job_px4_*.sh`,
  `job_bench_{1,2,3}.sh` + `job_bench_merge.sh`, `job_film.sh`, `job_rehearsal.sh`, `cleanup.sh`.
- Gazebo GUI under WSLg uses software rendering (low frame rate). Film mode uses the WSLg display
  (`DISPLAY=:0`) because headless EGL stalled; `ffmpeg:=` may point at a Windows `ffmpeg.exe` (NVENC) (D-33).
- Use a distinct `ROS_DOMAIN_ID` (tests use 77) to avoid interference.

### 8.7 Film mode (D-33)

`film:=<shots.yaml>` adds a `film_camera` model with an ogre2 camera sensor, bridges `/film/image` and
`/world/<w>/set_pose`, starts `film_director` which moves the camera along keyframed shots in **simulation
time** (eased fixed `eye/look` shots or `follow` a drone's odometry; `aeropact_eval/shots.py`, ROS-free,
unit-tested) and pipes frames to ffmpeg; `<output>.frames.csv` maps frames to sim time. Verified: 50 s
window → 1251 frames, 15.000–65.000 s. World dressing (facades, roofs, sky, shadows, drone halos) is
visual-only. Never publishes on fleet topics.

---

## 9. Known limitations / status

- Simulation only; no hardware-in-the-loop, no flight test, no authority approval
  (`docs/HARDWARE_DEPLOYMENT.md` ladder steps 5–9 not done).
- Full ROS system is not byte-reproducible (D-3); claims are statistical (5 seeds per benchmark cell).
- Benchmark is small: 3 scenarios × 6 systems × 5 seeds; many CIs overlap.
- PX4 backend runs only at real time; `time_scale` does not apply; ~150 MB per vehicle.
- Radio partitions/loss/drift faults require the simulated medium; with `radio:=mesh` they need netem/iptables.
- HMAC mode = group key: a stolen key lets an attacker join and impersonate (Ed25519 mode fixes
  impersonation, D-30; distributed rehearsal uses Ed25519 by default). Mesh frames are authenticated, not
  encrypted (no confidentiality claimed). Depot hand-off services ride plain DDS; docs recommend SROS2.
- Replay counter is wall-clock based; a node whose clock jumps backwards is rejected by peers until its
  clock passes its previous highest counter (the CounterSource only guarantees monotonicity within a
  process lifetime). Docs ask for chrony-disciplined clocks.
- Wind affects plant energy only, not airframe dynamics. Kinematic backend has no building collisions
  (plant reports them).
- PX4 simulated battery is held above failsafe (`SIM_BAT_MIN_PCT 50`); in SITL scenarios the plant is
  the pack's truth.
- Payload release driver for a real airframe, pad occupancy sensor drivers and pad charging hardware are
  "to supply" (interfaces fixed, D-31/D-32). DELIVERED is not yet gated on a release confirmation.
- DDS discovery across the mesh needs a discovery server / static peers on a site.
- The magnetic field matches PX4's default location; another site sets `geodetic_origin` and
  `magnetic_field`.
- `tools/wsl/` scripts have machine-specific assumptions; `test_fleet.key` is public by design.
- CI never runs Gazebo, PX4 or scenarios; those were run locally in WSL.
- The radio carries no multi-hop relaying (single-hop, D-6); state still spreads via re-gossip.

---

## 10. Tough judge Q&A (robotics implementation)

**Q1. What exactly runs on each drone, and why one container?**
A component container `/<id>/computer` with lifecycle components: `vehicle_interface` (px4 only),
`safety_supervisor`, `flight_manager`, `coordinator` (+ `mesh_radio_bridge` when using the real transport).
It models one companion computer: one process = one fate, intra-process comms cheap, ~52 MB RSS per drone.
`drone_isolation:=shared` packs all drones into one container to save memory (used by acceptance tests);
the safety argument doesn't depend on process isolation (`docs/OPERATIONS.md`).
(`src/aeropact_bringup/launch/scenario.launch.py`, `vehicle.launch.py`)

**Q2. How do you guarantee the same parcel is never delivered twice when the radio splits the fleet?**
Layered: (1) partition policy gates new claims (QUORUM needs a majority of drones+depots reachable; STRICT
needs a reachable shard-lease holder); (2) fenced leases whose renewals count only once acknowledged per
policy — an isolated owner's lease lapses on its own clock before any observer may re-open (I3);
(3) re-opening a foreign lease is itself gated by the policy (D-5); (4) the depot hands out one parcel per
job id and refuses stale fencing tokens (`STALE_EPOCH`) — the physical backstop (I1); (5) after pickup the
merge's progress class makes the picked-up version beat any concurrent re-open (point of no return), and
if two drones are somehow past pickup (only possible without depot arbitration) the merge loser returns
its parcel (`DUPLICATE_RESOLVED`). Results: 0 duplicates in 45/45 PACT benchmark runs, AT-03 and PX4 split
brain tests assert 0 duplicate deliveries and dispatches.

**Q3. Prove the zombie-stop bound. Clocks drift.**
Owner valid while `local_now < t_send(latest confirmed renewal) + ttl` (own clock). Observer re-opens when
`local_now − t_observed > ttl·(1+margin) + grace` (own clock), and `t_observed ≥ t_send` in real time since
you can only observe after it was sent. With margin 0.02 and each clock within ±1 % (relative ≤ 2 %), the
observer's interval is never shorter in real time than the owner's ttl. Property-tested over 300 random
partition timings, renewal delays and ±1 % drifts (`test_ownership.cpp` `ZombieStopHoldsUnderDriftProperty`);
AT-09 runs ±10000 ppm with two partitions and checks I3 and I1. Before asking for a parcel the coordinator
re-checks its lease (`request_pickup` → `ZOMBIE_STOP`). Wording in the docs: D-4 says "up to
`margin/2` relative drift"; ARCHITECTURE §6 says "default 2 % against up to 1 % drift each" — same claim
(each clock ±1 %, margin 2 %). OPTIMISTIC_BOUNDED gives this up (renewals always confirmed); depot
arbitration is its backstop.

**Q4. Why is your merge a valid CRDT if it has a fencing epoch that can be raised by re-opens?**
`epoch` is excluded from the version order and merged separately by `max`; the version is chosen by a
total order (progress class, claim_epoch, rank, bid, lower owner, lease_seq, remaining fields). The
product of a max-semilattice and a total-order join is a join-semilattice: commutative, associative,
idempotent. Checked on 20,000 random triples in gtest and by hypothesis against the compiled C++ via
`ci/core/merge_oracle` (D-2, `merge.cpp`).

**Q5. Where is consensus in your CBBA?**
The replica merge *is* the consensus step: within a claim_epoch the higher bid wins, ties to the lower id;
an outbid claim keeps the epoch (`OwnershipManager::claim`) so it competes on bid. The loser sees
`TASK_LOST` and releases every task queued after the lost one (bundle repair). Claims must strictly beat the
standing bid. Urgent (priority 1) tasks trigger an immediate re-auction. (`auction.cpp`,
`coordinator_node.cpp` `allocation_step`, `bundle_repair`)

**Q6. How do you tell a dead drone from a partitioned one?**
Phi-accrual (phi > 5 SUSPECT, > 9 UNREACHABLE), indirect probes via 2 relays (a relay that heard the peer
in the last 3 s keeps it from UNREACHABLE for 6 s), Suspicion broadcasts, and DECLARED_FAILED only on:
distress; or a quorum of ≥ 2 observers **while this node sees a majority**, with physical evidence (FAILED
health, SOC < 8 %, descent < −3 m/s) or ≥ 60 s silence; or silence beyond the peer's own advertised max
endurance + 30 s (physical certainty, works even in a minority). Only then is an in-flight parcel marked
`ABORTED lost_in_flight` and re-ordered by the depot. A minority cannot declare by quorum (D-17). AT-06
checks no replacement before declaration and redispatch ≤ 30 s. (`failure_detector.cpp`)

**Q7. What if a "failed" drone was just partitioned and delivers anyway?**
The depot's replacement `<id>-R` is aborted (`original_delivered`) by any node if still pre-pickup; if the
replacement is already in flight, the original carrier returns its parcel (`DUPLICATE_RESOLVED`); I1 counts
by root job following `replaces`. (`reconcile_replacements`, depot `on_merged`, D-17)

**Q8. Is the safety supervisor really independent of the network?**
It's a separate package whose dependencies are geometry/interfaces/std ROS msgs; a gtest
(`test_independence.cpp`) fails the build if any of its files mention `aeropact_core`, `aeropact_agent`,
`aeropact_depot`, `radio/rx|tx`, `RadioFrame`, `GossipDelta`, `CoordinatorStatus`. Inputs: odometry,
battery, on-board proximity contacts, flight manager requests, autopilot status. Geofence is loaded once
from the world file. AT-08 cuts the network (loss 1.0) and sets a carrier's SOC to 8 %: safety lands it, no
collisions/NFZ/geofence. Caveat: in simulation the "on-board sensing" is `ProximitySensorNode` using ground
truth + noise — a stand-in for ADS-B/FLARM/ranging.

**Q9. How do two drones avoid each other without talking?**
Separation reflex inside each supervisor at 20 Hz: predicts conflicts over 6 s (9 m horizontal, 5 m
vertical, 70 m range), deterministic candidate search (right turns first, slower speeds, vertical
escapes), and an id tie-break: the lower id climbs, the higher descends (never below 6 m AGL), so choices
are complementary. Test `HeadOnConflictResolvedFromSensingOnly`. Plus per-id cruise layers 32/38/44/50 m.

**Q10. How is PX4 integrated? MAVLink?**
No MAVLink in the fleet path: uXRCE-DDS. PX4's uXRCE-DDS client talks to a Micro XRCE-DDS Agent (UDP 8888
in SITL, serial TELEM2 921600 on hardware), which exposes uORB topics as ROS 2 topics under
`/<id>/fmu/in|out/*` using `px4_msgs` (release/1.16). The vehicle interface publishes
`OffboardControlMode` + `TrajectorySetpoint` (NED velocity) at 20 Hz and `VehicleCommand`s; reads
`VehicleStatus` (v1), global/local position, attitude, land detector, command acks, battery.

**Q11. Who has authority when PX4 and your stack disagree?**
PX4 always wins. `OffboardArbiter` never contests a mode change made by the autopilot: leaving OFFBOARD
on its own latches `AUTOPILOT_OVERRIDE`; the supervisor reports action `AUTOPILOT` (7) above every other
contingency; the coordinator treats it as a safety override (releases work, parcel reported
`safety_landing`); the vehicle disarms after PX4's land detector reports touchdown. A PX4 auto-disarm is
never undone without a fresh enable (D-29, found by a PX4 rerun). Disarm requests in the air become LAND;
motors are cut only by explicit termination. Companion loss → PX4 `COM_OBL_RC_ACT 3` (Return) after
`COM_OF_LOSS_T 1.0` s.

**Q12. Why not use PX4's local NED position as the fleet frame?**
Each vehicle's EKF origin is wherever it initialised, and PX4's local projection is spherical (~0.3 %
east-scale error, ~3 m/km). The interface projects PX4's **global** estimate (WGS84) onto the site's
ellipsoidal tangent plane anchored at `world.yaml geodetic_origin` (`frames.hpp`); velocities come from the
local estimate. On this backend the fleet stack never sees ground truth (D-23). Tested in `test_frames`.

**Q13. Do you fly ground truth anywhere?**
On `backend:=gazebo` the vehicle odometry comes from Gazebo's `OdometryPublisher` (ground truth) and
`MulticopterVelocityControl` is an ideal velocity controller. On `backend:=px4` the fleet uses PX4's EKF2
estimate; only the simulated environment (plant battery, proximity sensing, audit, film) uses
`ground_truth/odom`. Kinematic is a point mass with first-order lag.

**Q14. How does the mesh transport authenticate frames, and what does it not protect against?**
CDR-serialised RadioFrame in an envelope: HMAC-SHA256 (256-bit fleet key, key id for rotation,
constant-time compare) or Ed25519 per-node signatures over header+payload; strictly increasing per-sender
counter (wall-clock ns) and a 64-entry sliding replay window; the authenticated sender must equal
`frame.src`; a bridge only transmits its own node's frames. It does not encrypt (no confidentiality), does
not stop jamming/DoS, and in HMAC mode a stolen key allows impersonation (fixed by Ed25519 + roster
revocation). Rejections counted on `/diagnostics` and logged as `RADIO_AUTH_REJECT`. 15 codec tests incl.
every single-bit flip; loopback test with an attacker. (`frame_codec.hpp`, `mesh_radio_bridge_node.hpp`)

**Q15. How realistic is your radio model?**
Single-hop broadcast: hard range cutoff (1500 m default), base loss 2 % rising linearly to 100 % from 70 %
of range, per-node and global loss, uniform latency 50–250 ms, scripted group partitions and one-way link
failures; seeded and decision-count-stable. No terrain/building shadowing, no bandwidth model, no
contention. (`channel_model.cpp`) The real transport path was exercised over UDP multicast on loopback,
never over radios.

**Q16. Why are your system-level results statistical, not deterministic like sim3d?**
A multi-process ROS 2 graph with DDS delivery and executor scheduling is not byte-reproducible. Determinism
is required and tested where achievable — the core (exact tests), the world generator (byte-identical
output), every random stream seeded — and the full system is judged with acceptance gates and multi-seed
benchmarks with 95 % CIs (D-3).

**Q17. How do you keep simulation time honest at startup?**
The lifecycle manager configures/activates every node in order with a wall timer, then publishes latched
`/system/ready`; the kinematic world doesn't advance `/clock` until then, and Gazebo starts paused and is
un-paused by the lifecycle manager's `on_ready_command` (`gz service .../control pause: false`). The fault
injector retries targets for 30 s (D-16).

**Q18. How do you handle batteries that are worse than the model?**
Three layers: planning uses a pessimistic energy rule (`soc − 0.05 − 1.15·need ≥ 0.20`, I5);
the coordinator learns a consumption factor online and diverts to an unreserved pad while still feasible
(`ENERGY_DIVERT`); the supervisor measures discharge rate and lands when time-to-empty is short relative to
time-to-land/time-to-site, with fixed 10 %/5 % floors as backstop (D-15). AT-07 drains ×4 with no airborne
depletion. The plant's battery coefficients deliberately differ from the planner's.

**Q19. What bugs did end-to-end runs find?**
Near-collision when an energy divert landed onto a pad another vehicle was using (D-27); a contingency-
landing livelock ending in airborne depletion at 42 m (D-28); a PX4 re-arm race after auto-disarm (D-29);
PX4's default 60 s simulated battery grounding vehicles in the rehearsal (D-26); a harness resume bug
interleaving two simulations; and a baseline that unfairly inherited PACT's majority-gated failure
detector (D-22). Earlier: bay stacking deadlock (D-13), cancelled-goal drift (D-14), minority false
declaration causing a double delivery (D-17). All fixed with regression tests; benchmark rerun.

**Q20. Is the comparison to baselines fair?**
Baselines share the stack: same auction scoring/energy rule (cbba_plain, greedy), same pessimistic energy
rule in the central planner's greedy global assignment. cbba_plain removes leases, shard leases and depot
arbitration and uses a naive 30 s failure timeout (D-22, decided because the earlier baseline secretly
contained PACT's partition-aware quorum). Central with no hub fault is `central_full`; with `kill_service`
it is `central_hub_loss`. Overlapping CIs are called out as noise in the README.

**Q21. What does QUORUM actually count?**
`MembershipView.known` = roster drones not DECLARED_FAILED + all depots + self; reachable = ALIVE or SUSPECT
peers within known + self; majority = ⌊known/2⌋+1. So 6 drones + 2 depots split 3+1 / 3+1 → neither side
has 5 → pact_quorum stops new claims during the partition, then catches up (timeline plot); pact_strict
keeps working on shards whose lease holder is on its side; pact_optimistic makes up to 2 bounded optimistic
claims of non-urgent jobs.

**Q22. How do you prove replicas converge after a partition?**
Core: convergence under permutation and duplication property tests, I2 epoch monotonicity. System: AT-10
samples every coordinator's `task_digest` (id/state/epochs/owner/bid, excluding lease_seq which ticks by
design, D-20) on a common 5 s grid; all six must agree within 60 s of the heal. Anti-entropy full sync
every 10 s repairs loss.

**Q23. How heavy is the protocol on the radio?**
~116–125 frames/drone/min in the benchmark (heartbeat 1 Hz, delta gossip 1 Hz only when non-empty, full
sync every 10 s, change-only self status, probe backoff to 20 s for UNREACHABLE peers, D-19). Healthy
acceptance gates ≤ 120; under partition PACT runs ~124.

**Q24. How would you deploy this on a real site?**
One `vehicle.launch.py` per companion (XRCE agent over serial to the FC, vehicle interface, safety,
flight manager, coordinator, mesh bridge, black-box MCAP) and one `depot.launch.py` per depot, all from a
validated site file; no central server; orders via `/depots/<id>/submit_order`. `tools/px4/distributed_sitl.sh`
runs these exact launch files against PX4 SITL over the authenticated mesh (4/4 orders on time). Ladder:
unit → SIL → SITL → distributed rehearsal → HIL → tethered → single vehicle → two vehicles → fleet
(`docs/HARDWARE_DEPLOYMENT.md`). Steps from HIL onward are not done.

**Q25. What's tested in CI vs only locally?**
CI (`PACT/.github/workflows/aeropact.yml`): pure-Python tests + hypothesis; standalone C++ core +
PX4 logic + codec + hypothesis on the compiled merge; ROS 2 Jazzy container build + unit/property/loopback
tests + ament linters (px4_msgs skipped). Gazebo, PX4 SITL, acceptance scenarios and the benchmark were run
locally in WSL2 (Ubuntu 24.04, 16 cores, 7.8 GB).

**Q26. Why C++ lifecycle components rather than Python nodes?**
D-1: industrial ROS 2 practice — managed bring-up order (lifecycle manager), deterministic activation,
composable containers per computer, typed interfaces, explicit QoS, and the same component code is
deployable on a companion computer. Python is used only for tooling (world generator, eval, launch).

---

## 11. Quick file index

- Protocol core: `src/aeropact_core/src/{merge,replica,ownership,partition_policy,failure_detector,auction,energy,route_planner}.cpp`
- Coordinator: `src/aeropact_agent/src/coordinator_node.cpp`; flight: `flight_manager_node.cpp`; bring-up: `lifecycle_manager_node.cpp`
- Safety: `src/aeropact_safety/src/supervisor.cpp`, `config/safety_policy.yaml`, `test/test_independence.cpp`
- Depot: `src/aeropact_depot/src/{depot_node,arbiter}.cpp`
- PX4: `src/aeropact_px4/src/{px4_vehicle_interface_node,offboard_arbiter}.cpp`, `include/aeropact_px4/frames.hpp`, `config/px4_sitl.params`, `scripts/px4_sitl_instance.sh`
- Radio: `src/aeropact_radio/include/aeropact_radio/{frame_codec,mesh_radio_bridge_node}.hpp`, `src/frame_codec.cpp`, `src/fleet_keygen.cpp`
- Sim: `src/aeropact_sim/src/*.cpp`, `scripts/generate_world.py`, `maps/*.yaml`
- Launch: `src/aeropact_bringup/launch/{scenario,vehicle,depot,demo}.launch.py`, `site_config.py`
- Tests: `src/*/test/`, `tests/`, `ci/core/`
- Results: `results/summary.md`, `results/results.csv`, `docs/img/`
- Why: `docs/DECISIONS.md`; How: `docs/ARCHITECTURE.md`, `docs/OPERATIONS.md`, `docs/PX4_SITL.md`
