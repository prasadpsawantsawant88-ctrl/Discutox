"use client";
import { ExternalLink } from "lucide-react";
import type { Source } from "@/lib/types";
import { Badge } from "./ui";

const PLATFORM_COLORS: Record<string, string> = {
  reddit: "#ff5700", hackernews: "#ff6600", stackexchange: "#f48024", quora: "#b92b27", linkedin: "#0a66c2",
  glassdoor: "#0caa41", ambitionbox: "#2b62c4", x: "#8899a6", youtube: "#ff0033", github: "#8b949e",
  github_web: "#8b949e", lemmy: "#00bc8c", bluesky: "#1185fe", devto: "#3b49df", medium: "#a8a8a8",
  trustpilot: "#00b67a", web: "#b57bff",
};

export function PlatformDot({ platform }: { platform: string }) {
  return <span aria-hidden className="inline-block h-2 w-2 shrink-0 rounded-full" style={{ background: PLATFORM_COLORS[platform] || "#b57bff" }} />;
}

export function AccessBadge({ access }: { access: Source["access"] }) {
  const map: Record<string, { tone: "good" | "warn" | "neutral" | "bad"; label: string }> = {
    full: { tone: "good", label: "Full text" },
    partial: { tone: "good", label: "Partial text" },
    snippet: { tone: "warn", label: "Snippet only" },
    metadata: { tone: "neutral", label: "Metadata only" },
    restricted: { tone: "bad", label: "Restricted" },
    unavailable: { tone: "bad", label: "Unavailable" },
  };
  const m = map[access] || map.metadata;
  return <Badge tone={m.tone}>{m.label}</Badge>;
}

export function SourceCard({ s, n }: { s: Source; n?: number }) {
  const eng = s.engagement ? Object.entries(s.engagement).filter(([, v]) => v !== null && v !== undefined) : [];
  return (
    <article className="group rounded-xl border border-line bg-surface p-3.5 transition-colors hover:border-accent/40">
      <div className="flex items-center gap-1.5 text-[12px] text-muted">
        {n !== undefined && <span className="mr-0.5 inline-flex h-[18px] min-w-[18px] items-center justify-center rounded-md bg-accent/10 px-1 text-[11px] font-bold text-accent">{n}</span>}
        <PlatformDot platform={s.platform} />
        <span className="font-semibold text-ink">{s.platform_name}</span>
        {s.community && <span className="truncate">· {s.community}</span>}
        {s.published && <span className="shrink-0">· {s.published.slice(0, 10)}</span>}
      </div>
      <a href={s.url} target="_blank" rel="noopener noreferrer nofollow" className="mt-1.5 flex items-start gap-1.5 font-semibold leading-snug hover:text-accent">
        <span className="line-clamp-2">{s.title}</span>
        <ExternalLink size={13} className="mt-1 shrink-0 opacity-50 group-hover:opacity-100" />
      </a>
      {s.excerpt && <p className="mt-1.5 line-clamp-3 text-[13px] leading-relaxed text-muted">{s.excerpt}</p>}
      <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
        <AccessBadge access={s.access} />
        {s.flags?.map((f) => (
          <Badge key={f} tone={f.includes("injection") || f.includes("promotional") ? "bad" : f.includes("firsthand") ? "accent" : "neutral"}>{f}</Badge>
        ))}
        {eng.map(([k, v]) => (
          <Badge key={k}>{v} {k}</Badge>
        ))}
        <span className="ml-auto text-[11px] text-faint">{s.id} · via {s.provider}</span>
      </div>
    </article>
  );
}
