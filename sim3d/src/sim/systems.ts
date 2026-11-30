/**
 * Systems under test (docs/05_evaluation_plan.md section 5.2, REQ-EVAL-001). A scenario picks one with
 * `system:` (default `pact`); the bench runner overrides it to compare systems on identical worlds, workloads
 * and fault scripts.
 *
 *  - `pact`             decentralised bid / claim / back-off over the radio, epoch-fenced leases (the default), with
 *                       radio-shadow-aware ownership: a learned radio map, planned-silence leases and a connectivity
 *                       term in the bid (Decision 22).
 *  - `pact_fixed_lease` ablation: `pact` exactly as before Decision 22 (fixed leases, no radio map, no connectivity
 *                       term). Same P2P protocol otherwise.
 *  - `central_full`     a central hub assigns idle drones to open tasks every `auction_period_s`, with global
 *                       knowledge and no radio limits; the hub never fails (upper bound).
 *  - `central_hub_loss` the same hub, but `kill_service(central_hub)` takes it down: drones finish the task they
 *                       hold, then hold / return to their pad (no new work).
 *  - `greedy_nearest`   decentralised; each idle drone claims the nearest feasible task straight away, without
 *                       priorities, deadlines or neighbour bids. The board's atomic claim still applies.
 *
 *  - `cbba_plain`       decentralised; the same bid / claim / back-off auction over the radio (consensus among
 *                       neighbours only), but the board is unfenced: no atomic claim, no leases (so no expiry and no
 *                       zombie-stop) and no depot arbitration. A drone treats a task as free unless it can hear the
 *                       drone holding it, so claims made out of radio range lead to duplicate dispatches and
 *                       duplicate deliveries. Invariants I1 / I3 are expected to break for this system.
 *  - `pact_nofence`     evaluation-only ablation (Decision 25): `pact` exactly (P2P replicas, gossip, leases, zombie-stop,
 *                       partition policy, failure detector, radio map, depot re-open on lease expiry), with ONLY the
 *                       depot's epoch fence removed: the origin depot hands the parcel to any drone that asks while
 *                       the task is not DELIVERED / ABORTED (no epoch comparison, no "already granted" refusal, no
 *                       re-fence), and a drone that was handed a parcel delivers it. Unfenced: I1 / I3 are reported,
 *                       not gated. Never a configuration of the real system.
 *  - `leader_elect`     evaluation-only competitor (Decision 26): the obvious alternative to PACT, "elect a new hub when
 *                       the central one dies". While the hub lives it is `central_hub_loss`. After
 *                       `kill_service(central_hub)` the drones run Raft-style leader election over the simulated radio
 *                       (src/sim/LeaderElection.ts: terms, one vote per term, strict majority of the full roster,
 *                       randomized 1.5-3 s timeouts, 0.5 s heartbeats, PreVote + CheckQuorum; RPCs routed hop by hop
 *                       over drone-to-drone links, src/sim/LeaderElectService.ts). The leader dispatches with the
 *                       central planner's rule to the idle drones whose heartbeat acks it hears; no leader, no new work.
 *                       Claims still go through the same atomic, leased task board as the central baselines, so a
 *                       stale leader's double assignment cannot become a double delivery: fenced by construction
 *                       (stale assignments are counted separately). Never a configuration of the real system.
 */
export type SystemId = 'pact' | 'pact_fixed_lease' | 'central_full' | 'central_hub_loss' | 'greedy_nearest' | 'cbba_plain' | 'pact_nofence' | 'leader_elect';

export const SYSTEM_IDS: readonly SystemId[] = ['pact', 'pact_fixed_lease', 'central_full', 'central_hub_loss', 'greedy_nearest', 'cbba_plain', 'pact_nofence', 'leader_elect'];

/** Systems that run the P2P protocol (every drone and depot a node with its own replica, src/p2p). */
export function isP2P(system: SystemId): boolean {
  return system === 'pact' || system === 'pact_fixed_lease' || system === 'pact_nofence';
}

/** P2P systems with radio-shadow-aware ownership on (Decision 22). */
export function usesRadioMap(system: SystemId): boolean {
  return system === 'pact' || system === 'pact_nofence';
}

export type Allocation = 'auction' | 'central' | 'greedy' | 'cbba';

/**
 * Systems that keep the ownership fencing (atomic claims, leases, depot arbitration); I1 / I3 are gated for these only.
 * `pact_nofence` keeps leases and the P2P protocol but not the depot fence, so it is reported as unfenced.
 */
export function isFenced(system: SystemId): boolean {
  return system !== 'cbba_plain' && system !== 'pact_nofence';
}

/** P2P systems whose origin depots enforce the epoch fence at pickup (every P2P system but the `pact_nofence` ablation). */
export function depotFence(system: SystemId): boolean {
  return system !== 'pact_nofence';
}

export function allocationOf(system: SystemId): Allocation {
  if (system === 'central_full' || system === 'central_hub_loss' || system === 'leader_elect') return 'central';
  if (system === 'greedy_nearest') return 'greedy';
  if (system === 'cbba_plain') return 'cbba';
  return 'auction';
}

/** Systems whose dispatch depends on the central hub service (`kill_service(central_hub)` affects them). */
export function dependsOnHub(system: SystemId): boolean {
  return system === 'central_hub_loss' || system === 'leader_elect';
}

/** Services that `kill_service` can target. */
export const SERVICES = ['central_hub'] as const;
