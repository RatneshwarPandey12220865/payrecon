import { Play } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { ErrorBox, PageHeader, Spinner } from "../components/Feedback";
import { Badge, toneFor } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "../components/ui/card";
import { Input, Label, Select } from "../components/ui/input";
import { EmptyRow, Table, TBody, TD, TH, THead, TR } from "../components/ui/table";
import { useAuth } from "../context/AuthContext";
import { useAsync } from "../hooks/useAsync";
import { formatDateTime } from "../lib/utils";
import { api, errorMessage } from "../services/api";
import type { BankAccount, Page, ReconciliationRun } from "../types";

export function Reconciliation() {
  const { user } = useAuth();
  const canRun = user?.role !== "analyst";
  const runs = useAsync(() => api.get<Page<ReconciliationRun>>("/reconciliation", { params: { limit: 50 } }).then((r) => r.data));
  const accounts = useAsync(() => api.get<BankAccount[]>("/bank-accounts").then((r) => r.data));

  const [form, setForm] = useState({
    bank_account_id: "",
    date_from: "",
    date_to: "",
    date_tolerance_days: 3,
    amount_tolerance: "0",
    fuzzy_threshold: 85,
    detect_anomalies: true,
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Poll while any run is still in progress.
  const inProgress = runs.data?.items.some((r) => r.status === "queued" || r.status === "running");
  const reloadRuns = runs.reload;
  useEffect(() => {
    if (!inProgress) return;
    const t = setInterval(() => void reloadRuns(), 2000);
    return () => clearInterval(t);
  }, [inProgress, reloadRuns]);

  async function start(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.post("/reconciliation/run", {
        ...form,
        bank_account_id: form.bank_account_id ? Number(form.bank_account_id) : null,
        date_from: form.date_from || null,
        date_to: form.date_to || null,
      });
      void runs.reload();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader title="Reconciliation runs" description="Match bank transactions against internal records and surface discrepancies." />

      {canRun && (
        <Card className="mb-6">
          <CardHeader>
            <CardTitle>Start a new run</CardTitle>
            <CardDescription>
              Matching passes: exact reference → reference only → amount + date + description → unique amount + date → fuzzy (when an amount tolerance is set).
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={start} className="grid gap-4 md:grid-cols-4">
              <div>
                <Label>Bank account</Label>
                <Select value={form.bank_account_id} onChange={(e) => setForm({ ...form, bank_account_id: e.target.value })}>
                  <option value="">All accounts</option>
                  {accounts.data?.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.name} ••{a.account_last4}
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <Label>From</Label>
                <Input type="date" value={form.date_from} onChange={(e) => setForm({ ...form, date_from: e.target.value })} />
              </div>
              <div>
                <Label>To</Label>
                <Input type="date" value={form.date_to} onChange={(e) => setForm({ ...form, date_to: e.target.value })} />
              </div>
              <div>
                <Label>Date tolerance (days)</Label>
                <Input
                  type="number"
                  min={0}
                  max={30}
                  value={form.date_tolerance_days}
                  onChange={(e) => setForm({ ...form, date_tolerance_days: Number(e.target.value) })}
                />
              </div>
              <div>
                <Label>Amount tolerance (₹)</Label>
                <Input type="number" min={0} step="0.01" value={form.amount_tolerance} onChange={(e) => setForm({ ...form, amount_tolerance: e.target.value })} />
              </div>
              <div>
                <Label>Description similarity ≥</Label>
                <Input
                  type="number"
                  min={50}
                  max={100}
                  value={form.fuzzy_threshold}
                  onChange={(e) => setForm({ ...form, fuzzy_threshold: Number(e.target.value) })}
                />
              </div>
              <label className="flex items-center gap-2 self-end pb-2 text-sm">
                <input
                  type="checkbox"
                  checked={form.detect_anomalies}
                  onChange={(e) => setForm({ ...form, detect_anomalies: e.target.checked })}
                />
                Flag anomalies (Isolation Forest)
              </label>
              <Button type="submit" disabled={busy} className="self-end">
                <Play className="h-4 w-4" /> {busy ? "Starting…" : "Run reconciliation"}
              </Button>
            </form>
            <div className="mt-3">
              <ErrorBox message={error} />
            </div>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardContent className="pt-5">
          {runs.loading && !runs.data ? (
            <Spinner />
          ) : (
            <Table>
              <THead>
                <TR>
                  <TH>Run</TH>
                  <TH>Status</TH>
                  <TH>Period</TH>
                  <TH className="text-right">Bank</TH>
                  <TH className="text-right">Internal</TH>
                  <TH className="text-right">Matched</TH>
                  <TH className="text-right">Discrepancies</TH>
                  <TH className="text-right">Completion</TH>
                  <TH>Started</TH>
                </TR>
              </THead>
              <TBody>
                {runs.data?.items.length ? (
                  runs.data.items.map((r) => (
                    <TR key={r.id}>
                      <TD>
                        <Link className="font-medium text-brand-600 hover:underline" to={`/reconciliation/${r.id}`}>
                          #{r.id}
                        </Link>
                      </TD>
                      <TD>
                        <Badge tone={toneFor(r.status)}>{r.status}</Badge>
                      </TD>
                      <TD>{r.date_from || r.date_to ? `${r.date_from ?? "…"} → ${r.date_to ?? "…"}` : "All dates"}</TD>
                      <TD className="text-right">{r.total_bank}</TD>
                      <TD className="text-right">{r.total_internal}</TD>
                      <TD className="text-right">{r.matched_count}</TD>
                      <TD className="text-right">{r.discrepancy_count}</TD>
                      <TD className="text-right">{r.status === "completed" ? `${r.completion_pct.toFixed(1)}%` : "—"}</TD>
                      <TD>{formatDateTime(r.created_at)}</TD>
                    </TR>
                  ))
                ) : (
                  <EmptyRow colSpan={9}>No runs yet. Upload a bank statement and an internal ledger, then start a run.</EmptyRow>
                )}
              </TBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </>
  );
}
