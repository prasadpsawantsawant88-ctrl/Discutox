"use client";
import { useEffect, useRef, useState } from "react";
import { BarChart3, Check, GitCompare, Moon, MoreHorizontal, PanelLeftClose, Pencil, Pin, PinOff, Plus, Search, Settings, Sun, Trash2 } from "lucide-react";
import type { Conversation } from "@/lib/types";
import { Button, cx, IconButton, inputCls, Logo, Modal } from "./ui";

export function Sidebar({ conversations, activeId, onSelect, onNew, onRename, onPin, onDelete, onSearch, view, setView,
  onCompare, theme, toggleTheme, onClose }: {
  conversations: Conversation[]; activeId: string | null; onSelect: (id: string) => void; onNew: () => void;
  onRename: (id: string, title: string) => void; onPin: (id: string, pinned: boolean) => void; onDelete: (id: string) => void;
  onSearch: (q: string) => void; view: string; setView: (v: "settings" | "usage") => void; onCompare: () => void;
  theme: "dark" | "light"; toggleTheme: () => void; onClose: () => void;
}) {
  const [q, setQ] = useState("");
  const [confirm, setConfirm] = useState<Conversation | null>(null);
  useEffect(() => {
    const t = setTimeout(() => onSearch(q), 220);
    return () => clearTimeout(t);
  }, [q, onSearch]);
  const pinned = conversations.filter((c) => c.pinned);
  const recent = conversations.filter((c) => !c.pinned);

  return (
    <aside className="flex h-full w-[272px] flex-col border-r border-line bg-surface">
      <div className="flex h-14 items-center justify-between px-4">
        <button onClick={onNew} aria-label="DISCUTOX home"><Logo className="h-[22px]" /></button>
        <IconButton label="Collapse sidebar" onClick={onClose}><PanelLeftClose size={18} /></IconButton>
      </div>
      <div className="px-3">
        <Button variant="primary" className="w-full" onClick={onNew}><Plus size={16} /> New research</Button>
        <div className="relative mt-3">
          <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-faint" />
          <input aria-label="Search conversations" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search research" className={cx(inputCls, "h-9 pl-9")} />
        </div>
      </div>
      <nav aria-label="Conversations" className="scroll-thin mt-3 flex-1 overflow-y-auto px-2 pb-3">
        {pinned.length > 0 && <Group label="Saved" items={pinned} {...{ activeId, onSelect, onRename, onPin }} onDelete={(c) => setConfirm(c)} />}
        <Group label={q ? "Results" : "Recent"} items={recent} {...{ activeId, onSelect, onRename, onPin }} onDelete={(c) => setConfirm(c)} />
        {!conversations.length && <p className="px-3 py-6 text-center text-[13px] text-faint">{q ? "Nothing matches." : "Your research will appear here."}</p>}
      </nav>
      <div className="space-y-0.5 border-t border-line p-2">
        <NavBtn icon={<GitCompare size={16} />} label="Compare topics" onClick={onCompare} />
        <NavBtn icon={<BarChart3 size={16} />} label="Usage" active={view === "usage"} onClick={() => setView("usage")} />
        <NavBtn icon={<Settings size={16} />} label="Settings" active={view === "settings"} onClick={() => setView("settings")} />
        <NavBtn icon={theme === "dark" ? <Sun size={16} /> : <Moon size={16} />} label={theme === "dark" ? "Light theme" : "Dark theme"} onClick={toggleTheme} />
      </div>
      <Modal open={!!confirm} onClose={() => setConfirm(null)} title="Delete research?">
        <p className="text-sm text-muted">“{confirm?.title}” and its sources will be removed from this computer. This can’t be undone.</p>
        <div className="mt-4 flex justify-end gap-2">
          <Button variant="ghost" onClick={() => setConfirm(null)}>Keep it</Button>
          <Button variant="danger" onClick={() => { if (confirm) onDelete(confirm.id); setConfirm(null); }}>Delete research</Button>
        </div>
      </Modal>
    </aside>
  );
}

function NavBtn({ icon, label, onClick, active }: { icon: React.ReactNode; label: string; onClick: () => void; active?: boolean }) {
  return (
    <button onClick={onClick} className={cx("flex h-9 w-full items-center gap-2.5 rounded-lg px-3 text-[13.5px] font-semibold transition-colors",
      active ? "bg-raised text-ink" : "text-muted hover:bg-raised hover:text-ink")}>
      {icon}{label}
    </button>
  );
}

function Group({ label, items, activeId, onSelect, onRename, onPin, onDelete }: {
  label: string; items: Conversation[]; activeId: string | null; onSelect: (id: string) => void;
  onRename: (id: string, t: string) => void; onPin: (id: string, p: boolean) => void; onDelete: (c: Conversation) => void;
}) {
  if (!items.length) return null;
  return (
    <div className="mb-2">
      <p className="px-3 pb-1 pt-2 text-[11px] font-bold uppercase tracking-wider text-faint">{label}</p>
      <ul>{items.map((c) => <Item key={c.id} c={c} active={c.id === activeId} {...{ onSelect, onRename, onPin, onDelete }} />)}</ul>
    </div>
  );
}

function Item({ c, active, onSelect, onRename, onPin, onDelete }: {
  c: Conversation; active: boolean; onSelect: (id: string) => void; onRename: (id: string, t: string) => void;
  onPin: (id: string, p: boolean) => void; onDelete: (c: Conversation) => void;
}) {
  const [menu, setMenu] = useState(false);
  const [editing, setEditing] = useState(false);
  const [title, setTitle] = useState(c.title);
  const ref = useRef<HTMLLIElement>(null);
  useEffect(() => {
    if (!menu) return;
    const close = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setMenu(false); };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [menu]);
  const commit = () => {
    setEditing(false);
    const t = title.trim();
    if (t && t !== c.title) onRename(c.id, t);
    else setTitle(c.title);
  };
  return (
    <li ref={ref} className="group relative">
      {editing ? (
        <div className="flex items-center gap-1 px-1">
          <input autoFocus aria-label="Conversation title" value={title} maxLength={120} onChange={(e) => setTitle(e.target.value)}
                 onKeyDown={(e) => { if (e.key === "Enter") commit(); if (e.key === "Escape") { setTitle(c.title); setEditing(false); } }}
                 onBlur={commit} className={cx(inputCls, "h-8 text-[13px]")} />
          <IconButton label="Save title" onMouseDown={(e) => e.preventDefault()} onClick={commit}><Check size={15} /></IconButton>
        </div>
      ) : (
        <button onClick={() => onSelect(c.id)} aria-current={active ? "page" : undefined}
                className={cx("flex h-9 w-full items-center rounded-lg pl-3 pr-9 text-left text-[13.5px] transition-colors",
                  active ? "bg-raised font-semibold text-ink" : "text-muted hover:bg-raised hover:text-ink")}>
          <span className="truncate">{c.title}</span>
        </button>
      )}
      {!editing && (
        <IconButton label="Conversation options" onClick={() => setMenu((v) => !v)} aria-expanded={menu}
                    className={cx("absolute right-0.5 top-0 h-9 w-8", menu ? "opacity-100" : "opacity-0 focus:opacity-100 group-hover:opacity-100")}>
          <MoreHorizontal size={16} />
        </IconButton>
      )}
      {menu && (
        <div role="menu" className="absolute right-1 top-9 z-30 w-40 animate-fadeUp rounded-xl border border-line bg-surface p-1 shadow-xl">
          <MenuItem icon={<Pencil size={14} />} label="Rename" onClick={() => { setMenu(false); setEditing(true); }} />
          <MenuItem icon={c.pinned ? <PinOff size={14} /> : <Pin size={14} />} label={c.pinned ? "Unpin" : "Pin to saved"} onClick={() => { setMenu(false); onPin(c.id, !c.pinned); }} />
          <MenuItem icon={<Trash2 size={14} />} label="Delete" danger onClick={() => { setMenu(false); onDelete(c); }} />
        </div>
      )}
    </li>
  );
}

function MenuItem({ icon, label, onClick, danger }: { icon: React.ReactNode; label: string; onClick: () => void; danger?: boolean }) {
  return (
    <button role="menuitem" onClick={onClick} className={cx("flex h-8 w-full items-center gap-2 rounded-lg px-2.5 text-[13px] font-semibold hover:bg-raised", danger ? "text-bad" : "text-ink")}>
      {icon}{label}
    </button>
  );
}
