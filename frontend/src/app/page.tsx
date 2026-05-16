"use client";

import { useEffect, useState } from "react";
import { getNodeStatus, NodeStatus } from "@/lib/api";
import Link from "next/link";

const NODE_URLS: Record<string, string> = {
  node1: "http://localhost:8001",
  node2: "http://localhost:8002",
  node3: "http://localhost:8003",
  node4: "http://localhost:8004",
  node5: "http://localhost:8005",
};

const STATUS_COLOR: Record<string, string> = {
  alive: "#4ade80",
  suspected: "#facc15",
  dead: "#f87171",
};

interface NodeCard {
  name: string;
  status: NodeStatus | null;
  error: boolean;
}

export default function Home() {
  const [nodes, setNodes] = useState<NodeCard[]>(
    Object.keys(NODE_URLS).map((name) => ({ name, status: null, error: false }))
  );

  const fetchAll = async () => {
    const updated = await Promise.all(
      Object.entries(NODE_URLS).map(async ([name, url]) => {
        try {
          const status = await getNodeStatus(url);
          return { name, status, error: false };
        } catch {
          return { name, status: null, error: true };
        }
      })
    );
    setNodes(updated);
  };

  useEffect(() => {
    fetchAll();
    const id = setInterval(fetchAll, 3000);
    return () => clearInterval(id);
  }, []);

  const alive = nodes.filter((n) => n.status?.status === "ok").length;

  return (
    <main style={{ padding: "2rem", maxWidth: 900 }}>
      <h1 style={{ fontSize: "1.4rem", marginBottom: "0.25rem" }}>KV Store — Admin Dashboard</h1>
      <p style={{ color: "#888", marginBottom: "1.5rem", fontSize: "0.85rem" }}>
        {alive}/{nodes.length} nodes healthy · auto-refreshes every 3 s
      </p>

      <nav style={{ display: "flex", gap: "1rem", marginBottom: "2rem" }}>
        {[["Hash Ring", "/ring"], ["Membership", "/membership"], ["Hinted Handoffs", "/hints"]].map(
          ([label, href]) => (
            <Link
              key={href}
              href={href}
              style={{
                color: "#7eb8f7",
                textDecoration: "none",
                padding: "0.3rem 0.8rem",
                border: "1px solid #333",
                borderRadius: 4,
                fontSize: "0.85rem",
              }}
            >
              {label}
            </Link>
          )
        )}
      </nav>

      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(260px, 1fr))", gap: "1rem" }}>
        {nodes.map(({ name, status, error }) => (
          <div key={name} style={{ border: "1px solid #2a2a2a", borderRadius: 6, padding: "1rem" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.5rem" }}>
              <strong>{name}</strong>
              <span style={{ fontSize: "0.75rem", color: error ? "#f87171" : "#4ade80" }}>
                {error ? "unreachable" : "ok"}
              </span>
            </div>

            {status ? (
              <table style={{ fontSize: "0.8rem", borderCollapse: "collapse", width: "100%" }}>
                <tbody>
                  <tr><td style={{ color: "#888", paddingRight: 8 }}>node_id</td><td>{status.node_id}</td></tr>
                  <tr><td style={{ color: "#888" }}>N / W / R</td><td>{status.config.n} / {status.config.w} / {status.config.r}</td></tr>
                  <tr><td style={{ color: "#888" }}>peers alive</td><td>{status.membership.alive}</td></tr>
                  <tr>
                    <td style={{ color: "#888" }}>suspected</td>
                    <td style={{ color: status.membership.suspected > 0 ? "#facc15" : "inherit" }}>
                      {status.membership.suspected}
                    </td>
                  </tr>
                </tbody>
              </table>
            ) : (
              <p style={{ color: "#555", fontSize: "0.8rem" }}>{error ? "connection refused" : "loading…"}</p>
            )}
          </div>
        ))}
      </div>
    </main>
  );
}
