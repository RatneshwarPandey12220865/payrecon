import { AlertTriangle, FileUp, GitCompareArrows, LayoutDashboard, LogOut, Settings, Wallet } from "lucide-react";
import { NavLink, Navigate, Outlet } from "react-router-dom";
import { Spinner } from "../components/Feedback";
import { NotificationBell } from "../components/NotificationBell";
import { useAuth } from "../context/AuthContext";
import { cn, titleCase } from "../lib/utils";

const nav = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/uploads", label: "Uploads", icon: FileUp },
  { to: "/reconciliation", label: "Reconciliation", icon: GitCompareArrows },
  { to: "/discrepancies", label: "Discrepancies", icon: AlertTriangle },
  { to: "/admin", label: "Admin", icon: Settings, adminOnly: true },
];

export function AppLayout() {
  const { user, loading, logout } = useAuth();
  if (loading) return <Spinner />;
  if (!user) return <Navigate to="/login" replace />;

  return (
    <div className="flex min-h-screen">
      <aside className="hidden w-60 shrink-0 flex-col border-r border-slate-200 bg-white md:flex">
        <div className="flex items-center gap-2 px-5 py-5">
          <div className="rounded-lg bg-brand-600 p-1.5 text-white">
            <Wallet className="h-5 w-5" />
          </div>
          <span className="text-lg font-semibold">PayRecon</span>
        </div>
        <nav className="flex flex-1 flex-col gap-1 px-3">
          {nav
            .filter((item) => !item.adminOnly || user.role === "admin")
            .map(({ to, label, icon: Icon, end }) => (
              <NavLink
                key={to}
                to={to}
                end={end}
                className={({ isActive }) =>
                  cn(
                    "flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium text-slate-600 hover:bg-slate-100",
                    isActive && "bg-brand-50 text-brand-700",
                  )
                }
              >
                <Icon className="h-4 w-4" /> {label}
              </NavLink>
            ))}
        </nav>
        <div className="border-t border-slate-200 p-4">
          <p className="truncate text-sm font-medium">{user.full_name}</p>
          <p className="truncate text-xs text-slate-500">{titleCase(user.role)}</p>
          <button onClick={logout} className="mt-3 flex items-center gap-2 text-sm text-slate-500 hover:text-slate-900">
            <LogOut className="h-4 w-4" /> Sign out
          </button>
        </div>
      </aside>
      <div className="flex-1 overflow-x-hidden">
        <header className="flex items-center justify-end border-b border-slate-200 bg-white px-6 py-2">
          <NotificationBell />
        </header>
        <main className="p-6 lg:p-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
