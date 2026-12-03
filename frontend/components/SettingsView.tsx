"use client";
import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, KeyRound, RefreshCw } from "lucide-react";
import { api, type ModelsStatus, type PromptEntry, type PromptStat } from "@/lib/api";
import { Badge, Button, cx, Field, inputBase, inputCls, Toggle } from "./ui";

type S = Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any

const CONNECTORS = [
  { key: "hackernews", label: "Hacker News", note: "Official Algolia API, no key needed" },
  { key: "stackexchange", label: "Stack Exchange", note: "Official API; 300 requests/day without a key" },
  { key: "lemmy", label: "Lemmy", note: "Public instance API (lemmy.world by default)" },
  { key: "bluesky", label: "Bluesky", note: "Public AppView; search may require sign-in at times" },
  { key: "github", label: "GitHub Discussions", note: "Needs GITHUB_TOKEN in .env (read-only)" },
];

export function SettingsView({ onChanged }: { onChanged: () => void }) {
  const [s, setS] = useState<S | null>(null);
  const [masked, setMasked] = useState("");
  const [configured, setConfigured] = useState(false);
  const [key, setKey] = useState("");
  const [msg, setMsg] = useState<{ tone: "good" | "bad"; text: string } | null>(null);
  const [models, setModels] = useState<ModelsStatus | null>(null);
  const [busy, setBusy] = useState(false);
  const [prov, setProv] = useState<S | null>(null);
  const [advanced, setAdvanced] = useState(false);
  const [prompts, setPrompts] = useState<{ prompts: PromptEntry[]; stats: PromptStat[] } | null>(null);

  const load = useCallback(async () => {
    const r = await api.settings();
    setS(r.settings);
    setMasked(r.api_key_masked);
    setConfigured(r.gemini_configured);
    setModels(await api.models());
    setProv(await api.providers());
  }, []);
  useEffect(() => { load().catch((e) => setMsg({ tone: "bad", text: e.message })); }, [load]);

  const save = async (patch: S) => {
    try {
      const r = await api.saveSettings(patch);
      setS(r.settings);
      setModels(await api.models());
      setProv(await api.providers());
      onChanged();
    } catch (e) {
      setMsg({ tone: "bad", text: (e as Error).message });
    }
  };

  const saveKey = async () => {
    setBusy(true);
    setMsg(null);
    try {
      const r = await api.saveKey(key);
      setKey("");
      setMasked(r.api_key_masked);
      setConfigured(true);
      setMsg(r.discovery.ok
        ? { tone: "good", text: `Key saved. Found ${r.discovery.count} compatible Gemini models.` }
        : { tone: "bad", text: `Key saved, but model discovery failed: ${r.discovery.error}` });
      setModels(await api.models());
      onChanged();
    } catch (e) {
      setMsg({ tone: "bad", text: (e as Error).message });
    } finally {
      setBusy(false);
    }
  };

  const refresh = async () => {
    setBusy(true);
    try {
      const r = await api.refreshModels();
      setModels(r);
      setMsg(r.discovery.ok ? { tone: "good", text: "Model list refreshed from your API key." } : { tone: "bad", text: r.discovery.error || "Discovery failed" });
    } finally {
      setBusy(false);
    }
  };

  if (!s) return <div className="p-8 text-muted">Loading settings…</div>;
  const eligible = models?.models.filter((m) => m.eligible) || [];

  return (
    <div className="mx-auto w-full max-w-3xl px-4 py-8 sm:px-6">
      <h1 className="font-display text-2xl font-semibold">Settings</h1>
      <p className="mt-1 text-sm text-muted">Everything is stored locally on this computer.</p>
      {msg && (
        <p role="status" className={cx("mt-4 flex items-center gap-2 rounded-xl p-3 text-sm", msg.tone === "good" ? "bg-good/10 text-good" : "bg-bad/10 text-bad")}>
          {msg.tone === "good" ? <CheckCircle2 size={16} /> : <AlertTriangle size={16} />} {msg.text}
        </p>
      )}

      <Section title="Gemini API key" desc="Stored only in the local .env file (never in the database or logs).">
        <div className="flex items-center gap-2 text-sm">
          <KeyRound size={16} className="text-muted" />
          {configured ? <>Current key <code className="rounded bg-raised px-1.5 py-0.5">{masked}</code></> : <span className="text-warn">No key configured yet</span>}
        </div>
        <div className="mt-3 flex flex-col gap-2 sm:flex-row">
          <input type="password" autoComplete="off" value={key} onChange={(e) => setKey(e.target.value)} placeholder="Paste a Gemini API key (from aistudio.google.com)" aria-label="Gemini API key" className={inputCls} />
          <Button variant="primary" disabled={busy || key.trim().length < 20} onClick={saveKey}>Save &amp; test key</Button>
        </div>
        {configured && (
          <button className="mt-2 text-[13px] text-bad hover:underline" onClick={async () => { await api.deleteKey(); setConfigured(false); setMasked(""); onChanged(); }}>
            Remove key
          </button>
        )}
      </Section>

      <Section title="Cost safety">
        <Toggle checked={s.zero_cost_mode} onChange={(v) => save({ zero_cost_mode: v })} label="Zero-Cost Mode"
                description="Only free-tier models are used and paid features stay off. For a hard guarantee, keep billing disabled on the Google project behind your key: local counters cannot see your bill." />
        {!s.zero_cost_mode && <p className="mt-1 flex gap-2 rounded-xl bg-warn/10 p-3 text-[13px] text-warn"><AlertTriangle size={15} className="mt-0.5 shrink-0" /> Paid models (e.g. Pro) may now be used if your project has billing enabled. Charges are not tracked locally.</p>}
        <Field label="Daily Gemini request budget" hint="Local safety cap across all research. Resets at midnight Pacific (when Google resets free quotas).">
          <input type="number" min={1} max={100000} value={s.daily_request_budget} onChange={(e) => setS({ ...s, daily_request_budget: Number(e.target.value) })} onBlur={() => save({ daily_request_budget: s.daily_request_budget })} className={cx(inputBase, "w-40")} />
        </Field>
      </Section>

      <Section title="Models" desc="Discovered from your key. The router picks the cheapest capable model per task and falls back automatically.">
        <div className="mb-2 flex items-center gap-2">
          <Button size="sm" onClick={refresh} disabled={busy || !configured}><RefreshCw size={14} /> Refresh model list</Button>
          <span className="text-[12px] text-faint">{eligible.length} eligible{models?.discovered_at ? "" : " · not discovered yet (using conservative defaults)"}</span>
        </div>
        <div className="overflow-x-auto rounded-xl border border-line">
          <table className="w-full text-left text-[13px]">
            <thead className="bg-raised text-[12px] text-muted"><tr><th className="px-3 py-2">Model</th><th className="px-2">Tier</th><th className="px-2">Health</th><th className="px-2 text-right">Today</th><th className="px-3 text-right">Use</th></tr></thead>
            <tbody>
              {models?.models.map((m) => (
                <tr key={m.id} className="border-t border-line">
                  <td className="px-3 py-2"><span className="font-mono text-[12.5px]">{m.id}</span> <Badge>{m.category}</Badge>{m.preview && <Badge tone="warn" className="ml-1">preview</Badge>}</td>
                  <td className="px-2">{m.free_tier && !m.billing_required ? <Badge tone="good">free tier</Badge> : <Badge tone="warn">paid</Badge>}</td>
                  <td className="px-2">{!m.available ? <Badge tone="bad">unavailable</Badge> : m.health.status === "cooldown" ? <Badge tone="warn">cooldown {m.health.cooldown_remaining_s}s</Badge> : <Badge tone="good">healthy</Badge>}</td>
                  <td className="px-2 text-right tabular-nums">{m.requests_today}</td>
                  <td className="px-3 text-right">
                    <input type="checkbox" aria-label={`Allow ${m.id}`} checked={!s.disabled_models.includes(m.id)} disabled={!m.eligible && !s.disabled_models.includes(m.id)}
                           onChange={(e) => save({ disabled_models: e.target.checked ? s.disabled_models.filter((x: string) => x !== m.id) : [...s.disabled_models, m.id] })}
                           className="accent-[rgb(var(--accent))]" />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {models?.discovery_error && <p className="mt-2 text-[13px] text-bad">{models.discovery_error}</p>}
        <Toggle checked={s.auto_model_selection} onChange={(v) => save({ auto_model_selection: v })} label="Automatic model selection" description="Recommended. Turn off to prefer one model (fallback still applies)." />
        {!s.auto_model_selection && (
          <Field label="Preferred model">
            <select value={s.preferred_model} onChange={(e) => save({ preferred_model: e.target.value })} className={inputCls}>
              <option value="">Choose…</option>
              {eligible.map((m) => <option key={m.id} value={m.id}>{m.id}</option>)}
            </select>
          </Field>
        )}
      </Section>

      <Section title="Research defaults">
        <div className="grid gap-3 sm:grid-cols-3">
          <Field label="Depth">
            <select value={s.default_depth} onChange={(e) => save({ default_depth: e.target.value })} className={inputCls}>
              <option value="quick">Quick</option><option value="deep">Deep</option><option value="comprehensive">Comprehensive</option>
            </select>
          </Field>
          <Field label="Answer length">
            <select value={s.answer_style} onChange={(e) => save({ answer_style: e.target.value })} className={inputCls}>
              <option value="concise">Concise</option><option value="balanced">Balanced</option><option value="detailed">Detailed</option>
            </select>
          </Field>
          <Field label="Answer language">
            <select value={s.default_language} onChange={(e) => save({ default_language: e.target.value })} className={inputCls}>
              {[["en", "English"], ["hi", "Hindi"], ["es", "Spanish"], ["fr", "French"], ["de", "German"], ["pt", "Portuguese"], ["gu", "Gujarati"], ["ja", "Japanese"]].map(([c, n]) => <option key={c} value={c}>{n}</option>)}
            </select>
          </Field>
        </div>
      </Section>

      <Section title="Search" desc="DISCUTOX tries providers in order and records which one answered.">
        <Toggle checked={s.search_providers.includes("searxng")} onChange={(v) => save({ search_providers: v ? ["searxng", ...s.search_providers.filter((p: string) => p !== "searxng")] : s.search_providers.filter((p: string) => p !== "searxng") })}
                label="SearXNG (self-hosted, preferred)" description={<>Status: {prov?.searxng?.reachable ? <span className="text-good">reachable</span> : <span className="text-warn">not reachable — start it with Docker (see README) or leave DDGS on</span>}</>} />
        {s.search_providers.includes("searxng") && (
          <Field label="SearXNG URL"><input value={s.searxng_url} onChange={(e) => setS({ ...s, searxng_url: e.target.value })} onBlur={() => save({ searxng_url: s.searxng_url })} className={inputCls} /></Field>
        )}
        <Toggle checked={s.search_providers.includes("ddgs")} onChange={(v) => save({ search_providers: v ? [...s.search_providers, "ddgs"] : s.search_providers.filter((p: string) => p !== "ddgs") })}
                label="DDGS metasearch (zero setup)" description="Queries public search result pages at a gentle pace. Used when SearXNG is unavailable." />
        <Toggle checked={s.gemini_grounding} onChange={(v) => save({ gemini_grounding: v })} label="Gemini Google Search grounding (last resort)"
                description="Off by default: grounding is not assumed to be free. Only used to discover URLs; each call counts against your request budget." />
        <p className="mb-1 mt-3 text-sm font-semibold">Public API connectors</p>
        {CONNECTORS.map((c) => (
          <Toggle key={c.key} checked={s.enable_connectors.includes(c.key)} label={c.label} description={c.note}
                  onChange={(v) => save({ enable_connectors: v ? [...s.enable_connectors, c.key] : s.enable_connectors.filter((x: string) => x !== c.key) })} />
        ))}
      </Section>

      <Section title="Data">
        <Field label="Keep research for" hint="Older unpinned conversations are deleted at startup. Pinned research is kept.">
          <select value={s.retention_days} onChange={(e) => save({ retention_days: Number(e.target.value) })} className={cx(inputBase, "w-48")}>
            <option value={0}>Forever</option><option value={30}>30 days</option><option value={90}>90 days</option><option value={365}>1 year</option>
          </select>
        </Field>
      </Section>

      <button className="mt-6 text-sm font-semibold text-accent hover:underline" onClick={async () => { setAdvanced((v) => !v); if (!prompts) setPrompts(await api.prompts()); }}>
        {advanced ? "Hide" : "Show"} advanced settings
      </button>
      {advanced && (
        <>
          <Section title="Retries & timeouts">
            <div className="grid gap-3 sm:grid-cols-2">
              <Field label="Request timeout (seconds)"><input type="number" min={10} max={300} value={s.request_timeout_seconds} onChange={(e) => setS({ ...s, request_timeout_seconds: Number(e.target.value) })} onBlur={() => save({ request_timeout_seconds: s.request_timeout_seconds })} className={inputCls} /></Field>
              <Field label="Max attempts per AI step"><input type="number" min={1} max={8} value={s.max_attempts_per_call} onChange={(e) => setS({ ...s, max_attempts_per_call: Number(e.target.value) })} onBlur={() => save({ max_attempts_per_call: s.max_attempts_per_call })} className={inputCls} /></Field>
            </div>
          </Section>
          <Section title="Task-specific model overrides" desc="Leave blank to let the router decide.">
            <div className="grid gap-2 sm:grid-cols-2">
              {Object.keys(models?.task_preferences || {}).map((task) => (
                <Field key={task} label={task} hint={`Default order: ${(models?.task_preferences[task] || []).join(" → ")}`}>
                  <select value={s.task_model_overrides[task] || ""} onChange={(e) => save({ task_model_overrides: { ...s.task_model_overrides, [task]: e.target.value || undefined } })} className={inputCls}>
                    <option value="">Automatic</option>
                    {eligible.map((m) => <option key={m.id} value={m.id}>{m.id}</option>)}
                  </select>
                </Field>
              ))}
            </div>
          </Section>
          <Section title="Prompt corpus" desc="Registered prompts with live usage statistics. Edit files in /prompts and bump the version in registry.yaml.">
            <Toggle checked={s.debug_prompts} onChange={(v) => save({ debug_prompts: v })} label="Log rendered prompts locally" description="Writes prompts to data/discutox.log for debugging. Off by default." />
            <div className="mt-2 overflow-x-auto rounded-xl border border-line">
              <table className="w-full text-left text-[12.5px]">
                <thead className="bg-raised text-muted"><tr><th className="px-3 py-2">Prompt</th><th className="px-2">Stage</th><th className="px-2 text-right">Calls</th><th className="px-2 text-right">Schema fails</th><th className="px-3 text-right">Avg tokens in/out</th></tr></thead>
                <tbody>
                  {prompts?.prompts.filter((p) => p.kind === "task").map((p) => {
                    const st = prompts.stats.find((x) => x.prompt_id === p.id && x.prompt_version === p.version);
                    return (
                      <tr key={p.id} className="border-t border-line">
                        <td className="px-3 py-1.5"><span className="font-mono">{p.id}</span> <span className="text-faint">v{p.version}</span><div className="text-[11.5px] text-faint">{p.purpose}</div></td>
                        <td className="px-2">{p.stage}</td>
                        <td className="px-2 text-right tabular-nums">{st?.calls ?? 0}</td>
                        <td className="px-2 text-right tabular-nums">{st?.validation_failures ?? 0}</td>
                        <td className="px-3 text-right tabular-nums">{st ? `${Math.round(st.avg_input)}/${Math.round(st.avg_output)}` : "—"}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </Section>
        </>
      )}
    </div>
  );
}

function Section({ title, desc, children }: { title: string; desc?: string; children: React.ReactNode }) {
  return (
    <section className="mt-6 rounded-2xl border border-line bg-surface p-5">
      <h2 className="font-display text-[16px] font-semibold">{title}</h2>
      {desc && <p className="mt-0.5 text-[13px] text-muted">{desc}</p>}
      <div className="mt-3">{children}</div>
    </section>
  );
}
