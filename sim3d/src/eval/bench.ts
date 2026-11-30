import { SimulationEngine } from '../sim/SimulationEngine';
import { isFenced, isP2P, SYSTEM_IDS, type SystemId } from '../sim/systems';
import type { Scenario } from '../scenario/types';
import { worldConfigFrom } from '../scenario/load';
import { createWorld } from '../world/buildWorld';
import { Rng } from '../world/rng';
import { computeMetrics, type RunMetrics } from './metrics';

/**
 * Benchmark runner (TC-12, REQ-EVAL-002): scenario x system x seed, each run headless for a fixed window of
 * simulated time, metrics from the event log (REQ-EVAL-003). Runs are sequential and deterministic: the same
 * matrix gives the same rows (wall-clock is only used for the compute-time column).
 */

export interface BenchOptions {
  scenarios: Scenario[];
  systems: readonly SystemId[];
  /** Seeds per (scenario, system); run i uses `scenario.seed + i`, so systems are paired on identical seeds. */
  seeds: number;
  windowS: number;
  onRun?: (row: BenchRow, i: number, total: number) => void;
}

export interface BenchRow extends RunMetrics {
  scenario: string;
  map: string;
  system: SystemId;
  seed: number;
  windowS: number;
  eventHash: string;
  events: number;
  tickP95Ms: number;
  /** Messages sent per drone per minute, beacons (HEARTBEAT) excluded (AT-11 budget 120). */
  msgsPerDroneMin: number;
  /** Backhaul copies sent per depot per minute, mean over depots (Decision 20). */
  backhaulPerDepotMin: number;
  /** Backhaul payload bytes per depot per second, mean over depots. */
  backhaulBytesPerDepotS: number;
  /** Radio payload bytes sent per drone per second, beacons (HEARTBEAT) excluded: gossip and protocol overhead. */
  bytesPerDroneS: number;
}

export function runOne(scn: Scenario, system: SystemId, seed: number, windowS: number): BenchRow {
  return runOneWith(scn, system, seed, windowS).row;
}

/** `runOne`, also handing back the engine (event log, nodes) for experiment-specific measures. */
export function runOneWith(scn: Scenario, system: SystemId, seed: number, windowS: number): { row: BenchRow; eng: SimulationEngine } {
  const s: Scenario = { ...scn, seed, system };
  const eng = new SimulationEngine(createWorld(worldConfigFrom(s)), s);
  eng.start();
  const steps = Math.round(windowS / 0.05);
  const times: number[] = new Array(steps);
  for (let i = 0; i < steps; i++) {
    const t0 = performance.now();
    eng.update(0.05);
    times[i] = performance.now() - t0;
  }
  times.sort((a, b) => a - b);
  const m = computeMetrics(eng.events, windowS);
  const row: BenchRow = { scenario: scn.name, map: scn.map, system, seed, windowS, ...m, eventHash: eng.eventHash(), events: eng.events.length, tickP95Ms: Math.round((times[Math.floor(steps * 0.95)] ?? 0) * 100) / 100, msgsPerDroneMin: msgsPerDroneMin(eng, windowS), bytesPerDroneS: bytesPerDroneS(eng, windowS), ...backhaulLoad(eng, windowS) };
  return { row, eng };
}

/** Mean backhaul load per depot: copies per minute and payload bytes per second (Decision 20). */
export function backhaulLoad(eng: SimulationEngine, seconds: number): { backhaulPerDepotMin: number; backhaulBytesPerDepotS: number } {
  const ds = eng.world.depots;
  if (!ds.length || seconds <= 0) return { backhaulPerDepotMin: 0, backhaulBytesPerDepotS: 0 };
  let c = 0;
  let b = 0;
  for (const d of ds) {
    const s = eng.net.backhaulStats(d.id);
    c += s.copies;
    b += s.bytes;
  }
  return { backhaulPerDepotMin: Math.round((10 * c) / ds.length / (seconds / 60)) / 10, backhaulBytesPerDepotS: Math.round(b / ds.length / seconds) };
}

/** Messages sent per live drone per minute, beacons excluded (AT-11). */
export function msgsPerDroneMin(eng: SimulationEngine, seconds: number): number {
  if (!eng.agents.length || seconds <= 0) return 0;
  let n = 0;
  for (const a of eng.agents) for (const [type, v] of Object.entries(eng.net.stats(a.id).byType)) if (type !== 'HEARTBEAT') n += v?.sent ?? 0;
  return Math.round((10 * n) / eng.agents.length / (seconds / 60)) / 10;
}

/** Radio payload bytes sent per live drone per second, beacons excluded. */
export function bytesPerDroneS(eng: SimulationEngine, seconds: number): number {
  if (!eng.agents.length || seconds <= 0) return 0;
  let n = 0;
  for (const a of eng.agents) for (const [type, v] of Object.entries(eng.net.stats(a.id).byType)) if (type !== 'HEARTBEAT') n += v?.bytes ?? 0;
  return Math.round(n / eng.agents.length / seconds);
}

// ---- AT-06-style recovery experiment (REQ-EVAL-004 recovery-time CDF) -------------------------------------------

export interface RecoveryRow {
  system: SystemId;
  seed: number;
  victim: string;
  task: string;
  tKill: number;
  /** Sim seconds from the kill to the declaration that ordered the replacement (pact: the origin depot's peer_failed;
   * baselines: their fixed endurance-bound stand-in, `SIM.tFailed`). null: never declared within the run. */
  detectS: number | null;
  /** Declaration -> first claim of the replacement by another drone (AT-06 recovery). null: not claimed. */
  recoveryS: number | null;
  /** Kill -> replacement claimed. */
  totalS: number | null;
}

/**
 * Per system and seed: run once to find the first pickup after `afterS`, then rerun with that carrier killed 10 s
 * later (sudden death), and measure detection and recovery from the event log (Decision 18 definition). Every system
 * re-orders a lost parcel the same way (priority 1, fresh window; Decision 19).
 */
export function runRecovery(scn: Scenario, systems: readonly SystemId[], seeds: number, o: { afterS?: number; tailS?: number } = {}): RecoveryRow[] {
  const afterS = o.afterS ?? 120;
  const tailS = o.tailS ?? 200;
  const rows: RecoveryRow[] = [];
  const runFor = (s: Scenario, seconds: number) => {
    const eng = new SimulationEngine(createWorld(worldConfigFrom(s)), s);
    eng.start();
    for (let i = 0; i < Math.round(seconds / 0.05); i++) eng.update(0.05);
    return eng.events;
  };
  const taskOf = (e: { data: Record<string, unknown> }) => (typeof e.data.task === 'string' ? e.data.task : undefined);
  for (const system of systems) {
    for (let i = 0; i < seeds; i++) {
      const seed = scn.seed + i;
      const pick = runFor({ ...scn, seed, system, faults: [] }, afterS + 210).find((e) => e.type === 'picked_up' && e.t > afterS);
      if (!pick || !pick.agent) continue;
      const task = taskOf(pick)!;
      const tKill = Math.round((pick.t + 10) * 20) / 20;
      const ev = runFor({ ...scn, seed, system, faults: [{ t: tKill, type: 'kill_drone', id: pick.agent }] }, tKill + tailS);
      const re = ev.find((e) => e.type === 'task_reordered' && e.data.of === task);
      const decl = re && isP2P(system) ? ev.find((e) => e.type === 'peer_failed' && e.data.peer === pick.agent && e.data.node === task.split(':')[0]) : re;
      const declT = decl ? decl.t : null;
      const claim = re ? ev.find((e) => e.type === 'claimed' && taskOf(e) === re.data.task && e.agent !== pick.agent) : undefined;
      const r1 = (x: number) => Math.round(x * 10) / 10;
      rows.push({ system, seed, victim: pick.agent, task, tKill, detectS: declT === null ? null : r1(declT - tKill), recoveryS: claim && declT !== null ? r1(claim.t - declT) : null, totalS: claim ? r1(claim.t - tKill) : null });
    }
  }
  return rows;
}

export function runBench(o: BenchOptions): BenchRow[] {
  const rows: BenchRow[] = [];
  const total = o.scenarios.length * o.systems.length * o.seeds;
  for (const scn of o.scenarios) {
    for (let i = 0; i < o.seeds; i++) {
      for (const sys of o.systems) {
        const row = runOne(scn, sys, scn.seed + i, o.windowS);
        rows.push(row);
        o.onRun?.(row, rows.length, total);
      }
    }
  }
  return rows;
}

// ---- statistics ---------------------------------------------------------------------------------------

export interface Estimate {
  mean: number;
  lo: number;
  hi: number;
  n: number;
}

/** Mean with a 95 % percentile-bootstrap CI (docs/05 section 5.5). Seeded, so the summary is reproducible. */
export function bootstrapMean(xs: readonly number[], resamples = 2000, seed = 1): Estimate | null {
  if (!xs.length) return null;
  const mean = xs.reduce((a, b) => a + b, 0) / xs.length;
  if (xs.length === 1) return { mean, lo: mean, hi: mean, n: 1 };
  const rng = new Rng(seed);
  const ms: number[] = [];
  for (let r = 0; r < resamples; r++) {
    let s = 0;
    for (let i = 0; i < xs.length; i++) s += xs[Math.floor(rng.next() * xs.length)];
    ms.push(s / xs.length);
  }
  ms.sort((a, b) => a - b);
  return { mean, lo: ms[Math.floor(0.025 * resamples)], hi: ms[Math.min(resamples - 1, Math.floor(0.975 * resamples))], n: xs.length };
}

function vals(rows: readonly BenchRow[], key: keyof RunMetrics): number[] {
  return rows.map((r) => r[key]).filter((v): v is number => typeof v === 'number');
}

function fmt(e: Estimate | null, digits = 1): string {
  if (!e) return 'n/a';
  if (e.n === 1 || e.lo === e.hi) return e.mean.toFixed(digits);
  return `${e.mean.toFixed(digits)} [${e.lo.toFixed(digits)}, ${e.hi.toFixed(digits)}]`;
}

// ---- acceptance checks ----------------------------------------------------------------------------------

export interface Check {
  id: string;
  pass: boolean | null;
  detail: string;
}

/** Mean on-time rate of one (scenario, system) cell. */
function cellMean(rows: readonly BenchRow[], scenario: string, system: SystemId): number | null {
  const xs = vals(rows.filter((r) => r.scenario === scenario && r.system === system), 'onTimeRate');
  return xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null;
}

/**
 * AT-05 (hub kill): PACT's on-time rate on the hub-loss scenario degrades by <= 15 % vs healthy, the
 * `central_hub_loss` baseline by > 40 % (relative to its own healthy run, where the hub never dies).
 * Invariants: every run finished and fenced systems kept I1 / I3 (`cbba_plain` is reported, not gated).
 */
export function acceptanceChecks(rows: readonly BenchRow[], healthy = 's0_healthy', hubLoss = 's1_hub_loss'): Check[] {
  const out: Check[] = [];
  const ph = cellMean(rows, healthy, 'pact');
  const pl = cellMean(rows, hubLoss, 'pact');
  const ch = cellMean(rows, healthy, 'central_hub_loss');
  const cl = cellMean(rows, hubLoss, 'central_hub_loss');
  if (ph !== null && pl !== null && ch !== null && cl !== null && (ph <= 0 || ch <= 0)) {
    out.push({ id: 'AT-05', pass: false, detail: `no relative drop defined: healthy on-time rate pact ${ph.toFixed(1)} %, central_hub_loss ${ch.toFixed(1)} % (hub loss: pact ${pl.toFixed(1)} %, central_hub_loss ${cl.toFixed(1)} %)` });
  } else if (ph !== null && pl !== null && ch !== null && cl !== null) {
    const pDrop = (100 * (ph - pl)) / ph;
    const cDrop = (100 * (ch - cl)) / ch;
    out.push({
      id: 'AT-05',
      pass: pDrop <= 15 && cDrop > 40,
      detail: `on-time rate, healthy -> hub loss: pact ${ph.toFixed(1)} -> ${pl.toFixed(1)} % (drop ${pDrop.toFixed(1)} %, gate <= 15 %); central_hub_loss ${ch.toFixed(1)} -> ${cl.toFixed(1)} % (drop ${cDrop.toFixed(1)} %, gate > 40 %)`,
    });
  } else out.push({ id: 'AT-05', pass: null, detail: `needs ${healthy} and ${hubLoss} with pact and central_hub_loss in the matrix` });
  // invariants I1 / I3 are gated for fenced systems only: `cbba_plain` has no fencing by design and is reported
  const fenced = rows.filter((r) => isFenced(r.system));
  const dup = fenced.reduce((a, r) => a + r.duplicateDeliveries, 0);
  const zom = fenced.reduce((a, r) => a + r.zombiePickups, 0);
  const unf = rows.filter((r) => !isFenced(r.system));
  const unfNote = unf.length ? `; unfenced (${[...new Set(unf.map((r) => r.system))].join(', ')}; not gated): duplicate deliveries ${unf.reduce((a, r) => a + r.duplicateDeliveries, 0)} in ${unf.length} runs` : '';
  out.push({ id: 'Invariants I1 / I3', pass: dup === 0 && zom === 0, detail: `${rows.length} runs completed; fenced systems: duplicate deliveries ${dup}, zombie pickups ${zom}${unfNote} (the AT-12 policy sweep is \`make sweep\`)` });
  return out;
}

// ---- outputs --------------------------------------------------------------------------------------------

const CSV_COLS: (keyof BenchRow)[] = ['scenario', 'map', 'system', 'seed', 'windowS', 'released', 'due', 'delivered', 'onTime', 'onTimeRate', 'onTimePctOfDelivered', 'meanLatenessS', 'deliveredAfterFirstFault', 'duplicateDeliveries', 'zombiePickups', 'leaseExpiries', 'depotRefusals', 'lossOfSeparation', 'batteryDepleted', 'msgsPerDroneMin', 'backhaulPerDepotMin', 'backhaulBytesPerDepotS', 'events', 'eventHash', 'tickP95Ms', 'falseReopens', 'plannedSilences', 'bytesPerDroneS'];

export function toCsv(rows: readonly BenchRow[], extra: readonly string[] = []): string {
  const cols: string[] = [...CSV_COLS, ...extra];
  const lines = [cols.join(',')];
  for (const r of rows) lines.push(cols.map((c) => { const v = (r as unknown as Record<string, unknown>)[c]; return v === null || v === undefined ? '' : String(v); }).join(','));
  return lines.join('\n') + '\n';
}

export function summaryMarkdown(rows: readonly BenchRow[], o: { seeds: number; windowS: number }): string {
  const scenarios = [...new Set(rows.map((r) => r.scenario))];
  const systems = [...new Set(rows.map((r) => r.system))].sort((a, b) => SYSTEM_IDS.indexOf(a) - SYSTEM_IDS.indexOf(b));
  const L: string[] = [];
  L.push('# PACT benchmark summary', '');
  L.push(`${rows.length} runs: ${scenarios.length} scenario(s) x ${systems.length} system(s) x ${o.seeds} seed(s), ${o.windowS} s of simulated time each.`);
  L.push('Metrics come from the event log only. Values are means with a 95 % bootstrap CI in brackets. Simulation only: no claim of real-world flight readiness.', '');
  L.push('**On-time rate** = tasks that fell due inside the window and were delivered by their deadline, divided by the tasks that fell due.', '');
  for (const scn of scenarios) {
    L.push(`## ${scn}`, '');
    L.push('| System | On-time rate % | Delivered | Delivered after first fault | Mean lateness s | Dup. deliveries | Zombie pickups | Loss of sep. | Msgs / drone / min | Backhaul copies / depot / min | Tick p95 ms |');
    L.push('|---|---|---|---|---|---|---|---|---|---|---|');
    for (const sys of systems) {
      const rs = rows.filter((r) => r.scenario === scn && r.system === sys);
      if (!rs.length) continue;
      const tick = Math.max(...rs.map((r) => r.tickP95Ms));
      L.push(`| \`${sys}\` | ${fmt(bootstrapMean(vals(rs, 'onTimeRate')))} | ${fmt(bootstrapMean(vals(rs, 'delivered')))} | ${fmt(bootstrapMean(vals(rs, 'deliveredAfterFirstFault')))} | ${fmt(bootstrapMean(vals(rs, 'meanLatenessS')))} | ${sum(rs, 'duplicateDeliveries')} | ${sum(rs, 'zombiePickups')} | ${sum(rs, 'lossOfSeparation')} | ${fmt(bootstrapMean(rs.map((r) => r.msgsPerDroneMin ?? 0)))} | ${fmt(bootstrapMean(rs.map((r) => r.backhaulPerDepotMin ?? 0)))} | ${tick.toFixed(1)} |`);
    }
    L.push('');
  }
  L.push('## Acceptance checks', '');
  for (const c of acceptanceChecks(rows)) L.push(`- **${c.id}**: ${c.pass === null ? 'not evaluated' : c.pass ? 'PASS' : 'FAIL'} — ${c.detail}`);
  L.push('', '## Systems', '');
  L.push('- `pact`: decentralised bid / claim / back-off over the radio; every drone and depot keeps its own CRDT replica, synchronised by gossip over the simulated network; epoch-fenced leases on local clocks, depot arbitration, the scenario partition policy (STRICT / QUORUM / OPTIMISTIC_BOUNDED) and failure detection with physical evidence.');
  L.push('- `central_full`: central hub, global greedy assignment every auction period, no radio limits, never fails (upper bound).');
  L.push('- `central_hub_loss`: the same hub; `kill_service(central_hub)` stops all new dispatches.');
  L.push('- `greedy_nearest`: decentralised, nearest feasible task first, no priorities, deadlines or bids.');
  L.push('- `cbba_plain`: the PACT radio auction on an unfenced board: no atomic claim, no leases, no depot arbitration (duplicates are expected and not gated).');
  if (systems.includes('pact_nofence')) L.push('- `pact_nofence`: evaluation-only ablation (Decision 25): `pact` with only the depot epoch fence removed; the depot hands the parcel to any drone that asks while the task is not delivered / aborted (not gated).');
  if (systems.includes('leader_elect')) L.push('- `leader_elect`: evaluation-only competitor (Decision 26): `central_hub_loss` while the hub lives; after `kill_service(central_hub)` the drones elect a dispatcher by Raft-style leader election over the simulated radio (strict majority of the roster, PreVote + CheckQuorum, RPCs routed hop by hop via drones and depots), and the leader assigns the idle drones it hears with the hub rule. Claims use the same atomic, leased board as the central baselines (fenced, gated).');
  L.push('');
  return L.join('\n');
}

function sum(rows: readonly BenchRow[], k: keyof RunMetrics): number {
  return rows.reduce((a, r) => a + ((r[k] as number) ?? 0), 0);
}
