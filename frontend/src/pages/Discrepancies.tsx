import { useState } from "react";
import { DiscrepancyTable } from "../components/DiscrepancyTable";
import { ErrorBox, PageHeader, Spinner } from "../components/Feedback";
import { Card, CardContent } from "../components/ui/card";
import { Label, Select } from "../components/ui/input";
import { useAsync } from "../hooks/useAsync";
import { api } from "../services/api";
import type { Discrepancy, Page } from "../types";

const TYPES = ["missing_in_bank", "missing_in_internal", "duplicate", "amount_mismatch", "date_mismatch", "anomaly"];

export function Discrepancies() {
  const [filters, setFilters] = useState({ type: "", status: "open", severity: "" });
  const list = useAsync(() => {
    const params = Object.fromEntries(Object.entries({ ...filters, limit: 200 }).filter(([, v]) => v !== ""));
    return api.get<Page<Discrepancy>>("/discrepancies", { params }).then((r) => r.data);
  }, [filters.type, filters.status, filters.severity]);

  return (
    <>
      <PageHeader title="Discrepancies" description="Investigate missing, duplicate and mismatched transactions across all runs." />
      <Card>
        <CardContent className="pt-5">
          <div className="mb-4 grid gap-3 sm:grid-cols-3">
            <div>
              <Label>Type</Label>
              <Select value={filters.type} onChange={(e) => setFilters({ ...filters, type: e.target.value })}>
                <option value="">All types</option>
                {TYPES.map((t) => (
                  <option key={t} value={t}>
                    {t.replace(/_/g, " ")}
                  </option>
                ))}
              </Select>
            </div>
            <div>
              <Label>Status</Label>
              <Select value={filters.status} onChange={(e) => setFilters({ ...filters, status: e.target.value })}>
                <option value="">Any status</option>
                <option value="open">Open</option>
                <option value="investigating">Investigating</option>
                <option value="resolved">Resolved</option>
                <option value="ignored">Ignored</option>
              </Select>
            </div>
            <div>
              <Label>Severity</Label>
              <Select value={filters.severity} onChange={(e) => setFilters({ ...filters, severity: e.target.value })}>
                <option value="">Any severity</option>
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </Select>
            </div>
          </div>
          <ErrorBox message={list.error} />
          {list.loading && !list.data ? (
            <Spinner />
          ) : (
            <>
              <p className="mb-2 text-xs text-slate-500">{list.data?.total ?? 0} discrepancies</p>
              <DiscrepancyTable items={list.data?.items ?? []} onChanged={() => void list.reload()} />
            </>
          )}
        </CardContent>
      </Card>
    </>
  );
}
