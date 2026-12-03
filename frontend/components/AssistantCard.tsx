"use client";
import { useMemo, useState } from "react";
import { Check, Copy, Download, Layers, Printer, ShieldQuestion, Sparkles, Square } from "lucide-react";
import type { Message } from "@/lib/types";
import { Answer } from "./Answer";
import { ActivityList, AnalyticsTab, ResearchTab, SourcesTab } from "./Tabs";
import { Badge, Button, cx, Mark } from "./ui";

type Tab = "answer" | "sources" | "analytics" | "research";

export function AssistantCard({ m, conversationId, isLast, busy, onFollowup, onExpand, onChallenge, onCancel }: {
  m: Message; conversationId: string | null; isLast: boolean; busy: boolean;
  onFollowup: (q: string) => void; onExpand: () => void; onChallenge: () => void; onCancel: () => void;
}) {
  const [tab, setTab] = useState<Tab>("answer");
  const [copied, setCopied] = useState(false);
  const meta = m.meta || {};
  const sources = meta.sources || [];
  const citations = meta.citations || [];
  const citedIds = useMemo(() => new Map(citations.map((c) => [c.id, c.n])), [citations]);
  const hasAnswer = !!m.content || !!m.rawStream;
  const isError = !!meta.error || !!m.errorText;

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(meta.export_markdown || m.content);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      /* clipboard blocked */
    }
  };

  const tabs: { id: Tab; label: string; count?: number }[] = [
    { id: "answer", label: "Answer" },
    { id: "sources", label: "Sources", count: sources.length },
    { id: "analytics", label: "Analytics" },
    { id: "research", label: "Research" },
  ];

  return (
    <div className="animate-fadeUp">
      <div className="mb-2 flex items-center gap-2">
        <Mark className="h-6 w-6" />
        {!m.live && !isError && meta.workflow && (
          <div className="flex flex-wrap gap-1">
            <Badge tone="accent">{meta.category}</Badge>
            <Badge>{meta.depth}</Badge>
          </div>
        )}
        {m.live && <span className="text-[13px] font-semibold text-muted">Researching…</span>}
      </div>

      {(sources.length > 0 || !m.live) && !isError && !meta.clarification && (
        <div role="tablist" aria-label="Answer views" className="no-print mb-3 flex gap-1 overflow-x-auto border-b border-line scroll-thin">
          {tabs.map((t) => (
            <button
              key={t.id}
              role="tab"
              aria-selected={tab === t.id}
              onClick={() => setTab(t.id)}
              className={cx("-mb-px whitespace-nowrap border-b-2 px-3 py-2 text-[13px] font-semibold transition-colors",
                tab === t.id ? "border-accent text-ink" : "border-transparent text-muted hover:text-ink")}
            >
              {t.label}{t.count ? <span className="ml-1 text-faint">{t.count}</span> : null}
            </button>
          ))}
        </div>
      )}

      {tab === "answer" && (
        <div>
          {m.live && m.activity && m.activity.length > 0 && (
            <div className="mb-4 rounded-xl border border-line bg-surface/60 p-3.5">
              <ActivityList items={m.activity.slice(-7)} live={!m.rawStream} />
              {sources.length > 0 && !m.rawStream && (
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {sources.slice(0, 8).map((s) => <Badge key={s.id}>{s.platform_name}: {s.title.slice(0, 38)}{s.title.length > 38 ? "…" : ""}</Badge>)}
                </div>
              )}
              <div className="mt-3">
                <Button size="sm" variant="ghost" onClick={onCancel}><Square size={13} /> Stop research</Button>
              </div>
            </div>
          )}
          {isError ? (
            <p className="rounded-xl border border-bad/30 bg-bad/5 p-3.5 text-[14px] text-ink">{m.errorText || m.content.replace(/^_|_$/g, "")}</p>
          ) : hasAnswer ? (
            m.live ? <Answer raw={m.rawStream} sources={sources} live /> : <Answer markdown={m.content} citations={citations} />
          ) : null}

          {!m.live && !isError && citations.length > 0 && (
            <div className="mt-4 flex flex-wrap gap-1.5">
              {citations.slice(0, 12).map((c) => (
                <a key={c.n} href={c.url} target="_blank" rel="noopener noreferrer nofollow"
                   className="inline-flex max-w-[260px] items-center gap-1.5 rounded-lg border border-line bg-surface px-2 py-1 text-[12px] text-muted hover:border-accent/50 hover:text-ink">
                  <span className="font-bold text-accent">{c.n}</span>
                  <span className="truncate">{c.platform_name} · {c.title}</span>
                </a>
              ))}
            </div>
          )}

          {!m.live && !isError && hasAnswer && !meta.clarification && (
            <div className="no-print mt-4 flex flex-wrap items-center gap-1.5">
              <Button size="sm" variant="ghost" onClick={copy} aria-label="Copy answer with sources">
                {copied ? <Check size={14} /> : <Copy size={14} />} {copied ? "Copied" : "Copy"}
              </Button>
              {conversationId && (
                <>
                  <a className="inline-flex h-8 items-center gap-1.5 rounded-xl px-3 text-[13px] font-semibold text-muted hover:bg-raised hover:text-ink"
                     href={`/api/conversations/${conversationId}/export?format=md`}><Download size={14} /> Markdown</a>
                  <a className="inline-flex h-8 items-center gap-1.5 rounded-xl px-3 text-[13px] font-semibold text-muted hover:bg-raised hover:text-ink"
                     href={`/api/conversations/${conversationId}/export?format=csv`}><Download size={14} /> Sources CSV</a>
                  <a className="inline-flex h-8 items-center gap-1.5 rounded-xl px-3 text-[13px] font-semibold text-muted hover:bg-raised hover:text-ink"
                     href={`/api/conversations/${conversationId}/export?format=json`}><Download size={14} /> JSON</a>
                </>
              )}
              <Button size="sm" variant="ghost" onClick={() => window.print()}><Printer size={14} /> PDF</Button>
              {isLast && (
                <>
                  <span className="mx-1 h-5 w-px bg-line" />
                  <Button size="sm" variant="outline" disabled={busy} onClick={onExpand}><Layers size={14} /> Expand research</Button>
                  <Button size="sm" variant="outline" disabled={busy} onClick={onChallenge}><ShieldQuestion size={14} /> Challenge this answer</Button>
                </>
              )}
            </div>
          )}

          {isLast && !m.live && (meta.followups?.length ?? 0) > 0 && (
            <div className="no-print mt-5">
              <p className="mb-2 flex items-center gap-1.5 text-[12px] font-semibold uppercase tracking-wide text-faint"><Sparkles size={13} /> Follow up</p>
              <div className="flex flex-col gap-1.5">
                {meta.followups!.map((f) => (
                  <button key={f} disabled={busy} onClick={() => onFollowup(f)}
                          className="rounded-xl border border-line bg-surface px-3.5 py-2.5 text-left text-[14px] text-ink transition-colors hover:border-accent/50 hover:bg-raised disabled:opacity-50">
                    {f}
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
      {tab === "sources" && <SourcesTab sources={sources} citedIds={citedIds} />}
      {tab === "analytics" && <AnalyticsTab a={meta.analytics} />}
      {tab === "research" && <ResearchTab report={meta.report} activity={m.activity} validation={meta.validation} />}
    </div>
  );
}
