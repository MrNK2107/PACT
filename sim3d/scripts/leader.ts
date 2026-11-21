/**
 * Decision 26: `leader_elect` against PACT on the radio splits (experiment B) and the election downtime after the hub
 * dies (experiment C). Experiment A is plain `scripts/bench.ts` (see docs/DECISIONS.md, Decision 26).
 *
 *  B  the two sweep scenarios with the hub killed at 60 s (`*_hubless` variants, src/eval/sweep.ts; a no-op for pact):
 *     pact x 3 partition policies + leader_elect once per scenario, N seeds. Writes <outB>/sweep.{json,csv,md} and
 *     <outB>/sides.md: per side of the split, deliveries and claims made during the split, and (leader_elect) the
 *     share of the split with a leader on that side.
 *  C  s1_hub_loss, N seeds: kill -> first leader elected, -> first leader dispatch, -> first claim; the never-failing
 *     hub (`central_full`, same seed) gives the reference kill -> first dispatch / claim. Writes <outC>/election_downtime.{md,json}.
 *
 * Options: --seeds=N (default 30), --window=S (default 900), --outB=dir (../results/sweep_leader),
 *   --outC=dir (../results/bench_leader), --only=B|C.
 */
import { mkdirSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { bootstrapMean, runOneWith, type Estimate } from '../src/eval/bench';
import { POLICIES, runSweep, sweepCells, sweepCsv, sweepMarkdown, sweepScenario, sweepSize, type SweepRow } from '../src/eval/sweep';
import { SCENARIOS } from '../src/scenario/registry';
import type { Scenario } from '../src/scenario/types';
import type { SimulationEngine } from '../src/sim/SimulationEngine';
import type { SystemId } from '../src/sim/systems';

function opt(name: string, def: string): string {
  const flag = process.argv.find((a) => a.startsWith(`--${name}=`));
  return flag ? flag.slice(name.length + 3) : def;
}

const seeds = Number(opt('seeds', '30'));
const windowS = Number(opt('window', '900'));
const outB = resolve(opt('outB', '../results/sweep_leader'));
const outC = resolve(opt('outC', '../results/bench_leader'));
const only = opt('only', '');

const f = (e: Estimate | null, d = 1) => (!e ? 'n/a' : e.n === 1 || e.lo === e.hi ? e.mean.toFixed(d) : `${e.mean.toFixed(d)} [${e.lo.toFixed(d)}, ${e.hi.toFixed(d)}]`);
const median = (xs: number[]) => {
  if (!xs.length) return NaN;
  const s = [...xs].sort((a, b) => a - b);
  return s.length % 2 ? s[(s.length - 1) / 2] : (s[s.length / 2 - 1] + s[s.length / 2]) / 2;
};

// ---- B: radio splits ------------------------------------------------------------------------------------------

interface SideRow {
  scenario: string;
  system: SystemId;
  policy: string;
  seed: number;
  side: number;
  drones: string[];
  majority: boolean;
  deliveredInSplit: number;
  claimedInSplit: number;
  /** Share of the split during which some drone of this side was leader (leader_elect only). */
  leaderShare: number | null;
  staleAssigns: number | null;
  elections: number | null;
}

function splitOf(s: Scenario): { t0: number; t1: number; groups: string[][] } {
  const p = s.faults.find((x) => x.type === 'partition') as Extract<Scenario['faults'][number], { type: 'partition' }>;
  return { t0: p.t, t1: p.until ?? Infinity, groups: p.groups };
}

function leaderShare(eng: SimulationEngine, drones: string[], t0: number, t1: number, end: number): number {
  const iv: [number, number][] = [];
  const open = new Map<string, number>();
  for (const e of eng.events) {
    if (!e.agent || !drones.includes(e.agent)) continue;
    if (e.type === 'leader_elected') open.set(e.agent, e.t);
    else if (e.type === 'leader_stepdown' && open.has(e.agent)) {
      iv.push([open.get(e.agent)!, e.t]);
      open.delete(e.agent);
    }
  }
  for (const s of open.values()) iv.push([s, end]);
  // union of intervals, clipped to the split
  const c = iv.map(([a, b]) => [Math.max(a, t0), Math.min(b, t1)] as [number, number]).filter(([a, b]) => b > a).sort((x, y) => x[0] - y[0]);
  let total = 0;
  let cur: [number, number] | null = null;
  for (const x of c) {
    if (!cur || x[0] > cur[1]) {
      if (cur) total += cur[1] - cur[0];
      cur = [x[0], x[1]];
    } else cur[1] = Math.max(cur[1], x[1]);
  }
  if (cur) total += cur[1] - cur[0];
  return total / (t1 - t0);
}

function runB(): void {
  const names = ['at03_split_brain_strict_hubless', 'dm_canyon_partition_hubless'];
  const scenarios = names.map((n) => sweepScenario(n, SCENARIOS));
  const systems: SystemId[] = ['pact'];
  const references: SystemId[] = ['leader_elect'];
  const expected = sweepSize({ scenarios, systems, references, policies: POLICIES, seeds });
  const sides: SideRow[] = [];
  const rows = runSweep({
    scenarios,
    systems,
    references,
    policies: POLICIES,
    seeds,
    windowS,
    onError: (c) => console.error(`run failed: ${c.scenario} ${c.policy} ${c.system} seed ${c.seed}: ${c.error}`),
    onRun: (r, i, total) => console.log(`[B ${i}/${total}] ${r.scenario} ${r.policy} ${r.system} seed ${r.seed}: on-time ${r.onTimeRate ?? 'n/a'} %, delivered ${r.delivered}, dup ${r.duplicateDeliveries}, msgs ${r.msgsPerDroneMin}`),
    onEngine: (row: SweepRow, eng) => {
      const scn = scenarios.find((s) => s.name === row.scenario)!;
      const { t0, t1, groups } = splitOf(scn);
      const roster = eng.agents.map((a) => a.id);
      const all = [...new Set([...roster, ...eng.events.filter((e) => e.agent && /^A\d+$/.test(e.agent)).map((e) => e.agent!)])];
      const n = all.length;
      groups.forEach((g, side) => {
        const drones = g.filter((id) => /^A\d+$/.test(id));
        const inSplit = (e: { t: number; agent: string | null }) => e.t >= t0 && e.t < t1 && !!e.agent && drones.includes(e.agent);
        sides.push({
          scenario: row.scenario,
          system: row.system,
          policy: row.system === 'leader_elect' ? 'n/a (Raft)' : row.policy,
          seed: row.seed,
          side,
          drones,
          majority: drones.length >= Math.floor(n / 2) + 1,
          deliveredInSplit: eng.events.filter((e) => e.type === 'delivered' && inSplit(e)).length,
          claimedInSplit: eng.events.filter((e) => e.type === 'claimed' && inSplit(e)).length,
          leaderShare: eng.election ? leaderShare(eng, drones, t0, Math.min(t1, windowS), windowS) : null,
          staleAssigns: eng.election ? eng.election.stats.staleAssigns : null,
          elections: eng.election ? eng.election.stats.elections : null,
        });
      });
    },
  });
  mkdirSync(outB, { recursive: true });
  writeFileSync(resolve(outB, 'sweep.json'), JSON.stringify({ seeds, windowS, scenarios: names, systems, references, policies: POLICIES, cells: sweepCells(rows), rows, sides }, null, 2) + '\n');
  writeFileSync(resolve(outB, 'sweep.csv'), sweepCsv(rows));
  const descriptions = Object.fromEntries(scenarios.map((s) => [s.name, `${s.map}: ${s.description}`]));
  const note = '> Decision 26 run: `leader_elect` is listed under the reference policy column because it ignores the partition policy; it is NOT unfenced (claims go through the atomic, leased board, so it is gated by AT-12 like `pact`). Its policy cell reads `n/a (Raft)`.';
  const md = sweepMarkdown(rows, { seeds, windowS, expected, policies: POLICIES, descriptions }).replace(/`leader_elect` \| `unfenced`/g, '`leader_elect` | `n/a (Raft)`');
  const nl = md.indexOf('\n\n');
  writeFileSync(resolve(outB, 'sweep.md'), `${md.slice(0, nl)}\n\n${note}${md.slice(nl)}`);

  const L: string[] = ['# leader_elect vs pact on the radio splits: per side of the split (Decision 26)', ''];
  L.push(`${seeds} seeds, ${windowS} s. Hub killed at 60 s in both scenarios (no-op for pact). "In split" = events from the partition start to its end, by drones of that side. Leader share = fraction of the split during which a drone of that side was leader (leader_elect only). Means with 95 % bootstrap CI.`, '');
  for (const scn of names) {
    const { t0, t1, groups } = splitOf(scenarios.find((s) => s.name === scn)!);
    L.push(`## ${scn} (split ${t0}-${t1} s)`, '');
    L.push('| System | Policy | Side | Drones | Majority of roster? | Delivered in split | Claimed in split | Leader share of split | Stale-leader assignments / run | Elections started / run |');
    L.push('|---|---|---|---|---|---|---|---|---|---|');
    const keys = [...new Set(sides.filter((s) => s.scenario === scn).map((s) => `${s.system}|${s.policy}`))];
    for (const k of keys) {
      const [system, policy] = k.split('|');
      groups.forEach((_, side) => {
        const rs = sides.filter((s) => s.scenario === scn && s.system === system && s.policy === policy && s.side === side);
        if (!rs.length) return;
        const ls = rs.map((r) => r.leaderShare).filter((x): x is number => x !== null);
        const st = rs.map((r) => r.staleAssigns).filter((x): x is number => x !== null);
        const el = rs.map((r) => r.elections).filter((x): x is number => x !== null);
        L.push(`| \`${system}\` | \`${policy}\` | ${side} | ${rs[0].drones.join(' ')} | ${rs[0].majority ? 'yes' : 'no'} | ${f(bootstrapMean(rs.map((r) => r.deliveredInSplit)))} | ${f(bootstrapMean(rs.map((r) => r.claimedInSplit)))} | ${ls.length ? f(bootstrapMean(ls.map((x) => x * 100))) + ' %' : 'n/a'} | ${st.length && side === 0 ? f(bootstrapMean(st), 2) : st.length ? '(per run, above)' : 'n/a'} | ${el.length && side === 0 ? f(bootstrapMean(el)) : el.length ? '(per run, above)' : 'n/a'} |`);
      });
    }
    L.push('');
  }
  writeFileSync(resolve(outB, 'sides.md'), L.join('\n'));
  console.log(L.join('\n'));
}

// ---- C: election downtime after the hub dies -------------------------------------------------------------------

function runC(): void {
  const scn = SCENARIOS['s1_hub_loss'];
  const out: { seed: number; kill: number; elected: number | null; dispatch: number | null; claim: number | null; refDispatch: number | null; refClaim: number | null; elections: number; leaders: number; stepdowns: number; staleAssigns: number }[] = [];
  for (let i = 0; i < seeds; i++) {
    const seed = scn.seed + i;
    const { eng } = runOneWith(scn, 'leader_elect', seed, windowS);
    const kill = eng.events.find((e) => e.type === 'fault_kill_service')!.t;
    const after = (type: string, ev = eng.events) => ev.find((e) => e.type === type && e.t >= kill)?.t ?? null;
    const ref = runOneWith(scn, 'central_full', seed, windowS).eng.events;
    const d = (t: number | null) => (t === null ? null : Math.round((t - kill) * 100) / 100);
    const st = eng.election!.stats;
    out.push({ seed, kill, elected: d(after('leader_elected')), dispatch: d(after('leader_dispatch')), claim: d(after('claimed')), refDispatch: d(after('hub_dispatch', ref)), refClaim: d(after('claimed', ref)), elections: st.elections, leaders: st.leaders, stepdowns: st.stepdowns, staleAssigns: st.staleAssigns });
    console.log(`[C ${i + 1}/${seeds}] seed ${seed}: elected +${out[i].elected}s, dispatch +${out[i].dispatch}s, claim +${out[i].claim}s (central_full dispatch +${out[i].refDispatch}s, claim +${out[i].refClaim}s)`);
  }
  const col = (k: keyof (typeof out)[number]) => out.map((r) => r[k]).filter((x): x is number => typeof x === 'number');
  const L: string[] = ['# leader_elect: election downtime after the hub dies (s1_hub_loss, Decision 26)', ''];
  L.push(`${seeds} seeds, ${windowS} s, kill_service(central_hub) at ${(out[0]?.kill ?? 180).toFixed(0)} s. Seconds after the kill. "Reference" = the never-failing hub (\`central_full\`) on the same seed: how long until the next dispatch / claim would have come anyway (a dispatch needs an idle drone and an open task). Mean with 95 % bootstrap CI; n = runs where the event happened.`, '');
  L.push('| Measure | Median s | Mean s [95 % CI] | n |', '|---|---|---|---|');
  const line = (label: string, k: keyof (typeof out)[number]) => {
    const xs = col(k);
    L.push(`| ${label} | ${median(xs).toFixed(2)} | ${f(bootstrapMean(xs), 2)} | ${xs.length}/${out.length} |`);
  };
  line('kill -> first leader elected', 'elected');
  line('kill -> first leader dispatch (ASSIGN sent)', 'dispatch');
  line('kill -> first claim (leader_elect)', 'claim');
  line('reference: kill -> next hub dispatch (central_full)', 'refDispatch');
  line('reference: kill -> next claim (central_full)', 'refClaim');
  L.push('');
  L.push(`Per run: elections started ${f(bootstrapMean(col('elections')))}, leaders elected ${f(bootstrapMean(col('leaders')))}, step-downs ${f(bootstrapMean(col('stepdowns')))}, stale-leader assignments ${f(bootstrapMean(col('staleAssigns')), 2)}.`, '');
  mkdirSync(outC, { recursive: true });
  writeFileSync(resolve(outC, 'election_downtime.json'), JSON.stringify({ seeds, windowS, rows: out }, null, 2) + '\n');
  writeFileSync(resolve(outC, 'election_downtime.md'), L.join('\n'));
  console.log(L.join('\n'));
}

const t0 = Date.now();
if (only !== 'B') runC();
if (only !== 'C') runB();
console.log(`done (${((Date.now() - t0) / 1000).toFixed(0)} s)`);
