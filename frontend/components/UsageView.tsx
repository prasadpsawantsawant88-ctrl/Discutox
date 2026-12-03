"use client";
import { useEffect, useState } from "react";
import { api, type UsageRow, type UsageSummary } from "@/lib/api";
import { Badge } from "./ui";

export function UsageView() {
  const [u, setU] = useState<UsageSummary | null>(null);
  const [err, setErr] = useState("");
  useEffect(() => { api.usage().then(setU).catch((e) => setErr(e.message)); }, []);
  if (err) return <div className="p-8 text-bad">{err}</div>;
  if (!u) return <div className="p-8 text-muted">Loading usage…</div>;
  const pct = Math.min(100, (u.today_total / u.daily_request_budget) * 100);
  const maxDay = Math.max(1, ...u.daily.map((d) => d.requests));
  return (
    <div className="mx-auto w-full max-w-3xl px-4 py-8 sm:px-6">
      <h1 className="font-display text-2xl font-semibold">Usage</h1>
      <p className="mt-1 text-sm text-muted">Quota day {u.quota_day} (Pacific time, matching Google’s reset). {u.zero_cost_mode ? <Badge tone="good">Zero-Cost Mode on</Badge> : <Badge tone="warn">Paid models allowed</Badge>}</p>

      <section className="mt-6 rounded-2xl border border-line bg-surface p-5">
        <div className="flex items-end justify-between">
          <div>
            <div className="text-[12px] font-semibold uppercase tracking-wide text-faint">Gemini requests today</div>
            <div className="font-display text-3xl font-semibold tabular-nums">{u.today_total}<span className="text-lg text-faint"> / {u.daily_request_budget}</span></div>
          </div>
          <span className="text-[12px] text-faint">includes routing, retries and fallbacks</span>
        </div>
        <div className="mt-3 h-2.5 overflow-hidden rounded-full bg-raised"><div className="brand-gradient h-full rounded-full" style={{ width: `${pct}%` }} /></div>
        <p className="mt-3 text-[12.5px] text-faint">{u.note}</p>
      </section>

      {u.daily.length > 0 && (
        <section className="mt-4 rounded-2xl border border-line bg-surface p-5">
          <h2 className="font-display font-semibold">Last 7 days</h2>
          <div className="mt-4 flex h-32 items-end gap-2">
            {u.daily.map((d) => (
              <div key={d.day} className="flex flex-1 flex-col items-center gap-1">
                <span className="text-[11px] tabular-nums text-muted">{d.requests}</span>
                <div className="w-full max-w-[56px] rounded-t-md bg-accent/70" style={{ height: `${(d.requests / maxDay) * 90}px` }} title={`${d.requests} requests, ${d.failures} failed`} />
                <span className="text-[10.5px] text-faint">{d.day.slice(5)}</span>
              </div>
            ))}
          </div>
        </section>
      )}

      <UsageTable title="By model" rows={u.by_model} />
      <UsageTable title="By research stage" rows={u.by_stage} />
      <UsageTable title="By prompt (id + version)" rows={u.by_prompt} />

      <section className="mt-4 rounded-2xl border border-line bg-surface p-5">
        <h2 className="font-display font-semibold">Search providers today</h2>
        {u.search_today.length ? (
          <ul className="mt-2 space-y-1 text-sm">
            {u.search_today.map((s) => <li key={s.key} className="flex justify-between"><span>{s.key}</span><span className="tabular-nums text-muted">{s.ok}/{s.requests} ok · {s.results} results</span></li>)}
          </ul>
        ) : <p className="mt-2 text-sm text-muted">No searches yet today.</p>}
        {u.errors_today.length > 0 && (
          <>
            <h3 className="mt-4 text-sm font-semibold">Model errors today</h3>
            <ul className="mt-1 space-y-1 text-[13px] text-warn">{u.errors_today.map((e, i) => <li key={i}>{e.model}: {e.error_kind} × {e.n}</li>)}</ul>
          </>
        )}
      </section>
    </div>
  );
}

function UsageTable({ title, rows }: { title: string; rows: UsageRow[] }) {
  if (!rows.length) return null;
  return (
    <section className="mt-4 overflow-hidden rounded-2xl border border-line bg-surface">
      <h2 className="px-5 pt-4 font-display font-semibold">{title}</h2>
      <div className="overflow-x-auto p-2">
        <table className="w-full text-left text-[13px]">
          <thead className="text-[12px] text-faint"><tr><th className="px-3 py-1.5">Name</th><th className="px-2 text-right">Requests</th><th className="px-2 text-right">OK</th><th className="px-2 text-right">Tokens in</th><th className="px-2 text-right">Tokens out</th><th className="px-3 text-right">Avg latency</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.key} className="border-t border-line">
                <td className="px-3 py-1.5 font-mono text-[12.5px]">{r.key || "—"}</td>
                <td className="px-2 text-right tabular-nums">{r.requests}</td>
                <td className="px-2 text-right tabular-nums">{r.ok}</td>
                <td className="px-2 text-right tabular-nums">{(r.input_tokens || 0).toLocaleString()}{r.estimated ? "*" : ""}</td>
                <td className="px-2 text-right tabular-nums">{(r.output_tokens || 0).toLocaleString()}</td>
                <td className="px-3 text-right tabular-nums">{r.avg_latency_ms ? `${(r.avg_latency_ms / 1000).toFixed(1)}s` : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="px-3 pb-2 pt-1 text-[11.5px] text-faint">* includes local estimates where Gemini did not report token counts</p>
      </div>
    </section>
  );
}
