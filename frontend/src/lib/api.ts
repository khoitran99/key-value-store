const DEFAULT_NODE_URL = process.env.NEXT_PUBLIC_NODE_URL ?? "http://localhost:8001";

export interface NodeStatus {
  node_id: string;
  host: string;
  port: number;
  status: string;
  config: {
    n: number;
    w: number;
    r: number;
    vnode_count: number;
    seed_nodes: string[];
  };
}

export async function getNodeStatus(nodeUrl = DEFAULT_NODE_URL): Promise<NodeStatus> {
  const res = await fetch(`${nodeUrl}/admin/status`, { cache: "no-store" });
  if (!res.ok) throw new Error(`Node status fetch failed: ${res.status}`);
  return res.json();
}

// Additional API functions will be added in Phase 11:
//   getRingState()      — GET /admin/ring
//   getPendingHints()   — GET /admin/hints
