"use client";

import { useEffect, useState } from "react";
import { getHints, HintsState } from "@/lib/api";

export default function HintsPage() {
  const [hints, setHints] = useState<HintsState | null>(null);
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);

  const fetch = async () => {
    try {
      const h = await getHints();
      setHints(h);
      setUpdatedAt(new Date());
    } catch { /* cluster unreachable */ }
  };

  useEffect(() => {
    fetch();
    const id = setInterval(fetch, 3000);
    return () => clearInterval(id);
  }, []);

  const entries = hints ? Object.entries(hints.pending) : [];

  return (
    <main style={{ padding: "2rem", maxWidth: 600 }}>
      <a href="/" style={{ color: "#7eb8f7", fontSize: "0.85rem" }}>← Dashboard</a>
      <h1 style={{ fontSize: "1.2rem", margin: "1rem 0 0.25rem" }}>Hinted Handoffs</h1>
      <p style={{ color: "#888", fontSize: "0.8rem", marginBottom: "1.5rem" }}>
        Pending hints on node1 · auto-refreshes every 3 s
        {updatedAt && ` · ${updatedAt.toLocaleTimeString()}`}
      </p>

      {!hints && (
        <p style={{ color: "#555" }}>Loading or cluster unreachable…</p>
      )}

      {hints && (
        <>
          <div style={{ marginBottom: "1.5rem", padding: "0.75rem 1rem", background: "#1a1a1a", borderRadius: 6 }}>
            <span style={{ color: "#888", fontSize: "0.85rem" }}>Total pending hints: </span>
            <strong style={{ color: hints.total > 0 ? "#facc15" : "#4ade80" }}>{hints.total}</strong>
          </div>

          {entries.length === 0 ? (
            <p style={{ color: "#4ade80", fontSize: "0.9rem" }}>No pending hints — all replicas are in sync.</p>
          ) : (
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "0.85rem" }}>
              <thead>
                <tr style={{ borderBottom: "1px solid #2a2a2a", color: "#888" }}>
                  <th style={{ textAlign: "left", padding: "0.4rem 0.6rem", fontWeight: "normal" }}>Target Node</th>
                  <th style={{ textAlign: "left", padding: "0.4rem 0.6rem", fontWeight: "normal" }}>Pending Hints</th>
                </tr>
              </thead>
              <tbody>
                {entries.map(([nodeId, count]) => (
                  <tr key={nodeId} style={{ borderBottom: "1px solid #1a1a1a" }}>
                    <td style={{ padding: "0.4rem 0.6rem" }}>{nodeId}</td>
                    <td style={{ padding: "0.4rem 0.6rem", color: "#facc15" }}>{count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </>
      )}
    </main>
  );
}
