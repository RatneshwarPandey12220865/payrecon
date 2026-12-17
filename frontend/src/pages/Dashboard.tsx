import { AlertTriangle, CheckCircle2, Landmark, Percent, Receipt, XCircle } from "lucide-react";
import { Link } from "react-router-dom";
import { Area, AreaChart, Bar, BarChart, CartesianGrid, Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ErrorBox, PageHeader, Spinner } from "../components/Feedback";
import { StatCard } from "../components/StatCard";
import { Button } from "../components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "../components/ui/card";
import { useAsync } from "../hooks/useAsync";
import { formatMoney, titleCase } from "../lib/utils";
import { api } from "../services/api";
import type { Overview, TrendPoint } from "../types";

const COLORS = ["#2f6fed", "#10b981", "#f59e0b", "#ef4444", "#8b5cf6", "#06b6d4"];

export function Dashboard() {
  const overview = useAsync(() => api.get<Overview>("/analytics/overview").then((r) => r.data));
  const trends = useAsync(() => api.get<TrendPoint[]>("/analytics/trends", { params: { granularity: "day" } }).then((r) => r.data));

  if (overview.loading) return <Spinner />;
  if (overview.error || !overview.data) return <ErrorBox message={overview.error} />;
  const o = overview.data;

  const discrepancyData = Object.entries(o.discrepancies_by_type).map(([name, value]) => ({ name: titleCase(name), value }));
  const matchData = Object.entries(o.match_types).map(([name, value]) => ({ name: titleCase(name), value }));
  const trendData = (trends.data ?? []).map((p) => ({
    period: p.period.slice(5),
    Bank: Number(p.bank_amount),
    Internal: Number(p.internal_amount),
  }));

  return (
    <>
      <PageHeader
        title="Reconciliation overview"
        description={o.latest_run_id ? `Figures from reconciliation run #${o.latest_run_id}` : "No reconciliation has been run yet"}
        actions={
          <Link to="/reconciliation">
            <Button>Run reconciliation</Button>
          </Link>
        }
      />

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        <StatCard label="Bank transactions" value={o.total_bank_transactions.toLocaleString()} icon={Landmark} />
        <StatCard label="Internal transactions" value={o.total_internal_transactions.toLocaleString()} icon={Receipt} />
        <StatCard label="Completion" value={`${o.completion_pct.toFixed(1)}%`} icon={Percent} tone={o.completion_pct > 95 ? "good" : "warn"} />
        <StatCard label="Matched" value={o.matched.toLocaleString()} icon={CheckCircle2} tone="good" />
        <StatCard label="Unmatched" value={o.unmatched.toLocaleString()} icon={XCircle} tone={o.unmatched ? "warn" : "good"} />
        <StatCard
          label="Open discrepancies"
          value={o.discrepancies_open.toLocaleString()}
          hint={`${formatMoney(o.unreconciled_amount)} unreconciled`}
          icon={AlertTriangle}
          tone={o.discrepancies_open ? "bad" : "good"}
        />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Discrepancies by type</CardTitle>
            <CardDescription>Latest completed run</CardDescription>
          </CardHeader>
          <CardContent className="h-72">
            {discrepancyData.length ? (
              <ResponsiveContainer>
                <PieChart>
                  <Pie data={discrepancyData} dataKey="value" nameKey="name" innerRadius={55} outerRadius={95} paddingAngle={2}>
                    {discrepancyData.map((_, i) => (
                      <Cell key={i} fill={COLORS[i % COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip />
                  <Legend />
                </PieChart>
              </ResponsiveContainer>
            ) : (
              <p className="pt-20 text-center text-sm text-slate-400">No discrepancies 🎉</p>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>How transactions were matched</CardTitle>
            <CardDescription>Matching strategy that paired each transaction</CardDescription>
          </CardHeader>
          <CardContent className="h-72">
            <ResponsiveContainer>
              <BarChart data={matchData}>
                <CartesianGrid strokeDasharray="3 3" vertical={false} />
                <XAxis dataKey="name" fontSize={12} />
                <YAxis fontSize={12} allowDecimals={false} />
                <Tooltip />
                <Bar dataKey="value" name="Matches" fill="#2f6fed" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>

      <Card className="mt-6">
        <CardHeader>
          <CardTitle>Daily volume</CardTitle>
          <CardDescription>Absolute transaction value per day, bank vs internal records</CardDescription>
        </CardHeader>
        <CardContent className="h-80">
          <ResponsiveContainer>
            <AreaChart data={trendData}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="period" fontSize={12} />
              <YAxis fontSize={12} tickFormatter={(v: number) => `${(v / 100000).toFixed(1)}L`} />
              <Tooltip formatter={(v: number) => formatMoney(v)} />
              <Legend />
              <Area type="monotone" dataKey="Bank" stroke="#2f6fed" fill="#2f6fed22" />
              <Area type="monotone" dataKey="Internal" stroke="#10b981" fill="#10b98122" />
            </AreaChart>
          </ResponsiveContainer>
        </CardContent>
      </Card>
    </>
  );
}
