/**
 * Decision 27: does the depot pickup lock (epoch fence) matter under faults beyond the lease assumptions?
 * Runs the fault-injection variants of at03_split_brain_strict in sim3d/eval_scenarios/faults_lock/*.yaml (kept out of
 * the scenario registry) for `pact` vs `pact_nofence`, paired on identical seeds, and writes
 *   <out>/runs.json, <out>/runs.csv, <out>/summary.md
 * Options: --seeds=N (default 30), --window=S (default 900), --out=dir (default ../results/faults_lock),
 *   --scenarios=a,b (default: every YAML in the folder).
 * Metrics per run, from the event log: duplicate deliveries (I1), depot refusals (`board_task_taken` from the depot:
 * the lock saying no; `depotRefusals` = the controller-side `task_taken` metric), zombie pickups (I3), on-time rate.
 */
import { mkdirSync, readdirSync, readFileSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { bootstrapMean, runOneWith, type Estimate } from '../src/eval/bench';
import { findMap } from '../src/map/registry';
import { loadScenario, parseScenarioYaml } from '../src/scenario/load';
import type { Scenario } from '../src/scenario/types';
import type { SystemId } from '../src/sim/systems';

function opt(name: string, def: string): string {
  const flag = process.argv.find((a) => a.startsWith(`--${name}=`));
  return flag ? flag.slice(name.length + 3) : def;
}

const dir = resolve(__dirname, '../eval_scenarios/faults_lock');
const seeds = Number(opt('seeds', '30'));
const windowS = Number(opt('window', '900'));
const out = resolve(opt('out', '../results/faults_lock'));
const files = readdirSync(dir).filter((f) => f.endsWith('.yaml')).sort();
const scenarios: Scenario[] = files.map((f) => loadScenario(parseScenarioYaml(readFileSync(resolve(dir, f), 'utf8'), f), f, () => null, findMap));
const pick = opt('scenarios', '').split(',').filter(Boolean);
const run = pick.length ? scenarios.filter((s) => pick.includes(s.name)) : scenarios;
const systems: SystemId[] = ['pact', 'pact_nofence'];

interface Row {
  scenario: string;
  system: SystemId;
  seed: number;
  duplicates: number;
  depotLockRefusals: number;
  taskTakenMetric: number;
  zombiePickups: number;
  onTimeRate: number | null;
  delivered: number;
  reopens: number;
  unfencedDeliveries: number;
  i1i3Problems: number;
  eventHash: string;
}

const rows: Row[] = [];
const t0 = Date.now();
for (const scn of run) {
  for (const system of systems) {
    for (let i = 0; i < seeds; i++) {
      const seed = scn.seed + i;
      const { row, eng } = runOneWith(scn, system, seed, windowS);
      const count = (pred: (e: (typeof eng.events)[number]) => boolean) => eng.events.filter(pred).length;
      const r: Row = {
        scenario: scn.name,
        system,
        seed,
        duplicates: row.duplicateDeliveries,
        depotLockRefusals: count((e) => e.type === 'board_task_taken'),
        taskTakenMetric: row.depotRefusals,
        zombiePickups: row.zombiePickups,
        onTimeRate: row.onTimeRate,
        delivered: row.delivered,
        reopens: row.leaseExpiries,
        unfencedDeliveries: count((e) => e.type === 'board_delivered' && (e.data as { unfenced?: boolean }).unfenced === true),
        i1i3Problems: row.duplicateDeliveries + row.zombiePickups,
        eventHash: row.eventHash,
      };
      rows.push(r);
      console.log(`${scn.name} ${system} seed ${seed}: dup ${r.duplicates}, lock refusals ${r.depotLockRefusals}, zombie ${r.zombiePickups}, on-time ${r.onTimeRate ?? 'n/a'} %`);
    }
  }
}

const fmt = (e: Estimate | null, d = 2) => (!e ? 'n/a' : e.lo === e.hi ? e.mean.toFixed(d) : `${e.mean.toFixed(d)} [${e.lo.toFixed(d)}, ${e.hi.toFixed(d)}]`);
const L: string[] = ['# Faults beyond the lease assumptions: pact vs pact_nofence (Decision 27)', ''];
L.push(`${seeds} seeds per (variant, system), seeds paired, ${windowS} s each. Means with 95 % percentile-bootstrap CIs. Scenario files: sim3d/eval_scenarios/faults_lock/.`, '');
L.push('| Variant | System | Duplicates / run | Runs with a duplicate | Depot lock refusals / run | task_taken metric / run | Zombie pickups / run | On-time % | Delivered / run | Re-opens / run | Identical logs |');
L.push('|---|---|---|---|---|---|---|---|---|---|---|');
for (const scn of run) {
  const hashes = new Map(rows.filter((r) => r.scenario === scn.name && r.system === 'pact').map((r) => [r.seed, r.eventHash]));
  for (const system of systems) {
    const rs = rows.filter((r) => r.scenario === scn.name && r.system === system);
    const v = (k: keyof Row) => rs.map((r) => r[k]).filter((x): x is number => typeof x === 'number');
    const same = rs.filter((r) => hashes.get(r.seed) === r.eventHash).length;
    L.push(`| ${scn.name} | \`${system}\` | ${fmt(bootstrapMean(v('duplicates')))} | ${rs.filter((r) => r.duplicates > 0).length}/${rs.length} | ${fmt(bootstrapMean(v('depotLockRefusals')))} | ${fmt(bootstrapMean(v('taskTakenMetric')))} | ${fmt(bootstrapMean(v('zombiePickups')))} | ${fmt(bootstrapMean(v('onTimeRate')), 1)} | ${fmt(bootstrapMean(v('delivered')), 1)} | ${fmt(bootstrapMean(v('reopens')), 1)} | ${system === 'pact' ? '-' : `${same}/${rs.length}`} |`);
  }
}
L.push('');
for (const scn of run) L.push(`- **${scn.name}**: ${scn.description}`);
L.push('');
mkdirSync(out, { recursive: true });
writeFileSync(resolve(out, 'runs.json'), JSON.stringify({ seeds, windowS, scenarios: run.map((s) => s.name), systems, rows }, null, 2) + '\n');
const keys = Object.keys(rows[0] ?? {}) as (keyof Row)[];
writeFileSync(resolve(out, 'runs.csv'), [keys.join(','), ...rows.map((r) => keys.map((k) => String(r[k] ?? '')).join(','))].join('\n') + '\n');
writeFileSync(resolve(out, 'summary.md'), L.join('\n'));
console.log(`\n${L.join('\n')}`);
console.log(`wrote ${out} (${((Date.now() - t0) / 1000).toFixed(0)} s)`);
