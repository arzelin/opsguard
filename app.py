import os
import sqlite3
from flask import Flask, g, redirect, render_template_string, request, url_for

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "opsguard-secret-key")
DATABASE = os.environ.get("DATABASE_PATH", "opsguard.db")

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS operators (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    domain TEXT NOT NULL,
    service_model TEXT NOT NULL,
    cloud_platform TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sla_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    operator_id INTEGER NOT NULL,
    metric_name TEXT NOT NULL,
    target_val REAL NOT NULL,
    actual_val REAL NOT NULL,
    unit TEXT NOT NULL DEFAULT '%',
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
    severity TEXT NOT NULL,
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
  <title>OpsGuard — Neon Governance Portal</title>
  <style>
    :root {
      --bg: #07060d;
      --surface: #100d1d;
      --surface-2: #171229;
      --border: rgba(168, 85, 247, 0.22);
      --border-bright: rgba(192, 132, 252, 0.55);
      --ink: #f5f3ff;
      --muted: #a79ec7;
      --neon: #a855f7;
      --neon-bright: #c084fc;
      --neon-soft: rgba(168, 85, 247, 0.16);
      --glow: 0 0 24px rgba(168, 85, 247, 0.22);
      --ok-bg: rgba(16, 185, 129, 0.14);
      --ok-text: #6ee7b7;
      --ok-border: rgba(52, 211, 153, 0.35);
      --warn-bg: rgba(245, 158, 11, 0.14);
      --warn-text: #fcd34d;
      --warn-border: rgba(251, 191, 36, 0.35);
      --bad-bg: rgba(244, 63, 94, 0.16);
      --bad-text: #fda4af;
      --bad-border: rgba(251, 113, 133, 0.4);
    }

    * { box-sizing: border-box; }
    html { scroll-behavior: smooth; }

    body {
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background:
        radial-gradient(circle at 15% 0%, rgba(147, 51, 234, 0.22), transparent 42%),
        radial-gradient(circle at 88% 12%, rgba(192, 132, 252, 0.12), transparent 36%),
        var(--bg);
      color: var(--ink);
      line-height: 1.55;
    }

    /* Top Nav */
    .topbar {
      position: sticky;
      top: 0;
      z-index: 25;
      background: rgba(7, 6, 13, 0.82);
      backdrop-filter: blur(12px);
      border-bottom: 1px solid var(--border);
    }
    .topbar-inner {
      max-width: 1140px;
      margin: 0 auto;
      padding: 12px 20px;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
    }
    .brand {
      color: #fff;
      font-weight: 700;
      font-size: 1.05rem;
      text-decoration: none;
      display: flex;
      align-items: center;
      gap: 9px;
      letter-spacing: 0.01em;
    }
    .brand-pulse {
      width: 10px;
      height: 10px;
      border-radius: 50%;
      background: var(--neon-bright);
      box-shadow: 0 0 12px var(--neon-bright);
    }
    .nav-links {
      display: flex;
      flex-wrap: wrap;
      gap: 4px;
    }
    .nav-links a {
      color: var(--muted);
      text-decoration: none;
      font-size: 0.85rem;
      font-weight: 500;
      padding: 6px 11px;
      border-radius: 8px;
      border: 1px solid transparent;
      transition: all 0.18s ease;
    }
    .nav-links a:hover {
      color: #fff;
      background: var(--neon-soft);
      border-color: var(--border);
    }

    /* Cover Banner */
    .cover {
      position: relative;
      padding: 52px 20px 44px;
      border-bottom: 1px solid var(--border);
      background:
        linear-gradient(145deg, rgba(168, 85, 247, 0.18) 0%, rgba(16, 13, 29, 0.92) 55%, rgba(7, 6, 13, 0.98) 100%);
    }
    .container {
      max-width: 1140px;
      margin: 0 auto;
    }
    .cover-badge {
      display: inline-flex;
      align-items: center;
      gap: 7px;
      padding: 5px 12px;
      border-radius: 999px;
      font-size: 0.76rem;
      font-weight: 600;
      color: var(--neon-bright);
      background: var(--neon-soft);
      border: 1px solid var(--border-bright);
      margin-bottom: 14px;
    }
    .cover h1 {
      margin: 0 0 10px;
      font-size: clamp(1.75rem, 3.6vw, 2.45rem);
      font-weight: 800;
      letter-spacing: -0.025em;
      background: linear-gradient(90deg, #ffffff 0%, #e9d5ff 55%, #c084fc 100%);
      -webkit-background-clip: text;
      -webkit-text-fill-color: transparent;
    }
    .cover p {
      margin: 0 0 24px;
      max-width: 700px;
      color: var(--muted);
      font-size: 0.96rem;
    }
    .cover-actions {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      align-items: center;
    }

    /* Buttons */
    .btn-neon {
      background: linear-gradient(135deg, #9333ea 0%, #c084fc 100%);
      color: #090612;
      border: none;
      border-radius: 9px;
      padding: 10px 16px;
      font-size: 0.88rem;
      font-weight: 700;
      text-decoration: none;
      cursor: pointer;
      box-shadow: 0 0 20px rgba(168, 85, 247, 0.35);
      transition: transform 0.15s ease, box-shadow 0.15s ease;
    }
    .btn-neon:hover {
      transform: translateY(-1px);
      box-shadow: 0 0 28px rgba(192, 132, 252, 0.55);
    }
    .btn-outline {
      background: rgba(23, 18, 41, 0.85);
      color: var(--ink);
      border: 1px solid var(--border);
      border-radius: 9px;
      padding: 9px 14px;
      font-size: 0.86rem;
      font-weight: 600;
      text-decoration: none;
      cursor: pointer;
      transition: border-color 0.18s ease, background 0.18s ease;
    }
    .btn-outline:hover {
      border-color: var(--border-bright);
      background: var(--neon-soft);
    }
    .btn-done {
      background: rgba(168, 85, 247, 0.18);
      color: var(--neon-bright);
      border: 1px solid var(--border-bright);
      border-radius: 7px;
      padding: 5px 11px;
      font-size: 0.78rem;
      font-weight: 700;
      cursor: pointer;
    }
    .btn-done:hover {
      background: var(--neon);
      color: #090612;
    }
    .btn-del {
      background: var(--bad-bg);
      color: var(--bad-text);
      border: 1px solid var(--bad-border);
      border-radius: 7px;
      padding: 5px 10px;
      font-size: 0.78rem;
      font-weight: 700;
      cursor: pointer;
    }
    .btn-del:hover {
      background: rgba(244, 63, 94, 0.28);
    }

    /* Main Layout */
    .main {
      padding: 30px 20px 56px;
    }
    .eyebrow {
      font-size: 0.74rem;
      font-weight: 700;
      letter-spacing: 0.09em;
      text-transform: uppercase;
      color: var(--neon-bright);
      margin-bottom: 4px;
    }

    /* KPI Cards */
    .kpis {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(215px, 1fr));
      gap: 14px;
      margin-bottom: 28px;
    }
    .kpi {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 18px 20px;
      box-shadow: var(--glow);
      transition: border-color 0.2s ease, transform 0.2s ease;
    }
    .kpi:hover {
      border-color: var(--border-bright);
      transform: translateY(-2px);
    }
    .kpi .label { font-size: 0.82rem; color: var(--muted); font-weight: 500; }
    .kpi .val {
      font-size: 1.9rem;
      font-weight: 800;
      margin-top: 4px;
      color: #fff;
    }
    .kpi .hint { font-size: 0.76rem; color: var(--muted); margin-top: 4px; }

    /* Module Cards */
    .card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 22px;
      margin-bottom: 22px;
      box-shadow: var(--glow);
    }
    .card h2 {
      margin: 0 0 16px;
      font-size: 1.15rem;
      font-weight: 700;
      color: #fff;
      padding-bottom: 10px;
      border-bottom: 1px solid var(--border);
    }

    form.row-form {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin-bottom: 16px;
    }
    input, select {
      background: var(--surface-2);
      color: var(--ink);
      border: 1px solid var(--border);
      border-radius: 9px;
      padding: 9px 12px;
      font-size: 0.88rem;
      outline: none;
      transition: border-color 0.18s ease, box-shadow 0.18s ease;
    }
    input::placeholder { color: #7c729e; }
    input:focus, select:focus {
      border-color: var(--neon-bright);
      box-shadow: 0 0 0 3px rgba(168, 85, 247, 0.18);
    }

    /* Tables */
    .table-wrap { overflow-x: auto; }
    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 0.88rem;
    }
    th, td {
      padding: 11px 12px;
      border-bottom: 1px solid rgba(168, 85, 247, 0.14);
      text-align: left;
      vertical-align: middle;
    }
    th {
      background: var(--surface-2);
      color: var(--neon-bright);
      font-size: 0.75rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.05em;
    }
    tr:hover td {
      background: rgba(168, 85, 247, 0.05);
    }

    /* Badges */
    .badge {
      display: inline-block;
      padding: 3px 10px;
      border-radius: 999px;
      font-size: 0.74rem;
      font-weight: 700;
      letter-spacing: 0.02em;
    }
    .ok { background: var(--ok-bg); color: var(--ok-text); border: 1px solid var(--ok-border); }
    .warn { background: var(--warn-bg); color: var(--warn-text); border: 1px solid var(--warn-border); }
    .bad { background: var(--bad-bg); color: var(--bad-text); border: 1px solid var(--bad-border); }

    footer {
      text-align: center;
      color: var(--muted);
      font-size: 0.8rem;
      padding: 14px 20px 30px;
      border-top: 1px solid rgba(168, 85, 247, 0.12);
    }
  </style>
</head>
<body>
  <nav class="topbar">
    <div class="topbar-inner">
      <a class="brand" href="#top"><span class="brand-pulse"></span>OpsGuard</a>
      <div class="nav-links">
        <a href="#dashboard">Overview</a>
        <a href="#operators">Operators</a>
        <a href="#sla">SLA</a>
        <a href="#compliance">Compliance &amp; Exit</a>
        <a href="#risks">Risks</a>
      </div>
    </div>
  </nav>

  <header class="cover" id="top">
    <div class="container">
      <div class="cover-badge">Cloud Outsourcing &amp; Managed Services</div>
      <h1>OpsGuard Governance Portal</h1>
      <p>
        Sleek command workspace for overseeing cloud operators across HR, Procurement, and Finance—tracking
        independent SLAs, verifying compliance and exit readiness, and logging lifecycle risks.
      </p>
      <div class="cover-actions">
        <a class="btn-neon" href="#dashboard">Explore Dashboard</a>
        <a class="btn-outline" href="#operators">+ Add Operator</a>
        <form method="post" action="{{ url_for('reset_demo') }}" style="display:inline">
          <button class="btn-outline" type="submit">Reset Sample Data</button>
        </form>
      </div>
    </div>
  </header>

  <main class="main" id="dashboard">
    <div class="container">
      <div class="eyebrow">Live Telemetry Summary</div>
      <div class="kpis">
        <div class="kpi">
          <div class="label">Active Operators</div>
          <div class="val">{{ operators|length }}</div>
          <div class="hint">Outsourcing &amp; Managed Services</div>
        </div>
        <div class="kpi">
          <div class="label">SLA Breaches</div>
          <div class="val">{{ breach_count }}</div>
          <div class="hint">Actual below agreed target</div>
        </div>
        <div class="kpi">
          <div class="label">Checklist Completed</div>
          <div class="val">{{ done_checks }}/{{ checklists|length }}</div>
          <div class="hint">Compliance &amp; exit readiness</div>
        </div>
        <div class="kpi">
          <div class="label">Logged Risks</div>
          <div class="val">{{ risks|length }}</div>
          <div class="hint">Lifecycle risk register</div>
        </div>
      </div>

      <!-- 1. OPERATORS -->
      <section class="card" id="operators">
        <div class="eyebrow">01 / Service Scope</div>
        <h2>Cloud Operators &amp; Service Scope</h2>
        <form class="row-form" method="post" action="{{ url_for('add_operator') }}">
          <input name="name" placeholder="Operator Name (e.g., WorkdayOps)" required>
          <select name="domain">
            <option>HR</option>
            <option>Procurement</option>
            <option>Finance</option>
            <option>IT Operations</option>
          </select>
          <select name="service_model">
            <option>Outsourcing</option>
            <option>Managed Service</option>
          </select>
          <input name="cloud_platform" placeholder="Cloud (e.g., AWS / Azure)" required>
          <button class="btn-neon" type="submit">Add Operator</button>
        </form>
        <div class="table-wrap">
          <table>
            <thead>
              <tr><th>Operator</th><th>Function</th><th>Model</th><th>Cloud Platform</th><th>Action</th></tr>
            </thead>
            <tbody>
              {% for op in operators %}
              <tr>
                <td><strong>{{ op['name'] }}</strong></td>
                <td>{{ op['domain'] }}</td>
                <td>{{ op['service_model'] }}</td>
                <td>{{ op['cloud_platform'] }}</td>
                <td>
                  <form method="post" action="{{ url_for('delete_operator', op_id=op['id']) }}" style="display:inline">
                    <button class="btn-del" type="submit">Delete</button>
                  </form>
                </td>
              </tr>
              {% endfor %}
            </tbody>
          </table>
        </div>
      </section>

      <!-- 2. SLA MONITORING -->
      <section class="card" id="sla">
        <div class="eyebrow">02 / Performance Oversight</div>
        <h2>Independent SLA Monitoring</h2>
        <form class="row-form" method="post" action="{{ url_for('add_sla') }}">
          <select name="operator_id" required>
            {% for op in operators %}<option value="{{ op['id'] }}">{{ op['name'] }} ({{ op['domain'] }})</option>{% endfor %}
          </select>
          <input name="metric_name" placeholder="Metric (e.g., Payroll Uptime)" required>
          <input name="target_val" type="number" step="0.01" placeholder="Target (e.g., 99.9)" required>
          <input name="actual_val" type="number" step="0.01" placeholder="Actual (e.g., 99.4)" required>
          <input name="unit" value="%" style="width:72px">
          <button class="btn-neon" type="submit">Log SLA</button>
        </form>
        <div class="table-wrap">
          <table>
            <thead>
              <tr><th>Operator</th><th>Metric</th><th>Target</th><th>Actual</th><th>Status</th></tr>
            </thead>
            <tbody>
              {% for s in slas %}
              {% set breached = s['actual_val'] < s['target_val'] %}
              <tr>
                <td>{{ s['op_name'] }}</td>
                <td>{{ s['metric_name'] }}</td>
                <td>{{ s['target_val'] }}{{ s['unit'] }}</td>
                <td>{{ s['actual_val'] }}{{ s['unit'] }}</td>
                <td><span class="badge {{ 'bad' if breached else 'ok' }}">{{ 'BREACH' if breached else 'MET' }}</span></td>
              </tr>
              {% endfor %}
            </tbody>
          </table>
        </div>
      </section>

      <!-- 3. COMPLIANCE & EXIT CHECKLISTS -->
      <section class="card" id="compliance">
        <div class="eyebrow">03 / Assurance &amp; Continuity</div>
        <h2>Compliance &amp; Contracted Exit Checklists</h2>
        <form class="row-form" method="post" action="{{ url_for('add_checklist') }}">
          <select name="operator_id" required>
            {% for op in operators %}<option value="{{ op['id'] }}">{{ op['name'] }} ({{ op['domain'] }})</option>{% endfor %}
          </select>
          <select name="checklist_type">
            <option>Compliance</option>
            <option>Exit Plan</option>
          </select>
          <input name="item_title" placeholder="Requirement (e.g., PDPA Encryption / CSV Export)" style="min-width:260px" required>
          <button class="btn-neon" type="submit">Add Item</button>
        </form>
        <div class="table-wrap">
          <table>
            <thead>
              <tr><th>Operator</th><th>Category</th><th>Requirement</th><th>Status</th><th>Action</th></tr>
            </thead>
            <tbody>
              {% for c in checklists %}
              <tr>
                <td>{{ c['op_name'] }}</td>
                <td>{{ c['checklist_type'] }}</td>
                <td>{{ c['item_title'] }}</td>
                <td><span class="badge {{ 'ok' if c['is_done'] else 'warn' }}">{{ 'Verified' if c['is_done'] else 'Pending' }}</span></td>
                <td>
                  <form method="post" action="{{ url_for('toggle_checklist', item_id=c['id']) }}" style="display:inline">
                    <button class="btn-done" type="submit">{{ 'Undo' if c['is_done'] else 'Mark Done' }}</button>
                  </form>
                </td>
              </tr>
              {% endfor %}
            </tbody>
          </table>
        </div>
      </section>

      <!-- 4. RISK REGISTER -->
      <section class="card" id="risks">
        <div class="eyebrow">04 / Risk Governance</div>
        <h2>Lifecycle Risk Register</h2>
        <form class="row-form" method="post" action="{{ url_for('add_risk') }}">
          <select name="operator_id" required>
            {% for op in operators %}<option value="{{ op['id'] }}">{{ op['name'] }} ({{ op['domain'] }})</option>{% endfor %}
          </select>
          <input name="title" placeholder="Risk Description" required>
          <select name="category">
            <option>Vendor Lock-in</option>
            <option>Privacy &amp; Compliance</option>
            <option>SLA Visibility</option>
            <option>Multi-Cloud Complexity</option>
          </select>
          <select name="severity">
            <option>High</option>
            <option>Medium</option>
            <option>Low</option>
          </select>
          <input name="mitigation" placeholder="Mitigation Strategy" required>
          <button class="btn-neon" type="submit">Add Risk</button>
        </form>
        <div class="table-wrap">
          <table>
            <thead>
              <tr><th>Operator</th><th>Risk</th><th>Category</th><th>Severity</th><th>Mitigation</th></tr>
            </thead>
            <tbody>
              {% for r in risks %}
              <tr>
                <td>{{ r['op_name'] }}</td>
                <td>{{ r['title'] }}</td>
                <td>{{ r['category'] }}</td>
                <td><span class="badge {{ 'bad' if r['severity']=='High' else ('warn' if r['severity']=='Medium' else 'ok') }}">{{ r['severity'] }}</span></td>
                <td>{{ r['mitigation'] }}</td>
              </tr>
              {% endfor %}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  </main>

  <footer>
    OpsGuard &middot; Neon Purple Governance UI &middot; Flask &amp; SQLite
  </footer>
</body>
</html>
"""

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db

def seed_data(conn):
    conn.executemany(
        "INSERT INTO operators (name, domain, service_model, cloud_platform) VALUES (?, ?, ?, ?)",
        [
            ("PeopleCloud HR", "HR", "Outsourcing", "AWS"),
            ("ProcureFlow Asia", "Procurement", "Managed Service", "Microsoft Azure"),
            ("FinLedger Cloud", "Finance", "Outsourcing", "Google Cloud"),
        ],
    )
    conn.executemany(
        "INSERT INTO sla_records (operator_id, metric_name, target_val, actual_val, unit) VALUES (?, ?, ?, ?, ?)",
        [
            (1, "Monthly Payroll Availability", 99.9, 99.95, "%"),
            (2, "PO Approval Uptime", 99.5, 98.8, "%"),
            (3, "Month-End Close Portal Uptime", 99.9, 99.92, "%"),
        ],
    )
    conn.executemany(
        "INSERT INTO checklists (operator_id, checklist_type, item_title, is_done) VALUES (?, ?, ?, ?)",
        [
            (1, "Compliance", "PDPA employee data encryption at rest", 1),
            (2, "Exit Plan", "Standardized JSON/CSV supplier catalog export tested", 0),
            (3, "Exit Plan", "90-day transition support clause signed", 1),
        ],
    )
    conn.executemany(
        "INSERT INTO risks (operator_id, title, category, severity, mitigation) VALUES (?, ?, ?, ?, ?)",
        [
            (2, "Proprietary workflow lock-in during vendor switch", "Vendor Lock-in", "High", "Enforce open API & quarterly data export"),
            (1, "Cross-border HR backup storage", "Privacy & Compliance", "Medium", "Restrict storage region to Singapore/Malaysia"),
        ],
    )

def init_db():
    conn = sqlite3.connect(DATABASE)
    conn.executescript(SCHEMA_SQL)
    cur = conn.execute("SELECT COUNT(*) FROM operators")
    if cur.fetchone()[0] == 0:
        seed_data(conn)
    conn.commit()
    conn.close()

@app.teardown_appcontext
def close_db(error):
    db = g.pop("db", None)
    if db is not None:
        db.close()

@app.route("/")
def index():
    db = get_db()
    operators = db.execute("SELECT * FROM operators ORDER BY id DESC").fetchall()
    slas = db.execute("SELECT s.*, o.name AS op_name FROM sla_records s JOIN operators o ON s.operator_id = o.id ORDER BY s.id DESC").fetchall()
    checklists = db.execute("SELECT c.*, o.name AS op_name FROM checklists c JOIN operators o ON c.operator_id = o.id ORDER BY c.id DESC").fetchall()
    risks = db.execute("SELECT r.*, o.name AS op_name FROM risks r JOIN operators o ON r.operator_id = o.id ORDER BY r.id DESC").fetchall()
    breach_count = sum(1 for s in slas if s["actual_val"] < s["target_val"])
    done_checks = sum(1 for c in checklists if c["is_done"] == 1)
    return render_template_string(
        HTML_TEMPLATE,
        operators=operators,
        slas=slas,
        checklists=checklists,
        risks=risks,
        breach_count=breach_count,
        done_checks=done_checks,
    )

@app.post("/reset-demo")
def reset_demo():
    db = get_db()
    db.execute("DELETE FROM risks")
    db.execute("DELETE FROM checklists")
    db.execute("DELETE FROM sla_records")
    db.execute("DELETE FROM operators")
    db.execute("DELETE FROM sqlite_sequence WHERE name IN ('operators', 'sla_records', 'checklists', 'risks')")
    seed_data(db)
    db.commit()
    return redirect(url_for("index"))

@app.post("/operators")
def add_operator():
    db = get_db()
    db.execute(
        "INSERT INTO operators (name, domain, service_model, cloud_platform) VALUES (?, ?, ?, ?)",
        (request.form["name"].strip(), request.form["domain"], request.form["service_model"], request.form["cloud_platform"].strip()),
    )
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
    db.execute(
        "INSERT INTO sla_records (operator_id, metric_name, target_val, actual_val, unit) VALUES (?, ?, ?, ?, ?)",
        (int(request.form["operator_id"]), request.form["metric_name"].strip(), float(request.form["target_val"]), float(request.form["actual_val"]), request.form.get("unit", "%").strip() or "%"),
    )
    db.commit()
    return redirect(url_for("index"))

@app.post("/checklists")
def add_checklist():
    db = get_db()
    db.execute(
        "INSERT INTO checklists (operator_id, checklist_type, item_title) VALUES (?, ?, ?)",
        (int(request.form["operator_id"]), request.form["checklist_type"], request.form["item_title"].strip()),
    )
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
    db.execute(
        "INSERT INTO risks (operator_id, title, category, severity, mitigation) VALUES (?, ?, ?, ?, ?)",
        (int(request.form["operator_id"]), request.form["title"].strip(), request.form["category"], request.form["severity"], request.form["mitigation"].strip()),
    )
    db.commit()
    return redirect(url_for("index"))

init_db()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)
