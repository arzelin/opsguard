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
  <title>OpsGuard — Cloud Outsourcing Governance</title>
  <style>
    :root { --bg: #f6f8fa; --card: #ffffff; --border: #d0d7de; --primary: #0969da; --text: #1f2328; --muted: #59636e; }
    body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: var(--bg); color: var(--text); margin: 0; padding: 24px; }
    .container { max-width: 1100px; margin: 0 auto; }
    header { background: #161b22; color: #fff; padding: 20px 24px; border-radius: 10px; margin-bottom: 20px; }
    header h1 { margin: 0 0 6px; font-size: 1.6rem; }
    header p { margin: 0; color: #c9d1d9; font-size: 0.95rem; }
    .stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 14px; margin-bottom: 24px; }
    .stat-card { background: var(--card); border: 1px solid var(--border); border-radius: 8px; padding: 16px; }
    .stat-card .label { font-size: 0.85rem; color: var(--muted); }
    .stat-card .val { font-size: 1.7rem; font-weight: 700; margin-top: 4px; }
    section { background: var(--card); border: 1px solid var(--border); border-radius: 8px; padding: 20px; margin-bottom: 20px; }
    h2 { margin: 0 0 14px; font-size: 1.15rem; border-bottom: 1px solid var(--border); padding-bottom: 8px; }
    form.row { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 16px; }
    input, select, button { padding: 8px 10px; border: 1px solid var(--border); border-radius: 6px; font-size: 0.9rem; }
    button { background: var(--primary); color: #fff; border: none; cursor: pointer; font-weight: 600; }
    button:hover { opacity: 0.92; }
    button.btn-sm { padding: 4px 10px; font-size: 0.8rem; background: #2da44e; }
    button.btn-del { padding: 4px 8px; font-size: 0.8rem; background: #cf222e; }
    table { width: 100%; border-collapse: collapse; font-size: 0.9rem; }
    th, td { border-bottom: 1px solid var(--border); padding: 10px 8px; text-align: left; }
    th { background: #f6f8fa; font-weight: 600; }
    .badge { display: inline-block; padding: 2px 8px; border-radius: 12px; font-size: 0.78rem; font-weight: 600; }
    .ok { background: #dafbe1; color: #116329; }
    .breach { background: #ffebe9; color: #82071e; }
    .warn { background: #fff8c5; color: #6f4e00; }
  </style>
</head>
<body>
<div class="container">
  <header>
    <h1>OpsGuard</h1>
    <p>Governance &amp; Oversight Portal for Cloud Outsourcing &amp; Managed Services (HR, Procurement, Finance)</p>
  </header>

  <div class="stats">
    <div class="stat-card"><div class="label">Active Operators</div><div class="val">{{ operators|length }}</div></div>
    <div class="stat-card"><div class="label">SLA Breaches</div><div class="val">{{ breach_count }}</div></div>
    <div class="stat-card"><div class="label">Checklist Completed</div><div class="val">{{ done_checks }}/{{ checklists|length }}</div></div>
    <div class="stat-card"><div class="label">Logged Risks</div><div class="val">{{ risks|length }}</div></div>
  </div>

  <!-- 1. OPERATORS -->
  <section>
    <h2>1. Cloud Operators &amp; Service Scope</h2>
    <form class="row" method="post" action="{{ url_for('add_operator') }}">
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
      <button type="submit">Add Operator</button>
    </form>
    <table>
      <tr><th>Operator</th><th>Function</th><th>Model</th><th>Cloud Platform</th><th>Action</th></tr>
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
    </table>
  </section>

  <!-- 2. SLA MONITORING -->
  <section>
    <h2>2. Independent SLA Monitoring</h2>
    <form class="row" method="post" action="{{ url_for('add_sla') }}">
      <select name="operator_id" required>
        {% for op in operators %}<option value="{{ op['id'] }}">{{ op['name'] }} ({{ op['domain'] }})</option>{% endfor %}
      </select>
      <input name="metric_name" placeholder="Metric (e.g., Payroll Uptime)" required>
      <input name="target_val" type="number" step="0.01" placeholder="Target (e.g., 99.9)" required>
      <input name="actual_val" type="number" step="0.01" placeholder="Actual (e.g., 99.4)" required>
      <input name="unit" value="%" style="width:65px">
      <button type="submit">Log SLA</button>
    </form>
    <table>
      <tr><th>Operator</th><th>Metric</th><th>Target</th><th>Actual</th><th>Status</th></tr>
      {% for s in slas %}
      {% set breached = s['actual_val'] < s['target_val'] %}
      <tr>
        <td>{{ s['op_name'] }}</td>
        <td>{{ s['metric_name'] }}</td>
        <td>{{ s['target_val'] }}{{ s['unit'] }}</td>
        <td>{{ s['actual_val'] }}{{ s['unit'] }}</td>
        <td><span class="badge {{ 'breach' if breached else 'ok' }}">{{ 'BREACH' if breached else 'MET' }}</span></td>
      </tr>
      {% endfor %}
    </table>
  </section>

  <!-- 3. COMPLIANCE & EXIT CHECKLISTS -->
  <section>
    <h2>3. Compliance &amp; Contracted Exit Checklists</h2>
    <form class="row" method="post" action="{{ url_for('add_checklist') }}">
      <select name="operator_id" required>
        {% for op in operators %}<option value="{{ op['id'] }}">{{ op['name'] }} ({{ op['domain'] }})</option>{% endfor %}
      </select>
      <select name="checklist_type">
        <option>Compliance</option>
        <option>Exit Plan</option>
      </select>
      <input name="item_title" placeholder="Checklist Item (e.g., PDPA Data Encryption / CSV Data Export)" style="min-width:280px" required>
      <button type="submit">Add Item</button>
    </form>
    <table>
      <tr><th>Operator</th><th>Category</th><th>Requirement</th><th>Status</th><th>Toggle</th></tr>
      {% for c in checklists %}
      <tr>
        <td>{{ c['op_name'] }}</td>
        <td>{{ c['checklist_type'] }}</td>
        <td>{{ c['item_title'] }}</td>
        <td><span class="badge {{ 'ok' if c['is_done'] else 'warn' }}">{{ 'Verified' if c['is_done'] else 'Pending' }}</span></td>
        <td>
          <form method="post" action="{{ url_for('toggle_checklist', item_id=c['id']) }}" style="display:inline">
            <button class="btn-sm" type="submit">{{ 'Undo' if c['is_done'] else 'Mark Done' }}</button>
          </form>
        </td>
      </tr>
      {% endfor %}
    </table>
  </section>

  <!-- 4. RISK REGISTER -->
  <section>
    <h2>4. Lifecycle Risk Register</h2>
    <form class="row" method="post" action="{{ url_for('add_risk') }}">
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
      <button type="submit">Add Risk</button>
    </form>
    <table>
      <tr><th>Operator</th><th>Risk</th><th>Category</th><th>Severity</th><th>Mitigation</th></tr>
      {% for r in risks %}
      <tr>
        <td>{{ r['op_name'] }}</td>
        <td>{{ r['title'] }}</td>
        <td>{{ r['category'] }}</td>
        <td><span class="badge {{ 'breach' if r['severity']=='High' else ('warn' if r['severity']=='Medium' else 'ok') }}">{{ r['severity'] }}</span></td>
        <td>{{ r['mitigation'] }}</td>
      </tr>
      {% endfor %}
    </table>
  </section>
</div>
</body>
</html>
"""

def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db

def init_db():
    conn = sqlite3.connect(DATABASE)
    conn.executescript(SCHEMA_SQL)
    cur = conn.execute("SELECT COUNT(*) FROM operators")
    if cur.fetchone()[0] == 0:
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
