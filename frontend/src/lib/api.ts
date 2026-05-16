const DEFAULT_NODE_URL = process.env.NEXT_PUBLIC_NODE_URL ?? "http://localhost:8001";

export interface NodeConfig {
  n: number;
  w: number;
  r: number;
  vnode_count: number;
  seed_nodes: string[];
}

export interface MemberEntry {
  node_id: string;
  host: string;
  port: number;
  heartbeat: number;
  updated_at: number;
  status: "alive" | "suspected" | "dead";
}

export interface MembershipSummary {
  total: number;
  alive: number;
  suspected: number;
  dead: number;
  members: MemberEntry[];
}

export interface NodeStatus {
  node_id: string;
  host: string;
  port: number;
  status: string;
  config: NodeConfig;
  membership: MembershipSummary;
}

export interface RingState {
  nodes: string[];
  vnode_count: number;
  positions: Record<string, string>;
}

export interface HintsState {
  pending: Record<string, number>;
  total: number;
}

async function apiFetch<T>(path: string, nodeUrl = DEFAULT_NODE_URL): Promise<T> {
  const res = await fetch(`${nodeUrl}${path}`, { cache: "no-store" });
  if (!res.ok) throw new Error(`${path} returned ${res.status}`);
  return res.json();
}

export const getNodeStatus = (nodeUrl?: string) =>
  apiFetch<NodeStatus>("/admin/status", nodeUrl);

export const getRingState = (nodeUrl?: string) =>
  apiFetch<RingState>("/admin/ring", nodeUrl);

export const getHints = (nodeUrl?: string) =>
  apiFetch<HintsState>("/admin/hints", nodeUrl);
