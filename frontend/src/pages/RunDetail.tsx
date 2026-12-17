import { ArrowLeft, Check, Download, X } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { DiscrepancyTable } from "../components/DiscrepancyTable";
import { ErrorBox, PageHeader, Spinner } from "../components/Feedback";
import { StatCard } from "../components/StatCard";
import { Badge, toneFor } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Card, CardContent } from "../components/ui/card";
import { EmptyRow, Table, TBody, TD, TH, THead, TR } from "../components/ui/table";
import { useAuth } from "../context/AuthContext";
import { useAsync } from "../hooks/useAsync";
import { cn, formatDate, formatMoney, titleCase } from "../lib/utils";
import { api, downloadFile, errorMessage } from "../services/api";
import type { Discrepancy, Match, Page, ReconciliationRun, Transaction } from "../types";

type Tab = "matched" | "unmatched" | "discrepancies";

export function RunDetail() {
  const { id } = useParams();
  const runId = Number(id);
  const { user } = useAuth();
  const [tab, setTab] = useState<Tab>("discrepancies");
  const [side, setSide] = useState<"bank" | "internal">("bank");
  const [error, setError] = useState<string | null>(null);

  const run = useAsync(() => api.get<ReconciliationRun>(`/reconciliation/${runId}`).then((r) => r.data), [runId]);
  const matches = useAsync(
    () => api.get<Page<Match>>("/transactions/matched", { params: { run_id: runId, limit: 500 } }).then((r) => r.data),
    [runId],
  );
  const unmatched = useAsync(
    () =>
      api
        .get<Page<{ side: string; transaction: Transaction }>>("/transactions/unmatched", { params: { run_id: runId, side, limit: 500 } })
        .then((r) => r.data),
    [runId, side],
  );
  const discrepancies = useAsync(
    () => api.get<Page<Discrepancy>>("/discrepancies", { params: { run_id: runId, limit: 500 } }).then((r) => r.data),
    [runId],
  );

  if (run.loading) return <Spinner />;
  if (!run.data) return <ErrorBox message={run.error} />;
  const r = run.data;

  async function review(matchId: number, status: "confirmed" | "rejected") {
    try {
      await api.patch(`/transactions/matches/${matchId}`, { status });
      void matches.reload();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function exportReport(format: "csv" | "xlsx") {
    try {
      await downloadFile("/reports/export", { run_id: runId, format }, `run_${runId}.${format}`);
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  return (
    <>
      <Link to="/reconciliation" className="mb-3 inline-flex items-center gap-1 text-sm text-slate-500 hover:text-slate-900">
        <ArrowLeft className="h-4 w-4" /> All runs
      </Link>
      <PageHeader
        title={`Reconciliation run #${r.id}`}
        description={`Tolerance ±${String(r.params.date_tolerance_days ?? 3)} days · similarity ≥ ${String(r.params.fuzzy_threshold ?? 85)}`}
        actions={
          r.status === "completed" && (
            <div className="flex gap-2">
              <Button variant="outline" onClick={() => exportReport("csv")}>
                <Download className="h-4 w-4" /> CSV
              </Button>
              <Button onClick={() => exportReport("xlsx")}>
                <Download className="h-4 w-4" /> Excel report
              </Button>
            </div>
          )
        }
      />
      <ErrorBox message={error ?? r.error} />

      <div className="mb-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard label="Status" value={titleCase(r.status)} />
        <StatCard label="Matched" value={`${r.matched_count} / ${Math.max(r.total_bank, r.total_internal)}`} tone="good" />
        <StatCard label="Unmatched (bank / internal)" value={`${r.unmatched_bank} / ${r.unmatched_internal}`} tone="warn" />
        <StatCard label="Completion" value={`${r.completion_pct.toFixed(1)}%`} />
      </div>

      <div className="mb-4 flex gap-1 border-b border-slate-200">
        {(["discrepancies", "matched", "unmatched"] as Tab[]).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={cn(
              "-mb-px border-b-2 px-4 py-2 text-sm font-medium",
              tab === t ? "border-brand-600 text-brand-700" : "border-transparent text-slate-500 hover:text-slate-800",
            )}
          >
            {titleCase(t)}
            <span className="ml-2 rounded-full bg-slate-100 px-2 text-xs">
              {t === "matched" ? matches.data?.total ?? "…" : t === "unmatched" ? r.unmatched_bank + r.unmatched_internal : discrepancies.data?.total ?? "…"}
            </span>
          </button>
        ))}
      </div>

      <Card>
        <CardContent className="pt-5">
          {tab === "discrepancies" && <DiscrepancyTable items={discrepancies.data?.items ?? []} onChanged={() => void discrepancies.reload()} />}

          {tab === "matched" && (
            <Table>
              <THead>
                <TR>
                  <TH>Type</TH>
                  <TH>Confidence</TH>
                  <TH>Bank</TH>
                  <TH>Internal</TH>
                  <TH className="text-right">Δ Amount</TH>
                  <TH>Status</TH>
                  <TH />
                </TR>
              </THead>
              <TBody>
                {matches.data?.items.length ? (
                  matches.data.items.map((m) => (
                    <TR key={m.id}>
                      <TD>{titleCase(m.match_type)}</TD>
                      <TD>
                        <div className="flex items-center gap-2">
                          <div className="h-1.5 w-16 rounded bg-slate-100">
                            <div
                              className={cn("h-1.5 rounded", m.confidence >= 0.9 ? "bg-emerald-500" : m.confidence >= 0.7 ? "bg-amber-500" : "bg-red-500")}
                              style={{ width: `${m.confidence * 100}%` }}
                            />
                          </div>
                          {(m.confidence * 100).toFixed(0)}%
                        </div>
                      </TD>
                      <TD>
                        <TxnCell t={m.bank_transaction} />
                      </TD>
                      <TD>
                        <TxnCell t={m.internal_transaction} />
                      </TD>
                      <TD className="text-right">{Number(m.amount_difference) === 0 ? "—" : formatMoney(m.amount_difference)}</TD>
                      <TD>
                        <Badge tone={toneFor(m.status)}>{m.status}</Badge>
                      </TD>
                      <TD>
                        {user?.role !== "analyst" && m.status === "auto" && (
                          <div className="flex gap-1">
                            <Button size="icon" variant="ghost" title="Confirm match" onClick={() => review(m.id, "confirmed")}>
                              <Check className="h-4 w-4 text-emerald-600" />
                            </Button>
                            <Button size="icon" variant="ghost" title="Reject match" onClick={() => review(m.id, "rejected")}>
                              <X className="h-4 w-4 text-red-600" />
                            </Button>
                          </div>
                        )}
                      </TD>
                    </TR>
                  ))
                ) : (
                  <EmptyRow colSpan={7}>No matches.</EmptyRow>
                )}
              </TBody>
            </Table>
          )}

          {tab === "unmatched" && (
            <>
              <div className="mb-3 flex gap-2">
                <Button size="sm" variant={side === "bank" ? "default" : "outline"} onClick={() => setSide("bank")}>
                  Bank only ({r.unmatched_bank})
                </Button>
                <Button size="sm" variant={side === "internal" ? "default" : "outline"} onClick={() => setSide("internal")}>
                  Internal only ({r.unmatched_internal})
                </Button>
              </div>
              <Table>
                <THead>
                  <TR>
                    <TH>Date</TH>
                    <TH>Reference</TH>
                    <TH>Description</TH>
                    <TH className="text-right">Amount</TH>
                  </TR>
                </THead>
                <TBody>
                  {unmatched.data?.items.length ? (
                    unmatched.data.items.map(({ transaction: t }) => (
                      <TR key={t.id}>
                        <TD>{formatDate(t.txn_date)}</TD>
                        <TD className="font-mono text-xs">{t.reference ?? "—"}</TD>
                        <TD>{t.description ?? t.counterparty ?? "—"}</TD>
                        <TD className="text-right">{formatMoney(t.amount)}</TD>
                      </TR>
                    ))
                  ) : (
                    <EmptyRow colSpan={4}>Everything on this side was matched.</EmptyRow>
                  )}
                </TBody>
              </Table>
            </>
          )}
        </CardContent>
      </Card>
    </>
  );
}

function TxnCell({ t }: { t: Transaction }) {
  return (
    <div className="text-xs">
      <p className="font-medium text-slate-800">{formatMoney(t.amount)}</p>
      <p className="text-slate-500">
        {formatDate(t.txn_date)} · <span className="font-mono">{t.reference ?? "no ref"}</span>
      </p>
      <p className="max-w-56 truncate text-slate-400">{t.description}</p>
    </div>
  );
}
