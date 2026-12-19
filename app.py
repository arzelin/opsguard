import csv
import io
import json
import os
import sqlite3
import time
from urllib.request import urlopen
from flask import Flask, Response, g, redirect, render_template_string, request, url_for
app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "opsguard-secret-key")
DATABASE = os.environ.get("DATABASE_PATH", "opsguard.db")

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS operators (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    domain TEXT NOT NULL,
    service_model TEXT NOT NULL,
    cloud_platform TEXT NOT NULL,
    endpoint_url TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS sla_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    operator_id INTEGER NOT NULL,
    metric_name TEXT NOT NULL,
    target_uptime REAL NOT NULL,
    actual_uptime REAL NOT NULL,
    target_response_ms REAL NOT NULL DEFAULT 300.0,
    actual_response_ms REAL NOT NULL DEFAULT 180.0,
    checks_passed INTEGER NOT NULL DEFAULT 99,
    checks_total INTEGER NOT NULL DEFAULT 100,
    source TEXT NOT NULL DEFAULT 'Manual',
    FOREIGN KEY (operator_id) REFERENCES operators (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS checklists (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    operator_id INTEGER NOT NULL,
    checklist_type TEXT NOT NULL,
    item_title TEXT NOT NULL,
    is_done INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (operator_id) REFERENCES operators (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS risks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    operator_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    lifecycle_stage TEXT NOT NULL DEFAULT 'Operation',
    owner TEXT NOT NULL DEFAULT 'Governance Lead',
    likelihood INTEGER NOT NULL DEFAULT 3,
    impact INTEGER NOT NULL DEFAULT 3,
    mitigation TEXT NOT NULL,
    FOREIGN KEY (operator_id) REFERENCES operators (id) ON DELETE CASCADE
);
"""

HTML_TEMPLATE = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>OpsGuard — Cloud Governance Portal (G3)</title>
  <style>
    :root {
      --bg: #07060d; --surface: #100d1d; --surface-2: #171229;
      --border: rgba(168, 85, 247, 0.24); --border-bright: rgba(192, 132, 252, 0.58);
      --ink: #f5f3ff; --muted: #a79ec7; --neon: #a855f7; --neon-bright: #c084fc;
      --neon-soft: rgba(168, 85, 247, 0.16); --glow: 0 0 26px rgba(168, 85, 247, 0.2);
      --ok-bg: rgba(16, 185, 129, 0.14); --ok-text: #6ee7b7; --ok-border: rgba(52, 211, 153, 0.35);
      --warn-bg: rgba(245, 158, 11, 0.14); --warn-text: #fcd34d; --warn-border: rgba(251, 191, 36, 0.35);
      --bad-bg: rgba(244, 63, 94, 0.16); --bad-text: #fda4af; --bad-border: rgba(251, 113, 133, 0.4);
    }
    * { box-sizing: border-box; }
    html { scroll-behavior: smooth; }
    body {
      margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: radial-gradient(circle at 14% 0%, rgba(147, 51, 234, 0.24), transparent 42%), var(--bg);
      color: var(--ink); line-height: 1.55;
    }
    .topbar {
      position: sticky; top: 0; z-index: 25; background: rgba(7, 6, 13, 0.85);
      backdrop-filter: blur(12px); border-bottom: 1px solid var(--border);
    }
    .topbar-inner {
      max-width: 1180px; margin: 0 auto; padding: 12px 20px;
      display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px;
    }
    .brand { color: #fff; font-weight: 700; text-decoration: none; display: flex; align-items: center; gap: 9px; }
    .brand-pulse { width: 10px; height: 10px; border-radius: 50%; background: var(--neon-bright); box-shadow: 0 0 12px var(--neon-bright); }
    .nav-links { display: flex; flex-wrap: wrap; gap: 4px; }
    .nav-links a { color: var(--muted); text-decoration: none; font-size: 0.84rem; padding: 6px 10px; border-radius: 8px; }
    .nav-links a:hover { color: #fff; background: var(--neon-soft); }
    .cover { padding: 44px 20px 36px; border-bottom: 1px solid var(--border); background: linear-gradient(145deg, rgba(168, 85, 247, 0.18), rgba(7, 6, 13, 0.98)); }
    .container { max-width: 1180px; margin: 0 auto; }
    .cover-badge { display: inline-block; padding: 4px 12px; border-radius: 999px; font-size: 0.76rem; color: var(--neon-bright); background: var(--neon-soft); border: 1px solid var(--border-bright); margin-bottom: 10px; }
    .cover h1 { margin: 0 0 10px; font-size: clamp(1.75rem, 3.5vw, 2.3rem); color: #fff; }
    .cover p { margin: 0 0 20px; max-width: 760px; color: var(--muted); }
    .cover-actions { display: flex; flex-wrap: wrap; gap: 9px; }
    .btn-neon { background: linear-gradient(135deg, #9333ea, #c084fc); color: #090612; border: none; border-radius: 9px; padding: 9px 15px; font-size: 0.86rem; font-weight: 700; text-decoration: none; cursor: pointer; }
    .btn-outline { background: var(--surface-2); color: var(--ink); border: 1px solid var(--border); border-radius: 9px; padding: 8px 13px; font-size: 0.84rem; font-weight: 600; text-decoration: none; cursor: pointer; }
    .btn-done { background: var(--neon-soft); color: var(--neon-bright); border: 1px solid var(--border-bright); border-radius: 7px; padding: 5px 10px; font-size: 0.78rem; font-weight: 700; cursor: pointer; }
    .btn-del { background: var(--bad-bg); color: var(--bad-text); border: 1px solid var(--bad-border); border-radius: 7px; padding: 5px 10px; font-size: 0.78rem; font-weight: 700; cursor: pointer; }
    .main { padding: 26px 20px 48px; }
    .eyebrow { font-size: 0.73rem; font-weight: 700; letter-spacing: 0.09em; text-transform: uppercase; color: var(--neon-bright); margin-bottom: 4px; }
    .kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 14px; margin-bottom: 24px; }
    .kpi, .card { background: var(--surface); border: 1px solid var(--border); border-radius: 14px; padding: 20px; box-shadow: var(--glow); }
    .card { margin-bottom: 20px; }
    .kpi .val { font-size: 1.8rem; font-weight: 800; color: #fff; margin-top: 4px; }
    .kpi .label, .kpi .hint { font-size: 0.78rem; color: var(--muted); }
    .card h2 { margin: 0 0 14px; font-size: 1.1rem; padding-bottom: 10px; border-bottom: 1px solid var(--border); }
    form.row-form { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 14px; }
    input, select { background: var(--surface-2); color: var(--ink); border: 1px solid var(--border); border-radius: 9px; padding: 8px 11px; font-size: 0.86rem; }
    .table-wrap { overflow-x: auto; }
    table { width: 100%; border-collapse: collapse; font-size: 0.86rem; }
    th, td { padding: 10px; border-bottom: 1px solid rgba(168, 85, 247, 0.14); text-align: left; }
    th { background: var(--surface-2); color: var(--neon-bright); font-size: 0.74rem; text-transform: uppercase; }
    .badge { display: inline-block; padding: 3px 9px; border-radius: 999px; font-size: 0.73rem; font-weight: 700; }
    .ok { background: var(--ok-bg); color: var(--ok-text); border: 1px solid var(--ok-border); }
    .warn { background: var(--warn-bg); color: var(--warn-text); border: 1px solid var(--warn-border); }
    .bad { background: var(--bad-bg); color: var(--bad-text); border: 1px solid var(--bad-border); }
    footer { text-align: center; color: var(--muted); font-size: 0.8rem; padding: 16px 20px 30px; }
  </style>
</head>
<body>
  <nav class="topbar">
    <div class="topbar-inner">
      <a class="brand" href="#top"><span class="brand-pulse"></span>OpsGuard</a>
      <div class="nav-links">
        <a href="#dashboard">Overview</a><a href="#operators">S1</a><a href="#sla">S2</a>
        <a href="#compliance">S3 &amp; S4</a><a href="#risks">S5</a><a href="#sdg">SDG 12</a>
      </div>
    </div>
  </nav>
  <header class="cover" id="top">
    <div class="container">
      <div class="cover-badge">Prototype &middot; Cloud Outsourcing &amp; Managed Services (G3)</div>
      <h1>OpsGuard Governance Portal</h1>
      <p>Supports S1 open export (CSV/JSON), S2 independent SLA checks, S3 compliance scoring, S4 exit readiness, and S5 risk scoring (1–25).</p>
      <div class="cover-actions">
        <a class="btn-neon" href="#dashboard">Dashboard</a>
        <a class="btn-outline" href="{{ url_for('export_json') }}">Export JSON</a>
        <a class="btn-outline" href="{{ url_for('export_csv') }}">Export CSV</a>
        <form method="post" action="{{ url_for('reset_demo') }}" style="display:inline"><button class="btn-outline" type="submit">Reset Sample Data</button></form>
      </div>
    </div>
  </header>
  <main class="main" id="dashboard">
    <div class="container">
      <div class="kpis">
        <div class="kpi"><div class="label">SLA Breached</div><div class="val">{{ breach_count }}/{{ slas|length }}</div><div class="hint">Uptime &lt; target or latency &gt; target</div></div>
        <div class="kpi"><div class="label">Compliance (S3)</div><div class="val">{{ compliance_score }}%</div><div class="hint">{{ comp_done }}/{{ comp_total }} passed</div></div>
        <div class="kpi"><div class="label">Exit Readiness (S4)</div><div class="val">{{ exit_score }}%</div><div class="hint">{{ exit_done }}/{{ exit_total }} ready</div></div>
        <div class="kpi"><div class="label">High Risks (S5)</div><div class="val">{{ high_risk_count }}/{{ risks|length }}</div><div class="hint">Score &ge; 15</div></div>
      </div>

      <section class="card" id="operators">
        <div class="eyebrow">S1 &middot; Operators</div><h2>Cloud Operators</h2>
        <form class="row-form" method="post" action="{{ url_for('add_operator') }}">
          <input name="name" placeholder="Operator Name" required>
          <select name="domain"><option>HR</option><option>Procurement</option><option>Finance</option><option>Telecom / IT</option></select>
          <select name="service_model"><option>Outsourcing</option><option>Managed Service</option></select>
          <input name="cloud_platform" placeholder="AWS / Azure / GCP" required>
          <input name="endpoint_url" placeholder="Health URL (optional)">
          <button class="btn-neon" type="submit">Add</button>
        </form>
        <div class="table-wrap"><table><thead><tr><th>Name</th><th>Domain</th><th>Model</th><th>Cloud</th><th>Action</th></tr></thead><tbody>
          {% for op in operators %}<tr>
            <td><strong>{{ op['name'] }}</strong></td><td>{{ op['domain'] }}</td><td>{{ op['service_model'] }}</td><td>{{ op['cloud_platform'] }}</td>
            <td style="display:flex;gap:6px">
              {% if op['endpoint_url'] %}<form method="post" action="{{ url_for('probe_operator', op_id=op['id']) }}"><button class="btn-done" type="submit">Probe</button></form>{% endif %}
              <form method="post" action="{{ url_for('delete_operator', op_id=op['id']) }}"><button class="btn-del" type="submit">Delete</button></form>
            </td>
          </tr>{% endfor %}
        </tbody></table></div>
      </section>

      <section class="card" id="sla">
        <div class="eyebrow">S2 &middot; SLA</div><h2>Independent SLA Monitoring</h2>
        <form class="row-form" method="post" action="{{ url_for('add_sla') }}">
          <select name="operator_id" required>{% for op in operators %}<option value="{{ op['id'] }}">{{ op['name'] }}</option>{% endfor %}</select>
          <input name="metric_name" placeholder="Metric" required>
          <input name="target_uptime" type="number" step="0.01" value="99.9" required>
          <input name="actual_uptime" type="number" step="0.01" placeholder="Actual %" required>
          <input name="target_response_ms" type="number" step="1" value="300" required>
          <input name="actual_response_ms" type="number" step="1" placeholder="Actual ms" required>
          <button class="btn-neon" type="submit">Log SLA</button>
        </form>
        <div class="table-wrap"><table><thead><tr><th>Operator</th><th>Metric</th><th>Uptime</th><th>Latency</th><th>Status</th></tr></thead><tbody>
          {% for s in slas %}{% set breached = (s['actual_uptime'] < s['target_uptime']) or (s['actual_response_ms'] > s['target_response_ms']) %}<tr>
            <td>{{ s['op_name'] }}</td><td>{{ s['metric_name'] }}</td><td>{{ s['actual_uptime'] }}% / {{ s['target_uptime'] }}%</td>
            <td>{{ s['actual_response_ms']|int }}ms / {{ s['target_response_ms']|int }}ms</td>
            <td><span class="badge {{ 'bad' if breached else 'ok' }}">{{ 'BREACHED' if breached else 'MET' }}</span></td>
          </tr>{% endfor %}
        </tbody></table></div>
      </section>

      <section class="card" id="compliance">
        <div class="eyebrow">S3 &amp; S4 &middot; Checklists</div><h2>Compliance &amp; Exit Checklists</h2>
        <form class="row-form" method="post" action="{{ url_for('add_checklist') }}">
          <select name="operator_id" required>{% for op in operators %}<option value="{{ op['id'] }}">{{ op['name'] }}</option>{% endfor %}</select>
          <select name="checklist_type"><option>Compliance</option><option>Exit Plan</option></select>
          <input name="item_title" placeholder="Control / Exit Item" style="min-width:260px" required>
          <button class="btn-neon" type="submit">Add</button>
        </form>
        <div class="table-wrap"><table><thead><tr><th>Operator</th><th>Type</th><th>Item</th><th>Status</th><th>Action</th></tr></thead><tbody>
          {% for c in checklists %}<tr>
            <td>{{ c['op_name'] }}</td><td>{{ c['checklist_type'] }}</td><td>{{ c['item_title'] }}</td>
            <td><span class="badge {{ 'ok' if c['is_done'] else 'warn' }}">{{ 'Passed' if c['is_done'] else 'Pending' }}</span></td>
            <td><form method="post" action="{{ url_for('toggle_checklist', item_id=c['id']) }}"><button class="btn-done" type="submit">Toggle</button></form></td>
          </tr>{% endfor %}
        </tbody></table></div>
      </section>

      <section class="card" id="risks">
        <div class="eyebrow">S5 &middot; Risks</div><h2>Lifecycle Risk Register</h2>
        <form class="row-form" method="post" action="{{ url_for('add_risk') }}">
          <select name="operator_id" required>{% for op in operators %}<option value="{{ op['id'] }}">{{ op['name'] }}</option>{% endfor %}</select>
          <input name="title" placeholder="Risk" required>
          <select name="category"><option>Vendor Lock-in</option><option>Privacy &amp; Compliance</option><option>SLA Visibility</option><option>Multi-Cloud Complexity</option><option>Risk Governance</option></select>
          <select name="lifecycle_stage"><option>Assessment</option><option>Contracting</option><option>Operation</option><option>Review</option><option>Exit</option></select>
          <input name="owner" value="Governance Lead" style="width:140px" required>
          <select name="likelihood"><option value="1">L:1</option><option value="2">L:2</option><option value="3" selected>L:3</option><option value="4">L:4</option><option value="5">L:5</option></select>
          <select name="impact"><option value="1">I:1</option><option value="2">I:2</option><option value="3">I:3</option><option value="4" selected>I:4</option><option value="5">I:5</option></select>
          <input name="mitigation" placeholder="Mitigation" required>
          <button class="btn-neon" type="submit">Add</button>
        </form>
        <div class="table-wrap"><table><thead><tr><th>Operator</th><th>Risk</th><th>Stage</th><th>Owner</th><th>Score</th><th>Severity</th></tr></thead><tbody>
          {% for r in risks %}{% set score = r['likelihood'] * r['impact'] %}{% set sev = 'High' if score >= 15 else ('Medium' if score >= 6 else 'Low') %}<tr>
            <td>{{ r['op_name'] }}</td><td>{{ r['title'] }}</td><td>{{ r['lifecycle_stage'] }}</td><td>{{ r['owner'] }}</td>
            <td><strong>{{ score }}</strong></td><td><span class="badge {{ 'bad' if sev=='High' else ('warn' if sev=='Medium' else 'ok') }}">{{ sev }}</span></td>
          </tr>{% endfor %}
        </tbody></table></div>
      </section>

      <section class="card" id="sdg">
        <div class="eyebrow">SDG 12.2</div><h2>Sustainability &amp; Prototype Note</h2>
        <p style="margin:0;color:var(--muted)">Single-active portability, open exports, independent SLA checks, and planned exits reduce idle hardware waste. Local SQLite is ephemeral on temporary instances.</p>
      </section>
    </div>
  </main>
</body>
</html>
"""

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db

def ensure_columns(conn):
    migrations = {
        "operators": [("endpoint_url", "TEXT NOT NULL DEFAULT ''")],
        "sla_records": [
            ("target_response_ms", "REAL NOT NULL DEFAULT 300.0"),
            ("actual_response_ms", "REAL NOT NULL DEFAULT 180.0"),
            ("checks_passed", "INTEGER NOT NULL DEFAULT 99"),
            ("checks_total", "INTEGER NOT NULL DEFAULT 100"),
            ("source", "TEXT NOT NULL DEFAULT 'Manual'"),
        ],
        "risks": [
            ("lifecycle_stage", "TEXT NOT NULL DEFAULT 'Operation'"),
            ("owner", "TEXT NOT NULL DEFAULT 'Governance Lead'"),
            ("likelihood", "INTEGER NOT NULL DEFAULT 3"),
            ("impact", "INTEGER NOT NULL DEFAULT 3"),
        ],
    }
    for table, cols in migrations.items():
        existing = {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        for col_name, col_def in cols:
            if col_name not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_def}")

def seed_data(conn):
    conn.executemany(
        "INSERT INTO operators (name, domain, service_model, cloud_platform, endpoint_url) VALUES (?, ?, ?, ?, ?)",
        [
            ("TelcoHR Cloud", "HR", "Outsourcing", "AWS", ""),
            ("ProcureNet MSP", "Procurement", "Managed Service", "Azure", ""),
            ("FinLedger Ops", "Finance", "Outsourcing", "GCP", ""),
        ],
    )
    conn.executemany(
        """INSERT INTO sla_records (operator_id, metric_name, target_uptime, actual_uptime, target_response_ms, actual_response_ms, checks_passed, checks_total, source)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        [
            (1, "Payroll Portal", 99.9, 99.94, 300.0, 210.0, 999, 1000, "Baseline"),
            (2, "PO Approval API", 99.5, 98.7, 350.0, 420.0, 987, 1000, "Baseline"),
            (3, "Ledger Close", 99.9, 99.92, 300.0, 195.0, 999, 1000, "Baseline"),
        ],
    )
    conn.executemany(
        "INSERT INTO checklists (operator_id, checklist_type, item_title, is_done) VALUES (?, ?, ?, ?)",
        [
            (1, "Compliance", "PDPA 2010 encryption in transit & at rest", 1),
            (1, "Compliance", "Least-privilege RBAC & audit logging", 0),
            (2, "Exit Plan", "Open CSV/JSON export verified", 0),
            (3, "Exit Plan", "90-day transition & deletion clause", 1),
        ],
    )
    conn.executemany(
        """INSERT INTO risks (operator_id, title, category, lifecycle_stage, owner, likelihood, impact, mitigation)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        [
            (2, "Proprietary schema lock-in", "Vendor Lock-in", "Contracting", "Procurement Lead", 4, 5, "Mandate open export"),
            (1, "Cross-border HR backup", "Privacy & Compliance", "Operation", "DPO", 3, 4, "Pin MY/SG region"),
        ],
    )

def init_db():
    conn = sqlite3.connect(DATABASE)
    conn.executescript(SCHEMA_SQL)
    ensure_columns(conn)
    if conn.execute("SELECT COUNT(*) FROM operators").fetchone()[0] == 0:
        seed_data(conn)
    conn.commit()
    conn.close()

@app.teardown_appcontext
def close_db(error):
    db = g.pop("db", None)
    if db is not None:
        db.close()

@app.get("/healthz")
def healthz():
    return {"status": "ok"}, 200

@app.route("/")
def index():
    db = get_db()
    operators = db.execute("SELECT * FROM operators ORDER BY id DESC").fetchall()
    slas = db.execute("SELECT s.*, o.name AS op_name FROM sla_records s JOIN operators o ON s.operator_id = o.id ORDER BY s.id DESC").fetchall()
    checklists = db.execute("SELECT c.*, o.name AS op_name FROM checklists c JOIN operators o ON c.operator_id = o.id ORDER BY c.id DESC").fetchall()
    risks = db.execute("SELECT r.*, o.name AS op_name FROM risks r JOIN operators o ON r.operator_id = o.id ORDER BY r.id DESC").fetchall()
    breach_count = sum(1 for s in slas if (s["actual_uptime"] < s["target_uptime"]) or (s["actual_response_ms"] > s["target_response_ms"]))
    comp = [c for c in checklists if c["checklist_type"] == "Compliance"]
    ex = [c for c in checklists if c["checklist_type"] == "Exit Plan"]
    comp_done = sum(1 for c in comp if c["is_done"] == 1)
    exit_done = sum(1 for c in ex if c["is_done"] == 1)
    return render_template_string(
        HTML_TEMPLATE, operators=operators, slas=slas, checklists=checklists, risks=risks,
        breach_count=breach_count, comp_done=comp_done, comp_total=len(comp), exit_done=exit_done, exit_total=len(ex),
        compliance_score=round((comp_done / len(comp)) * 100) if comp else 0,
        exit_score=round((exit_done / len(ex)) * 100) if ex else 0,
        high_risk_count=sum(1 for r in risks if (r["likelihood"] * r["impact"]) >= 15),
    )

@app.post("/reset-demo")
def reset_demo():
    db = get_db()
    for tbl in ("risks", "checklists", "sla_records", "operators"):
        db.execute(f"DELETE FROM {tbl}")
    seed_data(db)
    db.commit()
    return redirect(url_for("index"))

@app.post("/operators")
def add_operator():
    db = get_db()
    db.execute("INSERT INTO operators (name, domain, service_model, cloud_platform, endpoint_url) VALUES (?, ?, ?, ?, ?)",
               (request.form["name"].strip(), request.form["domain"], request.form["service_model"], request.form["cloud_platform"].strip(), request.form.get("endpoint_url", "").strip()))
    db.commit()
    return redirect(url_for("index"))

@app.post("/operators/<int:op_id>/probe")
def probe_operator(op_id):
    db = get_db()
    op = db.execute("SELECT * FROM operators WHERE id = ?", (op_id,)).fetchone()
    if op and op["endpoint_url"].startswith(("http://", "https://")):
        start = time.perf_counter()
        ok = 0
        try:
            with urlopen(op["endpoint_url"], timeout=4) as resp:
                ok = 1 if 200 <= resp.status < 400 else 0
        except Exception:
            ok = 0
        ms = round((time.perf_counter() - start) * 1000, 1)
        db.execute("INSERT INTO sla_records (operator_id, metric_name, target_uptime, actual_uptime, target_response_ms, actual_response_ms, checks_passed, checks_total, source) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                   (op_id, "HTTP Probe", 99.9, 100.0 if ok else 0.0, 500.0, ms, ok, 1, "Probe"))
        db.commit()
    return redirect(url_for("index"))

@app.post("/operators/<int:op_id>/delete")
def delete_operator(op_id):
    db = get_db()
    db.execute("DELETE FROM operators WHERE id = ?", (op_id,))
    db.commit()
    return redirect(url_for("index"))

@app.post("/slas")
def add_sla():
    db = get_db()
    tu, au = float(request.form["target_uptime"]), float(request.form["actual_uptime"])
    tms, ams = float(request.form["target_response_ms"]), float(request.form["actual_response_ms"])
    db.execute("INSERT INTO sla_records (operator_id, metric_name, target_uptime, actual_uptime, target_response_ms, actual_response_ms, checks_passed, checks_total, source) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
               (int(request.form["operator_id"]), request.form["metric_name"].strip(), tu, au, tms, ams, int(round(au * 10)), 1000, "Manual"))
    db.commit()
    return redirect(url_for("index"))

@app.post("/checklists")
def add_checklist():
    db = get_db()
    db.execute("INSERT INTO checklists (operator_id, checklist_type, item_title) VALUES (?, ?, ?)",
               (int(request.form["operator_id"]), request.form["checklist_type"], request.form["item_title"].strip()))
    db.commit()
    return redirect(url_for("index"))

@app.post("/checklists/<int:item_id>/toggle")
def toggle_checklist(item_id):
    db = get_db()
    db.execute("UPDATE checklists SET is_done = CASE WHEN is_done = 1 THEN 0 ELSE 1 END WHERE id = ?", (item_id,))
    db.commit()
    return redirect(url_for("index"))

@app.post("/risks")
def add_risk():
    db = get_db()
    l, i = max(1, min(5, int(request.form["likelihood"]))), max(1, min(5, int(request.form["impact"])))
    db.execute("INSERT INTO risks (operator_id, title, category, lifecycle_stage, owner, likelihood, impact, mitigation) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
               (int(request.form["operator_id"]), request.form["title"].strip(), request.form["category"], request.form["lifecycle_stage"], request.form.get("owner", "Governance Lead").strip() or "Governance Lead", l, i, request.form["mitigation"].strip()))
    db.commit()
    return redirect(url_for("index"))

@app.get("/export.json")
def export_json():
    db = get_db()
    data = {t: [dict(r) for r in db.execute(f"SELECT * FROM {t}").fetchall()] for t in ("operators", "sla_records", "checklists", "risks")}
    return Response(json.dumps(data, indent=2), mimetype="application/json")

@app.get("/export.csv")
def export_csv():
    db = get_db()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["table", "id", "detail"])
    for r in db.execute("SELECT id, name, domain, cloud_platform FROM operators").fetchall():
        w.writerow(["operators", r["id"], f"{r['name']} | {r['domain']} | {r['cloud_platform']}"])
    for r in db.execute("SELECT id, metric_name, actual_uptime, target_uptime, actual_response_ms, target_response_ms FROM sla_records").fetchall():
        w.writerow(["sla_records", r["id"], f"{r['metric_name']} | {r['actual_uptime']}/{r['target_uptime']}% | {r['actual_response_ms']}/{r['target_response_ms']}ms"])
    for r in db.execute("SELECT id, checklist_type, item_title, is_done FROM checklists").fetchall():
        w.writerow(["checklists", r["id"], f"{r['checklist_type']} | {r['item_title']} | done={r['is_done']}"])
    for r in db.execute("SELECT id, title, lifecycle_stage, likelihood, impact FROM risks").fetchall():
        w.writerow(["risks", r["id"], f"{r['title']} | {r['lifecycle_stage']} | score={r['likelihood']*r['impact']}"])
    return Response(buf.getvalue(), mimetype="text/csv")

init_db()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
