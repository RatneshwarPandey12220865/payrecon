import { Bell } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAsync } from "../hooks/useAsync";
import { cn, formatDateTime } from "../lib/utils";
import { api } from "../services/api";
import type { Notification, NotificationList } from "../types";

const POLL_MS = 30_000; // reconciliation runs finish in the background, so check back periodically

const DOT: Record<Notification["level"], string> = {
  info: "bg-brand-500",
  success: "bg-emerald-500",
  warning: "bg-amber-500",
  error: "bg-red-500",
};

export function NotificationBell() {
  const [open, setOpen] = useState(false);
  const navigate = useNavigate();
  const panel = useRef<HTMLDivElement>(null);
  const notes = useAsync(() => api.get<NotificationList>("/notifications").then((r) => r.data), []);
  const { reload } = notes;

  useEffect(() => {
    const id = window.setInterval(() => void reload(), POLL_MS);
    return () => window.clearInterval(id);
  }, [reload]);

  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => {
      if (panel.current && !panel.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [open]);

  function toggle() {
    if (!open) void reload();
    setOpen(!open);
  }

  async function openNote(n: Notification) {
    if (!n.is_read) await api.post(`/notifications/${n.id}/read`).catch(() => undefined);
    setOpen(false);
    void reload();
    if (n.link) navigate(n.link);
  }

  async function markAll() {
    await api.post("/notifications/read-all");
    void reload();
  }

  const unread = notes.data?.unread ?? 0;
  return (
    <div className="relative" ref={panel}>
      <button onClick={toggle} className="relative rounded-full p-2 hover:bg-slate-100" aria-label={`Notifications (${unread} unread)`}>
        <Bell className="h-5 w-5 text-slate-600" />
        {unread > 0 && (
          <span className="absolute right-1 top-1 h-4 min-w-4 rounded-full bg-red-500 px-1 text-[10px] font-semibold leading-4 text-white">
            {unread > 99 ? "99+" : unread}
          </span>
        )}
      </button>
      {open && (
        <div className="absolute right-0 z-20 mt-2 w-96 max-w-[calc(100vw-2rem)] rounded-xl border border-slate-200 bg-white shadow-lg">
          <div className="flex items-center justify-between border-b border-slate-100 px-4 py-2">
            <span className="text-sm font-semibold">Notifications</span>
            {unread > 0 && (
              <button onClick={markAll} className="text-xs text-brand-600 hover:underline">
                Mark all read
              </button>
            )}
          </div>
          <div className="max-h-96 overflow-y-auto">
            {notes.data?.items.length ? (
              notes.data.items.map((n) => (
                <button
                  key={n.id}
                  onClick={() => void openNote(n)}
                  className={cn("flex w-full gap-3 border-b border-slate-50 px-4 py-3 text-left text-sm hover:bg-slate-50", !n.is_read && "bg-brand-50/60")}
                >
                  <span className={cn("mt-1.5 h-2 w-2 shrink-0 rounded-full", DOT[n.level])} />
                  <span className="min-w-0">
                    <span className="block font-medium">{n.title}</span>
                    <span className="block text-slate-600">{n.message}</span>
                    <span className="mt-1 block text-xs text-slate-400">{formatDateTime(n.created_at)}</span>
                  </span>
                </button>
              ))
            ) : (
              <p className="p-6 text-center text-sm text-slate-400">No notifications</p>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
