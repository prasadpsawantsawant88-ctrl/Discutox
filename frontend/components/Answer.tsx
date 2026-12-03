"use client";
import { useMemo, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { ExternalLink } from "lucide-react";
import type { Citation, Source } from "@/lib/types";
import { AccessBadge, PlatformDot } from "./SourceBits";
import { cx } from "./ui";

const FOLLOW_MARK = "<<<FOLLOWUPS>>>";

function prepareFinal(md: string) {
  // [3] -> link the renderer turns into a citation chip. Avoid touching real markdown links "[x](".
  return md.replace(/\[(\d{1,3})\](?!\()/g, "[$1](#cite-$1)");
}

function prepareStreaming(raw: string) {
  const body = raw.split(FOLLOW_MARK)[0];
  return body.replace(/\[\s*(S\d+(?:\s*[,;]\s*S?\d+)*)\s*\]/g, (_m, group: string) =>
    group
      .split(/[,;]/)
      .map((s) => s.trim().replace(/^(\d+)$/, "S$1"))
      .map((id) => `[${id}](#src-${id})`)
      .join(""),
  );
}

export function Answer({ markdown, raw, citations, sources, live }: {
  markdown?: string; raw?: string; citations?: Citation[]; sources?: Source[]; live?: boolean;
}) {
  const byN = useMemo(() => new Map((citations || []).map((c) => [String(c.n), c])), [citations]);
  const byId = useMemo(() => new Map((sources || []).map((s) => [s.id, s])), [sources]);
  const text = markdown !== undefined ? prepareFinal(markdown) : prepareStreaming(raw || "");
  return (
    <div className={cx("answer", live && "caret")}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          a: ({ href, children }) => {
            if (href?.startsWith("#cite-")) {
              const c = byN.get(href.slice(6));
              return c ? <CitationChip label={String(c.n)} source={c} /> : null;
            }
            if (href?.startsWith("#src-")) {
              const s = byId.get(href.slice(5));
              return s ? <CitationChip label="·" source={s} pending /> : null;
            }
            return (
              <a href={href} target="_blank" rel="noopener noreferrer nofollow">
                {children}
              </a>
            );
          },
          img: () => null, // never load remote images from model output
        }}
      >
        {text}
      </ReactMarkdown>
    </div>
  );
}

export function CitationChip({ label, source, pending }: { label: string; source: Source; pending?: boolean }) {
  const [pos, setPos] = useState<{ below: boolean; shift: number } | null>(null);
  const ref = useRef<HTMLSpanElement>(null);
  const show = () => {
    const r = ref.current?.getBoundingClientRect();
    if (!r) return setPos({ below: false, shift: 0 });
    const width = Math.min(320, window.innerWidth * 0.8);
    const center = r.left + r.width / 2;
    const shift = Math.max(8 + width / 2 - center, Math.min(0, window.innerWidth - 8 - width / 2 - center));
    setPos({ below: r.top < 240, shift });
  };
  const hide = () => setPos(null);
  return (
    <span ref={ref} className="relative inline-block align-baseline" onMouseEnter={show} onMouseLeave={hide}>
      <a
        href={source.url}
        target="_blank"
        rel="noopener noreferrer nofollow"
        className={cx(
          "cite ml-0.5 inline-flex h-[18px] min-w-[18px] -translate-y-[1px] items-center justify-center rounded-md px-1 text-[11px] font-bold leading-none no-underline transition-colors",
          pending ? "bg-raised text-faint" : "bg-accent/10 text-accent hover:bg-accent hover:text-surface",
        )}
        aria-label={`Source ${label}: ${source.title} (${source.platform_name})`}
        onFocus={show}
        onBlur={hide}
      >
        {label}
      </a>
      {pos && (
        <span
          role="tooltip"
          className={cx("pointer-events-none absolute left-1/2 z-40 block w-[min(320px,80vw)]", pos.below ? "top-full mt-2" : "bottom-full mb-2")}
          style={{ transform: `translateX(calc(-50% + ${pos.shift}px))` }}
        >
          <span className="block animate-fadeUp rounded-xl border border-line bg-surface p-3 text-left text-[13px] leading-snug shadow-xl">
            <span className="flex items-center gap-1.5 text-[12px] text-muted">
              <PlatformDot platform={source.platform} />
              <span className="font-semibold text-ink">{source.platform_name}</span>
              {source.community && <span className="truncate">· {source.community}</span>}
              {source.published && <span>· {source.published.slice(0, 10)}</span>}
            </span>
            <span className="mt-1 line-clamp-2 block font-semibold text-ink">{source.title}</span>
            {source.excerpt && <span className="mt-1 line-clamp-4 block text-muted">{source.excerpt}</span>}
            <span className="mt-2 flex items-center justify-between gap-2">
              <AccessBadge access={source.access} />
              <span className="inline-flex items-center gap-1 truncate text-[11px] text-faint">
                <ExternalLink size={11} /> {hostOf(source.url)}
              </span>
            </span>
          </span>
        </span>
      )}
    </span>
  );
}

export function hostOf(url: string) {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}
