import type { Assignment, HubView } from './CentralHub';
import { Rng } from '../world/rng';
import type { Vec3 } from '../world/types';

/**
 * Raft-style leader election for the evaluation-only `leader_elect` competitor (Decision 26). Agent side: a node
 * knows only its own state, its timers and what reaches it as messages; transport and routing are injected.
 *
 * Modelled (Raft, Ongaro & Ousterhout 2014; PreVote + CheckQuorum, Raft thesis section 9.6, as in etcd):
 *  - terms increase monotonically; any message with a higher term turns the receiver into a follower of that term;
 *  - a node votes at most once per term (`votedFor`), and a candidate wins only with a STRICT MAJORITY of the full
 *    configured roster (floor(n / 2) + 1, the candidate's own vote included), so at most one leader per term;
 *  - randomized election timeout U(electionMin, electionMax) after the last heartbeat from a leader (or the hub);
 *  - PreVote: a would-be candidate first asks for pre-votes at term + 1 and only bumps its term when a majority would
 *    vote for it, so a node cut off in a minority does not inflate its term and depose a healthy leader on heal;
 *  - CheckQuorum: a leader steps down when fewer than a majority acknowledged its heartbeats over the last
 *    checkQuorumS seconds (3 s: one maximum election timeout, so a multi-hop round trip at up to 0.8 s per hop fits),
 *    so a leader stranded in a minority stops dispatching within ~3 s;
 *  - leader stickiness: a node that heard a leader within electionMin ignores (pre-)vote requests.
 * Simplified: there is no replicated log (the dispatch state lives on the shared task board, see Decision 26), so the
 * "log up to date" vote check is vacuous; heartbeats carry no entries; followers piggyback their status on the ack.
 */

export type RaftRole = 'follower' | 'precandidate' | 'candidate' | 'leader';

/** What a follower reports to the leader in each heartbeat ack (the leader's only knowledge of the fleet). */
export interface RaftStatus {
  idle: boolean;
  pos: Vec3;
  battery: number;
}

export type RaftMsg =
  | { k: 'PREVOTE_REQ'; term: number }
  | { k: 'PREVOTE'; term: number; granted: boolean }
  | { k: 'VOTE_REQ'; term: number }
  | { k: 'VOTE'; term: number; granted: boolean }
  | { k: 'APPEND'; term: number }
  | { k: 'ACK'; term: number; ok: boolean; status?: RaftStatus }
  | { k: 'ASSIGN'; term: number; taskId: string; score: number };

export interface RaftConfig {
  electionMinS: number;
  electionMaxS: number;
  heartbeatS: number;
  /** CheckQuorum window: a leader steps down if fewer than a majority acked within the last this many seconds. */
  checkQuorumS: number;
  /** A received assignment not acted on within this many seconds is dropped. */
  assignTtlS: number;
}

export const RAFT_DEFAULTS: RaftConfig = { electionMinS: 1.5, electionMaxS: 3.0, heartbeatS: 0.5, checkQuorumS: 3.0, assignTtlS: 4.0 };

export type RaftEvent =
  | { type: 'leader_elected'; node: string; term: number; votes: number }
  | { type: 'leader_stepdown'; node: string; term: number; reason: 'higher_term' | 'check_quorum' }
  | { type: 'election_started'; node: string; term: number };

export function majorityOf(n: number): number {
  return Math.floor(n / 2) + 1;
}

export class RaftNode {
  term = 0;
  votedFor: string | null = null;
  role: RaftRole = 'follower';
  /** Current leader as far as this node knows (`'hub'` while the central hub is alive). */
  leader: string | null = null;
  lastLeaderContact = -Infinity;
  deadline: number;
  leaderSince = 0;
  private nextHeartbeat = 0;
  private votes = new Set<string>();
  private preVotes = new Set<string>();
  private preTerm = 0;
  /** Heartbeat acks per follower (leader only): when, and the status it reported. */
  readonly acks = new Map<string, { t: number; status: RaftStatus | undefined }>();
  /** The latest assignment from the current leader, until the controller consumes it or it expires. */
  pending: (Assignment & { term: number; at: number }) | null = null;

  constructor(
    readonly id: string,
    private readonly roster: () => readonly string[],
    private readonly rng: Rng,
    private readonly send: (to: string, msg: RaftMsg) => void,
    private readonly emit: (e: RaftEvent) => void,
    readonly cfg: RaftConfig = RAFT_DEFAULTS,
    now = 0,
  ) {
    this.deadline = now + this.timeout();
  }

  private timeout(): number {
    return this.rng.range(this.cfg.electionMinS, this.cfg.electionMaxS);
  }

  private peers(): string[] {
    return this.roster().filter((p) => p !== this.id);
  }

  private majority(): number {
    return majorityOf(this.roster().length);
  }

  private broadcast(msg: RaftMsg): void {
    for (const p of this.peers()) this.send(p, msg);
  }

  /** Heartbeat of the live central hub (term 0, global dispatch channel): suppresses elections. */
  hubHeartbeat(now: number): void {
    if (this.term > 0) return;
    this.leader = 'hub';
    this.lastLeaderContact = now;
    this.deadline = now + this.timeout();
  }

  private becomeFollower(term: number, now: number, reason: 'higher_term' | 'check_quorum'): void {
    if (this.role === 'leader') this.emit({ type: 'leader_stepdown', node: this.id, term: this.term, reason });
    if (term > this.term) {
      this.term = term;
      this.votedFor = null;
      this.pending = null;
    }
    this.role = 'follower';
    this.leader = null;
    this.acks.clear();
    this.deadline = now + this.timeout();
  }

  private startPreVote(now: number): void {
    this.role = 'precandidate';
    this.preTerm = this.term + 1;
    this.preVotes = new Set([this.id]);
    this.deadline = now + this.timeout();
    this.broadcast({ k: 'PREVOTE_REQ', term: this.preTerm });
    this.checkPreVotes(now);
  }

  private checkPreVotes(now: number): void {
    if (this.role !== 'precandidate' || this.preVotes.size < this.majority()) return;
    this.term = this.preTerm;
    this.votedFor = this.id;
    this.role = 'candidate';
    this.leader = null;
    this.pending = null;
    this.votes = new Set([this.id]);
    this.deadline = now + this.timeout();
    this.emit({ type: 'election_started', node: this.id, term: this.term });
    this.broadcast({ k: 'VOTE_REQ', term: this.term });
    this.checkVotes(now);
  }

  private checkVotes(now: number): void {
    if (this.role !== 'candidate' || this.votes.size < this.majority()) return;
    this.role = 'leader';
    this.leader = this.id;
    this.leaderSince = now;
    this.lastLeaderContact = now;
    this.acks.clear();
    this.emit({ type: 'leader_elected', node: this.id, term: this.term, votes: this.votes.size });
    this.nextHeartbeat = now;
    this.heartbeat(now);
  }

  private heartbeat(now: number): void {
    if (now < this.nextHeartbeat - 1e-9) return;
    this.nextHeartbeat = now + this.cfg.heartbeatS;
    this.broadcast({ k: 'APPEND', term: this.term });
  }

  /** Followers (by id) whose ack is at most `withinS` old. */
  freshFollowers(now: number, withinS = this.cfg.electionMinS): string[] {
    return [...this.acks.keys()].sort().filter((p) => now - this.acks.get(p)!.t <= withinS + 1e-9);
  }

  tick(now: number): void {
    if (this.pending && now - this.pending.at > this.cfg.assignTtlS) this.pending = null;
    if (this.role === 'leader') {
      // CheckQuorum: a leader that cannot hear a majority stops leading
      if (now - this.leaderSince >= this.cfg.checkQuorumS && this.freshFollowers(now, this.cfg.checkQuorumS).length + 1 < this.majority()) {
        this.becomeFollower(this.term, now, 'check_quorum');
        return;
      }
      this.heartbeat(now);
      return;
    }
    if (now >= this.deadline) this.startPreVote(now);
  }

  receive(from: string, m: RaftMsg, now: number, status: () => RaftStatus): void {
    const inLease = this.leader !== null && now - this.lastLeaderContact < this.cfg.electionMinS;
    switch (m.k) {
      case 'PREVOTE_REQ': {
        // does not change our term; grant only if we would vote and have no live leader
        const granted = m.term > this.term && !inLease && this.role !== 'leader';
        this.send(from, { k: 'PREVOTE', term: m.term, granted });
        return;
      }
      case 'PREVOTE':
        if (this.role === 'precandidate' && m.term === this.preTerm && m.granted) {
          this.preVotes.add(from);
          this.checkPreVotes(now);
        }
        return;
      case 'VOTE_REQ': {
        if (m.term > this.term && inLease) return; // leader stickiness
        if (m.term > this.term) this.becomeFollower(m.term, now, 'higher_term');
        const granted = m.term === this.term && (this.votedFor === null || this.votedFor === from);
        if (granted) {
          this.votedFor = from;
          this.deadline = now + this.timeout();
        }
        this.send(from, { k: 'VOTE', term: this.term, granted });
        return;
      }
      case 'VOTE':
        if (m.term > this.term) this.becomeFollower(m.term, now, 'higher_term');
        else if (this.role === 'candidate' && m.term === this.term && m.granted) {
          this.votes.add(from);
          this.checkVotes(now);
        }
        return;
      case 'APPEND': {
        if (m.term < this.term) {
          this.send(from, { k: 'ACK', term: this.term, ok: false });
          return;
        }
        if (m.term > this.term || this.role !== 'follower') this.becomeFollower(m.term, now, 'higher_term');
        this.leader = from;
        this.lastLeaderContact = now;
        this.deadline = now + this.timeout();
        this.send(from, { k: 'ACK', term: this.term, ok: true, status: status() });
        return;
      }
      case 'ACK':
        if (m.term > this.term) this.becomeFollower(m.term, now, 'higher_term');
        else if (this.role === 'leader' && m.term === this.term && m.ok) this.acks.set(from, { t: now, status: m.status });
        return;
      case 'ASSIGN':
        if (m.term > this.term) this.becomeFollower(m.term, now, 'higher_term');
        if (m.term === this.term && this.role !== 'leader') {
          if (this.role !== 'follower') this.becomeFollower(m.term, now, 'higher_term');
          this.leader = from;
          this.lastLeaderContact = now;
          this.pending = { droneId: this.id, taskId: m.taskId, score: m.score, term: m.term, at: now };
        }
        return;
    }
  }
}

/** HubView over the election: what the current leader assigned to each drone. */
export class ElectionDispatch implements HubView {
  constructor(private readonly nodeOf: (id: string) => RaftNode | undefined) {}

  assignmentFor(droneId: string): Assignment | null {
    const p = this.nodeOf(droneId)?.pending;
    return p ? { droneId: p.droneId, taskId: p.taskId, score: p.score } : null;
  }

  consume(droneId: string): void {
    const n = this.nodeOf(droneId);
    if (n) n.pending = null;
  }
}

/** Per-node election RNG stream, independent of the engine's and the network's streams. */
export function raftRng(seed: number, id: string): Rng {
  let h = 0x72616674; // "raft"
  for (let i = 0; i < id.length; i++) h = Math.imul(h ^ id.charCodeAt(i), 0x01000193) >>> 0;
  return new Rng((seed ^ h) >>> 0);
}
