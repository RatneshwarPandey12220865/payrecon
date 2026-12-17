import { useState } from "react";
import { formatDate, formatMoney, titleCase } from "../lib/utils";
import { api, errorMessage } from "../services/api";
import type { Discrepancy, DiscrepancyStatus } from "../types";
import { ErrorBox } from "./Feedback";
import { Badge, toneFor } from "./ui/badge";
import { Button } from "./ui/button";
import { Input, Select } from "./ui/input";
import { EmptyRow, Table, TBody, TD, TH, THead, TR } from "./ui/table";

/** Discrepancy list with inline investigation workflow (status + resolution note). */
export function DiscrepancyTable({ items, onChanged }: { items: Discrepancy[]; onChanged: () => void }) {
  const [editing, setEditing] = useState<number | null>(null);
  const [status, setStatus] = useState<DiscrepancyStatus>("investigating");
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);

  function open(d: Discrepancy) {
    setEditing(d.id);
    setStatus(d.status === "open" ? "investigating" : d.status);
    setNote(d.resolution_note ?? "");
    setError(null);
  }

  async function save(id: number) {
    try {
      await api.patch(`/discrepancies/${id}`, { status, resolution_note: note || null });
      setEditing(null);
      onChanged();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  return (
    <>
      <ErrorBox message={error} />
      <Table>
        <THead>
          <TR>
            <TH>Type</TH>
            <TH>Severity</TH>
            <TH>Description</TH>
            <TH className="text-right">Amount</TH>
            <TH>Status</TH>
            <TH>Raised</TH>
            <TH />
          </TR>
        </THead>
        <TBody>
          {items.length ? (
            items.map((d) => (
              <TR key={d.id}>
                <TD className="whitespace-nowrap font-medium">{titleCase(d.type)}</TD>
                <TD>
                  <Badge tone={toneFor(d.severity)}>{d.severity}</Badge>
                </TD>
                <TD className="max-w-md">
                  <p>{d.description}</p>
                  {d.type === "anomaly" && <p className="text-xs text-violet-600">Advisory ML flag — needs human review, not a confirmed issue.</p>}
                  {d.resolution_note && <p className="text-xs text-slate-500">Note: {d.resolution_note}</p>}
                  {editing === d.id && (
                    <div className="mt-2 flex flex-wrap gap-2">
                      <Select className="w-40" value={status} onChange={(e) => setStatus(e.target.value as DiscrepancyStatus)}>
                        <option value="open">Open</option>
                        <option value="investigating">Investigating</option>
                        <option value="resolved">Resolved</option>
                        <option value="ignored">Ignored</option>
                      </Select>
                      <Input className="w-64" placeholder="Resolution note" value={note} onChange={(e) => setNote(e.target.value)} />
                      <Button size="sm" onClick={() => save(d.id)}>
                        Save
                      </Button>
                      <Button size="sm" variant="ghost" onClick={() => setEditing(null)}>
                        Cancel
                      </Button>
                    </div>
                  )}
                </TD>
                <TD className="text-right whitespace-nowrap">{formatMoney(d.amount)}</TD>
                <TD>
                  <Badge tone={toneFor(d.status)}>{d.status}</Badge>
                </TD>
                <TD className="whitespace-nowrap">{formatDate(d.created_at)}</TD>
                <TD>
                  {editing !== d.id && (
                    <Button size="sm" variant="outline" onClick={() => open(d)}>
                      Investigate
                    </Button>
                  )}
                </TD>
              </TR>
            ))
          ) : (
            <EmptyRow colSpan={7}>No discrepancies match these filters.</EmptyRow>
          )}
        </TBody>
      </Table>
    </>
  );
}
