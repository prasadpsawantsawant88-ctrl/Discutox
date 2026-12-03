"use client";
import { useEffect, useRef, useState } from "react";
import { ArrowUp, SlidersHorizontal, X } from "lucide-react";
import type { AppConfig, Depth, ResearchOptions } from "@/lib/types";
import { Badge, cx, IconButton, inputCls, Segmented } from "./ui";

export const DEPTHS: { value: Depth; label: string; hint: string }[] = [
  { value: "quick", label: "Quick", hint: "~15–45s · up to 8 sources · 2–4 Gemini requests" },
  { value: "deep", label: "Deep", hint: "~30–110s · up to 20 sources · up to 8 requests, adds analysis" },
  { value: "comprehensive", label: "Comprehensive", hint: "~90–200s · up to 40 sources · up to 12 requests" },
];

export function Composer({ onSubmit, busy, options, setOptions, config, big, placeholder }: {
  onSubmit: (q: string) => void; busy: boolean; options: ResearchOptions; setOptions: (o: ResearchOptions) => void;
  config: AppConfig | null; big?: boolean; placeholder?: string;
}) {
  const [text, setText] = useState("");
  const [showFilters, setShowFilters] = useState(false);
  const ta = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const el = ta.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 220)}px`;
  }, [text]);

  const submit = () => {
    const q = text.trim();
    if (!q || busy) return;
    onSubmit(q);
    setText("");
  };

  const activeFilters = options.platforms_include.length + options.platforms_exclude.length + (options.time_range ? 1 : 0)
    + (options.geography ? 1 : 0) + (options.firsthand_only ? 1 : 0);

  const togglePlatform = (key: string) => {
    const inc = options.platforms_include.includes(key);
    const exc = options.platforms_exclude.includes(key);
    // cycle: neutral -> include -> exclude -> neutral
    if (!inc && !exc) setOptions({ ...options, platforms_include: [...options.platforms_include, key] });
    else if (inc) setOptions({ ...options, platforms_include: options.platforms_include.filter((p) => p !== key), platforms_exclude: [...options.platforms_exclude, key] });
    else setOptions({ ...options, platforms_exclude: options.platforms_exclude.filter((p) => p !== key) });
  };

  return (
    <form
      onSubmit={(e) => { e.preventDefault(); submit(); }}
      className={cx("glow rounded-2xl border border-line bg-surface", big ? "p-3" : "p-2.5")}
    >
      <label htmlFor="dx-question" className="sr-only">Ask DISCUTOX</label>
      <textarea
        id="dx-question"
        ref={ta}
        rows={big ? 2 : 1}
        value={text}
        onChange={(e) => setText(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); submit(); }
        }}
        placeholder={placeholder || "Ask what people are saying about anything…"}
        className={cx("w-full resize-none bg-transparent px-2 text-ink placeholder:text-faint focus:outline-none", big ? "py-2 text-[17px]" : "py-1.5 text-[15px]")}
      />
      <div className="mt-1 flex flex-wrap items-center gap-2 px-1">
        <Segmented label="Research depth" value={options.depth} onChange={(d) => setOptions({ ...options, depth: d })} options={DEPTHS} />
        <button type="button" onClick={() => setShowFilters((v) => !v)} aria-expanded={showFilters}
                className={cx("inline-flex h-8 items-center gap-1.5 rounded-xl px-2.5 text-[12.5px] font-semibold transition-colors",
                  showFilters || activeFilters ? "bg-accent/10 text-accent" : "text-muted hover:bg-raised hover:text-ink")}>
          <SlidersHorizontal size={14} /> Filters{activeFilters ? ` · ${activeFilters}` : ""}
        </button>
        {config && (
          <span className="hidden text-[12px] text-faint sm:inline" title="Gemini requests used today (local count) / your daily safety budget">
            {config.zero_cost_mode ? "Zero-Cost Mode" : "Paid models allowed"} · {config.requests_today}/{config.daily_request_budget} today
          </span>
        )}
        <button type="submit" disabled={busy || !text.trim()} aria-label="Start research"
                className="brand-gradient ml-auto inline-flex h-9 w-9 items-center justify-center rounded-xl text-white shadow-sm transition-opacity disabled:opacity-35 dark:text-[#1a1020]">
          <ArrowUp size={18} strokeWidth={2.5} />
        </button>
      </div>

      {showFilters && (
        <div className="mt-3 space-y-3 border-t border-line px-1 pt-3">
          <div>
            <div className="mb-1.5 flex items-center justify-between">
              <span className="text-[12.5px] font-semibold">Platforms</span>
              <span className="text-[11.5px] text-faint">Click to include · again to exclude · again to reset</span>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {(config?.platforms || []).map((p) => {
                const inc = options.platforms_include.includes(p.key);
                const exc = options.platforms_exclude.includes(p.key);
                return (
                  <button type="button" key={p.key} onClick={() => togglePlatform(p.key)} aria-pressed={inc || exc}
                          className={cx("rounded-lg border px-2 py-1 text-[12px] font-semibold transition-colors",
                            inc ? "border-good/50 bg-good/10 text-good" : exc ? "border-bad/40 bg-bad/10 text-bad line-through" : "border-line text-muted hover:text-ink")}>
                    {p.name}
                  </button>
                );
              })}
            </div>
          </div>
          <div className="grid gap-3 sm:grid-cols-3">
            <label className="text-[12.5px] font-semibold">Date range
              <select value={options.time_range} onChange={(e) => setOptions({ ...options, time_range: e.target.value as ResearchOptions["time_range"] })} className={cx(inputCls, "mt-1 h-9")}>
                <option value="">Any time</option><option value="week">Past week</option><option value="month">Past month</option><option value="year">Past year</option>
              </select>
            </label>
            <label className="text-[12.5px] font-semibold">Geography
              <input value={options.geography} maxLength={60} onChange={(e) => setOptions({ ...options, geography: e.target.value })} placeholder="e.g. India" className={cx(inputCls, "mt-1 h-9")} />
            </label>
            <label className="text-[12.5px] font-semibold">Answer length
              <select value={options.answer_style} onChange={(e) => setOptions({ ...options, answer_style: e.target.value as ResearchOptions["answer_style"] })} className={cx(inputCls, "mt-1 h-9")}>
                <option value="">Default</option><option value="concise">Concise</option><option value="balanced">Balanced</option><option value="detailed">Detailed</option>
              </select>
            </label>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <label className="flex items-center gap-2 text-[13px]">
              <input type="checkbox" checked={options.firsthand_only} onChange={(e) => setOptions({ ...options, firsthand_only: e.target.checked })} className="accent-[rgb(var(--accent))]" />
              Firsthand experiences only <Badge>heuristic</Badge>
            </label>
            {activeFilters > 0 && (
              <IconButton label="Clear filters" type="button" className="ml-auto h-8 w-auto px-2 text-[12px]"
                          onClick={() => setOptions({ ...options, platforms_include: [], platforms_exclude: [], time_range: "", geography: "", firsthand_only: false })}>
                <X size={14} /> Clear
              </IconButton>
            )}
          </div>
        </div>
      )}
    </form>
  );
}
