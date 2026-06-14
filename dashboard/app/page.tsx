"use client";

import { useEffect, useMemo, useState } from "react";

type Stats = {
  total_requests: number;
  cache_hit_rate: number;
  p50_latency_ms: number;
  p95_latency_ms: number;
  avg_latency_ms: number;
  total_cost_usd: number;
  provider_breakdown: Record<string, number>;
};

type RecentRequest = {
  id: number;
  created_at: number;
  provider: string;
  model: string;
  status: string;
  cache_hit: number;
  latency_ms: number;
  total_tokens: number;
  cost_usd: number;
};

const defaultStats: Stats = {
  total_requests: 0,
  cache_hit_rate: 0,
  p50_latency_ms: 0,
  p95_latency_ms: 0,
  avg_latency_ms: 0,
  total_cost_usd: 0,
  provider_breakdown: {}
};

function formatMs(value: number) {
  return `${Math.round(value)}ms`;
}

function formatPct(value: number) {
  return `${Math.round(value * 100)}%`;
}

function formatMoney(value: number) {
  return `$${value.toFixed(5)}`;
}

export default function Dashboard() {
  const gatewayUrl = process.env.NEXT_PUBLIC_GATEWAY_URL || "http://localhost:8000";
  const [stats, setStats] = useState<Stats>(defaultStats);
  const [recent, setRecent] = useState<RecentRequest[]>([]);
  const [prompt, setPrompt] = useState("Explain semantic caching in one practical sentence.");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<string>("");
  const [error, setError] = useState<string>("");

  async function refresh() {
    const [statsRes, recentRes] = await Promise.all([
      fetch(`${gatewayUrl}/dashboard/stats`, { cache: "no-store" }),
      fetch(`${gatewayUrl}/dashboard/recent?limit=8`, { cache: "no-store" })
    ]);
    if (statsRes.ok) setStats(await statsRes.json());
    if (recentRes.ok) setRecent((await recentRes.json()).requests ?? []);
  }

  useEffect(() => {
    refresh().catch(() => undefined);
    const id = window.setInterval(() => refresh().catch(() => undefined), 4000);
    return () => window.clearInterval(id);
  }, []);

  const providerSummary = useMemo(() => {
    const entries = Object.entries(stats.provider_breakdown || {});
    if (!entries.length) return "No traffic yet";
    return entries.map(([name, count]) => `${name}: ${count}`).join(" · ");
  }, [stats.provider_breakdown]);

  async function sendPrompt() {
    setLoading(true);
    setError("");
    setResult("");
    try {
      const response = await fetch(`${gatewayUrl}/v1/chat/completions`, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Gateway-API-Key": "dev-key" },
        body: JSON.stringify({
          model: "mock-free-local",
          messages: [{ role: "user", content: prompt }],
          temperature: 0,
          max_tokens: 180
        })
      });
      const body = await response.json();
      if (!response.ok) throw new Error(JSON.stringify(body));
      const content = body?.choices?.[0]?.message?.content ?? JSON.stringify(body, null, 2);
      setResult(`provider=${response.headers.get("X-LLM-Gateway-Provider")} cache=${response.headers.get("X-LLM-Gateway-Cache")}\n\n${content}`);
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Request failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="container">
      <section className="hero">
        <div>
          <span className="badge">LLM Gateway / Smart Proxy</span>
          <h1>Provider failover, semantic cache, budgets, observability.</h1>
          <p>
            OpenAI-compatible gateway with a free mock provider for local demos. Add real provider keys when you want production inference.
          </p>
        </div>
        <div className="card" style={{ minWidth: 260 }}>
          <h3>Gateway URL</h3>
          <strong>{gatewayUrl}</strong>
          <p>{providerSummary}</p>
        </div>
      </section>

      <section className="grid">
        <div className="card"><h3>Total requests</h3><div className="metric">{stats.total_requests}</div></div>
        <div className="card"><h3>Cache hit-rate</h3><div className="metric">{formatPct(stats.cache_hit_rate)}</div></div>
        <div className="card"><h3>p95 latency</h3><div className="metric">{formatMs(stats.p95_latency_ms)}</div></div>
        <div className="card"><h3>Total cost</h3><div className="metric">{formatMoney(stats.total_cost_usd)}</div></div>
      </section>

      <section className="layout">
        <div className="card">
          <h3>Try the gateway</h3>
          <textarea value={prompt} onChange={(e) => setPrompt(e.target.value)} />
          <div className="row" style={{ marginTop: 12 }}>
            <button onClick={sendPrompt} disabled={loading}>{loading ? "Sending..." : "Send request"}</button>
            <span style={{ color: "var(--muted)" }}>Send twice to see semantic/exact cache hit.</span>
          </div>
          {error && <pre>{error}</pre>}
          {result && <pre>{result}</pre>}
        </div>

        <div className="card">
          <h3>Latency & budget</h3>
          <div className="kv">
            <div><span>p50 latency</span><strong>{formatMs(stats.p50_latency_ms)}</strong></div>
            <div><span>avg latency</span><strong>{formatMs(stats.avg_latency_ms)}</strong></div>
            <div><span>cache hit-rate</span><strong>{formatPct(stats.cache_hit_rate)}</strong></div>
            <div><span>cost/request avg</span><strong>{stats.total_requests ? formatMoney(stats.total_cost_usd / stats.total_requests) : "$0.00000"}</strong></div>
          </div>
        </div>
      </section>

      <section className="card" style={{ marginTop: 16 }}>
        <h3>Recent traffic</h3>
        <table className="table">
          <thead><tr><th>Time</th><th>Provider</th><th>Model</th><th>Status</th><th>Cache</th><th>Latency</th><th>Tokens</th><th>Cost</th></tr></thead>
          <tbody>
            {recent.map((r) => (
              <tr key={r.id}>
                <td>{new Date(r.created_at * 1000).toLocaleTimeString()}</td>
                <td>{r.provider}</td>
                <td>{r.model}</td>
                <td className={r.status === "ok" ? "status-ok" : "status-error"}>{r.status}</td>
                <td>{r.cache_hit ? "HIT" : "MISS"}</td>
                <td>{formatMs(r.latency_ms)}</td>
                <td>{r.total_tokens}</td>
                <td>{formatMoney(r.cost_usd)}</td>
              </tr>
            ))}
            {!recent.length && <tr><td colSpan={8}>No requests yet. Send one from the playground above.</td></tr>}
          </tbody>
        </table>
      </section>
    </main>
  );
}
