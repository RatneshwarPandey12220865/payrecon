from tests.conftest import API, register

BANK_CSV = (
    "Date,Reference,Description,Amount\n"
    "05/01/2026,UTR1,NEFT CR ACME,1000.00\n"
    "06/01/2026,UTR2,NEFT CR ZENITH,2500.00\n"
    "06/01/2026,UTR2,NEFT CR ZENITH,2500.00\n"
    "07/01/2026,UTR3,NEFT CR ORBIT,990.00\n"
    "08/01/2026,,BANK CHARGES,-59.00\n"
).encode()

INTERNAL_CSV = (
    "date,reference,description,amount\n"
    "2026-01-05,UTR1,Payment Acme,1000.00\n"
    "2026-01-06,UTR2,Payment Zenith,2500.00\n"
    "2026-01-07,UTR3,Payment Orbit,1000.00\n"
    "2026-01-09,UTR4,Payment Nova,400.00\n"
).encode()


def upload(client, auth, content, source, name):
    return client.post(f"{API}/statements/upload", headers=auth, data={"source": source},
                       files={"file": (name, content, "text/csv")})


def test_auth_flow(client):
    auth = register(client)
    me = client.get(f"{API}/auth/me", headers=auth)
    assert me.status_code == 200 and me.json()["role"] == "admin"

    login = client.post(f"{API}/auth/login", data={"username": "admin@acme.example.com", "password": "supersecret1"})
    assert login.status_code == 200
    refreshed = client.post(f"{API}/auth/refresh", json={"refresh_token": login.json()["refresh_token"]})
    assert refreshed.status_code == 200

    bad = client.post(f"{API}/auth/login", data={"username": "admin@acme.example.com", "password": "wrong-password"})
    assert bad.status_code == 401
    assert client.get(f"{API}/auth/me").status_code == 401


def test_full_reconciliation_flow(client, auth):
    r = upload(client, auth, BANK_CSV, "bank", "bank.csv")
    assert r.status_code == 201, r.text
    assert r.json()["valid_rows"] == 5
    assert upload(client, auth, INTERNAL_CSV, "internal", "ledger.csv").status_code == 201
    # same file twice is rejected (idempotent imports)
    assert upload(client, auth, BANK_CSV, "bank", "bank.csv").status_code == 409

    run = client.post(f"{API}/reconciliation/run", headers=auth, json={"detect_anomalies": False})
    assert run.status_code == 202
    run_id = run.json()["id"]

    # TestClient executes background tasks before returning, so the run is finished here.
    detail = client.get(f"{API}/reconciliation/{run_id}", headers=auth).json()
    assert detail["status"] == "completed", detail
    assert detail["matched_count"] == 3
    assert detail["unmatched_bank"] == 2  # duplicate + bank charges
    assert detail["unmatched_internal"] == 1  # UTR4

    discrepancies = client.get(f"{API}/discrepancies", headers=auth, params={"run_id": run_id}).json()
    kinds = sorted(d["type"] for d in discrepancies["items"])
    assert kinds == ["amount_mismatch", "duplicate", "missing_in_bank", "missing_in_internal"]

    matched = client.get(f"{API}/transactions/matched", headers=auth, params={"run_id": run_id}).json()
    assert matched["total"] == 3
    assert {"bank_transaction", "internal_transaction"} <= matched["items"][0].keys()

    unmatched = client.get(f"{API}/transactions/unmatched", headers=auth,
                           params={"run_id": run_id, "side": "internal"}).json()
    assert [u["transaction"]["reference"] for u in unmatched["items"]] == ["UTR4"]

    d_id = discrepancies["items"][0]["id"]
    upd = client.patch(f"{API}/discrepancies/{d_id}", headers=auth,
                       json={"status": "resolved", "resolution_note": "Bank fee, booked manually"})
    assert upd.status_code == 200 and upd.json()["resolved_at"] is not None

    overview = client.get(f"{API}/analytics/overview", headers=auth).json()
    assert overview["latest_run_id"] == run_id and overview["matched"] == 3

    assert client.get(f"{API}/analytics/trends", headers=auth, params={"granularity": "month"}).status_code == 200
    xlsx = client.get(f"{API}/reports/export", headers=auth, params={"run_id": run_id, "format": "xlsx"})
    assert xlsx.status_code == 200 and xlsx.content[:2] == b"PK"
    csv = client.get(f"{API}/reports/export", headers=auth, params={"run_id": run_id, "format": "csv"})
    assert csv.status_code == 200 and b"discrepancy" in csv.content
    # IDs stay integers even where some rows have no value (pandas would otherwise write 86.0)
    first_row = csv.text.splitlines()[1].split(",")
    assert first_row[0].isdigit(), first_row
    assert not any(cell.endswith(".0") and cell[:-2].isdigit() for line in csv.text.splitlines()[1:] for cell in line.split(","))

    logs = client.get(f"{API}/audit-logs", headers=auth).json()
    assert any(entry["action"] == "discrepancy.updated" for entry in logs)


def test_tenant_isolation(client, auth):
    upload(client, auth, BANK_CSV, "bank", "bank.csv")
    run_id = client.post(f"{API}/reconciliation/run", headers=auth, json={}).json()["id"]

    other = register(client, org="Other Inc", email="admin@other.example.com")
    assert client.get(f"{API}/reconciliation/{run_id}", headers=other).status_code == 404
    assert client.get(f"{API}/statements", headers=other).json()["total"] == 0
    assert client.get(f"{API}/discrepancies", headers=other).json()["total"] == 0


def test_role_based_access(client, auth):
    r = client.post(f"{API}/organizations/users", headers=auth, json={
        "full_name": "Ana Lyst", "email": "analyst@acme.example.com", "password": "analyst-pass", "role": "analyst"})
    assert r.status_code == 201
    token = client.post(f"{API}/auth/login", data={"username": "analyst@acme.example.com", "password": "analyst-pass"}).json()
    analyst = {"Authorization": f"Bearer {token['access_token']}"}

    assert upload(client, analyst, BANK_CSV, "bank", "bank.csv").status_code == 403
    assert client.post(f"{API}/reconciliation/run", headers=analyst, json={}).status_code == 403
    assert client.get(f"{API}/statements", headers=analyst).status_code == 200
    assert client.get(f"{API}/audit-logs", headers=analyst).status_code == 403


def test_invalid_upload_rejected(client, auth):
    r = upload(client, auth, b"foo,bar\n1,2\n", "bank", "bad.csv")
    assert r.status_code == 422


def test_notifications_for_runs_and_bad_imports(client, auth):
    bad_rows = BANK_CSV + b"09/01/2026,UTR9,ZENITH,99999999999999999999.00\n"
    r = upload(client, auth, bad_rows, "bank", "bank.csv")
    assert r.status_code == 201 and r.json()["invalid_rows"] == 1  # oversized amount is a row error, not a 500
    upload(client, auth, INTERNAL_CSV, "internal", "ledger.csv")
    run_id = client.post(f"{API}/reconciliation/run", headers=auth, json={"detect_anomalies": False}).json()["id"]

    notes = client.get(f"{API}/notifications", headers=auth).json()
    assert notes["unread"] == 2
    titles = [n["title"] for n in notes["items"]]
    assert titles[0] == f"Reconciliation run #{run_id} completed" and "invalid row" in titles[1]
    assert notes["items"][0]["link"] == f"/reconciliation/{run_id}"

    # notifications are per user: another organisation sees nothing
    other = register(client, org="Other Inc", email="admin@other.example.com")
    assert client.get(f"{API}/notifications", headers=other).json() == {"items": [], "unread": 0}
    assert client.post(f"{API}/notifications/{notes['items'][0]['id']}/read", headers=other).status_code == 404

    assert client.post(f"{API}/notifications/{notes['items'][0]['id']}/read", headers=auth).status_code == 204
    assert client.get(f"{API}/notifications", headers=auth).json()["unread"] == 1
    assert client.post(f"{API}/notifications/read-all", headers=auth).status_code == 204
    assert client.get(f"{API}/notifications", headers=auth).json()["unread"] == 0
