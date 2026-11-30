import { describe, expect, it } from 'vitest';
import { scenarioWith, worldConfigFrom } from '../scenario/load';
import { getScenario } from '../scenario/registry';
import type { FaultDef, Scenario } from '../scenario/types';
import { createWorld } from '../world/buildWorld';
import { scoreTask, type ScoreContext } from './AgentCoordinator';
import { assignGreedy, CentralHub, type HubDrone } from './CentralHub';
import { SimulationEngine } from './SimulationEngine';
import { allocationOf, dependsOnHub, depotFence, isFenced, isP2P, SYSTEM_IDS, usesRadioMap, type SystemId } from './systems';

/** TC-11 baselines: the central planner, the hub service, system selection and the kill_service fault. */

const BASE = getScenario('test_small');

function engine(system: SystemId, faults: FaultDef[] = []): SimulationEngine {
  const s: Scenario = { ...BASE, system, faults };
  return new SimulationEngine(createWorld(worldConfigFrom(s)), s);
}

function run(eng: SimulationEngine, seconds: number): SimulationEngine {
  eng.start();
  for (let i = 0; i < seconds * 20; i++) eng.update(0.05);
  return eng;
}

function hubDrones(eng: SimulationEngine, over: Partial<ScoreContext> = {}): HubDrone[] {
  return eng.agents.map((a) => ({
    id: a.id,
    ctx: { pos: a.body.pos, battery: a.body.battery, capacityKg: a.capacityKg, now: 0, energy: eng.energy, wind: eng.world.wind, homePad: a.pad.pos, socReserve: 0.2, obstacles: eng.obstacles, ...over },
  }));
}

describe('systems', () => {
  it('maps every system to an allocation mode', () => {
    expect(SYSTEM_IDS.map(allocationOf)).toEqual(['auction', 'auction', 'central', 'central', 'greedy', 'cbba', 'auction', 'central']);
  });

  it('pact_nofence (Decision 25) is pact on the P2P stack with only the depot fence off, and is not gated', () => {
    expect(SYSTEM_IDS).toContain('pact_nofence');
    expect(isP2P('pact_nofence')).toBe(true);
    expect(usesRadioMap('pact_nofence')).toBe(usesRadioMap('pact'));
    expect(allocationOf('pact_nofence')).toBe('auction');
    expect(isFenced('pact_nofence')).toBe(false);
    expect(depotFence('pact_nofence')).toBe(false);
    for (const s of SYSTEM_IDS.filter((x) => x !== 'pact_nofence')) expect(depotFence(s)).toBe(true);
    expect(SYSTEM_IDS.filter((s) => !isFenced(s))).toEqual(['cbba_plain', 'pact_nofence']);
  });

  it('the engine runs pact_nofence on the P2P stack with the depot fence off, and pact with it on', () => {
    const n = engine('pact_nofence');
    expect(n.p2p).toBe(true);
    expect(n.p2pConfig.fence).toBe(false);
    expect(n.p2pConfig.radioMap.enabled).toBe(true);
    expect(n.board.fenced).toBe(true); // the ledger view is the same as under pact
    const p = engine('pact');
    expect(p.p2pConfig.fence).toBe(true);
    expect(engine('cbba_plain').board.fenced).toBe(false);
  });

  it('leader_elect (Decision 26) is a hub system that elects a leader; fenced through the shared board', () => {
    expect(SYSTEM_IDS).toContain('leader_elect');
    expect(isP2P('leader_elect')).toBe(false);
    expect(allocationOf('leader_elect')).toBe('central');
    expect(isFenced('leader_elect')).toBe(true);
    expect(SYSTEM_IDS.filter(dependsOnHub)).toEqual(['central_hub_loss', 'leader_elect']);
    const e = engine('leader_elect');
    expect(e.hub).not.toBeNull();
    expect(e.election).not.toBeNull();
    expect(e.board.fenced).toBe(true);
    expect([...e.election!.nodes.keys()]).toEqual(e.agents.map((a) => a.id));
    for (const s of SYSTEM_IDS.filter((x) => x !== 'leader_elect')) expect(engine(s).election).toBeNull();
  });

  it('scenario files may pick a system and unknown systems are rejected', () => {
    expect(scenarioWith(BASE, { system: 'central_full' }).system).toBe('central_full');
    expect(() => scenarioWith(BASE, { system: 'nope' as SystemId })).toThrow(/system must be one of/);
  });
});

describe('assignGreedy (central planner)', () => {
  const eng = engine('central_full');
  const open = eng.board.open();
  const drones = hubDrones(eng);

  it('gives each drone at most one task and each task at most one drone', () => {
    const out = assignGreedy(drones, open);
    expect(out.length).toBe(Math.min(drones.length, open.length));
    expect(new Set(out.map((a) => a.droneId)).size).toBe(out.length);
    expect(new Set(out.map((a) => a.taskId)).size).toBe(out.length);
  });

  it('takes the globally best (drone, task) pair first and is deterministic', () => {
    let best = -Infinity;
    for (const d of drones) for (const t of open) best = Math.max(best, scoreTask(t, d.ctx, 0)?.score ?? -Infinity);
    const out = assignGreedy(drones, open);
    expect(out[0].score).toBeCloseTo(best, 9);
    expect(assignGreedy([...drones].reverse(), [...open].reverse())).toEqual(out);
  });

  it('respects the hard constraints (payload, energy reserve)', () => {
    expect(assignGreedy(hubDrones(eng, { capacityKg: 0 }), open)).toEqual([]);
    expect(assignGreedy(hubDrones(eng, { battery: 10 }), open)).toEqual([]);
  });

  it('a killed hub hands out nothing and stops planning', () => {
    const hub = new CentralHub(2);
    expect(hub.due(0)).toBe(true);
    const out = hub.plan(0, drones, open);
    expect(hub.assignmentFor(out[0].droneId)).toEqual(out[0]);
    expect(hub.due(1)).toBe(false);
    hub.kill(1);
    expect(hub.assignmentFor(out[0].droneId)).toBeNull();
    expect(hub.due(10)).toBe(false);
    expect(hub.killedAt).toBe(1);
  });
});

describe('baseline systems in the engine', () => {
  it.each(['central_full', 'greedy_nearest'] as SystemId[])('%s delivers parcels without breaking I1', { timeout: 60000 }, (sys) => {
    const eng = run(engine(sys), 300);
    const delivered = eng.events.filter((e) => e.type === 'delivered').map((e) => (e.data as { task: string }).task);
    expect(delivered.length).toBeGreaterThanOrEqual(3);
    expect(new Set(delivered).size).toBe(delivered.length);
    if (sys === 'central_full') expect(eng.events.some((e) => e.type === 'hub_dispatch')).toBe(true);
    else expect(eng.hub).toBeNull();
  });

  it('kill_service(central_hub) stops new claims in central_hub_loss only', { timeout: 60000 }, () => {
    const faults: FaultDef[] = [{ t: 30, type: 'kill_service', name: 'central_hub' }];
    const lossy = run(engine('central_hub_loss', faults), 300);
    expect(lossy.hub!.alive).toBe(false);
    expect(lossy.events.some((e) => e.type === 'fault_kill_service')).toBe(true);
    expect(lossy.events.filter((e) => e.type === 'claimed' && e.t > 30.01)).toEqual([]);
    expect(lossy.events.filter((e) => e.type === 'hub_dispatch' && e.t > 30.01)).toEqual([]);

    const ideal = run(engine('central_full', faults), 300);
    expect(ideal.hub!.alive).toBe(true);
    expect(ideal.events.some((e) => e.type === 'claimed' && e.t > 30.01)).toBe(true);

    const pact = run(engine('pact', faults), 300);
    const k = pact.events.find((e) => e.type === 'fault' && (e.data as { type?: string }).type === 'kill_service');
    expect(k?.data).toMatchObject({ affected: false });
    expect(pact.events.some((e) => e.type === 'claimed' && e.t > 30.01)).toBe(true);
  });

  it('leader_elect: no election while the hub lives; after kill_service a leader is elected over the radio and dispatches', { timeout: 60000 }, () => {
    const faults: FaultDef[] = [{ t: 30, type: 'kill_service', name: 'central_hub' }];
    const eng = run(engine('leader_elect', faults), 300);
    expect(eng.hub!.alive).toBe(false);
    const k = eng.events.find((e) => e.type === 'fault' && (e.data as { type?: string }).type === 'kill_service');
    expect(k?.data).toMatchObject({ affected: true });
    const elected = eng.events.filter((e) => e.type === 'leader_elected');
    expect(eng.events.filter((e) => (e.type === 'leader_elected' || e.type === 'election_started') && e.t < 30)).toEqual([]);
    expect(elected.length).toBeGreaterThan(0);
    expect(elected[0].t).toBeGreaterThan(30 + 1.5 - 1e-9);
    // at most one leader per term
    const terms = elected.map((e) => e.data.term as number);
    expect(new Set(terms).size).toBe(terms.length);
    expect(eng.events.filter((e) => e.type === 'hub_dispatch' && e.t > 30.01)).toEqual([]);
    expect(eng.events.some((e) => e.type === 'leader_dispatch')).toBe(true);
    expect(eng.events.some((e) => e.type === 'claimed' && e.t > 30.01)).toBe(true);
    const delivered = eng.events.filter((e) => e.type === 'delivered').map((e) => e.data.task);
    expect(new Set(delivered).size).toBe(delivered.length);
    // Raft traffic travels over the radio and is counted
    const types = new Set(eng.agents.flatMap((a) => Object.keys(eng.net.stats(a.id).byType)));
    for (const t of ['ELECT_REQ', 'ELECT_VOTE', 'LEADER_HB', 'LEADER_ACK']) expect(types.has(t)).toBe(true);
  });

  it('kill_service of an unknown service is reported as failed', () => {
    const eng = run(engine('pact', [{ t: 1, type: 'kill_service', name: 'billing' }]), 2);
    expect(eng.events.some((e) => e.type === 'fault_kill_service_failed')).toBe(true);
  });

  it.each(['central_hub_loss', 'greedy_nearest', 'leader_elect'] as SystemId[])('%s is deterministic (AT-01)', { timeout: 60000 }, (sys) => {
    const faults: FaultDef[] = [{ t: 40, type: 'kill_service', name: 'central_hub' }];
    expect(run(engine(sys, faults), 90).eventHash()).toBe(run(engine(sys, faults), 90).eventHash());
  });
});

describe('fleet size', () => {
  it('logs fleet_capped when the scenario asks for more drones than there are pads', () => {
    const s: Scenario = { ...BASE, fleet: { ...BASE.fleet, n_drones: 40, max_drones: 50 } };
    const eng = new SimulationEngine(createWorld(worldConfigFrom(s)), s);
    const capped = eng.events.find((e) => e.type === 'fleet_capped');
    expect(capped?.data).toMatchObject({ requested: 40, spawned: eng.agents.length });
    expect(eng.agents.length).toBeLessThan(40);
    expect(engine('pact').events.some((e) => e.type === 'fleet_capped')).toBe(BASE.fleet.n_drones > engine('pact').agents.length);
  });
});

describe('radio-shadow-aware ownership vs its ablation (Decision 22)', () => {
  function canyon(system: SystemId): SimulationEngine {
    const s: Scenario = { ...getScenario('dm_canyon_shadow'), system };
    return new SimulationEngine(createWorld(worldConfigFrom(s)), s);
  }

  it('pact_fixed_lease is exactly PACT before Decision 22 (event-log hash pinned from the pre-change code)', { timeout: 120000 }, () => {
    // dm_canyon_shadow seed 31001, 240 s: hash of the `pact` run at commit 7949a71 (fixed 20 s leases, no radio map)
    const eng = run(canyon('pact_fixed_lease'), 240);
    expect(eng.p2p).toBe(true);
    expect(eng.p2pConfig.radioMap.enabled).toBe(false);
    expect(eng.events.some((e) => e.type === 'planned_silence')).toBe(false);
    expect(eng.eventHash()).toBe('20014dbc');
  });

  it('pact learns the canyon shadows, plans silences within [base, cap] and keeps I1 / I3; deterministic (AT-01)', { timeout: 120000 }, () => {
    const eng = run(canyon('pact'), 300);
    expect(eng.p2pConfig.radioMap.enabled).toBe(true);
    const ps = eng.events.filter((e) => e.type === 'planned_silence');
    expect(ps.length).toBeGreaterThan(0);
    const base = eng.p2pConfig.lease.leaseTtlS;
    for (const e of ps) {
      expect(e.data.leaseS as number).toBeGreaterThan(base);
      expect(e.data.leaseS as number).toBeLessThanOrEqual(eng.p2pConfig.radioMap.leaseCapS);
    }
    // every replica's lease lengths stay within [base, cap]
    for (const { replica } of eng.replicas()) for (const r of replica.tasks()) if (r.state === 'CLAIMED' || r.state === 'COMMITTED') {
      expect(r.lease_s).toBeGreaterThanOrEqual(base);
      expect(r.lease_s).toBeLessThanOrEqual(eng.p2pConfig.radioMap.leaseCapS);
    }
    const dark = eng.nodeOf('A01')!.radioMap!.knownCells().filter((c) => c.dark / c.samples >= 0.5);
    expect(dark.length).toBeGreaterThan(3);
    const delivered = eng.events.filter((e) => e.type === 'delivered').map((e) => e.data.task);
    expect(new Set(delivered).size).toBe(delivered.length);
    expect(run(canyon('pact'), 300).eventHash()).toBe(eng.eventHash());
  });
});
