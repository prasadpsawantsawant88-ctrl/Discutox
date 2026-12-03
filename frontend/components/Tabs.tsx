"use client";
import { useMemo, useState } from "react";
import { AlertTriangle, CheckCircle2, Search } from "lucide-react";
import type { Activity, Analytics, Report, Source, Validation } from "@/lib/types";
import { SourceCard } from "./SourceBits";
import { Badge, cx, inputBase, inputCls } from "./ui";

/* ------------------------------------------------------------------ Sources */
export function SourcesTab({ sources, citedIds }: { sources: Source[]; citedIds: Map<string, number> }) {
  const [q, setQ] = useState("");
  const [platform, setPlatform] = useState("all");
  const [access, setAccess] = useState("all");
  const [onlyCited, setOnlyCited] = useState(false);
  const platforms = useMemo(() => Array.from(new Set(sources.map((s) => s.platform_name))), [sources]);
  const list = sources
    .filter((s) => platform === "all" || s.platform_name === platform)
    .filter((s) => access === "all" || s.access === access)
    .filter((s) => !onlyCited || citedIds.has(s.id))
    .filter((s) => !q || (s.title + " " + s.excerpt + " " + s.url).toLowerCase().includes(q.toLowerCase()))
    .sort((a, b) => (citedIds.get(a.id) ?? 999) - (citedIds.get(b.id) ?? 999));
  if (!sources.length) return <Empty text="No sources were retrieved for this answer." />;
  return (
    <div>
      <div className="flex flex-wrap items-center gap-2">
        <div className="relative min-w-[180px] flex-1">
          <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-faint" />
          <input aria-label="Search sources" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search sources" className={cx(inputCls, "h-9 pl-9")} />
        </div>
        <select aria-label="Filter by platform" value={platform} onChange={(e) => setPlatform(e.target.value)} className={cx(inputBase, "h-9 w-auto")}>
          <option value="all">All platforms</option>
          {platforms.map((p) => <option key={p}>{p}</option>)}
        </select>
        <select aria-label="Filter by access level" value={access} onChange={(e) => setAccess(e.target.value)} className={cx(inputBase, "h-9 w-auto")}>
          <option value="all">Any access</option>
          <option value="full">Full text</option>
          <option value="partial">Partial text</option>
          <option value="snippet">Snippet only</option>
        </select>
        <label className="flex items-center gap-1.5 text-[13px] text-muted">
          <input type="checkbox" checked={onlyCited} onChange={(e) => setOnlyCited(e.target.checked)} className="accent-[rgb(var(--accent))]" /> Cited only
        </label>
      </div>
      <p className="mt-2 text-[12px] text-faint">{list.length} of {sources.length} sources</p>
      <div className="mt-2 grid gap-2.5 md:grid-cols-2">
        {list.map((s) => <SourceCard key={s.id} s={s} n={citedIds.get(s.id)} />)}
      </div>
      {!list.length && <Empty text="No sources match these filters." />}
    </div>
  );
}

/* ---------------------------------------------------------------- Analytics */
function Bars({ rows, total, colorFor }: { rows: { label: string; count: number }[]; total: number; colorFor?: (l: string) => string }) {
  const max = Math.max(1, ...rows.map((r) => r.count));
  return (
    <div className="space-y-1.5">
      {rows.map((r) => (
        <div key={r.label} className="grid grid-cols-[110px_1fr_auto] items-center gap-2 text-[13px]">
          <span className="truncate text-muted" title={r.label}>{r.label}</span>
          <span className="h-2.5 overflow-hidden rounded-full bg-raised">
            <span className="block h-full rounded-full" style={{ width: `${(r.count / max) * 100}%`, background: colorFor?.(r.label) || "rgb(var(--accent))" }} />
          </span>
          <span className="w-14 text-right tabular-nums text-muted">{r.count}<span className="text-faint">/{total}</span></span>
        </div>
      ))}
    </div>
  );
}

function Panel({ title, note, children }: { title: string; note?: string; children: React.ReactNode }) {
  return (
    <section className="rounded-xl border border-line bg-surface p-4">
      <h4 className="font-display text-[14px] font-semibold">{title}</h4>
      {note && <p className="mt-0.5 text-[12px] text-faint">{note}</p>}
      <div className="mt-3">{children}</div>
    </section>
  );
}

const SENT_COLORS: Record<string, string> = { positive: "rgb(var(--good))", neutral: "rgb(var(--faint))", negative: "rgb(var(--bad))" };
const STANCE_TONE: Record<string, "good" | "bad" | "warn" | "neutral"> = { positive: "good", negative: "bad", mixed: "warn", neutral: "neutral" };

export function AnalyticsTab({ a }: { a?: Analytics }) {
  if (!a) return <Empty text="Analytics appear once research finishes." />;
  const n = a.sample_size;
  return (
    <div>
      <p className="flex items-start gap-2 rounded-xl bg-raised p-3 text-[13px] text-muted">
        <AlertTriangle size={15} className="mt-0.5 shrink-0 text-warn" />
        <span>{a.disclaimer} Sample: <b className="text-ink">{n} sources</b>.</span>
      </p>
      {a.charts_suppressed ? (
        <Empty text={`Charts are hidden: ${n} sources is below the minimum of ${a.min_sample_for_charts} needed for a meaningful breakdown.`} />
      ) : (
        <div className="mt-3 grid gap-3 md:grid-cols-2">
          {a.themes && a.themes.length > 0 && (
            <div className="md:col-span-2">
              <Panel title="Recurring themes" note={a.themes_method}>
                <ul className="space-y-2">
                  {a.themes.map((t) => (
                    <li key={t.label} className="flex items-start gap-2 text-[13.5px]">
                      <Badge tone={STANCE_TONE[t.stance] || "neutral"}>{t.stance}</Badge>
                      <span className="flex-1"><b>{t.label}</b>{t.summary && <span className="text-muted"> — {t.summary}</span>}</span>
                      <span className="shrink-0 tabular-nums text-faint">{t.sources} src</span>
                    </li>
                  ))}
                </ul>
                {(a.firsthand_sources !== undefined) && (
                  <p className="mt-3 text-[12px] text-faint">Model-estimated: {a.firsthand_sources} firsthand accounts, {a.promotional_sources} possibly promotional sources (estimates, not proof).</p>
                )}
              </Panel>
            </div>
          )}
          {!a.sentiment.suppressed && a.sentiment.counts && (
            <Panel title="Sentiment of retrieved text" note={`${a.sentiment.n} sources · ${a.sentiment.method}`}>
              <Bars rows={a.sentiment.counts} total={a.sentiment.n} colorFor={(l) => SENT_COLORS[l]} />
            </Panel>
          )}
          <Panel title="Platform coverage" note="Where the analysed sources came from">
            <Bars rows={a.platforms} total={n} />
          </Panel>
          <Panel title="Content access" note="How much of each source DISCUTOX could actually read">
            <Bars rows={a.access} total={n} />
          </Panel>
          {a.recency.by_year.length > 0 && (
            <Panel title="Discussion dates" note={`${a.recency.undated} undated`}>
              <Bars rows={a.recency.by_year} total={n} />
            </Panel>
          )}
          {a.top_terms.length > 0 && (
            <Panel title="Frequently mentioned terms" note="Number of sources mentioning each term">
              <div className="flex flex-wrap gap-1.5">
                {a.top_terms.map((t) => <Badge key={t.label}>{t.label} · {t.sources}</Badge>)}
              </div>
            </Panel>
          )}
        </div>
      )}
    </div>
  );
}

/* ----------------------------------------------------------------- Research */
export function ResearchTab({ report, activity, validation }: { report?: Report; activity?: Activity[]; validation?: Validation }) {
  return (
    <div className="space-y-3">
      {activity && activity.length > 0 && (
        <Panel title="Research activity" note="Actual operations, in order">
          <ActivityList items={activity} />
        </Panel>
      )}
      {report && (
        <>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            <Stat label="Duration" value={`${report.duration_s}s`} />
            <Stat label="Gemini requests" value={`${report.ai_requests.used}/${report.ai_requests.budget}`} />
            <Stat label="Tokens in/out" value={`${fmt(report.tokens.input)} / ${fmt(report.tokens.output)}`} sub={report.tokens.estimated ? "partly estimated" : "measured"} />
            <Stat label="Sources analysed" value={`${report.sources_analyzed}`} sub={`${report.candidates_discovered} found · ${report.duplicates_removed} dupes`} />
          </div>
          <Panel title="Workflow & models">
            <p className="text-[13px] text-muted">
              Workflow <b className="text-ink">{report.workflow}</b> · category <b className="text-ink">{report.category}</b> · depth <b className="text-ink">{report.depth}</b> · plan: {report.plan_source}
            </p>
            <p className="mt-1 text-[12px] text-faint">Stages: {report.stages.join(" → ")}</p>
            <div className="mt-3 overflow-x-auto">
              <table className="w-full text-left text-[12.5px]">
                <thead className="text-faint"><tr><th className="py-1 pr-3 font-semibold">Stage</th><th className="pr-3 font-semibold">Model</th><th className="pr-3 font-semibold">Prompt</th><th className="pr-3 text-right font-semibold">Tokens</th><th className="text-right font-semibold">Latency</th></tr></thead>
                <tbody>
                  {report.models.map((m, i) => (
                    <tr key={i} className="border-t border-line">
                      <td className="py-1.5 pr-3">{m.stage}</td><td className="pr-3 font-mono">{m.model}</td><td className="pr-3 font-mono text-muted">{m.prompt}</td>
                      <td className="pr-3 text-right tabular-nums">{m.input_tokens}/{m.output_tokens}{m.estimated ? "*" : ""}</td><td className="text-right tabular-nums">{(m.latency_ms / 1000).toFixed(1)}s</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {report.fallbacks.length > 0 && (
              <ul className="mt-2 space-y-1 text-[12.5px] text-warn">
                {report.fallbacks.map((f, i) => (
                  <li key={i}>{f.event === "model_fallback" ? `${f.stage}: ${f.from} unavailable (${f.reason}) → ${f.to}` : f.event === "rate_limited" ? `Waited ${f.wait_s}s for project rate limit` : `${f.stage}: skipped ${f.model}`}</li>
                ))}
              </ul>
            )}
            <p className="mt-2 text-[12px] text-faint">{report.estimated_charges}</p>
          </Panel>
          <Panel title="Search coverage" note="Every query that ran, and what came back">
            <div className="flex flex-wrap gap-1.5">
              {Object.entries(report.platforms).map(([k, v]) => (
                <Badge key={k} tone={v.results ? "good" : "bad"}>{k}: {v.results} results{v.errors.length ? " · error" : ""}</Badge>
              ))}
            </div>
            <ul className="mt-3 space-y-1 text-[12.5px]">
              {report.queries.map((q, i) => (
                <li key={i} className="flex gap-2">
                  {q.ok ? <CheckCircle2 size={14} className="mt-0.5 shrink-0 text-good" /> : <AlertTriangle size={14} className="mt-0.5 shrink-0 text-warn" />}
                  <span className="flex-1"><span className="text-ink">{q.query}</span> <span className="text-faint">· {q.site || q.platform} · {q.provider} · {q.results} results{q.error ? ` · ${q.error}` : ""}</span></span>
                </li>
              ))}
            </ul>
            <p className="mt-2 text-[12px] text-faint">
              Retrieval: {Object.entries(report.retrieval).map(([k, v]) => `${v} ${k.replace("_", " ")}`).join(", ") || "none"} · {report.homepages_removed} homepages and {report.unsafe_urls_blocked} unsafe URLs excluded
            </p>
          </Panel>
          {validation && (
            <Panel title="Citation checks" note={validation.method}>
              <ul className="space-y-1 text-[13px] text-muted">
                <li>{validation.citations_used} sources cited · {validation.claims_checked} cited sentences checked</li>
                {validation.invalid_ids_removed.length > 0 && <li className="text-warn">Removed citations to sources that do not exist: {validation.invalid_ids_removed.join(", ")}</li>}
                {validation.snippet_only_claims > 0 && <li>{validation.snippet_only_claims} sentences rely only on search snippets</li>}
                {validation.quotes_unverified.length > 0 && <li className="text-warn">{validation.quotes_unverified.length} quotation(s) not found in retrieved text (quote marks removed)</li>}
                {validation.weak_support_claims.map((w, i) => <li key={i} className="text-warn">Weak support ({w.support}): “{w.sentence}”</li>)}
                {validation.uncited_substantive_sentences > 0 && <li>{validation.uncited_substantive_sentences} longer sentences have no citation</li>}
              </ul>
            </Panel>
          )}
          {(report.limitations.length > 0 || report.notes.length > 0) && (
            <Panel title="Limitations of this run">
              <ul className="list-disc space-y-1 pl-5 text-[13px] text-muted">
                {[...report.limitations, ...report.notes].map((l, i) => <li key={i}>{l}</li>)}
              </ul>
            </Panel>
          )}
          <Panel title="Always true">
            <ul className="list-disc space-y-1 pl-5 text-[13px] text-muted">
              {report.standing_limitations.map((l, i) => <li key={i}>{l}</li>)}
            </ul>
            <p className="mt-2 text-[12px] text-faint">Prompts: {report.prompts_used.join(", ")}</p>
          </Panel>
        </>
      )}
    </div>
  );
}

export function ActivityList({ items, live }: { items: Activity[]; live?: boolean }) {
  return (
    <ol className="space-y-1.5">
      {items.map((a, i) => {
        const last = live && i === items.length - 1;
        const tone = a.kind === "error" ? "text-bad" : a.kind === "fallback" || a.kind === "quota" ? "text-warn" : "text-muted";
        return (
          <li key={i} className={cx("flex items-start gap-2.5 text-[13px]", tone)}>
            <span className={cx("mt-[7px] h-1.5 w-1.5 shrink-0 rounded-full", last ? "animate-pulseDot bg-accent" : a.kind === "error" ? "bg-bad" : "bg-faint")} />
            <span className={cx("flex-1", last && "text-ink")}>{a.message}</span>
            <span className="shrink-0 tabular-nums text-[11px] text-faint">{a.t.toFixed(1)}s</span>
          </li>
        );
      })}
    </ol>
  );
}

function Stat({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="rounded-xl border border-line bg-surface p-3">
      <div className="text-[11.5px] font-semibold uppercase tracking-wide text-faint">{label}</div>
      <div className="mt-1 font-display text-lg font-semibold tabular-nums">{value}</div>
      {sub && <div className="text-[11.5px] text-faint">{sub}</div>}
    </div>
  );
}

function fmt(n: number) {
  return n >= 1000 ? `${(n / 1000).toFixed(1)}k` : String(n);
}

export function Empty({ text }: { text: string }) {
  return <p className="rounded-xl border border-dashed border-line p-6 text-center text-[13px] text-muted">{text}</p>;
}
