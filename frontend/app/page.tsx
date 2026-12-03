"use client";
import { useCallback, useEffect, useRef, useState } from "react";
import { AlertTriangle, ArrowRight, Menu, ShieldCheck } from "lucide-react";
import { api, safeStorage, streamResearch, type StreamEvent } from "@/lib/api";
import type { Activity, AppConfig, Conversation, Message, Mode, ResearchOptions, Source } from "@/lib/types";
import { AssistantCard } from "@/components/AssistantCard";
import { Composer } from "@/components/Composer";
import { SettingsView } from "@/components/SettingsView";
import { Sidebar } from "@/components/Sidebar";
import { UsageView } from "@/components/UsageView";
import { Button, cx, IconButton, inputCls, Logo, Modal } from "@/components/ui";

type View = "home" | "chat" | "settings" | "usage";

const EXAMPLES = [
  "Is an MBA in Business Analytics worth it in India?",
  "Is Power BI still worth learning in the age of AI?",
  "What problems do people face while owning electric vehicles?",
  "What are developers saying about React versus Vue?",
  "What are the most common complaints about food delivery apps?",
  "What business opportunities hide in customer complaints about co-working spaces?",
];

const DEFAULT_OPTIONS: ResearchOptions = {
  depth: "quick", platforms_include: [], platforms_exclude: [], time_range: "", geography: "", firsthand_only: false, answer_style: "",
};

export default function Page() {
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [configError, setConfigError] = useState("");
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [view, setView] = useState<View>("home");
  const [options, setOptions] = useState<ResearchOptions>(DEFAULT_OPTIONS);
  const [busy, setBusy] = useState(false);
  const [sidebar, setSidebar] = useState(true);
  const [theme, setTheme] = useState<"dark" | "light">("dark");
  const [compareOpen, setCompareOpen] = useState(false);
  const [notice, setNotice] = useState("");
  const runIdRef = useRef<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const searchQ = useRef("");

  const loadConfig = useCallback(async () => {
    try {
      const c = await api.config();
      setConfig(c);
      setConfigError("");
      return c;
    } catch (e) {
      setConfigError((e as Error).message || "DISCUTOX backend is not reachable.");
      return null;
    }
  }, []);
  const loadConversations = useCallback(async (q?: string) => {
    if (q !== undefined) searchQ.current = q;
    try { setConversations(await api.conversations(searchQ.current)); } catch { /* backend down: banner shows */ }
  }, []);

  useEffect(() => {
    setTheme(document.documentElement.classList.contains("dark") ? "dark" : "light");
    if (window.innerWidth < 900) setSidebar(false);
    loadConfig().then((c) => { if (c) setOptions((o) => ({ ...o, depth: c.default_depth })); });
    loadConversations();
  }, [loadConfig, loadConversations]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); newResearch(); }
      if (e.key === "/" && !(e.target as HTMLElement)?.closest("input,textarea,select")) {
        e.preventDefault();
        document.getElementById("dx-question")?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const toggleTheme = () => {
    const next = theme === "dark" ? "light" : "dark";
    document.documentElement.classList.toggle("dark", next === "dark");
    safeStorage("dx-theme", next);
    setTheme(next);
  };

  const newResearch = () => {
    if (busy) return;
    setActiveId(null);
    setMessages([]);
    setView("home");
    if (window.innerWidth < 900) setSidebar(false);
    setTimeout(() => document.getElementById("dx-question")?.focus(), 50);
  };

  const openConversation = async (id: string) => {
    if (busy) return;
    try {
      const r = await api.conversation(id);
      setActiveId(id);
      setMessages(r.messages.map((m) => ({ ...m, activity: m.meta?.report?.activity as Activity[] | undefined })));
      setView("chat");
      if (window.innerWidth < 900) setSidebar(false);
    } catch (e) {
      setNotice((e as Error).message);
    }
  };

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages.length, busy]);

  const updateLive = (fn: (m: Message) => Message) =>
    setMessages((ms) => ms.map((m, i) => (i === ms.length - 1 && m.live ? fn(m) : m)));

  const handle = (e: StreamEvent) => {
    switch (e.type) {
      case "CUSTOM": {
        const name = e.name as string;
        const value = e.value as Record<string, unknown>;
        if (name === "meta") {
          runIdRef.current = value.runId as string;
          setActiveId(value.conversationId as string);
          loadConversations();
        } else if (name === "activity") {
          updateLive((m) => ({ ...m, activity: [...(m.activity || []), value as unknown as Activity] }));
        } else if (name === "text_reset") {
          updateLive((m) => ({ ...m, rawStream: "" }));
        } else if (name === "answer_final") {
          updateLive((m) => ({ ...m, content: value.markdown as string,
            meta: { ...m.meta, citations: value.citations as never, followups: value.followups as string[], validation: value.validation as never, clarification: !!value.clarification } }));
        }
        break;
      }
      case "STATE_SNAPSHOT": {
        const snap = e.snapshot as { sources?: Source[]; analytics?: never; report?: never };
        updateLive((m) => ({ ...m, meta: { ...m.meta, ...(snap.sources ? { sources: snap.sources } : {}), ...(snap.analytics ? { analytics: snap.analytics } : {}), ...(snap.report ? { report: snap.report } : {}) } }));
        break;
      }
      case "TEXT_MESSAGE_CONTENT":
        updateLive((m) => ({ ...m, rawStream: (m.rawStream || "") + (e.delta as string) }));
        break;
      case "RUN_ERROR":
        updateLive((m) => ({ ...m, errorText: e.code === "cancelled" ? "Research cancelled." : (e.message as string) }));
        break;
    }
  };

  const ask = async (question: string, mode: Mode = "auto", override?: Partial<ResearchOptions>) => {
    if (busy) return;
    if (!config?.gemini_configured) {
      setView("settings");
      setNotice("Add your Gemini API key first. It stays on this computer.");
      return;
    }
    const label = mode === "expand" ? "Expand research" : mode === "challenge" ? "Challenge this answer" : question;
    const now = Date.now() / 1000;
    const userMsg: Message = { id: `u${now}`, role: "user", content: label, created_at: now, meta: {} };
    const live: Message = { id: `a${now}`, role: "assistant", content: "", created_at: now, meta: {}, live: true, activity: [] };
    setMessages((ms) => [...ms, userMsg, live]);
    setView("chat");
    setBusy(true);
    setNotice("");
    const ctrl = new AbortController();
    abortRef.current = ctrl;
    let convId = activeId;
    try {
      await streamResearch({ question, conversation_id: activeId, mode, ...options, ...override }, (ev) => {
        if (ev.type === "CUSTOM" && ev.name === "meta") convId = (ev.value as { conversationId: string }).conversationId;
        handle(ev);
      }, ctrl.signal);
    } catch (e) {
      if ((e as Error).name !== "AbortError") updateLive((m) => ({ ...m, errorText: (e as Error).message }));
    } finally {
      setBusy(false);
      abortRef.current = null;
      runIdRef.current = null;
      if (convId) {
        try {
          const r = await api.conversation(convId);
          setMessages((prev) => {
            const liveAct = prev[prev.length - 1]?.activity;
            return r.messages.map((m, i) => ({ ...m, activity: (m.meta?.report?.activity as Activity[] | undefined) || (i === r.messages.length - 1 ? liveAct : undefined) }));
          });
        } catch { /* keep live view */ }
      }
      loadConversations();
      loadConfig();
    }
  };

  const cancel = async () => {
    if (runIdRef.current) {
      try { await api.cancel(runIdRef.current); } catch { abortRef.current?.abort(); }
    } else {
      abortRef.current?.abort();
    }
  };

  const lastUserQuestion = () => {
    for (let i = messages.length - 1; i >= 0; i--) {
      const m = messages[i];
      if (m.role === "user" && !["Expand research", "Challenge this answer"].includes(m.content)) return m.content;
    }
    return "";
  };

  const backendDown = !!configError && !config;

  return (
    <div className="flex h-dvh overflow-hidden">
      {sidebar && (
        <>
          <div className="fixed inset-0 z-30 bg-black/40 md:hidden" onClick={() => setSidebar(false)} aria-hidden />
          <div className="fixed inset-y-0 left-0 z-40 md:static md:z-auto">
            <Sidebar conversations={conversations} activeId={activeId} onSelect={openConversation} onNew={newResearch}
              onRename={async (id, title) => { await api.patchConversation(id, { title }); loadConversations(); }}
              onPin={async (id, pinned) => { await api.patchConversation(id, { pinned }); loadConversations(); }}
              onDelete={async (id) => { await api.deleteConversation(id); if (id === activeId) newResearch(); loadConversations(); }}
              onSearch={loadConversations} view={view} setView={(v) => { setView(v); if (window.innerWidth < 900) setSidebar(false); }}
              onCompare={() => setCompareOpen(true)} theme={theme} toggleTheme={toggleTheme} onClose={() => setSidebar(false)} />
          </div>
        </>
      )}

      <main className="relative flex min-w-0 flex-1 flex-col">
        <header className="no-print flex h-14 shrink-0 items-center gap-2 border-b border-line/60 px-3">
          {!sidebar && <IconButton label="Open sidebar" onClick={() => setSidebar(true)}><Menu size={18} /></IconButton>}
          {!sidebar && <button onClick={newResearch} aria-label="Home"><Logo className="h-[18px]" /></button>}
          <div className="ml-auto flex items-center gap-2">
            {config && (
              <span className={cx("inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-[12px] font-semibold",
                config.zero_cost_mode ? "bg-good/10 text-good" : "bg-warn/10 text-warn")} title="Zero-Cost Mode only uses free-tier Gemini models">
                <ShieldCheck size={14} /> {config.zero_cost_mode ? "Free mode" : "Paid models on"}
              </span>
            )}
          </div>
        </header>

        {backendDown && (
          <div className="m-4 flex items-start gap-2 rounded-xl border border-bad/30 bg-bad/5 p-3 text-sm">
            <AlertTriangle size={16} className="mt-0.5 shrink-0 text-bad" />
            <span>Can’t reach the DISCUTOX backend ({configError}). Make sure <code>start.bat</code> is running, then refresh.</span>
          </div>
        )}
        {notice && (
          <div role="status" className="mx-4 mt-3 flex items-center justify-between gap-2 rounded-xl bg-accent/10 p-3 text-sm text-ink">
            {notice}<button className="text-muted hover:text-ink" onClick={() => setNotice("")} aria-label="Dismiss">✕</button>
          </div>
        )}

        <div className="scroll-thin flex-1 overflow-y-auto">
          {view === "settings" && <SettingsView onChanged={() => { loadConfig(); }} />}
          {view === "usage" && <UsageView />}

          {view === "home" && (
            <div className="mx-auto flex min-h-full w-full max-w-[760px] flex-col justify-center px-4 py-10">
              <div className="mb-8 text-center">
                <Logo className="mx-auto h-10 sm:h-14" />
                <p className="mt-4 font-display text-lg text-muted sm:text-xl">Beyond Search. <span className="brand-text font-semibold">Understand the Conversation.</span></p>
              </div>
              {config && !config.gemini_configured && (
                <button onClick={() => setView("settings")} className="mb-4 flex w-full items-center justify-between gap-3 rounded-xl border border-accent/30 bg-accent/5 p-3.5 text-left text-sm hover:bg-accent/10">
                  <span><b>One step left:</b> add your free Gemini API key to start researching.</span><ArrowRight size={16} className="shrink-0 text-accent" />
                </button>
              )}
              <Composer big onSubmit={(q) => ask(q)} busy={busy} options={options} setOptions={setOptions} config={config} />
              <div className="mt-6 grid gap-2 sm:grid-cols-2">
                {EXAMPLES.map((q) => (
                  <button key={q} onClick={() => ask(q)} disabled={busy}
                    className="rounded-xl border border-line bg-surface/60 px-3.5 py-3 text-left text-[13.5px] text-muted transition-colors hover:border-accent/40 hover:text-ink">
                    {q}
                  </button>
                ))}
              </div>
              <p className="mt-8 text-center text-[12px] text-faint">
                Answers summarise public discussions found at research time. They are a sample, not a survey, and a citation shows where a claim came from — not that it is true.
              </p>
            </div>
          )}

          {view === "chat" && (
            <div className="mx-auto w-full max-w-[780px] px-4 pb-6 pt-6 sm:px-6">
              {messages.map((m, i) =>
                m.role === "user" ? (
                  <div key={m.id} className="mb-5 mt-2 flex justify-end">
                    <p className="max-w-[85%] rounded-2xl rounded-br-md bg-raised px-4 py-2.5 text-[15px] leading-relaxed">{m.content}</p>
                  </div>
                ) : (
                  <div key={m.id} className="mb-8">
                    <AssistantCard m={m} conversationId={activeId} isLast={i === messages.length - 1} busy={busy}
                      onFollowup={(q) => ask(q)} onExpand={() => ask(lastUserQuestion(), "expand")}
                      onChallenge={() => ask(lastUserQuestion(), "challenge")} onCancel={cancel} />
                  </div>
                ),
              )}
              <div ref={bottomRef} />
            </div>
          )}
        </div>

        {view === "chat" && (
          <div className="no-print shrink-0 px-4 pb-4 pt-2 sm:px-6">
            <div className="mx-auto max-w-[780px]">
              <Composer onSubmit={(q) => ask(q)} busy={busy} options={options} setOptions={setOptions} config={config} placeholder="Ask a follow-up, or something new…" />
            </div>
          </div>
        )}
      </main>

      <CompareDialog open={compareOpen} onClose={() => setCompareOpen(false)} onRun={(q) => { setCompareOpen(false); newResearch(); setTimeout(() => ask(q, "auto", { depth: options.depth === "quick" ? "deep" : options.depth }), 0); }} />
    </div>
  );
}

function CompareDialog({ open, onClose, onRun }: { open: boolean; onClose: () => void; onRun: (q: string) => void }) {
  const [items, setItems] = useState(["", ""]);
  const [aspect, setAspect] = useState("");
  const valid = items.filter((x) => x.trim()).length >= 2;
  const run = () => {
    const names = items.map((x) => x.trim()).filter(Boolean);
    onRun(`Compare ${names.join(" vs ")}: what do real users say${aspect.trim() ? ` about ${aspect.trim()}` : " about their strengths, weaknesses and who each suits"}?`);
    setItems(["", ""]);
    setAspect("");
  };
  return (
    <Modal open={open} onClose={onClose} title="Compare topics">
      <p className="text-[13px] text-muted">Products, companies, technologies or career paths. DISCUTOX researches each one and compares them on the same criteria (Deep research).</p>
      <div className="mt-3 space-y-2">
        {items.map((v, i) => (
          <input key={i} value={v} maxLength={80} onChange={(e) => setItems(items.map((x, j) => (j === i ? e.target.value : x)))}
                 placeholder={["e.g. Power BI", "e.g. Tableau", "Optional third option"][i]} aria-label={`Option ${i + 1}`} className={inputCls} />
        ))}
        {items.length < 3 && <button className="text-[13px] font-semibold text-accent" onClick={() => setItems([...items, ""])}>+ Add a third option</button>}
        <input value={aspect} maxLength={120} onChange={(e) => setAspect(e.target.value)} placeholder="Focus (optional), e.g. careers in India" aria-label="Comparison focus" className={inputCls} />
      </div>
      <div className="mt-4 flex justify-end gap-2">
        <Button variant="ghost" onClick={onClose}>Cancel</Button>
        <Button variant="primary" disabled={!valid} onClick={run}>Compare</Button>
      </div>
    </Modal>
  );
}
