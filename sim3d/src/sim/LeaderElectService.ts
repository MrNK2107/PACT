import type { Envelope, MessageType } from '../p2p/contracts';
import type { Network } from '../net/Network';
import type { ScoreContext } from './AgentCoordinator';
import { assignGreedy, type HubDrone } from './CentralHub';
import { ElectionDispatch, RAFT_DEFAULTS, RaftNode, raftRng, type RaftConfig, type RaftEvent, type RaftMsg, type RaftStatus } from './LeaderElection';
import type { Task } from './Task';

/** Routed Raft message: origin, final destination, hops left, and the Raft message itself. */
export interface RoutedPayload {
  o: string;
  to: string;
  ttl: number;
  m: RaftMsg;
}

const TYPE_OF: Record<RaftMsg['k'], MessageType> = {
  PREVOTE_REQ: 'ELECT_REQ',
  VOTE_REQ: 'ELECT_REQ',
  PREVOTE: 'ELECT_VOTE',
  VOTE: 'ELECT_VOTE',
  APPEND: 'LEADER_HB',
  ACK: 'LEADER_ACK',
  ASSIGN: 'ASSIGN',
};

export const ELECTION_TYPES: ReadonlySet<MessageType> = new Set(Object.values(TYPE_OF));

export interface LeaderElectDeps {
  net: Network;
  seed: number;
  roster: () => readonly string[];
  /** Live state of a drone (the drone's own knowledge of itself); null if it is gone. */
  statusOf: (id: string) => RaftStatus | null;
  /** Bid context for a drone as the leader knows it (reported position and battery). */
  ctxFor: (id: string, status: RaftStatus, now: number) => ScoreContext | null;
  /** Open tasks the leader can see (the same task visibility as the central hub; Decision 26). */
  openTasks: () => readonly Task[];
  /** Sender's local clock (envelope `t_send`). */
  localTime: (id: string) => number;
  /** Structured / logged events. */
  event: (type: string, agent: string | null, data: Record<string, unknown>) => void;
  planPeriodS: number;
  cfg?: RaftConfig;
  /** Hop limit of the routed transport. */
  maxHops?: number;
  /** Routing-table refresh period (s). */
  routeRefreshS?: number;
}

/**
 * Engine side of `leader_elect` (Decision 26): one RaftNode per drone, a routed transport over the simulated radio,
 * the hub heartbeat while the hub lives, and the elected leader's dispatch rounds.
 *
 * Transport: every Raft RPC is a unicast from origin to destination, carried hop by hop over the radio. Each hop is
 * an ordinary `Network` send (range, dead zones, loss, latency draws, partitions and link_loss all apply; every hop
 * is counted in the message statistics). Next hops come from an idealised link-state routing table: shortest paths
 * over the current links (`Network.linkUp`) of the drones and the depots, refreshed every `routeRefreshS`, whose own
 * overhead is not counted (favourable to `leader_elect`). Depots never vote or lead; they only forward, over the radio
 * or over the depot backhaul (Decision 20) when it is up, the same infrastructure PACT's depots use.
 */
export class LeaderElectService {
  readonly nodes = new Map<string, RaftNode>();
  readonly dispatch: ElectionDispatch;
  readonly cfg: RaftConfig;
  private readonly maxHops: number;
  private readonly routeRefreshS: number;
  private adj: Map<string, string[]> | null = null;
  private adjAt = -Infinity;
  private nextHubBeat = 0;
  private nextPlan = new Map<string, { term: number; at: number }>();
  /** Counters for the report. */
  readonly stats = { assigns: 0, staleAssigns: 0, dispatchRounds: 0, unroutable: 0, relayed: 0, elections: 0, leaders: 0, stepdowns: 0 };
  private now = 0;

  constructor(private readonly d: LeaderElectDeps) {
    this.cfg = d.cfg ?? RAFT_DEFAULTS;
    this.maxHops = d.maxHops ?? 8;
    this.routeRefreshS = d.routeRefreshS ?? 0.5;
    this.dispatch = new ElectionDispatch((id) => this.nodes.get(id));
  }

  add(id: string, now: number): void {
    const node = new RaftNode(id, this.d.roster, raftRng(this.d.seed, id), (to, m) => this.send(id, to, m), (e) => this.onRaftEvent(e), this.cfg, now);
    this.nodes.set(id, node);
    this.adj = null;
  }

  remove(id: string): void {
    this.nodes.delete(id);
    this.nextPlan.delete(id);
    this.adj = null;
  }

  /** While the central hub is alive it heartbeats every node over its global dispatch channel (no radio). */
  hubAlive(now: number): void {
    if (now < this.nextHubBeat - 1e-9) return;
    this.nextHubBeat = now + this.cfg.heartbeatS;
    for (const id of [...this.nodes.keys()].sort()) this.nodes.get(id)!.hubHeartbeat(now);
  }

  /** Highest term any node holds (observer-side, for the stale-assignment counter only). */
  maxTerm(): number {
    let t = 0;
    for (const n of this.nodes.values()) t = Math.max(t, n.term);
    return t;
  }

  /** Current leaders (normally zero or one; two only while a stale leader has not yet stepped down). */
  leaders(): string[] {
    return [...this.nodes.values()].filter((n) => n.role === 'leader').map((n) => n.id).sort();
  }

  onEnvelope(at: string, env: Envelope, now: number): void {
    this.now = now;
    if (!ELECTION_TYPES.has(env.type)) return;
    const p = env.payload as RoutedPayload;
    if (p.to === at) {
      const node = this.nodes.get(at);
      if (node) node.receive(p.o, p.m, now, () => this.d.statusOf(at) ?? { idle: false, pos: { x: 0, y: 0, z: 0 }, battery: 0 });
      return;
    }
    if (p.ttl <= 0) return;
    this.stats.relayed++;
    this.forward(at, { ...p, ttl: p.ttl - 1 });
  }

  /** Timers, heartbeats, CheckQuorum, and (leader only) a dispatch round every `planPeriodS`. */
  stepNode(id: string, now: number): void {
    this.now = now;
    const node = this.nodes.get(id);
    if (!node) return;
    node.tick(now);
    if (node.role !== 'leader') return;
    const np = this.nextPlan.get(id);
    if (np && np.term === node.term && now < np.at - 1e-9) return;
    this.nextPlan.set(id, { term: node.term, at: now + this.d.planPeriodS });
    this.planRound(node, now);
  }

  private planRound(node: RaftNode, now: number): void {
    const drones: HubDrone[] = [];
    const self = this.d.statusOf(node.id);
    const consider = (id: string, st: RaftStatus | undefined | null) => {
      if (!st || !st.idle) return;
      const ctx = this.d.ctxFor(id, st, now);
      if (ctx) drones.push({ id, ctx });
    };
    consider(node.id, self);
    for (const p of node.freshFollowers(now)) consider(p, node.acks.get(p)!.status);
    if (!drones.length) return;
    const out = assignGreedy(drones, this.d.openTasks());
    if (!out.length) return;
    this.stats.dispatchRounds++;
    const stale = node.term < this.maxTerm();
    for (const a of out) {
      this.stats.assigns++;
      if (stale) this.stats.staleAssigns++;
      if (a.droneId === node.id) node.pending = { ...a, term: node.term, at: now };
      else this.send(node.id, a.droneId, { k: 'ASSIGN', term: node.term, taskId: a.taskId, score: a.score });
    }
    this.d.event('leader_dispatch', node.id, { term: node.term, n: out.length, idle: drones.length, stale });
  }

  private onRaftEvent(e: RaftEvent): void {
    if (e.type === 'election_started') this.stats.elections++;
    else if (e.type === 'leader_elected') this.stats.leaders++;
    else this.stats.stepdowns++;
    const { type, node, ...data } = e;
    this.d.event(type, node, data);
  }

  // ---- routed transport ---------------------------------------------------------------------------------

  private send(from: string, to: string, m: RaftMsg): void {
    this.forward(from, { o: from, to, ttl: this.maxHops - 1, m });
  }

  private forward(at: string, p: RoutedPayload): void {
    const hop = this.nextHop(at, p.to);
    if (!hop) {
      this.stats.unroutable++;
      return;
    }
    this.d.net.send({ type: TYPE_OF[p.m.k], src: at, dst: hop, t_send: this.d.localTime(at), payload: p });
  }

  private adjacency(): Map<string, string[]> {
    if (this.adj && this.now - this.adjAt < this.routeRefreshS - 1e-9) return this.adj;
    const ids = this.d.net.ids().filter((id) => this.nodes.has(id) || this.d.net.kindOf(id) === 'depot');
    const adj = new Map<string, string[]>();
    for (const a of ids) adj.set(a, []);
    for (let i = 0; i < ids.length; i++) {
      for (let j = 0; j < ids.length; j++) {
        if (i !== j && this.d.net.linkUp(ids[i], ids[j])) adj.get(ids[i])!.push(ids[j]);
      }
    }
    this.adj = adj;
    this.adjAt = this.now;
    return adj;
  }

  /** First hop of a shortest path at -> to (BFS, neighbours in id order); null if unreachable within the hop limit. */
  nextHop(at: string, to: string): string | null {
    const adj = this.adjacency();
    if (!adj.has(at) || !adj.has(to)) return null;
    const first = new Map<string, string>();
    const depth = new Map<string, number>([[at, 0]]);
    const q: string[] = [at];
    for (let i = 0; i < q.length; i++) {
      const u = q[i];
      const du = depth.get(u)!;
      if (du >= this.maxHops) continue;
      for (const v of adj.get(u)!) {
        if (depth.has(v)) continue;
        depth.set(v, du + 1);
        first.set(v, u === at ? v : first.get(u)!);
        if (v === to) return first.get(v)!;
        q.push(v);
      }
    }
    return null;
  }
}
