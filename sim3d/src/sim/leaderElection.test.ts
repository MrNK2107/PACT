import { describe, expect, it } from 'vitest';
import { majorityOf, RAFT_DEFAULTS, RaftNode, raftRng, type RaftConfig, type RaftEvent, type RaftMsg, type RaftStatus } from './LeaderElection';

/** Raft-style election of `leader_elect` (Decision 26) on a tiny deterministic message bus with partitions. */

const STATUS: RaftStatus = { idle: true, pos: { x: 0, y: 0, z: 0 }, battery: 100 };

type Timed = { t: number; type: RaftEvent['type']; node: string; term?: number; reason?: string; votes?: number };

class Cluster {
  readonly nodes = new Map<string, RaftNode>();
  readonly events: Timed[] = [];
  now = 0;
  private q: { at: number; seq: number; from: string; to: string; m: RaftMsg }[] = [];
  private seq = 0;
  groups: string[][] | null = null;
  readonly ids: string[];

  constructor(n: number, seed = 7, cfg: RaftConfig = RAFT_DEFAULTS, readonly delay = 0.1) {
    this.ids = Array.from({ length: n }, (_, i) => `N${i + 1}`);
    for (const id of this.ids) {
      this.nodes.set(id, new RaftNode(id, () => this.ids, raftRng(seed, id), (to, m) => this.send(id, to, m), (e) => this.events.push({ ...e, t: this.now }), cfg, 0));
    }
  }

  private linked(a: string, b: string): boolean {
    if (!this.groups) return true;
    const g = (x: string) => this.groups!.findIndex((gr) => gr.includes(x));
    return g(a) === g(b);
  }

  private send(from: string, to: string, m: RaftMsg): void {
    if (!this.linked(from, to)) return;
    this.q.push({ at: this.now + this.delay, seq: ++this.seq, from, to, m });
  }

  run(seconds: number, dt = 0.05): void {
    const end = this.now + seconds;
    while (this.now < end - 1e-9) {
      this.now = Math.round((this.now + dt) * 1000) / 1000;
      this.q.sort((a, b) => a.at - b.at || a.seq - b.seq);
      while (this.q.length && this.q[0].at <= this.now + 1e-9) {
        const e = this.q.shift()!;
        if (this.linked(e.from, e.to)) this.nodes.get(e.to)!.receive(e.from, e.m, this.now, () => STATUS);
      }
      for (const id of this.ids) this.nodes.get(id)!.tick(this.now);
    }
  }

  leaders(): RaftNode[] {
    return [...this.nodes.values()].filter((n) => n.role === 'leader');
  }

  elected(): Timed[] {
    return this.events.filter((e) => e.type === 'leader_elected');
  }
}

describe('Raft-style leader election (leader_elect, Decision 26)', () => {
  it('majority is a strict majority of the full roster', () => {
    expect([1, 2, 3, 4, 5, 6, 12].map(majorityOf)).toEqual([1, 2, 2, 3, 3, 4, 7]);
  });

  it('a connected fleet elects exactly one leader per term, and every node follows it', () => {
    const c = new Cluster(5);
    c.run(20);
    const el = c.elected();
    expect(el.length).toBeGreaterThan(0);
    const terms = el.map((e) => e.term);
    expect(new Set(terms).size).toBe(terms.length);
    expect(c.leaders()).toHaveLength(1);
    const L = c.leaders()[0];
    for (const n of c.nodes.values()) {
      expect(n.term).toBe(L.term);
      if (n !== L) expect(n.leader).toBe(L.id);
    }
    // the first election happens after the randomized timeout, not before
    expect(el[0].t).toBeGreaterThanOrEqual(RAFT_DEFAULTS.electionMinS);
  });

  it('a node votes at most once per term', () => {
    const sent: { to: string; m: RaftMsg }[] = [];
    const n = new RaftNode('N1', () => ['N1', 'N2', 'N3'], raftRng(1, 'N1'), (to, m) => sent.push({ to, m }), () => {}, RAFT_DEFAULTS, 0);
    n.receive('N2', { k: 'VOTE_REQ', term: 1 }, 5, () => STATUS);
    n.receive('N3', { k: 'VOTE_REQ', term: 1 }, 5.1, () => STATUS);
    n.receive('N2', { k: 'VOTE_REQ', term: 1 }, 5.2, () => STATUS);
    expect(sent.map((s) => [s.to, (s.m as { granted: boolean }).granted])).toEqual([
      ['N2', true],
      ['N3', false],
      ['N2', true],
    ]);
    expect(n.votedFor).toBe('N2');
    n.receive('N3', { k: 'VOTE_REQ', term: 2 }, 5.3, () => STATUS);
    expect(n.votedFor).toBe('N3');
    expect(n.term).toBe(2);
  });

  it('a minority partition elects nobody; the majority side elects one leader', () => {
    const c = new Cluster(5, 11);
    c.groups = [['N1', 'N2'], ['N3', 'N4', 'N5']];
    c.run(30);
    const by = c.elected().map((e) => e.node);
    expect(by.length).toBeGreaterThan(0);
    expect(by.every((id) => ['N3', 'N4', 'N5'].includes(id))).toBe(true);
    expect(c.leaders().map((n) => n.id).every((id) => ['N3', 'N4', 'N5'].includes(id))).toBe(true);
    // PreVote: the minority never even bumps its term
    expect(c.nodes.get('N1')!.term).toBe(0);
    expect(c.nodes.get('N2')!.term).toBe(0);
  });

  it('an even split (3 | 3 of 6) elects nobody on either side', () => {
    const c = new Cluster(6, 5);
    c.groups = [['N1', 'N2', 'N3'], ['N4', 'N5', 'N6']];
    c.run(30);
    expect(c.elected()).toEqual([]);
    expect(c.leaders()).toEqual([]);
  });

  it('a leader cut off in a minority steps down (CheckQuorum); on heal the higher term wins', () => {
    const c = new Cluster(5, 3);
    c.run(15);
    const L1 = c.leaders()[0];
    const others = c.ids.filter((id) => id !== L1.id);
    c.groups = [[L1.id, others[0]], others.slice(1)];
    c.run(15);
    expect(L1.role).not.toBe('leader');
    expect(c.events.some((e) => e.type === 'leader_stepdown' && e.node === L1.id && e.reason === 'check_quorum')).toBe(true);
    const L2 = c.leaders()[0];
    expect(others.slice(1)).toContain(L2.id);
    expect(L2.term).toBeGreaterThan(L1.term);
    c.groups = null;
    c.run(10);
    expect(c.leaders()).toHaveLength(1);
    for (const n of c.nodes.values()) expect(n.term).toBe(c.leaders()[0].term);
  });

  it('a stale leader (CheckQuorum off) is deposed by the higher term when the partition heals', () => {
    const cfg: RaftConfig = { ...RAFT_DEFAULTS, checkQuorumS: 1e9 };
    const c = new Cluster(5, 3, cfg);
    c.run(15);
    const L1 = c.leaders()[0];
    const others = c.ids.filter((id) => id !== L1.id);
    c.groups = [[L1.id, others[0]], others.slice(1)];
    c.run(15);
    // split brain in leadership: the stale leader still believes it leads its old term
    expect(c.leaders().map((n) => n.id).sort()).toEqual([L1.id, c.leaders().find((n) => n !== L1)!.id].sort());
    const L2 = c.leaders().find((n) => n !== L1)!;
    expect(L2.term).toBeGreaterThan(L1.term);
    c.groups = null;
    c.run(5);
    expect(L1.role).toBe('follower');
    expect(c.events.some((e) => e.type === 'leader_stepdown' && e.node === L1.id && e.reason === 'higher_term')).toBe(true);
    expect(c.leaders()).toHaveLength(1);
  });

  it('any higher-term message turns a leader into a follower', () => {
    const c = new Cluster(3, 9);
    c.run(10);
    const L = c.leaders()[0];
    L.receive('N9', { k: 'APPEND', term: L.term + 5 }, c.now, () => STATUS);
    expect(L.role).toBe('follower');
    expect(L.term).toBeGreaterThanOrEqual(6);
  });

  it('only the current leader of the current term can hand out work', () => {
    const n = new RaftNode('N1', () => ['N1', 'N2', 'N3'], raftRng(1, 'N1'), () => {}, () => {}, RAFT_DEFAULTS, 0);
    n.receive('N2', { k: 'APPEND', term: 3 }, 1, () => STATUS);
    n.receive('N3', { k: 'ASSIGN', term: 2, taskId: 'old', score: 1 }, 1.1, () => STATUS);
    expect(n.pending).toBeNull();
    n.receive('N2', { k: 'ASSIGN', term: 3, taskId: 't1', score: 1 }, 1.2, () => STATUS);
    expect(n.pending?.taskId).toBe('t1');
    n.tick(1.2 + RAFT_DEFAULTS.assignTtlS + 0.1);
    expect(n.pending).toBeNull();
  });

  it('is deterministic for a fixed seed', () => {
    const a = new Cluster(5, 42);
    const b = new Cluster(5, 42);
    a.groups = b.groups = [['N1', 'N2'], ['N3', 'N4', 'N5']];
    a.run(12);
    b.run(12);
    a.groups = b.groups = null;
    a.run(12);
    b.run(12);
    expect(JSON.stringify(a.events)).toBe(JSON.stringify(b.events));
    expect(a.events.length).toBeGreaterThan(0);
  });
});
