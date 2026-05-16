"use client";

import { useEffect, useState } from "react";
import { getRingState, RingState } from "@/lib/api";

const NODE_COLORS = ["#7eb8f7", "#4ade80", "#facc15", "#f87171", "#c084fc"];

export default function RingPage() {
  const [ring, setRing] = useState<RingState | null>(null);
  const [error, setError] = useState(false);

  useEffect(() => {
    getRingState()
      .then(setRing)
      .catch(() => setError(true));
  }, []);

  const SIZE = 360;
  const CX = SIZE / 2;
  const R_OUTER = 140;
  const R_INNER = 100;

  const nodeList = ring ? [...ring.nodes].sort() : [];
  const colorMap = Object.fromEntries(nodeList.map((n, i) => [n, NODE_COLORS[i % NODE_COLORS.length]]));

  // Group positions by node
  const positionsByNode: Record<string, number[]> = {};
  if (ring) {
    for (const [pos, nodeId] of Object.entries(ring.positions)) {
      if (!positionsByNode[nodeId]) positionsByNode[nodeId] = [];
      positionsByNode[nodeId].push(Number(pos));
    }
  }

  // Normalize positions to [0, 2π]
  const MAX_HASH = 2n ** 256n;
  const toAngle = (pos: number) => {
    const fraction = BigInt(pos) * BigInt(1_000_000) / MAX_HASH;
    return (Number(fraction) / 1_000_000) * 2 * Math.PI;
  };

  const polarToXY = (angle: number, r: number) => ({
    x: CX + r * Math.cos(angle - Math.PI / 2),
    y: CX + r * Math.sin(angle - Math.PI / 2),
  });

  return (
    <main style={{ padding: "2rem", maxWidth: 700 }}>
      <a href="/" style={{ color: "#7eb8f7", fontSize: "0.85rem" }}>← Dashboard</a>
      <h1 style={{ fontSize: "1.2rem", margin: "1rem 0 0.5rem" }}>Hash Ring</h1>

      {error && <p style={{ color: "#f87171" }}>Could not reach cluster.</p>}
      {!ring && !error && <p style={{ color: "#888" }}>Loading…</p>}

      {ring && (
        <>
          <p style={{ color: "#888", fontSize: "0.85rem", marginBottom: "1.5rem" }}>
            {ring.nodes.length} nodes · {ring.vnode_count} virtual node positions
          </p>

          <div style={{ display: "flex", gap: "2rem", alignItems: "flex-start" }}>
            <svg width={SIZE} height={SIZE} style={{ flexShrink: 0 }}>
              {/* Ring background */}
              <circle cx={CX} cy={CX} r={R_OUTER} fill="none" stroke="#2a2a2a" strokeWidth={2} />
              <circle cx={CX} cy={CX} r={R_INNER} fill="none" stroke="#1a1a1a" strokeWidth={1} />

              {/* Vnode dots */}
              {Object.entries(positionsByNode).map(([nodeId, positions]) =>
                positions.map((pos) => {
                  const angle = toAngle(pos);
                  const { x, y } = polarToXY(angle, (R_OUTER + R_INNER) / 2);
                  return (
                    <circle key={`${nodeId}-${pos}`} cx={x} cy={y} r={4}
                      fill={colorMap[nodeId]} opacity={0.85}
                    />
                  );
                })
              )}

              {/* Node labels at spoke positions (average angle) */}
              {nodeList.map((nodeId) => {
                const positions = positionsByNode[nodeId] ?? [];
                if (!positions.length) return null;
                const avgAngle = positions.reduce((s, p) => s + toAngle(p), 0) / positions.length;
                const { x, y } = polarToXY(avgAngle, R_OUTER + 18);
                return (
                  <text key={nodeId} x={x} y={y} textAnchor="middle" dominantBaseline="middle"
                    fontSize={10} fill={colorMap[nodeId]}>
                    {nodeId}
                  </text>
                );
              })}

              <text x={CX} y={CX} textAnchor="middle" dominantBaseline="middle"
                fontSize={11} fill="#555">ring</text>
            </svg>

            {/* Legend */}
            <div>
              <p style={{ color: "#888", fontSize: "0.8rem", marginBottom: "0.5rem" }}>Nodes</p>
              {nodeList.map((nodeId) => (
                <div key={nodeId} style={{ display: "flex", alignItems: "center", gap: 8, marginBottom: 6, fontSize: "0.85rem" }}>
                  <span style={{ width: 10, height: 10, borderRadius: "50%", background: colorMap[nodeId], display: "inline-block" }} />
                  <span>{nodeId}</span>
                  <span style={{ color: "#555" }}>({positionsByNode[nodeId]?.length ?? 0} vnodes)</span>
                </div>
              ))}
            </div>
          </div>
        </>
      )}
    </main>
  );
}
