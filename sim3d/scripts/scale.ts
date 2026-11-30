/**
 * `npm run scale`: fleet-size scaling of the hub-loss scenario (s1_hub_loss, the hub dies at t = 180 s).
 * Fleet sizes 6 / 12 / 24 / 48 with load per drone held constant: order arrivals scale with the fleet
 * (2.5 / min per 12 drones) and depots x pads scale to keep 2 drones per charging pad, so pad scarcity does not
 * confound the radio-cost curve. Writes ../results/scale/: scale.json (every run), scale.csv, summary.md.
 * Message and byte counts exclude the 1 Hz heartbeat beacons (same measure as `make bench`, AT-11).
 * Options (flags or env): --seeds=N (SCALE_SEEDS, default 10), --window=S (SCALE_WINDOW, default 900),
 *   --sizes=6,12,24,48 (SCALE_SIZES), --systems=x,y (SCALE_SYSTEMS, default pact,cbba_plain,central_hub_loss),
 *   --out=dir (SCALE_OUT, default ../results/scale).
 */
import { mkdirSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { bootstrapMean, runOne, toCsv, type BenchRow } from '../src/eval/bench';
import { SCENARIOS } from '../src/scenario/registry';
import { scenarioWith } from '../src/scenario/load';
import { SYSTEM_IDS, type SystemId } from '../src/sim/systems';

function opt(name: string, env: string, def: string): string {
  const flag = process.argv.find((a) => a.startsWith(`--${name}=`));
  return flag ? flag.slice(name.length + 3) : (process.env[env] ?? def);
}

const seeds = Number(opt('seeds', 'SCALE_SEEDS', '10'));
const windowS = Number(opt('window', 'SCALE_WINDOW', '900'));
const sizes = opt('sizes', 'SCALE_SIZES', '6,12,24,48').split(',').map(Number);
const systems = opt('systems', 'SCALE_SYSTEMS', 'pact,cbba_plain,central_hub_loss').split(',').filter(Boolean) as SystemId[];
const out = resolve(opt('out', 'SCALE_OUT', '../results/scale'));
for (const s of systems) if (!SYSTEM_IDS.includes(s)) throw new Error(`unknown system ${s}; known: ${SYSTEM_IDS.join(', ')}`);

/** Depots x pads per fleet size: 2 drones per pad, within the scenario limits (depots <= 8, pads <= 3). */
function infra(n: number): { depots: number; pads: number } {
  const pads = Math.max(1, Math.round(n / 2));
  for (let p = 1; p <= 3; p++) for (let d = 2; d <= 8; d++) if (d * p >= pads && d * p <= pads + 2) return { depots: d, pads: p };
  return { depots: 8, pads: 3 };
}

const base = SCENARIOS['s1_hub_loss'];
const t0 = Date.now();
const rows: (BenchRow & { fleet: number })[] = [];
const total = sizes.length * systems.length * seeds;
let i = 0;
for (const n of sizes) {
  const { depots, pads } = infra(n);
  const scn = scenarioWith(base, {
    fleet: { n_drones: n, max_drones: Math.max(n, base.fleet.max_drones ?? n) },
    world: { depots, pads_per_depot: pads },
    workload: { arrival_rate_per_min: Math.round((2.5 * n / 12) * 100) / 100 },
  });
  for (const system of systems) {
    for (let seed = 1; seed <= seeds; seed++) {
      const r = runOne(scn, system, seed, windowS);
      rows.push({ ...r, scenario: `s1_hub_loss_n${n}`, fleet: n });
      i++;
      console.log(`[${i}/${total}] n=${n} ${system} seed ${seed}: on-time ${r.onTimeRate ?? 'n/a'} %, msgs/drone/min ${r.msgsPerDroneMin}, dup ${r.duplicateDeliveries}, tick p95 ${r.tickP95Ms} ms`);
    }
  }
}

const fmt = (xs: number[], d = 1) => {
  const e = bootstrapMean(xs);
  return e ? `${e.mean.toFixed(d)} [${e.lo.toFixed(d)}, ${e.hi.toFixed(d)}]` : 'n/a';
};
const L = ['# PACT fleet-size scaling (hub loss)', ''];
L.push(`${rows.length} runs: s1_hub_loss (hub dies at t = 180 s) x fleet ${sizes.join(' / ')} x ${systems.length} systems x ${seeds} seeds, ${windowS} s each. Load per drone is constant: arrivals ${2.5}/min per 12 drones, 2 drones per charging pad. Means with a 95 % bootstrap CI. Messages and bytes exclude the 1 Hz heartbeat beacons. Simulation only.`, '');
L.push('| Fleet | Depots x pads | System | On-time rate % | Delivered | Dup. deliveries / run | Msgs / drone / min | Radio bytes / drone / s | Backhaul copies / depot / min | Tick p95 ms |');
L.push('|---|---|---|---|---|---|---|---|---|---|');
for (const n of sizes) {
  const { depots, pads } = infra(n);
  for (const sys of systems) {
    const rs = rows.filter((r) => r.fleet === n && r.system === sys);
    const v = (k: keyof BenchRow) => rs.map((r) => r[k]).filter((x): x is number => typeof x === 'number');
    L.push(`| ${n} | ${depots} x ${pads} | \`${sys}\` | ${fmt(v('onTimeRate'))} | ${fmt(v('delivered'))} | ${fmt(v('duplicateDeliveries'), 2)} | ${fmt(v('msgsPerDroneMin'))} | ${fmt(v('bytesPerDroneS'), 0)} | ${fmt(v('backhaulPerDepotMin'))} | ${fmt(v('tickP95Ms'), 2)} |`);
  }
}
L.push('');
mkdirSync(out, { recursive: true });
writeFileSync(resolve(out, 'scale.json'), JSON.stringify({ seeds, windowS, sizes, systems, rows }, null, 2) + '\n');
writeFileSync(resolve(out, 'scale.csv'), toCsv(rows, ['fleet']));
writeFileSync(resolve(out, 'summary.md'), L.join('\n'));
console.log('\n' + L.join('\n'));
console.log(`wrote ${out} (${((Date.now() - t0) / 1000).toFixed(0)} s)`);
