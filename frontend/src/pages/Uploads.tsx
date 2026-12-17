import { Upload } from "lucide-react";
import { useState, type FormEvent } from "react";
import { ErrorBox, PageHeader, Spinner } from "../components/Feedback";
import { Badge, toneFor } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "../components/ui/card";
import { Input, Label, Select } from "../components/ui/input";
import { EmptyRow, Table, TBody, TD, TH, THead, TR } from "../components/ui/table";
import { useAuth } from "../context/AuthContext";
import { useAsync } from "../hooks/useAsync";
import { formatDateTime, titleCase } from "../lib/utils";
import { api, errorMessage } from "../services/api";
import type { BankAccount, Page, StatementSource, StatementUpload } from "../types";

export function Uploads() {
  const { user } = useAuth();
  const canUpload = user?.role !== "analyst";
  const uploads = useAsync(() => api.get<Page<StatementUpload>>("/statements", { params: { limit: 100 } }).then((r) => r.data));
  const accounts = useAsync(() => api.get<BankAccount[]>("/bank-accounts").then((r) => r.data));

  const [file, setFile] = useState<File | null>(null);
  const [source, setSource] = useState<StatementSource>("bank");
  const [accountId, setAccountId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<StatementUpload | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!file) return;
    const body = new FormData();
    body.append("file", file);
    body.append("source", source);
    if (accountId) body.append("bank_account_id", accountId);
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const { data } = await api.post<StatementUpload>("/statements/upload", body);
      setResult(data);
      setFile(null);
      (e.target as HTMLFormElement).reset();
      void uploads.reload();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader title="Statement uploads" description="Import bank statements, internal ledgers and payment gateway reports (CSV / Excel)." />

      {canUpload && (
        <Card className="mb-6">
          <CardHeader>
            <CardTitle>Upload a file</CardTitle>
            <CardDescription>
              Columns are detected automatically: date, amount (or debit/credit), reference/UTR, description/narration, counterparty.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={submit} className="grid gap-4 md:grid-cols-4 md:items-end">
              <div>
                <Label>Source</Label>
                <Select value={source} onChange={(e) => setSource(e.target.value as StatementSource)}>
                  <option value="bank">Bank statement</option>
                  <option value="internal">Internal ledger</option>
                  <option value="gateway">Payment gateway report</option>
                </Select>
              </div>
              <div>
                <Label>Bank account (optional)</Label>
                <Select value={accountId} onChange={(e) => setAccountId(e.target.value)} disabled={source !== "bank"}>
                  <option value="">—</option>
                  {accounts.data?.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.name} ••{a.account_last4}
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <Label>File</Label>
                <Input type="file" accept=".csv,.xlsx,.xls" onChange={(e) => setFile(e.target.files?.[0] ?? null)} required />
              </div>
              <Button type="submit" disabled={busy || !file}>
                <Upload className="h-4 w-4" /> {busy ? "Importing…" : "Upload & validate"}
              </Button>
            </form>
            <div className="mt-4 space-y-3">
              <ErrorBox message={error} />
              {result && (
                <div className="rounded-md border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800">
                  Imported <b>{result.valid_rows}</b> of {result.total_rows} rows from {result.filename}.
                  {result.invalid_rows > 0 && (
                    <ul className="mt-2 list-disc pl-5 text-amber-800">
                      {result.errors.slice(0, 8).map((err, i) => (
                        <li key={i}>
                          Row {err.row}: {err.error}
                        </li>
                      ))}
                      {result.errors.length > 8 && <li>…and {result.errors.length - 8} more</li>}
                    </ul>
                  )}
                </div>
              )}
            </div>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Upload history</CardTitle>
        </CardHeader>
        <CardContent>
          {uploads.loading ? (
            <Spinner />
          ) : (
            <Table>
              <THead>
                <TR>
                  <TH>#</TH>
                  <TH>File</TH>
                  <TH>Source</TH>
                  <TH>Status</TH>
                  <TH className="text-right">Valid</TH>
                  <TH className="text-right">Invalid</TH>
                  <TH>Uploaded</TH>
                </TR>
              </THead>
              <TBody>
                {uploads.data?.items.length ? (
                  uploads.data.items.map((u) => (
                    <TR key={u.id}>
                      <TD>{u.id}</TD>
                      <TD className="font-medium">{u.filename}</TD>
                      <TD>{titleCase(u.source)}</TD>
                      <TD>
                        <Badge tone={toneFor(u.status)}>{u.status}</Badge>
                      </TD>
                      <TD className="text-right">{u.valid_rows}</TD>
                      <TD className="text-right">{u.invalid_rows}</TD>
                      <TD>{formatDateTime(u.created_at)}</TD>
                    </TR>
                  ))
                ) : (
                  <EmptyRow colSpan={7}>No files uploaded yet.</EmptyRow>
                )}
              </TBody>
            </Table>
          )}
        </CardContent>
      </Card>
    </>
  );
}
