# PACT: design, rationale and pitch notes (for the onboarding site)

Sources read: docs/01..06, docs/04 PRD, docs/DECISIONS.md (Decisions 1-27), docs/KPIT_FORM_ANSWERS.md,
docs/PACT_DECK_UPDATES.md, docs/PACT_DECK_DESIGN_AND_PROMPTS.md, docs/formal/* (TLA+), docs/submission (listing),
final deck `docs/slides/sparkle/out/INSP27001692_PANGnovates.pptx` (text + speaker notes extracted), build_native.py,
NIGHT_NOTES_2026-10-31.md, NIGHT_RUN_NOTES.md, README.md, results/summary.md, git log (130 commits).

> NUMBER HYGIENE (important for teammates). The project has three generations of headline numbers:
> 1. 5-seed bench, before P2P (Oct 20-24): PACT 90.3 %, central 86.3 -> 56.8 %, 540-run sweep. **Obsolete.**
> 2. 5-seed bench, after P2P + backhaul (Oct 30): PACT 86.3 -> 86.3 %, central 86.3 -> 56.8 %, 240-run sweep.
>    Still in KPIT_FORM_ANSWERS.md (already submitted) and PACT_DECK_UPDATES.md / PACT_LLM_CONTEXT.md.
> 3. **30-seed bench (Decision 23, Nov 20) = the numbers the final deck and README quote:** PACT 72.5 -> 72.5 %,
>    central 74.5 -> 44.7 % (-40 %, -29.8 pts), deliveries after hub loss 19.0 vs 7.0. Use these when speaking.
> Decision 23 says the 5-seed 86.3 % was "a favourable draw". If a judge quotes 86.3 % from the form, say: "that was
> 5 seeds; at 30 seeds it's 72.5 % for both PACT and the never-failing central planner; the key result, zero drop for
> PACT vs a 40 % drop for the central fleet, holds at both."

---

## 1. Problem statement and KPIT framing

**Official KPIT Sparkle 2027 theme (verbatim):** "Decentralized Multi-Agent Coordination for Autonomous Logistics. In
the world of automated delivery and large-scale logistics, relying on a single central controller is a major risk. If
the 'brain' loses connection, the entire fleet stops. We are looking for undergraduate innovators to design and
prototype software frameworks or hardware subsystems that enable a 'swarm' of drones to work together without a
central command hub."

**Decoding (01 sec 1.2).** It is a fault-tolerant fleet-coordination problem. Three autonomy levels:
| Level | Question | PACT scope |
|---|---|---|
| Flight autonomy | stabilize, follow route, avoid obstacles | assumed / autopilot (PX4) |
| Mission autonomy | finish one assigned delivery | simple executor |
| **Fleet autonomy** | who does which job, where to recharge, how to recover, with no dispatcher | **core focus** |

"Without a central command hub" = **no single computer is required to make every operational decision**. Dashboard or
human supervisor may exist if drones stay safe and useful when it goes offline.

**Layers decentralized (01 sec 1.3):** compute onboard (+ optional depot nodes); decision authority = drones assign among
themselves; communication = P2P mesh/gossip, no mandatory relay hub; leadership = none permanent (optional soft
replaceable shard-lease holders); task intake MAY be centralized ("intake != control"), also replicable at depots.

**Core problem (01 sec 1.4):** Given N heterogeneous drones, M depots/charging sites and a stream of jobs, produce
assignments, sequences and recovery behavior that remain **safe, conflict-free and useful** under comms loss,
partitions, drone failures and dynamic job arrival, without a central controller.

**The hidden hard problem: split-brain.** Two drones lose contact; both have a stale view of the same unassigned parcel;
each decides to deliver it. Message dedup does not fix it: **"exactly-once messaging != exactly-once physical
delivery."** Needs an ownership mechanism that works while disconnected. Deck hook: *"Removing the hub is the easy part.
It also removes who owns each parcel."*

**Seven sub-questions (01 sec 1.5):** allocation; ownership/double-assignment under partitions; dead vs unreachable;
handoff/recovery; energy/pads/deadlines; safety independent of coordination; honest cost vs central planner.

**In scope:** simulated multi-drone logistics (depots, drop points, pads, no-fly zones), decentralized allocation,
sequencing, recharge, failure recovery, partition-aware ownership with tunable policy, fault-injection harness and
baselines, optional PX4/ArduPilot SITL. **Out of scope:** flight controllers/aero/airframes, real flight ops or
regulatory approval, adversarial security beyond auth stubs, CV perception.

**Success definition (01 sec 1.7):** under injected failures and partitions, PACT completes materially more deliveries on
time than a central planner that lost its hub, near-zero duplicate dispatches, bounded efficiency penalty vs ideal
central in healthy conditions.

**Why decentralized (the argument):** the hub is a single point of failure (hub dies -> central fleet's on-time 74.5 ->
44.7 %, deliveries 19.3 -> 7.0). Electing a new hub (Raft) recovers hub loss but stalls on the cut-off side of a split
(0 claims) and costs 1.3-2.4x radio. City radio is not reliable: towers, hills, storms split the fleet. So coordination
must survive splits, not just hub loss.

---

## 2. Assumptions (02) - all tagged and testable

**Challenge interpretation [C]:** C1 rubric unnamed -> reward framing, prototype, resilience, feasibility. C2 software-first
OK ("framework OR hardware"; stretch: ESP32 nodes). C3 monitoring dashboards allowed if drones continue without them
("dashboard-off" mode). C4 central task intake allowed (replicable at depots).

**Technical [T]:**
- T1 onboard companion compute (Raspberry Pi 4/5 class); agent tick < 50 ms for N<=30.
- T2 local autopilot (PX4/ArduPilot) for hold/waypoints/RTL/land via `FlightAdapter`.
- T3 lossy, delayed, asymmetric, range-limited links (loss 0-60 %, latency 50 ms-5 s).
- T4 **no global synchronized clock**; monotonic local clocks, drift +/-100 ppm default, up to 1 %; GPS time never relied
  on for safety. Leases use local monotonic time + drift margin.
- T5 noisy self-sensing (position sigma 1-3 m, SOC error ~5 %).
- T6 message authentication assumed (per-drone pre-provisioned keys); confidentiality not modelled; `verify()` stub.
- T7 N 3-50, depots 1-8, 1-3 pads per depot; benchmarks N<=30; scale sweep to 50 (actually ran to 48).
- T8 single parcel, one at a time per drone.
- T9 **depot has a local arbiter** that hands a parcel to only one drone: a local resource, not a fleet controller.
- T10 short-range proximity heartbeat (BLE/UWB/radio) even when long-range fails.
- T11 wind is a parametrized disturbance affecting energy (not CFD).
- T12 **depots linked by a backhaul** (wired/cellular): a transport between depots, NOT a coordination hub; carries the
  same gossip as the radio; can be cut (`backhaul_cut`) and partitions cut it; drones never use it; 10-40 ms latency
  default (Decision 20).

**Operational [O]:** O1 job = pickup, drop, priority 1-3, deadline, weight, optional window. O2 human supervisor optional.
O3 failure modes: battery depletion, motor/ESC fault, comms failure, sensor degradation. O4 parcel lost in flight ->
re-dispatch a replacement from depot. O5 **point of no return** after pickup: ownership sticky. O6 pads scarce, one
drone each; swap stations a variant.

**Regulatory [R]:** R1 simulation-first, claim "prototype of coordination software". R2 US reference: FAA Part 135 +
BVLOS waivers; BVLOS final rule reported at final-rule review as of 12 Oct 2026, don't call it final. R3 removing a
tactical controller does not remove accountable operators. R4 safety actions pre-authorized and independent of
coordination. (06: if hosted in India, substitute DGCA drone rules; roadmap Phase 3 "with a partner under DGCA rules".)

**Evaluation [E]:** E1 sim = relative merit only. E2 central full-info planner = upper bound; we don't claim to beat it
healthy. E3 >=30 seeds with CIs. E4 competitor docs are claims, not verified. E5 synthetic city layouts, Poisson
arrivals, clustered demand.

**Deliberately NOT assumed:** reliable comms; synchronized clocks for safety; silent = dead; a leader always available
or unique; coordination layer = collision avoidance.

---

## 3. Solution approach (03)

**Five design principles:** (1) Safety is local: no flight-safety action needs network agreement. (2) Ownership before
optimality: unambiguous slightly-suboptimal beats optimal-but-contested. (3) Degrade, don't stall: every failure maps to
a less-capable mode, never "wait for hub". (4) Make the trade-off explicit: availability vs duplicate risk is a tunable,
measured policy. (5) Honest baselines: central = upper bound when healthy.

**Layered architecture (top to bottom):**
1. Fleet/coordination layer (per drone, replicated): gossip state (CRDT), bundle auction (CBBA-lite), ownership (leases,
   fencing tokens, shard leases), partition policy, recharge scheduler.
2. Local mission layer: executes approved plan, energy model, local replanning, contingency selection.
3. **Safety layer** (independent process, highest priority): geofence, battery floor, separation reflex; HOLD/RTL/LAND
   state machine; can veto mission; never needs network.
4. Flight adapter: sim | PX4 SITL | ArduPilot SITL.
Depots run a thin **Depot Node**: parcel hand-off arbiter, pad reservation, fleet-state replica. "A resource, not a
controller."

**Shared state: gossip + CRDT (sec 3.3).** Push-pull gossip every 1 s, fan-out 3, adaptive.
| Object | CRDT | Merge |
|---|---|---|
| Task record | LWW keyed by (epoch, state_rank), state only forward | higher epoch; then higher rank; tie lower drone_id |
| Drone status | LWW by (drone_id, seq) | higher seq |
| Pad reservations | OR-set with expiry | union minus expired/removed |
| Shard leases | LWW by (shard_id, epoch) | higher epoch |
| Tombstones | G-set | grow-only, pruned after TTL |
Task state rank: UNASSIGNED 0 < CLAIMED 1 < COMMITTED 2 < PICKED_UP 3 < DELIVERED 4 | ABORTED 4 (implementation:
DELIVERED ranks 4.5, Decision 16). Terminal absorbing; re-open = new epoch, not regression.

**Allocation: CBBA-lite (sec 3.4).**
score(d,t,p) = w_pri*priority - w_dist*extra_distance - w_energy*extra_energy - w_late*expected_lateness - w_risk*route_risk
- w_pad*charging_contention; hard constraints: payload <= capacity; SOC after route >= reserve + SOC to nearest pad;
avoids no-fly; time window. Loop every 2 s or on event: bundle (greedy, B=3) -> claim (CLAIMED, epoch, bid, lease;
gossip) -> consensus (higher bid wins, tie lower id; losers release + bundle repair) -> commit after T_commit (3 s)
with no outbid -> recharge insertion. Implementation (Decision 16): claim window 0.85 s = max(claimWindow,
latency_hi + dt) so the later bidder always hears the earlier bid; a missed better bid gives a suboptimal winner, never a
duplicate. Decision 22 adds a connectivity term: minus w x forecast dark minutes on the leg (w=2 for P1, 0.5 otherwise).

**Ownership under partitions = THE MAIN CONTRIBUTION (sec 3.5), layered cheap to strict:**
- (a) **Fenced leases.** Every CLAIMED/COMMITTED record carries (epoch, lease_ttl); owner renews via heartbeat.
  Rule: *a drone must stop acting on a task (before pickup) when its own lease, computed with drift margin, expires,
  even if it cannot reach anyone.* Observers treat it expired only after `lease_ttl*(1+drift_margin)+grace`. This
  asymmetry guarantees the old owner stopped before a new owner starts (no zombie owner).
- (b) **Fencing tokens.** Re-assignment increments epoch; depot accepts only highest epoch seen; a zombie with stale
  epoch is refused at pickup.
- (c) **Point of no return.** After PICKED_UP, ownership sticky: no expiry on silence; drone delivers, safe-drops or is
  declared failed via failure quorum.
- (d) **Shard leases.** Map split into shards (500 m hex); a sub-group may claim new tasks only in shards whose lease
  it holds (STRICT). Delegation + short TTL mitigate stalls.
- (e) **Physical arbitration at the depot.** Depot hands the parcel to the first arriving drone with the highest valid
  epoch; loser gets TASK_TAKEN. Bounds waste to one extra sortie, never two parcels.
- (f) **Partition policy** for new, unowned tasks:
| Policy | New tasks under partition | Dup risk | Availability |
|---|---|---|---|
| STRICT | only in shards leased to my side (holder reachable) | ~0 | lowest |
| QUORUM (default) | only if >= majority of the fleet roster reachable | ~0 | medium |
| OPTIMISTIC_BOUNDED | non-critical tasks, limited count; **never priority 1**; depot backstops | low, bounded | highest |
  Committed / picked-up tasks proceed under all policies. Report a Pareto curve (completion vs duplicates).
- (g) **Reconnection/merge.** CRDT merge; duplicate pre-pickup -> lower epoch/bid aborts and rejoins auction; both past
  pickup (rare) -> one continues, other diverts; logged DUPLICATE_RESOLVED.

**Failure detection (sec 3.6).** Phi-accrual suspicion + indirect probing via k neighbours. States ALIVE -> SUSPECT
(no new work) -> UNREACHABLE (pre-pickup leases expire naturally; post-pickup task HELD) -> DECLARED_FAILED (needs
distress broadcast OR failure quorum of 2 independent observers OR T_failed beyond max endurance). Only then is the
in-flight parcel re-ordered. Endurance bound = physical upper limit needing no comms.

**Energy (3.7):** soc model with speed/payload/wind; reserve 20 % + reach nearest pad, pessimistic (sigma margin; impl. +15
%); pad reservations as OR-set; contention penalty in bids; swap-station variant.
Implementation power model (Decision 3): P = 60 + 170*(airspeed/cruise)^2 + 60*kg W (hover 240 W), `demoScale = 3`
accelerates the battery so charging is visible.

**Comms efficiency (3.8):** delta-state gossip, compact encoding, adaptive rate, bids prioritized over telemetry.
**Task intake (3.9):** any depot or drone; ID `depot_id:hlc_timestamp:nonce`; losing the order portal only stops new
external orders. **Safety layer (3.10):** separate process + watchdog, local sensors only; geofence -> HOLD/RTL; SOC <
floor -> LAND nearest; link loss alone -> continue committed task if safe; separation -> ORCA-style reflex.
Implementation: one fixed give-way order every drone evaluates the same way (no negotiation); onboard sensing 45 m keeps
separation without radio (Decision 10).

**"Why this should stand out" table (3.11):** "We used a swarm auction" vs auction + explicit ownership protocol that
survives partitions; assumes comms/leader vs models partitions, leader loss, zombies, asymmetric links; happy-path demo
vs fault-injection suite + Pareto; "beats central" vs honest upper bound; safety by coordination vs independent safety.

**Original tech plan (3.12)** was Python/asyncio; **actual build is TypeScript** (sim3d: Vite, React 18, React Three
Fiber, vitest, Node headless, YAML) plus **AeroPACT** in C++ ROS 2 Jazzy + Gazebo Harmonic + PX4 v1.16 SITL.

---

## 4. Novelty claims, landscape, risks (06)

**Defensible novelty (06 sec 6.3), what we claim:**
1. Layered ownership protocol (fenced leases + shard leases + point-of-no-return + physical depot arbitration) tailored
   to parcel logistics under partitions.
2. Tunable partition policy with measured availability-vs-duplicate Pareto frontier.
3. Energy/charging-aware allocation integrated with ownership.
4. Fault-injection benchmark + open deterministic harness.
5. Strict safety-layer separation verified with network disabled.
Later additions (deck): **planned silence** (leases sized from a learned, gossiped radio-shadow map, -56 % false
failovers, Decision 22); **evidence-based failure declaration** (expected-observer quorum + endurance bound, Decision
18); **TLA+ model check** of the ownership protocol.
**We do NOT claim:** first decentralized drone delivery, optimal allocation, real-world readiness, the auction itself.

**What's new vs prior art (be ready):**
| Prior art | What it gives | What PACT adds |
|---|---|---|
| CBBA (Choi, How 2009, IEEE T-RO) | decentralized bundle auction + consensus | auction is NOT claimed novel; PACT adds fenced ownership so a split can't double-deliver; cbba_plain baseline double-delivers 3.7-17.8/run in splits |
| Leases (Gray & Cheriton 1989, SOSP) | time-bounded ownership | asymmetric owner/observer timing with drift margin on local monotonic clocks; per-write lapse rule for variable leases; leases sized from radio-shadow forecast |
| Fencing tokens (Kleppmann 2017, DDIA) | stale-holder rejection at storage | the "storage" is a physical depot hand-off: the parcel itself is the guarded resource |
| CRDTs (Shapiro 2011) | merge-in-any-order replicas | job board with monotone (epoch, rank) key + single-writer rule (only origin depot writes PICKED_UP/re-open) |
| Phi-accrual (Hayashibara 2004) + SWIM-like probes | adaptive suspicion | physical evidence: quorum votes only from observers that *expected* to hear the drone (range + radio-zone geometry), plus endurance bound |
| Raft (leader election) | one leader, majority | measured as competitor `leader_elect`: ties on hub loss, stalls on minority/even splits, 1.3-2.4x radio |
| TLA+ (Lamport 2002) | model checking | 201 M states, 0 violations; mutants fail in 9 steps |

**Commercial landscape (06 sec 6.1):** Wing (Alphabet): publicly describes a decentralized automated network, one pilot
many drones -> "no dispatcher" alone isn't novel; our focus is partition-safe ownership. Zipline: centralized remote ops
with distributed sites (decentralized infrastructure, not peer task authority). Amazon Prime Air: strong onboard flight
autonomy, central orchestration. Matternet / UPS Flight Forward: full-stack healthcare, central ops center.
**Swarm/research:** Shield AI Hivemind, Auterion Nemyx (defense, degraded comms/GPS); CBBA variants; gossip, CRDT,
phi-accrual, leases/fencing from distributed DBs; ORCA/velocity obstacles for avoidance.

**Risk register (06 sec 6.5):** R1 scope (High/High; cut PX4/hardware first) - R2 subtle lease/clock bugs (property tests,
drift injection, determinism) - R3 judges see "just CBBA" (lead with ownership + Pareto + ablations) - R4 sim not
credible (document limits, sweeps, SITL) - R5 overclaiming readiness (explicit non-goals) - R6 STRICT stalls (short
shard leases, delegation, QUORUM default) - R7 false failure declaration -> duplicate parcels (endurance bound, quorum,
stickiness) - R8 gossip blow-up (delta, adaptive, budget) - R9 viz polish time sink - R10 competitor claims
misrepresented. Implementation risks (PRD 17): scope creep, clock/lease bugs, sim credibility, time.

**30-second pitch (06 sec 6.6):** "Everyone says 'no central hub.' The real question is what a drone fleet is allowed to
do when drones stop agreeing about the world. PACT gives every package exactly one accountable owner even during a
network split, keeps flight safety independent of coordination, and shows, with measured trade-offs, how much
resilience you gain and what it costs."

---

## 5. PRD essentials (04_agent_first_PRD.md)

Product: **PACT - Partition-Aware Coordination for Transport**, v0.1. Written "agent-first": every requirement has an ID,
interface and machine-checkable test. Ambiguity -> pick section 15 default, log in DECISIONS.md.

**Goals:** G1 decentralized allocation (energy/deadline/charging aware); G2 ownership with near-zero duplicate dispatch
under partitions; G3 graceful degradation (comms loss, drone failure, hub loss); G4 reproducible fault-injection
benchmark vs baselines; G5 <= 5-min demo (hub kill + partition). **Non-goals:** NG1 real-flight readiness, NG2 flight
control, NG3 adversarial security, NG4 perception.

**Personas:** judge/evaluator, researcher/student, fleet operator (future), coding agent.

**Success metrics (targets, "to be validated, not promised"):** M1 on-time under hub loss vs central_hub_loss >= +40 pp;
M2 healthy within -10 % of central ideal; M3 duplicate rate (STRICT/QUORUM) <= 0.5 %; M4 median recovery <= 30 s; M5 0
safety violations; M6 <= 120 msgs/drone/min at N=20; M7 determinism 100 %.

**REQ IDs (P0 must / P1 should / P2 stretch):**
- Simulation: SIM-001 (P0) deterministic, byte-identical event log by SHA-256; SIM-002 (P0) world: depots, pads, drops,
  polygon no-fly, wind; SIM-003 (P0) network: per-link loss, latency, range, asymmetric, scripted partitions; SIM-004
  (P0) faults kill_drone, link_loss, partition, kill_service, battery_drain, close_zone, urgent_job_burst, clock_drift;
  SIM-005 (P1) Poisson/clustered workload; SIM-006 (P2) PX4 SITL 3-5 drones.
- State: STATE-001 (P0) merge commutative/associative/idempotent (property tests); STATE-002 (P0) delta gossip tolerant
  of loss/dup/reorder; STATE-003 (P1) adaptive gossip, tombstone pruning.
- Allocation: AUC-001 (P0) bundle + score + hard constraints; AUC-002 (P0) deterministic conflict resolution + bundle
  repair; AUC-003 (P0) priority-1 arrival triggers immediate re-auction; AUC-004 (P1) B 1-5 + insertion; AUC-005 (P1)
  charging-contention penalty, ablatable.
- Ownership: OWN-001 (P0) fenced leases, zombie-stop on owner's local clock; OWN-002 (P0) sticky after pickup; OWN-003
  (P0) depot grants only highest valid epoch, others TASK_TAKEN; OWN-004 (P0) STRICT/QUORUM/OPTIMISTIC_BOUNDED via
  config; OWN-005 (P1) shard leases with delegation/renewal; OWN-006 (P0) post-merge duplicate resolution,
  DUPLICATE_RESOLVED.
- Failure: FAIL-001 (P0) phi-accrual states; FAIL-002 (P0) indirect probing; FAIL-003 (P0) DECLARED_FAILED = distress OR
  quorum OR endurance timeout; FAIL-004 (P0) replacement parcel only after DECLARED_FAILED.
- Energy: ENG-001 (P0) battery model + pessimistic estimate; ENG-002 (P0) never commit violating reserve + pad reach;
  ENG-003 (P0) pad reservations OR-set + depot arbitration; ENG-004 (P1) swap stations.
- Safety: SAF-001 (P0) separate unit, local inputs only, tested with network disabled; SAF-002 (P0) geofence, SOC floor,
  separation reflex; SAF-003 (P0) contingency table HOLD/RTL/LAND_NEAREST/CONTINUE_COMMITTED; SAF-004 (P0) safety can
  veto mission, veto logged.
- Eval: EVAL-001 (P0) baselines central_full, central_hub_loss, greedy_nearest, cbba_plain; EVAL-002 (P0) runner
  scenario x policy x baseline x seeds (implemented as CSV/JSON/summary.md, not parquet, Decision 13); EVAL-003 (P0)
  metrics from event log only; EVAL-004 (P1) plots (Pareto, recovery CDF, message load); VIZ-001 (P1) replay viewer.

**NFRs:** NFR-1 determinism, no wall clock; NFR-2 tick <= 50 ms at N=30; NFR-3 schema-validated, versioned messages,
unknown fields ignored; NFR-4 JSONL logs (t, agent, type, data); NFR-5 type hints/lint, >= 85 % coverage on state,
ownership, safety; NFR-6 scenario files only way to change experiments; NFR-7 `make demo` on fresh machine.

**Invariants (sec 8 + 03 sec 3.13), near-verbatim:**
- **I1 No double-delivery:** for each job, at most one parcel is delivered, except in logged DUPLICATE_RESOLVED events.
- **I2 Epoch monotonicity:** a task's epoch never decreases in any replica.
- **I3 Zombie stop:** no drone performs pickup for task t after its own lease for t has expired.
- **I4 Safety independence:** safety interventions occur with the network fully disabled (tested).
- **I5 Energy:** no drone commits to a plan that violates reserve under the pessimistic estimate.
- **I6 Convergence:** after a partition heals and with no new events, all replicas converge within T_converge (10 s).

**Interfaces (sec 9, change only via DECISIONS.md):** Task schema (task_id "D1:00000123:ab12", origin_depot, pickup,
drop, priority 1..3, deadline, weight_kg, shard "H-3-7", state, epoch, owner, bid, lease_ttl, created_at). DroneStatus
(drone_id, seq, pos, vel, soc, capacity_kg, health, mode CONNECTED|DEGRADED|PARTITIONED|SOLO, bundle, known_peers,
t_local). Message envelope {v, type, src, dst "*"|id, seq, sig "stub", payload}; types GOSSIP_DELTA, BID, CLAIM,
RELEASE, HEARTBEAT, PROBE, PROBE_ACK, PAD_RESERVE, PICKUP_REQ, PICKUP_GRANT, TASK_TAKEN, DISTRESS, SHARD_LEASE (later
added: ELECT_REQ/ELECT_VOTE/LEADER_HB/LEADER_ACK/ASSIGN for the leader_elect competitor). Scenario YAML (name, seed,
duration, fleet, world, workload, network, policy, faults). Python protocols: FlightAdapter (position, soc, goto, hold,
rtl, land_now, attach_parcel, release_parcel), AllocationPolicy (build_bundle, resolve), PartitionPolicy
(may_claim_new), Clock (now_local monotonic may drift; now_sim harness-only, forbidden in agent logic).

**Core pseudocode (sec 10):** agent_tick = safety.step() FIRST -> failure detector -> expire_leases(now_local) (zombie-stop)
-> gossip -> auction if urgent or period -> claim if partition policy allows -> commit_ready -> recharge insertion ->
mission.step (safety may veto). merge_task: higher epoch, then higher rank, then lower owner. depot_pickup: refuse if
PICKED_UP/DELIVERED, stale epoch or wrong owner -> TASK_TAKEN; else PICKED_UP + PICKUP_GRANT.

**Acceptance tests (sec 11) and status:**
| AT | Scenario | Pass condition | Result |
|---|---|---|---|
| AT-01 | Determinism | same seed -> identical events.jsonl hash | PASS (FNV-1a/event pins; every suite scenario) |
| AT-02 | CRDT merge | 10k permutations/dups -> same replica | PASS, 10 000 shuffles (Decision 16) |
| AT-03 | Split-brain STRICT | 5-min partition, 20 jobs -> 0 duplicate deliveries | PASS: 34 jobs during split, 0 dups |
| AT-04 | Zombie stop | isolated owner never picks up after lease | PASS: zombie_stop +18.9 s, re-open +21.7 s, new owner, old never picks up |
| AT-05 | Hub kill at t=600 (impl. 180 s) | PACT drop <= 15 %; central_hub_loss drop > 40 % | Failed narrowly at 5 seeds (34 %); **PASS at 30 seeds**: PACT 0 %, central 40.0 % |
| AT-06 | Drone failure | replacement only after DECLARED_FAILED; median recovery <= 30 s | PASS: declared 3.2-4.3 s, recovery median 7.1-12.4 s (9.0 with backhaul); 30-seed kill->claimed 9.7 s |
| AT-07 | Energy | low battery -> pad visit or abort, no SOC < floor | PASS (AeroPACT 9/9) |
| AT-08 | Safety isolation | network off, reflexes still fire (I4) | PASS (AeroPACT; sim3d on-board sensing) |
| AT-09 | Clock drift | 1 % drift -> no I3 violation | PASS: +10 000 ppm + 60 s link loss, one zombie stop, one re-open |
| AT-10 | Heal & converge | converge within T_converge | PASS: 2.0-2.4 s (bound 10 s) |
| AT-11 | Scalability N=30 1 h | tick p95 <= 50 ms; <= 120 msgs/drone/min | PASS: QUORUM 88.6, STRICT 94.3 msgs; tick p95 12.1 / 10.2 ms |
| AT-12 | Policy sweep | 3 policies x 30 seeds, Pareto, no crashes | PASS 240/240, 0 fenced violations |

**Task cards (sec 14):** TC-01 sim engine; TC-02 network model; TC-03 CRDT state; TC-04 gossip; TC-05 energy; TC-06
auction; TC-07 ownership; TC-08 depot; TC-09 failure; TC-10 safety; TC-11 baselines; TC-12 eval; TC-13 viewer & demo
(last one closed Oct 31). Map cards TC-M0..M8 (maps, flags, radio, weather, pads, terrain, islands, tiers).
**Milestones (sec 12):** P0 foundation (AT-01) -> P1 state (AT-02, AT-10) -> P2 allocation -> P3 ownership (AT-03/04) -> P4
failure/safety (AT-06/08) -> P5 eval (AT-05/12) -> P6 demo -> P7 stretch PX4/hardware.

**Section 15 defaults:**
| Parameter | Default |
|---|---|
| gossip_period_s | 1.0 (fan-out 3) |
| auction_period_s | 2.0 |
| bundle_len B | 3 |
| lease_ttl_s | 20 (renew every 5) |
| drift_margin | 0.02 + grace 2 s (observer re-opens after 20 x 1.02 + 2 = 22.4 s) |
| soc_reserve | 0.20 |
| partition policy | QUORUM |
| phi suspect / unreachable | 5 / 9 |
| failure quorum | 2 independent observers |
| T_commit | 3 s |
| shard size | 500 m hex |
**Open questions (sec 16) defaults:** multi-parcel deferred; no Rust rewrite; simulated depot in hardware demo; synthetic
city maps.

---

## 6. Evaluation plan (05)

Questions: resilience, ownership correctness, efficiency gap, recovery, policy trade-off, scaling.
Systems: central_full (upper bound), central_hub_loss, greedy_nearest, cbba_plain, pact_strict/quorum/optimistic,
ablations. Added later: pact_fixed_lease (Decision 22 ablation), pact_nofence (Decision 25), leader_elect (Decision 26).
Scenario matrix S0 healthy, S1 hub loss at 20 % of run, S2 lossy 20/40/60 %, S3 single partition 5 min, S4 flapping
partitions, S5 drone failure, S6 battery crunch, S7 urgent burst (10 P1 in 60 s), S8 clock drift 1 %, S9 combined, S10
scale N=5..50. Maps add a dimension: map x scenario x system x seed; each map 3-6 scenarios in tiers tutorial /
standard / hard / stress. Metrics from event logs: completion, on-time, lateness, duplicates, zombies, orphaned,
recovery time, throughput retention, distance, energy, wasted sorties, pad use, msgs/drone/min, bytes/assignment,
safety violations, tick CPU, false suspicion rate.
Hypotheses: H1 PACT retains >= 85 % of healthy on-time under hub loss, central <= 60 % (true: 100 % vs 60 %). H2
STRICT/QUORUM dup <= 0.5 %, unfenced materially higher (true). H3 healthy within 10 % of central_full (72.5 vs 74.5 %,
true). H4 ablating leases/fencing increases dups; ablating depot arbitration increases wasted sorties (fence ablation
showed 0 effect in normal runs, 12 dups/60 runs under stalled drones - Decisions 25, 27). "Report negative results
honestly."
Threats to validity: synthetic workloads, simplified energy/wind, idealized depot arbiter, no perception, RF transfer.
5-min demo script: problem (0:00-0:45) -> healthy fleet (-1:45) -> kill hub (-2:45) -> partition, no dups, depot backstop
(-3:45) -> drone failure + Pareto (-4:30) -> honest limits (-5:00).

---

## 7. Decisions log (docs/DECISIONS.md) - all 27, compact

| # | Date | Decision | One-line rationale / result |
|---|---|---|---|
| 1 | Oct 12 | Start with 1 well-modelled drone (A01) and a rich environment (depots, pads, NFZ, wind); x East, y Up, z North | User directive: model one drone and the world properly first |
| 2 | Oct 12 | Standalone deterministic browser sim with 5 agents, rich procedural 3D world, APF avoidance, HUD | Visual, self-contained multi-agent testbed (early prototype) |
| 3 | Oct 12 | World rebuilt around PRD task model: seeded procedural city, depots not "hubs", typed drop points, 500 m hex shards, YAML scenarios, PRD task schema, power model, faults, JSONL + FNV hash | Align sim with PRD; determinism (AT-01) |
| 4 | Oct 13 | Maps are first-class YAML (`sim3d/maps/<id>.yaml`); scenarios bind to a map; legacy maps byte-identical via golden pins | Maps should differ in geography/mechanics, not just size |
| 5 | Oct 13 | Generator feature flags, water modes, depot layouts (distributed/single_hub/hub_and_spoke/micro), farmland, rooftop-only | Variety without breaking legacy hashes |
| 6 | Oct 13 | Radio dead zones (circle/box/polygon, rangeFactor, lossAdd), `radio_blackout` fault; safety never reads radio | Interim geographic network degradation before TC-02 |
| 7 | Oct 13 | PadBook: one holder per pad, outages, public pads, `pad_outage`/`depot_outage` | Make charging scarce (REQ-ENG-003) |
| 8 | Oct 13 | Weather fronts, storm cells, altitude ceilings; cruise layers 28/37/46/55 m; fixed two controller deadlocks | Time-varying weather and airspace limits |
| 9 | Oct 13 | Terrain height fields (none/gentle/hilly/mountain), foundations, planner treats hills as obstacles | Hilly maps without changing flat maps |
| 10 | Oct 13 | On-board sensing (45 m) keeps separation without radio | Drones collided in dead zones, violating I4 |
| 11 | Oct 13 | Land masks for islands and lakes; one depot per large island | Archipelago/lake geographies |
| 12 | Oct 13 | Scenario tiers (tutorial/standard/hard/stress) + acceptance suite (`npm run scenarios`) checking I1, I3, AT-01 every run | New mechanics must not silently break scenarios |
| 13 | Oct 20 | Baselines central_full, central_hub_loss, greedy_nearest; central = global greedy with same score; `kill_service(central_hub)`; metrics from log; CSV + bootstrap CIs | REQ-EVAL-001/002; AT-05 failed narrowly at 900 s/5 seeds (34 %), passed at 1800 s; gate not tuned |
| 14 | Oct 24 | `cbba_plain` = same radio auction on an unfenced board; AT-12 sweep (then over soc_reserve); SVG plots | Show why fencing matters; partition policies needed network model first |
| 15 | Oct 25 | Depot siting forecasts stadium/hospital airspace and avoids it | World-gen threw for dense_metro_core seed 31006; only that world changed |
| 16 | Oct 30 | P2P phase 1: real network model (envelopes, loss, latency, partitions, link_loss, clock_drift, own RNG), CRDT replica, delta gossip + digest anti-entropy, ownership with **single-writer rule**, phi-accrual failure detector | Replace the shared TaskBoard with true replicated state; naive symmetric lease rule broke I3 in 673/2000 trials, PACT rule 0/4000 |
| 17 | Oct 30 | P2P phase 2: every drone runs a P2PNode, every depot a DepotNode (intake, arbitration, only re-opener); global board becomes a read-only ledger; message budget tuned (325 -> ~80-94 msgs/drone/min) | Wire the P2P layer into the engine; AT-11 budget |
| 18 | Oct 30 | Failure declared only on physical evidence: quorum votes only from observers that *expected* to hear the peer; silence also needs the endurance bound; urgent replacement parcels; SUSPECT peers get no new work; shard-lease delegation (hand-back) | False declarations 69-172 per run -> 0; AT-06 median recovery 7.1 s |
| 19 | Oct 30 | QUORUM counts the configured **fleet roster** minus declared-failed (not "recently heard"); P2P acceptance scenarios AT-03/04/06/09/10/11; AT-12 over real partition policies | Fixed a split-brain bug (minority thought itself majority); exposed QUORUM stalling when the resting mesh has no majority |
| 20 | Oct 30 | Depot **backhaul** (wired/cellular between depots), cut by partitions or `backhaul_cut`; drones never use it | Real depots are wired; without it QUORUM never claimed on spread-out maps; all gates pass again |
| 21 | Oct 31 | Replay viewer = re-simulation (deterministic), Load-log verification, film mode, scripted 6-scene demo, offline rendering | TC-13 without per-tick snapshots |
| 22 | Nov 20 | **Planned silence**: learned radio-shadow map (G-counter CRDT per 100 m cell, piggybacked on gossip), lease sized `clamp(base, 1.25 x dark + base/4 + 5 s, 90 s)`, per-write lapse rule for I3; `pact_fixed_lease` ablation | False failovers (lease expiry with live owner) -47 to -56 %, +1.9 deliveries in canyon; cost +9 % radio bytes; real death in a shadow re-opens after up to ~94 s |
| 23 | Nov 20 | Publish 30 seeds (720 runs) | 5-seed 86.3 % was a favourable draw; at 30 seeds AT-05 passes (PACT 0 %, central -40 %) |
| 24 | Nov | Scaling run 6/12/24/48 drones, constant load per drone | msgs/drone/min flat (74 -> 85); bytes grow 1.2 -> 6.6 KB/s; cbba_plain dups 0.3 -> 10.4/run; PACT 0 |
| 25 | Nov | Same-stack fence ablation `pact_nofence` | Reviewer: cbba_plain isn't like-for-like. Result: identical logs to pact in all runs; the fence was never exercised - upstream layers (leases, zombie-stop, policy, merge) already stop second claimants; fence is defence in depth |
| 26 | Nov | Competitor `leader_elect` (Raft with PreVote, CheckQuorum, stickiness; hop-by-hop over radio; ideal routing in its favour) | Ties PACT on hub loss (71.4 vs 72.5 %), but cut-off side 0 claims, 4/4 split 0 claims fleet-wide, 10-25 % fewer parcels, 1.3-2.4x messages, 53 elections/run on canyon |
| 27 | Nov | Faults beyond lease assumptions (clock skew 20 %, latency to 25 s, stalled drone 90/120 s) | Only a stalled drone (lease clock frozen while another claims) breaks without the fence: 12 dups in 60 runs without lock, 0 with (4.2-4.6 refusals/run). Skew/latency alone: 0 dups |

AeroPACT has its own log `aeropact/docs/DECISIONS.md` (D-22..D-33 referenced in commits: safety/depot defects, PX4
in the loop, authenticated UDP mesh, film mode D-33).

---

## 8. TLA+ formal model (docs/formal/)

**File:** `PACTOwnership.tla` (213 lines), TLC 1.7.4, Java 21, run 20 Nov 2026. Mirrors `sim3d/src/p2p/ownership.ts` and
`DepotNode.ts`. Scope: **one parcel, one depot, 2 drones** (3-drone run partial).

**What is modelled:**
- Variables: `now` (real time, bounding only, no node reads it), `clk` (local clocks), `skew` (drift used), `rec` (depot
  record: st, epoch, owner, lease, seenAt), `owns` (epoch each drone believes it owns), `lease`, `lastAck` (owner-local
  WRITE time of last confirmed renewal), `alive`, `net` (set of in-flight msgs: may be lost, duplicated, reordered;
  never forced to deliver -> covers any partition), history vars `granted`, `badReopen`, and `seen` (drone's monotonic
  replica epoch).
- Actions: Tick; Drift(n) (one clock gains a tick, up to DriftBudget); Claim(d,e,L) (optimistic claim of e+1 with lease L
  from {2,4}: covers adaptive planned-silence leases; stale knowledge allowed but never older than own replica);
  Renew; RecvAck (lastAck := write time of confirmed renewal); **ZombieStop** (owner stops when clk - lastAck > lease);
  RecvLost; RequestPickup (only while lease live); Crash; DepotClaim (only UNASSIGNED at next epoch; loser gets "lost");
  DepotRenew; **DepotReopen** (only when clk[depot] - seenAt > lease + Margin; records badReopen if owner still live);
  **DepotPickup** (FenceDepot: grant only owner of current epoch; mutant: grant anyone); Lose(m).
- Properties: `TypeOK`; **NoDoublePickup** (I1: |granted| <= 1); **NoReopenUnderLiveOwner** (I3: never re-open while
  owner holds a live lease); **EpochMonotonic** (temporal: depot epoch never decreases; I2).

**MC.cfg constants (real protocol):** Drones = {d1, d2}; Leases = {2, 4}; Margin = 2; DriftBudget = 1; MaxTime = 6;
MaxEpoch = 3; FenceDepot = TRUE; CHECK_DEADLOCK FALSE.

**Results:**
| Config | Result | States |
|---|---|---|
| MC.cfg (real protocol) | **no violation** of TypeOK, NoDoublePickup, NoReopenUnderLiveOwner; stopped manually before exhausting queue | 976,011,155 generated, **201,334,513 distinct**, 126.7 M left, depth >= 17 |
| MC_mutant_nofence.cfg (FenceDepot = FALSE, the plain auction) | **NoDoublePickup violated** | 1,168,398 generated, depth 9 |
| MC_mutant_nomargin.cfg (Margin = 0, ignores drift) | **NoReopenUnderLiveOwner violated** | 1,253,406 generated, depth 9 |
| 3 drones, MaxTime 7 (earlier) | no violation | 165,709,440 distinct, stopped for memory |

TLC also caught a modelling bug: an earlier version let a drone re-claim an epoch it had owned from stale knowledge
(code can't); found at depth 13; fixed by adding `seen`.
**Honest framing:** bounded, partially explored, one-parcel abstraction of the TypeScript code, not a proof of the
implementation. The mutants show the checker is not vacuous (removing either safeguard breaks quickly). Deck: "201 M
states, 0 errors (bounded)".
Takeaway for Decision 27: the model predicts that without the fence, double hand-off needs drift beyond the margin or
delayed/reordered messages; the sim found the realistic trigger is a stalled drone.

---

## 9. The final deck (KPIT Sparkle expert review)

File: `docs/slides/sparkle/out/INSP27001692_PANGnovates.pptx` (+ .pdf), built 21 Nov 23:12 by `build_native.py` /
`build_pptx.ps1` on the official KPIT "Sparkle Idea presentation template 2026-27" (native editable shapes, Work Sans,
lime 78D200 / deep green 428003 / violet 753DFF). Entry ID **INSP27001692**. 6 content slides + template closing slide.
Each slide states "KPIT asks ..." and answers it; sources printed on each slide; illustrations AI-generated. Rules from
commit 870cb0a: no middle dots, em/en dashes or daggers on slides. Earlier generations: 12-slide image-model deck
(PACT_DECK_DESIGN_AND_PROMPTS.md, "KPIT Studio" design system v2), 13-slide HTML deck (docs/slides/*.html), v5-v10
builds.

### Slide 1 - Opening
- Title: **PACT: Partition-Aware Coordination for Transport**; category "Decentralized Multi-agent Coordination for
  Autonomous Logistics"; **PANGnovates - Saveetha Engineering College**.
- Team: Nanda Kishor Suresh Priya (Team Lead & Systems Engineer), Ganesh Kumar T (Robotics & Simulation Engineer), Aman
  Singh (Verification & Test Engineer), Paul Shervin P (Research & Hardware Engineer); Dr. Karthika R N (Project Guide /
  Mentor).
- Say (0:00-0:30): who we are, the category, team and guide.

### Slide 2 - "What is the innovation in your idea?"
- KPIT asks: How is it innovative? Why best suited? What is unique?
- Headline: **"Removing the hub is the easy part. It also removes who owns each parcel."**
- City illustration with four callouts: Local auction (neighbours only); Radio shadow (silence is planned); Hub dark (no
  brain to lose); Depot = the lock (newest claim only).
- "Where the obvious designs break": Elect a new leader -> cut-off side stalls, 0 claims in a split (measured); Auction
  with no fencing -> double-delivers in a split, 3.7-17.8 per run; Greedy nearest job -> no priorities/deadlines, 66.5 %
  on time.
- "What PACT adds" (5 tiles with numbers): Depot lock at hand-off (newest claim takes parcel; frozen drone 12 dups -> 0);
  Planned silence (leases sized from radio-shadow map; false failovers -56 %); Layered ownership (cut-off owners stop
  themselves; 0 duplicates in 180 split runs); Failure confirmed by peers (probe before declaring; lost drone declared in
  3.7 s); Formally model-checked (TLA+ bounded: loss, splits, drift; 201 M states, 0 errors).
- Say: Hook first: everyone will remove the hub; the hard part is ownership without a coordinator. All failure modes
  measured. The depot lock never had to refuse anyone in normal runs (leases and split rule do the work); when a drone
  stalls, it blocked 12 duplicates. TLA+ is bounded (2 drones, 1 parcel).

### Slide 3 - "Key Differentiators"
- KPIT asks: unique features vs similar solutions.
- Headline: **"Four designs, same faults. Only PACT keeps both sides of a split working."**
- Table (Central hub no standby | Leader vote | Neighbour auction no fence | PACT):
  - On time, hub dies: 44.7 % x | 71.4 % | 73.1 % | **72.5 %**
  - Duplicates, radio split: not run | 0 (shared board*) | 3.7-17.8 x | **0 / 180 runs**
  - Cut-off side keeps working: no hub | 0 claims x | yes | **yes (STRICT / OPT.)**
  - Delivered / on time, split: not run | 25.4 / 86 % | 28.8 + dups | **28.8-31.4 / 77-81 %**
  - Duplicates, 48 drones: stalled | not run | 10.4 / run x | **0**
  - What it costs: one server, one outage | stalls in a split | correctness | radio traffic
  - *Leader vote claims through one board both sides can reach, so its 0 is by construction; it is on time more often
    but only its majority side delivers.
- "The price we pay": **77-122 msgs/drone/min**; bytes grow with fleet size; depots need a backhaul; still 1.3-2.4x less
  than a leader vote.
- Operator: no hub to run, saves about **Rs 73,400/year** (AWS EC2 t3.medium x2, Mumbai, $0.0448/h, Rs 93.5/$: 2 x 0.0448
  x 8760 h x 93.5 ~= Rs 73,390); safety layer untouched.
- Say: read each row as one moment of the night. Leader vote (Raft, ideal routing in its favour) ties on hub loss but
  its cut-off side makes 0 claims and it delivers 25.4 vs 31.4, at 1.3-2.4x radio. Neighbour auction double-delivers in
  splits and as fleet grows. PACT's price: radio; bytes 1.2 -> 6.6 KB/s per drone from 6 to 48 drones.

### Slide 4 - "Prototype / Proof of concept"
- Headline: **"It runs: 1,700+ simulator runs, a ROS 2 build and PX4 SITL."**
- 65 s demo video (click to play): 0:19 hub killed; 0:29 PACT goes on; 0:40 split, 0 dup. Side by side, 12 drones, same
  seed: **central hub 7 delivered vs PACT 18 delivered**. Radio split: 6 drones split 3 | 3, both sides work, 0 dups.
- AeroPACT (ROS 2, kinematic): on time healthy -> hub dies: central **59 -> 20 %**, PACT **70 -> 67 %**; 45 / 45 runs held
  every invariant. PX4 SITL: 4 autopilots, 6 / 6 delivered.
- Test counts: Simulator **444 tests, 75 / 75 scenarios**; AeroPACT **692 tests, 9 / 9 acceptance, 4 / 4 PX4**. Limit:
  no real flights yet.
- Say: each moment of the slide-2 story is its own seeded scenario; no single run is the whole night. AeroPACT runs the
  full ROS 2 graph on a kinematic backend (6 drones, 5 seeds). PX4 v1.16 SITL with 4 x500 airframes: 6/6 delivered; a
  motor cut is declared failed before the job is re-offered.

### Slide 5 - "Future plans / next steps"
- Headline: **"Next: from simulator to real drones, each step with a number to hit."**
- Timeline: DONE Nov 2026 software (two builds, 1,700+ runs, 0 dups) -> Dec 2026-Feb 2027 hardware-in-loop (PACT on Pi 5 +
  ESP32, <= 0.2 Mbit/s per channel) -> Mar-Jun 2027 indoor flights (4-6 drones, live faults, 0 dup, 0 loss of
  separation, netted cage) -> Jul-Dec 2027 outdoor pilot (4 km hospital route, 200 deliveries, partner, DGCA rules).
- Kit per drone **Rs 17,218** (Pi 5 Rs 13,409 + ESP32-S3 Rs 1,299 + microSD/regulator/cooler Rs 2,510, incl. GST, 20 Nov
  2026); airframes and flight controllers extra. Rig image is an AI concept.
- Features with targets: PH1 delta gossip (<= 0.2 Mbit/s per channel at 48 drones, today 2.5); PH1 latency-tolerant leases
  (>= 60 % on time at 25 s latency, today 28 %); PH1 depot failover (0 parcels lost in a depot crash); PH2 relay drone
  (heal splits within 60 s); PH3 wind-aware bids (0 battery-reserve breaches).
- Say: ESP-NOW runs at 1 Mbit/s nominal, Espressif measured ~214 kbit/s open air; our 48-drone fleet sends ~2.5 Mbit/s
  today, so delta gossip + splitting across channels is Phase 1 work. Latency-tolerant leases answer our own finding
  (faults_lock: 25 s delays -> 28 % on time).

### Slide 6 - "Technical Details and Reports"
- Headline: **"Proven research, rebuilt for drones, tested in 1,700+ seeded runs."**
- 1 Research we build on: market auctions (Choi 2009) -> drones bid; leases (Gray & Cheriton 1989) -> silent owner stops
  itself; fencing tokens (Kleppmann 2017) -> depot lock; CRDTs (Shapiro 2011) -> one shared job board, no server;
  phi-accrual + peer probes (Hayashibara 2004) -> lost drone in 3.7 s; TLA+ (Lamport 2002) -> 201 M states, 0 errors.
- 2 Findings (30 seeds): duplicates per run in split: neighbour auction 17.8 vs PACT 0 (180 runs); on-time drop when hub
  dies: central -29.8 pts, leader vote -3.1, PACT 0; claims by cut-off side in 4|4 split: leader vote 0, PACT STRICT 8;
  frozen drone 90-120 s: lock off 12 dups vs lock on 0 (cost 4.4 refused sorties/run; skew or delay alone 0 dups);
  fleet 6 -> 48: whole-fleet radio 7 -> 316 KB/s, PACT duplicates 0.
- 3 Reports: QR codes for code, demo video, reports. Limits: simulation only, radio ~N^2, 2 near-misses, 28 % on time at
  25 s delay.
- Speaker notes (good "how it works" crib): bids every 2 s (priority, deadline, distance, energy; ties -> lower ID);
  claim = epoch + 20 s lease renewed every 5 s; silent owner stops at lease end, depot re-opens only after lease x 1.02 +
  2 s; depot hands parcel only to newest epoch; peers probe and declare a silent drone lost in 3.7 s median and its
  parcel is re-ordered; separate safety layer never imports coordination code. 2 split runs logged one loss of
  separation each.

### Slide 7 - template closing slide (no PACT text).

**Reviewer documents (docs/submission/):** PACT_01_Project_Summary, PACT_02_Technical_Design_Document,
PACT_03_Evaluation_and_Results_Report, PACT_04_Setup_and_Reproduction_Guide (.docx + pdf; built by src/*.js). Decision
23 notes they still quote 5-seed figures. Demo videos: 3:10 (`video/out/pact_video_share.mp4`, 52 MB) and 60 s / 65 s
cut; README links a Google Drive copy.

---

## 10. KPIT form answers (docs/KPIT_FORM_ANSWERS.md) - as submitted (5-seed numbers)

- **Title:** PACT: Partition-Aware Coordination for Transport. **Category:** Decentralized Multi-agent Coordination For
  Autonomous Logistics.
- **Q3 Solution stage:** (c) research proposal ready and we have expertise working on the solution.
- **Q5:** Solution is an integral part of a larger product. **Q6 (294/300):** PACT is the coordination layer of a larger
  drone delivery system, on each drone's computer above autopilot, sensors and depots; 3D simulator, 300+ tests,
  benchmark vs 3 baselines; next ROS 2 + PX4, then hardware.
- **Q4 Solution (2976/3000):** 7 mechanisms: (1) auction scored by priority, distance, deadline, energy, pad demand;
  bid only if payload fits and battery covers job + pad + reserve; CLAIM; lower bid backs off. (2) Fenced ownership:
  epoch + lease renewed by heartbeat; silent owner -> lease ends, re-open at higher epoch; zombie-stop; depot gives
  parcel only to highest valid epoch. (3) CRDT job board synced by gossip; dead-zone drone keeps working and merges back.
  (4) Partition policy STRICT/QUORUM/OPTIMISTIC. (5) Safety: planned paths in heartbeats, one fixed give-way rule, never
  depends on auction. (6) Energy reserve, pads booked ahead. (7) Failure declared only on real evidence.
  Prototype: deterministic 3D TS + React Three Fiber sim, 8 city maps (2-12 km), ~30 YAML fault scenarios, A* routes,
  browser + headless, same seed = same log hash. Results (5-seed): hub dies at 180 s, central 86.3 -> 56.8 %, PACT
  stays 86.3 %; 240-run sweep, PACT 0 double deliveries, plain auction up to 17.8/run. Verification: 300+ tests,
  scenario checks, 100-run bench, 240-run sweep. Next: ROS 2 + PX4 in Gazebo, then small indoor fleet.
- **Q9 Uniqueness (1115/1200):** built for links that break; joins three rarely combined ideas: local auction, ownership
  fenced by epochs/leases/depot check, gossiped CRDT board on each drone; fixed rule for cut-off drones. Advantages: no
  SPOF (86.3 vs 56.8 %), never delivers twice (0 in 240 runs vs 17.8), safe (one give-way rule, 0 loss of safe gap),
  energy-aware, cheap (low compute, small messages, scales by adding drones), open and fair to test.

---

## 11. Key numbers cheat-sheet (30-seed unless noted)

- Hub loss (s1, 6 drones coastal_metro, hub killed 180 s): PACT 72.5 -> 72.5 %; central 74.5 -> 44.7 % (-40 %,
  -29.8 pts); leader_elect 71.4 %; greedy 66.5 %; cbba_plain 73.1 % (but 86 dup deliveries in 120 runs). Deliveries
  after kill: PACT 15.9, central 3.6. Total: 19.0 vs 7.0.
- Splits (AT-12 sweep, 30 seeds): at03 STRICT 76.9 % / 28.8, QUORUM 80.8 % / 30.0, OPT 80.9 % / 31.4; canyon STRICT
  90.7 %, QUORUM 82.1 %, OPT 82.8 % / 37.0; cbba_plain 3.67 and 17.8 dups/run. PACT 0 dups.
- Failure: declared 3.7 s median (quorum), replacement claimed 9.7 s median vs baselines 66.1-71.6 s (fixed 60 s timeout).
- Planned silence: canyon lease expiries 14.33 -> 6.33 (-56 %), dm_healthy 7.80 -> 4.13 (-47 %).
- Scale 6/12/24/48: msgs/drone/min 74/78/81/85; KB/s per drone 1.2/2.2/3.6/6.6; fleet 7 -> 316 KB/s; cbba dups 0.3 ->
  10.4; PACT 0.
- Message budget: 77-122 msgs/drone/min (beacons excluded); AT-11 N=30: 88.6 (QUORUM), tick p95 12 ms (budget 50).
- Backhaul: ~143 copies/min/depot, 3.4 KB/s (coastal_metro); up to 500/min.
- Convergence after heal: 2.0-2.4 s (bound 10 s).
- Lease: 20 s, renew 5 s, owner stops at 20 s on own clock, depot re-opens at 22.4 s.
- Tests: sim3d 444 (deck) / 422 (README); 75/75 scenarios; AeroPACT 692 tests, 9/9 kinematic, 4/4 PX4 SITL.
- TLA+: 201,334,513 distinct states, 0 violations; mutants fail at depth 9.
- Runs: 1,700+ simulator runs total (720 bench + 240 sweep + scale + nofence + leader + faults_lock + radiomap ...).
- Cost: no-hub saving ~Rs 73,400/yr; companion kit Rs 17,218/drone.
- Maps: 8 (coastal_metro, coastal_testbed, harbour_metro_xl 12 km, dense_metro_core, flatland_rural, industrial_port,
  river_valley, island_archipelago); ~35 scenarios.

---

## 12. Project timeline (git log, 130 commits, branch at time of writing `deck-final-kpit-sparkle`)

| Date (2026) | Milestone |
|---|---|
| Oct 7 | Repo created (gitignore, README) |
| Oct 8 | sim3d scaffold (Vite + React + TS); seeded RNG, procedural city, landmarks, NFZ, wind, shards, depots; determinism tests |
| Oct 9 | Scenario types/YAML loader; task model + task board; battery, obstacles, path planner; drone agent, controller, coordinator; workload generator |
| Oct 10 | Fixed-step engine + fault injection; renderer (city, drones, overlays); UI panels |
| Oct 12 | App shell, telemetry bridge, golden hash pins; maps as YAML (Decisions 1-4) |
| Oct 13-14 | Generator flags, water modes, new maps (dense_metro_core, flatland_rural, industrial_port), radio dead zones |
| Oct 15-16 | Canyon/clutter scenarios, pad reservations + outages, public pads, weather/ceilings |
| Oct 17-19 | Terrain, river_valley map, on-board sensing for separation; **AeroPACT (ROS 2 + Gazebo) first commit Oct 19** |
| Oct 20 | Islands/lakes, scenario tiers; AeroPACT CI, hypothesis property tests (C++ oracle) |
| Oct 21-22 | Acceptance suite, root Makefile, pluggable systems + central hub baseline, kill_service, bench runner, first bench |
| Oct 24 | cbba_plain baseline |
| Oct 25 | AeroPACT: defects fixed, **PX4 autopilot in the loop**, authenticated UDP mesh, per-vehicle launch; AT-12 sweep, SVG plots |
| Oct 26-27 | Depot-siting world-gen fix; sweep reruns |
| Oct 30 | **P2P layer** (CRDT replicas, gossip network, partition policies, failure detector; Decisions 16-20); AeroPACT merged into `aeropact/` with history |
| Oct 31 | Replay viewer, film mode, scripted demo (TC-13 closed); deck slides as HTML; demo video pipeline; reviewer documents (4 docx) |
| Nov 20 | **Planned silence** + 30-seed benchmark; **TLA+ model checked**; README at 30 seeds; expert-review deck sources |
| Nov 21 | Final KPIT Sparkle deck v9 then v10 (every slide answers its KPIT question; sources on each slide); Decisions 24-27 evidence |
| Nov 21 (uncommitted) | Title slide role names updated (Systems Engineer, Verification & Test Engineer, Research & Hardware Engineer) |

Night runs: 2026-10-20 (baselines, bench, README rewrite), 2026-10-24/25 (cbba_plain, sweep, plots, world-gen fix),
2026-10-30/31 (one repo for both sims, TC-13, film mode, video 3:10 + 60 s with subtitles; 391 tests, 75/75; AeroPACT
692 tests, 9/9, 4/4 PX4 in ~45 min).

---

## 13. Glossary

- **PACT**: Partition-Aware Coordination for Transport.
- **Partition / split / split-brain**: the radio network splits into groups that can't hear each other; split-brain =
  both sides act on the same job.
- **Hub / central controller**: one server that dispatches all drones (the SPOF KPIT wants removed).
- **Depot**: ground station with parcel hand-off bays and 1-3 charging pads; a local resource and arbiter, not a fleet
  controller. Runs a **DepotNode** (intake, pickup arbitration, only lease re-opener, shard-lease authority).
- **Depot lock / fence / depot arbitration**: depot hands a parcel only to the owner of the newest (highest) epoch;
  others get TASK_TAKEN.
- **Epoch**: per-task counter that rises each time the job is re-assigned/re-opened; a fencing token.
- **Fencing token**: monotonically increasing number a resource uses to reject stale holders (Kleppmann).
- **Lease**: time-limited ownership (default 20 s, renewed every 5 s by heartbeat). **Lease TTL** its length.
- **Drift margin / grace**: observer (depot) waits lease x (1 + 0.02) + 2 s before re-opening, so it never beats the
  owner's own expiry even with clock drift.
- **Zombie / zombie owner**: a drone still acting on a job whose lease expired. **Zombie-stop (I3)**: the owner stops on
  its own clock at lease end even if it hears nobody.
- **Single-writer rule**: only the origin depot writes PICKED_UP, lease re-opens, ABORTED+replacement, shard-lease
  grants; drones only claim over UNASSIGNED.
- **Point of no return / sticky ownership**: after pickup the lease doesn't expire on silence.
- **Claim / bid / outbid**: drone broadcasts CLAIM with its score; a better bid wins, ties to lower drone ID.
- **CBBA**: Consensus-Based Bundle Algorithm (Choi, Brunet, How 2009), decentralized auction; PACT uses "CBBA-lite".
- **Bundle**: ordered list of up to B=3 tasks a drone plans to do.
- **cbba_plain / neighbour auction / plain auction**: baseline: same radio auction with no epochs, leases or depot
  arbitration.
- **CRDT**: Conflict-free Replicated Data Type; replicas merge in any order (commutative, associative, idempotent) and
  converge. LWW-register (last-writer-wins by key), OR-set (observed-remove set), G-set (grow-only), G-counter.
- **Replica / ReplicaBoard / job board / order board**: each node's own copy of all task records.
- **Ledger**: global TaskBoard in sim, under pact just a read-only merged view for UI/metrics.
- **Gossip**: epidemic protocol: nodes periodically push changes (delta) to neighbours, which relay them.
  **Delta-state gossip**: only changed entries. **Anti-entropy / digest**: periodic summary (every 5 s) to find and fix
  differences. **Fan-out**: peers per round (3).
- **Backhaul**: wired/cellular link between depots carrying the same gossip; not a hub; drones never use it; can be cut.
- **Heartbeat / beacon**: frequent broadcast (position, intended path, status); 10 Hz link-layer beacons excluded from
  message counts.
- **Quorum**: majority. QUORUM policy = claim new work only if a majority of the configured **fleet roster** (minus
  declared-failed) is reachable. **Failure quorum** = 2 independent observers agreeing a drone is lost.
- **Partition policies**: STRICT (shard lease on my side), QUORUM (majority reachable; default), OPTIMISTIC_BOUNDED
  (limited low-priority claims, never P1).
- **Shard / shard lease**: 500 m hex region; lease = right to claim new tasks originating there; delegation/hand-back.
- **Phi-accrual detector**: suspicion level phi from heartbeat inter-arrival stats instead of a fixed timeout
  (Hayashibara). States ALIVE / SUSPECT / UNREACHABLE / DECLARED_FAILED.
- **Indirect probing**: ask k neighbours "have you heard X?" (PROBE / PROBE_ACK).
- **Expected observer**: a peer that should have heard the drone given range and mapped radio zones; only these vote.
- **Endurance bound**: max time aloft from SOC; silence longer than this proves the drone is down.
- **DISTRESS**: drone's own failure broadcast; sticky declaration.
- **Replacement parcel / re-order**: lost in-flight parcel re-ordered from depot as priority 1 only after DECLARED_FAILED.
- **Planned silence / radio map**: learned per-100 m-cell dark fraction (G-counter CRDT gossiped); leases lengthened to
  cover forecast dark stretches (max 90 s). **False failover / false re-open**: lease expiry with a live owner.
- **SOC**: state of charge. **Reserve**: 20 % + reach nearest pad, pessimistic. **Pad reservation**: booking a pad.
- **Safety layer**: independent geofence/SOC floor/separation reflex; HOLD, RTL (return to launch), LAND_NEAREST,
  CONTINUE_COMMITTED. **Give-way rule**: fixed priority order every drone evaluates the same way. **Loss of
  separation**: two drones closer than the safe gap. **DAA**: detect and avoid (45 m onboard sensing). **ORCA**: optimal
  reciprocal collision avoidance.
- **Geofence / NFZ / TFR**: allowed area / no-fly zone / temporary flight restriction (e.g. stadium).
- **Radio dead zone / radio shadow**: area with reduced range/extra loss (tall buildings, cranes). **radio_blackout**.
- **Fault injection**: scripted faults: kill_drone, kill_service(central_hub), partition, link_loss, clock_drift,
  battery_drain, close_zone, urgent_job_burst, pad_outage, depot_outage, weather_front, storm_cell, altitude_cap,
  backhaul_cut.
- **Determinism / seed / event-log hash**: fixed 20 Hz step + seeded RNG + ordered iteration => identical JSONL log and
  hash for the same scenario + seed (AT-01). **Golden pins**: pinned hashes in tests.
- **Bootstrap CI**: 95 % confidence interval by resampling seeds. **Paired seeds**: every system gets the same world,
  workload and faults.
- **On-time rate**: tasks due inside the window delivered by deadline / tasks due.
- **Systems**: pact, pact_fixed_lease, pact_nofence, central_full, central_hub_loss, greedy_nearest, cbba_plain,
  leader_elect.
- **Raft / leader election / PreVote / CheckQuorum / term**: consensus protocol; leader needs strict majority of roster.
- **TLA+ / TLC**: Lamport's spec language / its explicit-state model checker. **Mutant**: deliberately broken model.
- **sim3d**: TypeScript + React Three Fiber simulator. **AeroPACT**: ROS 2 Jazzy C++ lifecycle-component port with
  Gazebo Harmonic and **PX4 v1.16 SITL** (software-in-the-loop autopilots, x500 airframes). **Kinematic backend**:
  simplified motion instead of full physics.
- **ESP-NOW**: Espressif peer-to-peer Wi-Fi protocol (target radio for hardware phase); **Pi 5** companion computer.
- **Tier**: tutorial/standard/hard/stress scenario gate. **AT-xx**: acceptance test. **TC-xx**: task card. **REQ-xx**:
  requirement. **I1-I6**: invariants.
- **BVLOS**: beyond visual line of sight; **DGCA**: India's aviation regulator; **FAA Part 135**: US air-carrier rule.

---

## 14. Tough judge Q&A (crisp, grounded answers)

**Novelty and design**

1. **Q: Decentralized auctions (CBBA) exist since 2009. What's actually new?**
   A: We don't claim the auction. The new part is ownership under splits: epoch-fenced leases with asymmetric
   owner/observer timing and zombie-stop, a single-writer rule at the origin depot, a physical depot lock, a partition
   policy for cut-off drones, leases sized from a learned radio-shadow map, and evidence-based failure declaration.
   Measured: the same auction without fencing double-delivers 3.7-17.8 times per split run; PACT 0 in 180 runs.

2. **Q: Leases, fencing tokens, CRDTs, phi-accrual: these are textbook distributed-systems tools. Isn't this just
   assembly?** A: Yes, deliberately: proven parts reduce risk. The contribution is mapping them to a physical resource
   (a parcel at a depot) with no synchronized clocks, energy limits and planned radio shadows, then measuring the
   trade-offs (Pareto of policies, ablations, competitor leader_elect) and model-checking the core. Several adaptations
   were needed and are tested: per-write lapse rule for variable leases, single re-opener, expected-observer quorum.

3. **Q: Why not just elect a new leader when the hub dies (Raft)?** A: We built and measured it (leader_elect with
   PreVote, CheckQuorum, ideal routing in its favour). On hub loss it ties PACT (71.4 vs 72.5 %). But in a 2|4 split the
   minority side made 0 claims; in a 4|4 split neither side could elect, 0 claims fleet-wide for 300 s, where PACT made
   ~8 per side; 10-25 % fewer parcels; 1.3-2.4x radio traffic; 53 elections per run on the degraded canyon map.

4. **Q: Why not a central hub with a hot standby?** A: A standby fixes server death, not a radio split: drones cut off
   from the hub (and its standby) still stall. City radio splits fleets (towers, hills, storms). The hub also costs
   ~Rs 73,400/yr for two cloud instances. PACT needs no server at all.

5. **Q: Why not blockchain?** A: Blockchain consensus needs connectivity to a majority or heavy proof work, has
   seconds-to-minutes finality and big messages, and still stalls a cut-off minority, exactly what we must avoid on a
   ~0.2 Mbit/s radio. We don't need Byzantine global ordering of everything; we need one owner per parcel, which epoch
   fencing at the depot gives cheaply. (Our docs list adversarial/Byzantine security as future work, NG3.)

6. **Q: If the depot is the lock, isn't the depot a central hub?** A: No. Each depot arbitrates only its own parcels
   and pads (a local physical resource, assumption T9), like a locker. Losing one depot doesn't stop others; drones
   still coordinate peer to peer. The depot can't be avoided anyway: the parcel physically sits there. And the fence was
   never exercised in normal runs (pact vs pact_nofence identical logs); it's defence in depth that matters when a
   drone stalls (12 dups -> 0).

7. **Q: Isn't the depot backhaul a hidden central network?** A: It's a transport between depots carrying the same
   gossip they'd send by radio; no node directs the fleet through it; drones never use it; it can be cut
   (`backhaul_cut`) and partitions cut it. Real depots are fixed ground infrastructure with wired/cellular links.
   Without it, QUORUM stalls on spread-out maps (that's documented as QUORUM's cost; STRICT/OPTIMISTIC still work).

8. **Q: What happens if two drones really do both claim the same parcel?** A: Concurrent claims are resolved by merge
   order (higher bid, tie to lower ID); the claim window (0.85 s) means the later bidder hears the earlier bid. If
   both still believe they own it, only the newest epoch gets the parcel at the depot; the loser gets TASK_TAKEN and
   flies away empty: at worst one wasted sortie, never two parcels.

9. **Q: How do you prevent a zombie owner without synchronized clocks?** A: Asymmetry. The owner stops at lease end
   on its own monotonic clock (20 s); the depot re-opens only after 20 x 1.02 + 2 = 22.4 s on its clock. With drift
   within 2 %, the old owner has always stopped first. Property tests: 0 unsafe re-opens in 4,000 trials with +/-1-2 %
   drift, loss, delay; the naive symmetric rule broke in 673/2,000. TLA+ mutant with margin 0 fails in 9 steps.

10. **Q: What if a drone's clock drifts more than 2 %, or the drone freezes?** A: We tested beyond the assumption
    (Decision 27): 20 % relative skew and 25 s message delays gave 0 duplicates. A stalled drone (lease clock frozen
    90-120 s) did produce stale pickups: without the depot lock 12 duplicates in 60 runs, with it 0 (4.2-4.6 refused
    sorties per run). That's exactly why the lock exists.

11. **Q: What is the partition policy and which do you recommend?** A: STRICT: claim new work only in shards whose
    lease your side holds (~0 risk, least availability). QUORUM (default): only with a majority of the roster
    reachable; minority sides wait. OPTIMISTIC_BOUNDED: limited low-priority claims, never priority-1, depot backstops.
    All three had 0 duplicates in our sweep; it's an operator dial between availability and risk. On the canyon split
    STRICT gave 90.7 % on time, OPTIMISTIC the most parcels (37.0).

12. **Q: How do you tell a dead drone from one that's just out of range?** A: Phi-accrual suspicion + peer probes, but
    a quorum vote only counts from observers that *expected* to hear it (it must be within 0.8x expected radio range
    given mapped radio zones). Silence alone needs both T_failed and the endurance bound. Before this, out-of-range
    drones were falsely declared 69-172 times per run; after, 0. Real kills are declared in 3.2-4.3 s (median 3.7 s).

13. **Q: What happens to a parcel already in the air when the carrier dies?** A: Ownership is sticky after pickup; we
    never re-assign it on silence. Only after DECLARED_FAILED does the origin depot abort it and order a replacement
    parcel as priority 1 with a fresh window. Median from kill to the replacement being claimed: 9.7 s vs 66-72 s for
    baselines. If the carrier turns up alive and delivers, the pending replacement is cancelled.

14. **Q: What is "planned silence"?** A: Drones learn a shared map of radio-dark cells (CRDT G-counters piggybacked on
    gossip). Before entering a known shadow, the owner announces a longer lease (up to 90 s) so the depot doesn't
    re-open a job whose owner is just behind a building. Cut false failovers 56 % on the canyon map, +1.9 deliveries.
    Cost: ~9 % more radio bytes, and a real death inside a shadow is detected later (up to ~94 s) for pre-pickup jobs.

**Results and evaluation**

15. **Q: Your on-time rate is only 72.5 %. Isn't that low?** A: It's the same as the never-failing central planner on
    the same seeds (74.5 %, CIs overlap): the workload is deliberately tight. The point is the drop: PACT 0 when the hub
    dies vs -40 % for the central fleet. 72.5 % is the honest 30-seed number; an earlier 5-seed run showed 86.3 %.

16. **Q: The plain auction has a similar or higher on-time rate. Why is PACT better?** A: Because it gets there by
    flying parcels twice: 86 duplicate deliveries in 120 bench runs, 17.8 per run in canyon splits, 10.4 per run at 48
    drones even without splits. A duplicate is a lost parcel, wasted energy and a confused customer.

17. **Q: Isn't the simulation rigged in your favour?** A: Every system runs the same maps, seeds, workloads and fault
    scripts (paired seeds). The central planner uses the same score function and has global knowledge with no radio
    limits. leader_elect gets idealized routing and a shared board in its favour. Gates were fixed before runs and not
    tuned (AT-05 failed narrowly at 5 seeds and we reported it). 95 % bootstrap CIs, 30 seeds.

18. **Q: How do you know your results are reproducible?** A: Fixed 20 Hz steps, seeded RNG streams, ordered iteration:
    same scenario + seed = identical event-log hash (AT-01, pinned in tests). The replay viewer re-simulates and verifies
    a saved log event by event. Every number in the deck traces to a file in results/.

19. **Q: Did the depot lock ever actually matter?** A: Honest answer: in 1,380 normal runs pact and pact_nofence
    produced identical logs; the upstream layers already prevented every second claimant. It mattered under a stalled
    drone (12 duplicates in 60 runs without it, 0 with it). It's defence in depth, and the TLA+ mutant without it
    double-hands the parcel in 9 steps.

20. **Q: What does the formal verification really prove?** A: A bounded TLC check of a one-parcel, 2-drone abstraction
    with lossy/duplicating/reordering network, crashes, drift, two lease lengths: 201 M distinct states, no violation of
    no-double-pickup or no-reopen-under-live-owner; both mutants fail in 9 steps. It's not a proof of the TypeScript
    implementation and not exhaustive (we stopped it). We say "bounded" on the slide.

**Scalability and cost**

21. **Q: Does it scale?** A: Tested 6 -> 48 drones with constant load per drone: messages per drone stay ~flat (74 ->
    85/min), duplicates 0 at every size, tick p95 ~12 ms at N=30 (budget 50 ms). The honest limit: bytes per drone grow
    (1.2 -> 6.6 KB/s; fleet 316 KB/s) because gossip carries more of the job board, roughly N^2 fleet-wide. Phase-1
    fix: delta gossip of the board plus splitting the fleet across channels/neighbourhoods, target <= 0.2 Mbit/s per
    channel.

22. **Q: What does it cost to deploy?** A: No hub to run (saves ~Rs 73,400/yr vs two cloud instances). Per drone a
    companion kit ~Rs 17,218 (Pi 5 + ESP32-S3 + accessories), airframes and flight controllers extra. Radio cost
    77-122 msgs/drone/min.

23. **Q: Can ESP-NOW-class radios carry this?** A: Not yet at 48 drones on one channel: we send ~2.5 Mbit/s fleet-wide
    vs ESP-NOW's ~214 kbit/s measured open-air. That's the stated Phase-1 target (<= 0.2 Mbit/s per channel). At 6-12
    drones it's ~1-2 KB/s per drone, well within budget.

**Real-world readiness, safety, regulation**

24. **Q: Has this flown?** A: No. Simulation and SITL only, and we say so on every artifact. We have two
    implementations: sim3d (1,700+ runs) and AeroPACT on ROS 2 + Gazebo with real PX4 v1.16 autopilot software (4
    x500s, 6/6 delivered; 692 tests; 9/9 kinematic acceptance; 4/4 PX4). Next: Pi 5 + ESP32 hardware-in-loop (Dec-Feb),
    indoor cage flights (Mar-Jun 2027), outdoor pilot (Jul-Dec 2027).

25. **Q: How is collision safety handled if coordination fails?** A: Safety is a separate layer that never imports
    coordination code (invariant I4). Drones share intended paths in heartbeats and use one fixed give-way order, no
    negotiation; onboard sensing (45 m) keeps separation even with the radio dead. Honest caveat: 2 sweep runs (STRICT,
    canyon map) logged one loss of separation each; 0 in the 720-run bench.

26. **Q: What about regulation (DGCA / FAA BVLOS)?** A: Out of scope for the prototype; we claim coordination software,
    not an operational system. Removing a tactical controller doesn't remove accountable operators, safety procedures or
    airspace coordination; a human supervisor/dashboard can still exist (assumption C3/O2). Outdoor pilot planned
    with a partner under DGCA rules.

27. **Q: Security: what stops a malicious drone from claiming everything?** A: Out of scope today (NG3). AeroPACT
    already has an authenticated UDP mesh transport (per-drone keys, assumption T6); Byzantine resistance is future work.
    Note depots only hand parcels to the current epoch's owner, which bounds damage to stalled jobs, not stolen parcels.

28. **Q: What if a depot itself dies?** A: Its parcels can't be picked up anyway (they're physically there); other
    depots and drones continue. Already-picked-up parcels still deliver. Depot failover (0 parcels lost in a depot
    crash) is a Phase-1 roadmap target. `depot_outage` is a scenario fault.

29. **Q: What about weather and wind?** A: Weather fronts, storm cells and altitude ceilings are scenario faults; A*
    replans around closed zones; wind only changes energy cost (assumption T11). Wind-aware bids are a Phase-3 target.

30. **Q: Battery: how do you avoid a drone dying mid-route?** A: Hard constraint in every bid: battery must cover the
    job + reaching a charging pad + 20 % reserve, under a pessimistic (+15 %) estimate (I5). Pads are reserved ahead.
    In tests, a 10 % reserve gave more on-time but 13 battery-depleted events; 20 % and 30 % gave none.

31. **Q: What happens under very high latency?** A: Honest weakness: with 0.2-25 s random delays on-time falls to ~28 %
    (still 0 duplicates). Latency-tolerant leases are a Phase-1 target (>= 60 % at 25 s).

32. **Q: Why do drones under QUORUM sometimes do nothing?** A: By design: a minority side can't claim new work.
    Without the depot backhaul a fleet whose resting mesh has no majority component never claims (we found and
    documented it, Decision 19). That's why the policy is selectable and depots have a backhaul.

33. **Q: Is the energy model realistic?** A: Simplified: P = 60 + 170(v/v_cruise)^2 + 60*kg W, accelerated 3x for
    demos, no vertical-speed term. Results are relative between systems (E1), not absolute range predictions.

**Process and team**

34. **Q: How did you verify all this?** A: 444 sim3d unit/property tests (CRDT merge with 10,000 shuffles, I3
    property tests with drift), 75/75 scenario acceptance checks every run (I1, I3, determinism), 720-run bench, 240-run
    policy sweep, scale/ablation/competitor runs, TLA+ model check, and AeroPACT 692 C++/Python tests + Gazebo/PX4
    acceptance.

35. **Q: Why two simulators?** A: sim3d is fast and deterministic for thousands of experiments and the viewer;
    AeroPACT shows the protocol as real robotics software (ROS 2 lifecycle components, Gazebo physics, PX4 autopilots),
    the path to hardware. A protocol change in one is checked against the other.

36. **Q: What did you learn that surprised you?** A: (1) "Out of range" kept being read as "dead": 69-172 false
    declarations per run until we required expected observers. (2) QUORUM over "recently heard" drones caused split
    brain; switching to the fixed roster fixed it but exposed a stall. (3) The depot fence was never needed in normal
    runs; only a frozen drone triggers it. (4) Our 5-seed headline was a lucky draw; we republished at 30 seeds.

37. **Q: Who's the user and what's the business case?** A: Delivery firms, hospitals (medical cargo), disaster relief,
    ports, campuses. Value: no single point of failure, no double deliveries, no hub server to run; it's a coordination
    layer that sits above any autopilot (Q5: integral part of a larger product).

38. **Q: Where does PACT lose?** A: Radio traffic (77-122 msgs/drone/min vs ~0 for a central hub) and bytes growing with
    fleet size; QUORUM stalls on sparse meshes; STRICT can be slower; high latency hurts; leader_elect has a higher
    on-time rate in some split cells (86 vs 81 %) though it delivers fewer parcels; simulation only.
