"use client";

import { useEffect, useState } from "react";
import { getNodeStatus, MemberEntry } from "@/lib/api";

const NODE_URLS: Record<string, string> = {
  node1: "http://localhost:8001",
  node2: "http://localhost:8002",
  node3: "http://localhost:8003",
  node4: "http://localhost:8004",
  node5: "http://localhost:8005",
};

const STATUS_STYLE: Record<string, { color: string; label: string }> = {
  alive:     { color: "#4ade80", label: "ALIVE" },
  suspected: { color: "#facc15", label: "SUSPECTED" },
  dead:      { color: "#f87171", label: "DEAD" },
};

export default function MembershipPage() {
  const [members, setMembers] = useState<MemberEntry[]>([]);
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);

  const fetch = async () => {
    try {
      // Collect membership from node1 (coordinator view)
      const status = await getNodeStatus(NODE_URLS.node1);
      setMembers(status.membership.members);
      setUpdatedAt(new Date());
    } catch { /* cluster unreachable */ }
  };

  useEffect(() => {
    fetch();
    const id = setInterval(fetch, 2000);
    return () => clearInterval(id);
  }, []);

  return (
    <main style={{ padding: "2rem", maxWidth: 800 }}>
      <a href="/" style={{ color: "#7eb8f7", fontSize: "0.85rem" }}>← Dashboard</a>
      <h1 style={{ fontSize: "1.2rem", margin: "1rem 0 0.25rem" }}>Node Membership</h1>
      <p style={{ color: "#888", fontSize: "0.8rem", marginBottom: "1.5rem" }}>
        View from node1 · auto-refreshes every 2 s
        {updatedAt && ` · last updated ${updatedAt.toLocaleTimeString()}`}
      </p>

      <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "0.85rem" }}>
        <thead>
          <tr style={{ borderBottom: "1px solid #2a2a2a", color: "#888" }}>
            {["Node ID", "Host", "Port", "Heartbeat", "Last Seen (s ago)", "Status"].map((h) => (
              <th key={h} style={{ textAlign: "left", padding: "0.4rem 0.6rem", fontWeight: "normal" }}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {members.length === 0 && (
            <tr><td colSpan={6} style={{ color: "#555", padding: "1rem 0.6rem" }}>Loading or cluster unreachable…</td></tr>
          )}
          {members.map((m) => {
            const style = STATUS_STYLE[m.status] ?? STATUS_STYLE.dead;
            const age = ((Date.now() / 1000) - m.updated_at).toFixed(1);
            return (
              <tr key={m.node_id} style={{ borderBottom: "1px solid #1a1a1a" }}>
                <td style={{ padding: "0.4rem 0.6rem" }}>{m.node_id}</td>
                <td style={{ padding: "0.4rem 0.6rem", color: "#888" }}>{m.host}</td>
                <td style={{ padding: "0.4rem 0.6rem", color: "#888" }}>{m.port}</td>
                <td style={{ padding: "0.4rem 0.6rem" }}>{m.heartbeat}</td>
                <td style={{ padding: "0.4rem 0.6rem", color: "#888" }}>{age}</td>
                <td style={{ padding: "0.4rem 0.6rem" }}>
                  <span style={{ color: style.color, fontWeight: "bold", fontSize: "0.75rem" }}>
                    {style.label}
                  </span>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </main>
  );
}
