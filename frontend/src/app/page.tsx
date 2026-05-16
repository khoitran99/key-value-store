export default function Home() {
  return (
    <main style={{ padding: "2rem" }}>
      <h1 style={{ fontSize: "1.5rem", marginBottom: "0.5rem" }}>
        KV Store — Admin Dashboard
      </h1>
      <p style={{ color: "#888", marginBottom: "2rem" }}>
        Phase 1: scaffold complete. Full dashboard views land in Phase 11.
      </p>

      <nav>
        <ul style={{ listStyle: "none", padding: 0, display: "flex", gap: "1rem" }}>
          <li>
            <a href="/ring" style={{ color: "#7eb8f7" }}>Hash Ring</a>
          </li>
          <li>
            <a href="/membership" style={{ color: "#7eb8f7" }}>Node Membership</a>
          </li>
          <li>
            <a href="/hints" style={{ color: "#7eb8f7" }}>Hinted Handoffs</a>
          </li>
        </ul>
      </nav>
    </main>
  );
}
