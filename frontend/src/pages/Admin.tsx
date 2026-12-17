import { useState, type FormEvent } from "react";
import { ErrorBox, PageHeader } from "../components/Feedback";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "../components/ui/card";
import { Input, Select } from "../components/ui/input";
import { Table, TBody, TD, TH, THead, TR } from "../components/ui/table";
import { useAsync } from "../hooks/useAsync";
import { formatDateTime, titleCase } from "../lib/utils";
import { api, errorMessage } from "../services/api";
import type { AuditLog, BankAccount, Role, User } from "../types";

export function Admin() {
  const users = useAsync(() => api.get<User[]>("/organizations/users").then((r) => r.data));
  const accounts = useAsync(() => api.get<BankAccount[]>("/bank-accounts").then((r) => r.data));
  const logs = useAsync(() => api.get<AuditLog[]>("/audit-logs", { params: { limit: 50 } }).then((r) => r.data));
  const [error, setError] = useState<string | null>(null);

  const [newUser, setNewUser] = useState({ full_name: "", email: "", password: "", role: "analyst" as Role });
  const [newAccount, setNewAccount] = useState({ name: "", bank_name: "", account_last4: "", currency: "INR" });

  async function addUser(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await api.post("/organizations/users", newUser);
      setNewUser({ full_name: "", email: "", password: "", role: "analyst" });
      void users.reload();
      void logs.reload();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function addAccount(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      await api.post("/bank-accounts", newAccount);
      setNewAccount({ name: "", bank_name: "", account_last4: "", currency: "INR" });
      void accounts.reload();
      void logs.reload();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function toggleActive(u: User) {
    try {
      await api.patch(`/organizations/users/${u.id}`, { is_active: !u.is_active });
      void users.reload();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  return (
    <>
      <PageHeader title="Administration" description="Team members, bank accounts and the audit trail." />
      <ErrorBox message={error} />

      <div className="mt-4 grid gap-6 xl:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Team</CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={addUser} className="mb-4 grid gap-2 sm:grid-cols-2">
              <Input placeholder="Full name" required value={newUser.full_name} onChange={(e) => setNewUser({ ...newUser, full_name: e.target.value })} />
              <Input placeholder="Email" type="email" required value={newUser.email} onChange={(e) => setNewUser({ ...newUser, email: e.target.value })} />
              <Input
                placeholder="Temporary password"
                type="password"
                minLength={8}
                required
                value={newUser.password}
                onChange={(e) => setNewUser({ ...newUser, password: e.target.value })}
              />
              <div className="flex gap-2">
                <Select value={newUser.role} onChange={(e) => setNewUser({ ...newUser, role: e.target.value as Role })}>
                  <option value="analyst">Analyst</option>
                  <option value="finance_manager">Finance manager</option>
                  <option value="admin">Admin</option>
                </Select>
                <Button type="submit">Add</Button>
              </div>
            </form>
            <Table>
              <THead>
                <TR>
                  <TH>Name</TH>
                  <TH>Role</TH>
                  <TH>Status</TH>
                  <TH />
                </TR>
              </THead>
              <TBody>
                {users.data?.map((u) => (
                  <TR key={u.id}>
                    <TD>
                      <p className="font-medium">{u.full_name}</p>
                      <p className="text-xs text-slate-500">{u.email}</p>
                    </TD>
                    <TD>{titleCase(u.role)}</TD>
                    <TD>
                      <Badge tone={u.is_active ? "green" : "gray"}>{u.is_active ? "active" : "disabled"}</Badge>
                    </TD>
                    <TD>
                      <Button size="sm" variant="ghost" onClick={() => toggleActive(u)}>
                        {u.is_active ? "Disable" : "Enable"}
                      </Button>
                    </TD>
                  </TR>
                ))}
              </TBody>
            </Table>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Bank accounts</CardTitle>
          </CardHeader>
          <CardContent>
            <form onSubmit={addAccount} className="mb-4 grid gap-2 sm:grid-cols-2">
              <Input placeholder="Account name" required value={newAccount.name} onChange={(e) => setNewAccount({ ...newAccount, name: e.target.value })} />
              <Input placeholder="Bank" required value={newAccount.bank_name} onChange={(e) => setNewAccount({ ...newAccount, bank_name: e.target.value })} />
              <Input
                placeholder="Last 4 digits"
                pattern="\d{4}"
                required
                value={newAccount.account_last4}
                onChange={(e) => setNewAccount({ ...newAccount, account_last4: e.target.value })}
              />
              <Button type="submit">Add account</Button>
            </form>
            <Table>
              <THead>
                <TR>
                  <TH>Name</TH>
                  <TH>Bank</TH>
                  <TH>Account</TH>
                </TR>
              </THead>
              <TBody>
                {accounts.data?.map((a) => (
                  <TR key={a.id}>
                    <TD className="font-medium">{a.name}</TD>
                    <TD>{a.bank_name}</TD>
                    <TD>••••{a.account_last4}</TD>
                  </TR>
                ))}
              </TBody>
            </Table>
          </CardContent>
        </Card>
      </div>

      <Card className="mt-6">
        <CardHeader>
          <CardTitle>Audit log</CardTitle>
        </CardHeader>
        <CardContent>
          <Table>
            <THead>
              <TR>
                <TH>When</TH>
                <TH>Action</TH>
                <TH>Entity</TH>
                <TH>User</TH>
                <TH>Details</TH>
              </TR>
            </THead>
            <TBody>
              {logs.data?.map((l) => (
                <TR key={l.id}>
                  <TD className="whitespace-nowrap">{formatDateTime(l.created_at)}</TD>
                  <TD className="font-mono text-xs">{l.action}</TD>
                  <TD>
                    {l.entity_type} #{l.entity_id}
                  </TD>
                  <TD>{l.user_id ?? "system"}</TD>
                  <TD className="max-w-md truncate font-mono text-xs text-slate-500">{JSON.stringify(l.details)}</TD>
                </TR>
              ))}
            </TBody>
          </Table>
        </CardContent>
      </Card>
    </>
  );
}
