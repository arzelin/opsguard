import csv
import io
import os
from flask import Flask, Response, jsonify, render_template_string, request
from flask_cors import CORS
import mysql.connector
from mysql.connector import Error

app = Flask(__name__)
CORS(app)

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "127.0.0.1"),
    "user": os.getenv("DB_USER", "root"),
    "password": os.getenv("DB_PASSWORD", ""),
    "database": os.getenv("DB_NAME", "opsguard"),
    "port": int(os.getenv("DB_PORT", "3306")),
}

TABLES = {
    "operators": {
        "table": "cloud_operators",
        "fields": [
            "name", "department", "outsourcing_type", "cloud_platform",
            "service_description", "contact", "status",
        ],
        "required": ["name", "department", "cloud_platform"],
    },
    "sla": {
        "table": "sla_records",
        "fields": [
            "operator_id", "target_uptime", "target_response_ms",
            "total_checks", "successful_checks", "avg_response_ms",
        ],
        "required": [
            "operator_id", "target_uptime", "target_response_ms",
            "total_checks", "successful_checks", "avg_response_ms",
        ],
    },
    "compliance": {
        "table": "compliance_checklists",
        "fields": ["operator_id", "control_name", "status", "notes"],
        "required": ["operator_id", "control_name", "status"],
    },
    "exits": {
        "table": "exit_checklists",
        "fields": ["operator_id", "item_name", "status", "notes"],
        "required": ["operator_id", "item_name", "status"],
    },
    "risks": {
        "table": "risk_register",
        "fields": [
            "operator_id", "category", "description", "stage",
            "likelihood", "impact", "owner", "mitigation",
        ],
        "required": ["category", "description", "stage", "likelihood", "impact"],
    },
}


def get_connection():
    try:
        return mysql.connector.connect(**DB_CONFIG)
    except Error as exc:
        raise RuntimeError(
            "Cannot connect to MySQL. Check that MySQL is running and DB env vars are correct. "
            f"Details: {exc}"
        )


def init_db():
    conn = get_connection()
    cur = conn.cursor()
    statements = [
        """CREATE TABLE IF NOT EXISTS cloud_operators (
            id INT AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(150) NOT NULL,
            department VARCHAR(50) NOT NULL,
            outsourcing_type VARCHAR(100),
            cloud_platform VARCHAR(100) NOT NULL,
            service_description TEXT,
            contact VARCHAR(150),
            status VARCHAR(30) DEFAULT 'Active',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""",
        """CREATE TABLE IF NOT EXISTS sla_records (
            id INT AUTO_INCREMENT PRIMARY KEY,
            operator_id INT NOT NULL,
            target_uptime DECIMAL(6,2) NOT NULL,
            target_response_ms DECIMAL(10,2) NOT NULL,
            total_checks INT NOT NULL,
            successful_checks INT NOT NULL,
            avg_response_ms DECIMAL(10,2) NOT NULL,
            actual_uptime DECIMAL(6,2) NOT NULL,
            sla_status VARCHAR(20) NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (operator_id) REFERENCES cloud_operators(id) ON DELETE CASCADE
        )""",
        """CREATE TABLE IF NOT EXISTS compliance_checklists (
            id INT AUTO_INCREMENT PRIMARY KEY,
            operator_id INT NOT NULL,
            control_name VARCHAR(180) NOT NULL,
            status VARCHAR(30) DEFAULT 'Pending',
            notes TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (operator_id) REFERENCES cloud_operators(id) ON DELETE CASCADE
        )""",
        """CREATE TABLE IF NOT EXISTS exit_checklists (
            id INT AUTO_INCREMENT PRIMARY KEY,
            operator_id INT NOT NULL,
            item_name VARCHAR(180) NOT NULL,
            status VARCHAR(30) DEFAULT 'Pending',
            notes TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (operator_id) REFERENCES cloud_operators(id) ON DELETE CASCADE
        )""",
        """CREATE TABLE IF NOT EXISTS risk_register (
            id INT AUTO_INCREMENT PRIMARY KEY,
            operator_id INT NULL,
            category VARCHAR(100) NOT NULL,
            description TEXT NOT NULL,
            stage VARCHAR(50) NOT NULL,
            likelihood INT NOT NULL,
            impact INT NOT NULL,
            risk_score INT NOT NULL,
            risk_level VARCHAR(20) NOT NULL,
            owner VARCHAR(120),
            mitigation TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (operator_id) REFERENCES cloud_operators(id) ON DELETE SET NULL
        )""",
        """CREATE TABLE IF NOT EXISTS activity_logs (
            id INT AUTO_INCREMENT PRIMARY KEY,
            activity VARCHAR(255) NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )""",
    ]
    for sql in statements:
        cur.execute(sql)
    conn.commit()
    cur.close()
    conn.close()


def respond_error(message, status=400):
    return jsonify({"success": False, "error": message}), status


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>OpsGuard | Cloud Governance Portal</title>
  <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
    :root{--bg:#100d18;--panel:#191326;--card:#211a30;--card2:#281f39;--purple:#9333ea;--purple2:#a855f7;--text:#f8f7fb;--muted:#a9a1b8;--line:#342a45;--green:#34d399;--orange:#fbbf24;--red:#fb7185}
    *{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font-family:Inter,Arial,sans-serif;font-size:14px}.layout{display:flex;min-height:100vh}.sidebar{width:245px;background:#171121;border-right:1px solid var(--line);padding:26px 16px;display:flex;flex-direction:column;flex-shrink:0}.brand{font-size:22px;font-weight:800;display:flex;align-items:center;gap:10px;margin:0 8px 45px}.brand-icon{display:grid;place-items:center;width:34px;height:34px;border-radius:11px;background:linear-gradient(135deg,#9333ea,#c084fc);font-size:22px}.side-label,.eyebrow{font-size:10px;letter-spacing:1.4px;color:#8f83a5;font-weight:700}.side-label{margin:0 10px 12px}.sidebar nav{display:grid;gap:7px}.nav-item{border:0;background:transparent;color:#b9b0c8;text-align:left;padding:13px 12px;border-radius:10px;font:500 13px Inter;cursor:pointer;display:flex;gap:12px;align-items:center}.nav-item:hover,.nav-item.active{background:#302044;color:#fff}.nav-item.active{box-shadow:inset 3px 0 var(--purple2)}.sidebar-bottom{margin-top:auto;padding:16px 8px 0;color:var(--muted);font-size:11px}.status-dot,.online i{display:inline-block;width:7px;height:7px;border-radius:50%;background:var(--green);margin-right:7px}.main{min-width:0;flex:1;padding:0 34px;display:flex;flex-direction:column}.topbar{min-height:112px;border-bottom:1px solid var(--line);display:flex;justify-content:space-between;align-items:center}.topbar h1{font-size:25px;margin:6px 0 0}.eyebrow{margin:0}.top-right{display:flex;align-items:center;gap:18px}.online{font-size:11px;color:var(--muted)}.avatar{width:35px;height:35px;border-radius:50%;display:grid;place-items:center;background:#38244f;color:#d9b8ff;font-weight:700}.content{padding:27px 0 40px;flex:1}.loading{color:var(--muted);padding:30px}.page-intro{display:flex;justify-content:space-between;align-items:center;gap:20px;margin-bottom:22px}.page-intro p{color:var(--muted);margin:7px 0 0}.page-intro h2{font-size:18px;margin:0}.stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:15px;margin-bottom:20px}.stat,.panel{background:var(--card);border:1px solid var(--line);border-radius:14px}.stat{padding:19px}.stat-top{display:flex;justify-content:space-between;color:var(--muted);font-size:12px}.stat-value{font-size:28px;font-weight:800;margin:15px 0 5px}.stat-note{font-size:11px;color:var(--muted)}.stat-icon{width:32px;height:32px;border-radius:9px;background:#38234f;color:#d8b4fe;display:grid;place-items:center}.grid-two{display:grid;grid-template-columns:1.25fr 1fr;gap:16px}.panel{padding:19px;margin-bottom:16px;min-width:0}.panel-head{display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;gap:12px}.panel h3{font-size:14px;margin:0}.muted{color:var(--muted)}.small{font-size:11px}.table-wrap{overflow-x:auto}table{border-collapse:collapse;width:100%;white-space:nowrap}th{text-align:left;color:#9389a4;font-size:10px;text-transform:uppercase;letter-spacing:.8px;font-weight:600;padding:12px 10px;border-bottom:1px solid var(--line)}td{padding:13px 10px;border-bottom:1px solid #30263e;font-size:12px;color:#e5e0eb}tr:last-child td{border-bottom:0}.badge{display:inline-block;padding:5px 9px;border-radius:20px;font-size:10px;font-weight:700;background:#383044;color:#ddd}.badge.success{background:#123b32;color:#6ee7b7}.badge.warning{background:#473719;color:#fcd34d}.badge.danger{background:#482330;color:#fda4af}.badge.neutral{background:#383044;color:#c4b5fd}.btn{border:0;border-radius:9px;padding:10px 14px;font:600 12px Inter;cursor:pointer;text-decoration:none;display:inline-flex;align-items:center;gap:6px}.btn-primary{background:var(--purple);color:white}.btn-primary:hover{background:#7e22ce}.btn-ghost{background:#30263e;color:#d8d0e3}.btn-ghost:hover{background:#3d304e}.btn-danger{background:#512536;color:#fda4af}.btn-sm{padding:7px 10px;font-size:11px}.actions{display:flex;gap:6px}.progress{height:7px;background:#3a3047;border-radius:9px;overflow:hidden;min-width:100px}.progress span{display:block;height:100%;background:linear-gradient(90deg,#9333ea,#c084fc);border-radius:9px}.empty{padding:25px;text-align:center;color:var(--muted)}.search{background:#171121;border:1px solid var(--line);border-radius:8px;color:white;padding:10px 12px;outline:none;min-width:190px}.toolbar{display:flex;gap:9px;align-items:center;flex-wrap:wrap}.form-grid{display:grid;grid-template-columns:1fr 1fr;gap:13px;padding:10px 0 20px}.field{display:flex;flex-direction:column;gap:7px}.field.full{grid-column:1/-1}.field label{font-size:11px;color:#b9b0c8}.field input,.field select,.field textarea{width:100%;background:#171121;border:1px solid #453755;border-radius:8px;padding:11px;color:#fff;font:12px Inter;outline:none}.field textarea{min-height:75px;resize:vertical}.field input:focus,.field select:focus,.field textarea:focus{border-color:var(--purple2)}.modal{background:#211a30;color:white;border:1px solid #514064;border-radius:16px;width:min(620px,calc(100% - 30px));padding:22px}.modal::backdrop{background:#08050dcc}.modal-head{display:flex;justify-content:space-between;align-items:flex-start}.modal-head h2{font-size:19px;margin:7px 0}.icon-btn{background:transparent;border:0;color:#b9b0c8;font-size:18px;cursor:pointer}.modal-actions{display:flex;justify-content:flex-end;gap:8px;border-top:1px solid var(--line);padding-top:15px}.toast{position:fixed;right:25px;bottom:25px;background:#2a2140;border:1px solid #59436e;color:white;padding:13px 18px;border-radius:10px;display:none;z-index:10;box-shadow:0 8px 30px #0006}.toast.show{display:block}.info-card{padding:17px;border:1px solid var(--line);border-radius:12px;background:#1b1527}.info-card h4{margin:0 0 8px}.info-card p{color:var(--muted);line-height:1.65;font-size:12px;margin:0}.info-grid{display:grid;grid-template-columns:repeat(2,1fr);gap:13px}.bar-row{display:grid;grid-template-columns:140px 1fr 45px;gap:10px;align-items:center;margin:14px 0;font-size:11px;color:var(--muted)}footer{border-top:1px solid var(--line);padding:16px 0;color:#8f849e;font-size:10px;display:flex;justify-content:space-between}
    @media(max-width:1000px){.stats{grid-template-columns:repeat(2,1fr)}.grid-two{grid-template-columns:1fr}.sidebar{width:210px}.main{padding:0 22px}}
    @media(max-width:650px){.layout{display:block}.sidebar{width:100%;padding:15px;position:relative}.brand{margin:0 0 15px}.sidebar nav{display:flex;overflow-x:auto}.nav-item{white-space:nowrap;padding:10px}.side-label,.sidebar-bottom{display:none}.main{padding:0 15px}.topbar{min-height:90px}.topbar h1{font-size:21px}.online{display:none}.stats{grid-template-columns:1fr 1fr;gap:9px}.stat{padding:13px}.stat-value{font-size:23px}.page-intro{align-items:flex-start;flex-direction:column}.toolbar{width:100%;flex-wrap:wrap}.search{flex:1;min-width:0}.form-grid,.info-grid{grid-template-columns:1fr}.field.full{grid-column:auto}footer{gap:10px;flex-direction:column}}
  </style>
</head>
<body>
  <div class="layout">
    <aside class="sidebar">
      <div class="brand"><span class="brand-icon">⬡</span><span>OpsGuard</span></div>
      <p class="side-label">WORKSPACE</p>
      <nav id="navigation">
        <button class="nav-item active" data-page="dashboard">▦ <span>Dashboard</span></button>
        <button class="nav-item" data-page="operators">☁ <span>Cloud Operators</span></button>
        <button class="nav-item" data-page="sla">◷ <span>SLA Monitoring</span></button>
        <button class="nav-item" data-page="compliance">✓ <span>Compliance</span></button>
        <button class="nav-item" data-page="exits">⇥ <span>Exit Plans</span></button>
        <button class="nav-item" data-page="risks">⚑ <span>Risk Register</span></button>
        <button class="nav-item" data-page="sdg">♧ <span>SDG 12 Sustainability</span></button>
      </nav>
      <div class="sidebar-bottom"><span class="status-dot"></span> Prototype environment</div>
    </aside>

    <main class="main">
      <header class="topbar">
        <div><p class="eyebrow">CLOUD OUTSOURCING & MANAGED SERVICES</p><h1 id="page-title">Dashboard</h1></div>
        <div class="top-right"><span class="online"><i></i> System online</span><div class="avatar">OG</div></div>
      </header>
      <section id="page-content" class="content">
        <div class="loading">Loading OpsGuard...</div>
      </section>
      <footer>OpsGuard Governance Portal <span>University project prototype · SDG 12</span></footer>
    </main>
  </div>
  <div id="toast" class="toast"></div>
  <dialog id="record-dialog" class="modal">
    <form id="record-form">
      <div class="modal-head"><div><p class="eyebrow">RECORD MANAGEMENT</p><h2 id="modal-title">Add record</h2></div><button type="button" class="icon-btn" id="close-modal">✕</button></div>
      <div id="form-fields" class="form-grid"></div>
      <div class="modal-actions"><button type="button" class="btn btn-ghost" id="cancel-modal">Cancel</button><button class="btn btn-primary" type="submit">Save record</button></div>
    </form>
  </dialog>
  <script>
    const API = "/api";
    const content = document.getElementById("page-content");
    const titleEl = document.getElementById("page-title");
    const dialog = document.getElementById("record-dialog");
    const form = document.getElementById("record-form");
    const fieldsEl = document.getElementById("form-fields");
    let currentPage = "dashboard";
    let editingId = null;
    let operatorCache = [];

    const configs = {
      operators: {title:"Cloud Operators", endpoint:"operators", fields:[
        ["name","Operator name","text",true],["department","Department","select",true,["HR","Finance","Procurement"]],
        ["outsourcing_type","Outsourcing type","text"],["cloud_platform","Cloud platform","text",true],
        ["service_description","Service description","textarea"],["contact","Contact information","text"],["status","Status","select",false,["Active","Inactive"]]
      ], columns:["name","department","outsourcing_type","cloud_platform","status"]},
      sla: {title:"SLA Monitoring",endpoint:"sla",fields:[
        ["operator_id","Cloud operator","operator",true],["target_uptime","Target uptime (%)","number",true],
        ["target_response_ms","Target response time (ms)","number",true],["total_checks","Total checks","number",true],
        ["successful_checks","Successful checks","number",true],["avg_response_ms","Average response time (ms)","number",true]
      ],columns:["operator_id","target_uptime","actual_uptime","target_response_ms","avg_response_ms","sla_status"]},
      compliance:{title:"Compliance Checklist",endpoint:"compliance",fields:[
        ["operator_id","Cloud operator","operator",true],["control_name","Control name","text",true],
        ["status","Status","select",true,["Passed","Pending"]],["notes","Notes","textarea"]
      ],columns:["operator_id","control_name","status","notes"]},
      exits:{title:"Exit Plans",endpoint:"exits",fields:[
        ["operator_id","Cloud operator","operator",true],["item_name","Exit checklist item","text",true],
        ["status","Status","select",true,["Completed","Pending"]],["notes","Notes","textarea"]
      ],columns:["operator_id","item_name","status","notes"]},
      risks:{title:"Risk Register",endpoint:"risks",fields:[
        ["operator_id","Cloud operator (optional)","operator"],["category","Risk category","select",true,["Vendor Lock-in","Privacy and Compliance","Service Level","Multi-Cloud Complexity","Weak Risk Governance"]],
        ["description","Risk description","textarea",true],["stage","Lifecycle stage","select",true,["Assessment","Contracting","Operation","Review","Exit"]],
        ["likelihood","Likelihood (1–5)","number",true],["impact","Impact (1–5)","number",true],
        ["owner","Risk owner","text"],["mitigation","Mitigation / action","textarea"]
      ],columns:["category","description","stage","likelihood","impact","risk_score","risk_level","owner"]}
    };

    async function api(path, options={}) {
      const res = await fetch(`${API}${path}`, {headers:{"Content-Type":"application/json"}, ...options});
      const data = await res.json().catch(()=>({}));
      if (!res.ok) throw new Error(data.error || "Request failed");
      return data;
    }
    function toast(message){const el=document.getElementById("toast");el.textContent=message;el.classList.add("show");setTimeout(()=>el.classList.remove("show"),2800)}
    function esc(v){return String(v ?? "").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}
    function badge(v){let c=["MET","Passed","Completed","Active","Low"].includes(v)?"success":["BREACHED","High","Inactive"].includes(v)?"danger":["Pending","Medium"].includes(v)?"warning":"neutral";return `<span class="badge ${c}">${esc(v)}</span>`}
    function operatorName(id){const op=operatorCache.find(x=>String(x.id)===String(id));return op?op.name:`Operator #${id}`}
    function pageIntro(title,desc,button=""){return `<div class="page-intro"><div><h2>${title}</h2><p>${desc}</p></div>${button}</div>`}
    function stat(label,value,note,icon){return `<div class="stat"><div class="stat-top"><span>${label}</span><span class="stat-icon">${icon}</span></div><div class="stat-value">${value}</div><div class="stat-note">${note}</div></div>`}
    function tableHtml(rows,columns,resource){
      if(!rows.length)return `<div class="empty">No records yet. Select “Add record” to create your first entry.</div>`;
      const headers=columns.map(c=>`<th>${c.replaceAll("_"," ")}</th>`).join("");
      const body=rows.map(r=>`<tr>${columns.map(c=>{let v=r[c];if(c==="operator_id")v=operatorName(v);if(c==="status"||c==="sla_status"||c==="risk_level")v=badge(v);else if(c==="actual_uptime")v=`${esc(v)}%`;else v=esc(v);return `<td>${v??"—"}</td>`}).join("")}<td><div class="actions"><button class="btn btn-ghost btn-sm" data-edit="${r.id}" data-resource="${resource}">Edit</button><button class="btn btn-danger btn-sm" data-delete="${r.id}" data-resource="${resource}">Delete</button></div></td></tr>`).join("");
      return `<div class="table-wrap"><table><thead><tr>${headers}<th>Actions</th></tr></thead><tbody>${body}</tbody></table></div>`;
    }
    async function loadOperators(){operatorCache=await api("/operators");}
    async function renderDashboard(){
      const d=await api("/dashboard");const ops=await api("/operators");operatorCache=ops;
      content.innerHTML=`${pageIntro("Governance overview","Monitor cloud outsourcing performance, compliance and operational risks.")}
      <div class="stats">
      ${stat("Cloud Operators",d.operators,"Registered service providers","☁")}
      ${stat("SLA Compliance",d.sla_compliance+"%","Records meeting SLA targets","◷")}
      ${stat("Compliance Score",d.compliance_score+"%","Controls passed","✓")}
      ${stat("Exit Readiness",d.exit_readiness+"%","Exit checklist completed","⇥")}
      </div>
      <div class="grid-two">
      <div class="panel"><div class="panel-head"><h3>Cloud Operators</h3><span class="muted small">${ops.length} providers</span></div>
      ${ops.length?`<div class="table-wrap"><table><thead><tr><th>Operator</th><th>Department</th><th>Platform</th><th>Status</th></tr></thead><tbody>${ops.map(o=>`<tr><td><b>${esc(o.name)}</b></td><td>${esc(o.department)}</td><td>${esc(o.cloud_platform)}</td><td>${badge(o.status)}</td></tr>`).join("")}</tbody></table></div>`:'<div class="empty">No operators added yet.</div>'}</div>
      <div class="panel"><div class="panel-head"><h3>Risk overview</h3><span class="badge danger">${d.high_risks} high risks</span></div>
      <div class="stat-value">${d.total_risks}</div><div class="muted small">Total risks recorded in the risk register</div>
      <div class="bar-row"><span>High risk</span><div class="progress"><span style="width:${d.total_risks?d.high_risks/d.total_risks*100:0}%"></span></div><b>${d.high_risks}</b></div>
      <div class="info-card"><h4>Governance reminder</h4><p>Review provider performance, compliance controls and exit readiness regularly. SLA monitoring results can also support lifecycle risk reviews.</p></div></div>
      </div>`;
    }
    async function renderResource(resource){
      const cfg=configs[resource];const rows=await api(`/${cfg.endpoint}`);
      content.innerHTML=`${pageIntro(cfg.title,resourceDescription(resource),`<div class="toolbar"><input id="table-search" class="search" placeholder="Search records..."><a class="btn btn-ghost" href="${API}/${cfg.endpoint}/export">⬇ Export CSV</a><button class="btn btn-primary" id="add-record">＋ Add record</button></div>`)}
      <div class="panel"><div class="panel-head"><h3>${cfg.title} records</h3><span class="muted small">${rows.length} records</span></div><div id="table-area">${tableHtml(rows,cfg.columns,resource)}</div></div>`;
      document.getElementById("add-record").onclick=()=>openForm(resource);
      document.getElementById("table-search").addEventListener("input",e=>{const q=e.target.value.toLowerCase();const filtered=rows.filter(r=>JSON.stringify(r).toLowerCase().includes(q));document.getElementById("table-area").innerHTML=tableHtml(filtered,cfg.columns,resource)});
      content.querySelectorAll("[data-edit]").forEach(b=>b.onclick=()=>{const row=rows.find(r=>r.id==b.dataset.edit);openForm(resource,row)});
      content.querySelectorAll("[data-delete]").forEach(b=>b.onclick=()=>deleteRecord(resource,b.dataset.delete));
    }
    function resourceDescription(r){return ({operators:"Register and manage external cloud service providers.",sla:"Measure uptime and response time against agreed service-level targets.",compliance:"Track security and compliance controls for each cloud operator.",exits:"Prepare a structured exit plan before changing cloud service providers.",risks:"Identify, score and monitor risks throughout the outsourcing lifecycle."})[r]}
    async function openForm(resource,row=null){
      const cfg=configs[resource];editingId=row?.id??null;document.getElementById("modal-title").textContent=editingId?"Edit record":`Add ${cfg.title.toLowerCase()} record`;
      fieldsEl.innerHTML="";
      for(const f of cfg.fields){
        const [name,label,type,required,options]=f;let input="";
        if(type==="select"){input=`<select name="${name}" ${required?"required":""}>${(options||[]).map(o=>`<option value="${esc(o)}">${esc(o)}</option>`).join("")}</select>`}
        else if(type==="operator"){input=`<select name="${name}" ${required?"required":""}><option value="">Select operator</option>${operatorCache.map(o=>`<option value="${o.id}">${esc(o.name)}</option>`).join("")}</select>`}
        else if(type==="textarea")input=`<textarea name="${name}">${esc(row?.[name]??"")}</textarea>`;
        else input=`<input name="${name}" type="${type}" ${required?"required":""} ${type==="number"?(name==="likelihood"||name==="impact"?'min="1" max="5" step="1"':'min="0" step="any"'):""} value="${esc(row?.[name]??"")}">`;
        fieldsEl.insertAdjacentHTML("beforeend",`<div class="field ${type==="textarea"?"full":""}"><label>${label}${required?" *":""}</label>${input}</div>`);
      }
      if(row){for(const [k,v] of Object.entries(row)){const el=form.elements[k];if(el)el.value=v??""}}
      dialog.showModal();
    }
    async function deleteRecord(resource,id){if(!confirm("Are you sure you want to delete this record?"))return;try{await api(`/${configs[resource].endpoint}/${id}`,{method:"DELETE"});toast("Record deleted");await render()}catch(e){toast(e.message)}}
    async function renderSDG(){
      content.innerHTML=`${pageIntro("SDG 12 · Responsible Consumption and Production","OpsGuard supports Target 12.2: efficient and sustainable use of natural resources, including energy.")}
      <div class="panel"><div class="panel-head"><h3>How OpsGuard supports sustainability</h3><span class="badge success">Target 12.2</span></div><div class="info-grid">
      <div class="info-card"><h4>Resource optimization</h4><p>Monitoring service performance and utilization can help organizations identify oversized or underused cloud resources.</p></div>
      <div class="info-card"><h4>Portable cloud design</h4><p>Portable workloads make it easier to move services to a better-matched platform without keeping full duplicate environments running.</p></div>
      <div class="info-card"><h4>Reduced duplication</h4><p>Planned provider exits can reduce long periods of parallel operation and unnecessary stored data copies.</p></div>
      <div class="info-card"><h4>Shared infrastructure</h4><p>Virtualization and shared cloud infrastructure can improve hardware utilization compared with separate underused physical servers.</p></div>
      </div></div>
      <div class="panel"><h3>Important note</h3><p class="muted">This prototype provides governance guidance. It does not directly measure electricity consumption or carbon emissions. Actual energy figures would require verified cloud-provider metrics.</p></div>`;
    }
    async function render(){
      try{
        await loadOperators();
        titleEl.textContent=currentPage==="sdg"?"SDG 12 Sustainability":currentPage==="dashboard"?"Dashboard":configs[currentPage].title;
        if(currentPage==="dashboard")await renderDashboard();else if(currentPage==="sdg")await renderSDG();else await renderResource(currentPage);
      }catch(e){content.innerHTML=`<div class="panel"><h3>Unable to load data</h3><p class="muted">${esc(e.message)}</p><p class="muted small">Check that Flask and MySQL are running, then refresh this page.</p></div>`}
    }
    document.getElementById("navigation").addEventListener("click",e=>{
      const b=e.target.closest("[data-page]");if(!b)return;currentPage=b.dataset.page;
      document.querySelectorAll(".nav-item").forEach(x=>x.classList.toggle("active",x===b));render();
    });
    document.getElementById("close-modal").onclick=()=>dialog.close();
    document.getElementById("cancel-modal").onclick=()=>dialog.close();
    form.addEventListener("submit",async e=>{
      e.preventDefault();const resource=currentPage;const cfg=configs[resource];const data=Object.fromEntries(new FormData(form).entries());
      cfg.fields.forEach(f=>{if(f[2]==="number"&&data[f[0]]!=="")data[f[0]]=Number(data[f[0]]);if(f[2]==="operator"&&data[f[0]]!=="")data[f[0]]=Number(data[f[0]])});
      try{await api(`/${cfg.endpoint}${editingId?"/"+editingId:""}`,{method:editingId?"PUT":"POST",body:JSON.stringify(data)});dialog.close();toast("Record saved successfully");await render()}catch(err){toast(err.message)}
    });
    (async()=>{try{await loadOperators()}catch(e){}await render()})();
  </script>
</body>
</html>
"""


@app.get("/")
def index():
    return render_template_string(HTML_TEMPLATE)


@app.get("/api/health")
def health():
    return jsonify({"success": True, "message": "OpsGuard API is running"})


@app.get("/api/<resource>/export")
def export_csv(resource):
    if resource not in TABLES:
        return respond_error("Unknown resource", 404)
    cfg = TABLES[resource]
    conn = get_connection()
    cur = conn.cursor(dictionary=True)
    cur.execute(f"SELECT * FROM {cfg['table']} ORDER BY id DESC")
    rows = cur.fetchall()
    fieldnames = [desc[0] for desc in cur.description] if cur.description else []
    cur.close()
    conn.close()

    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    for row in rows:
        writer.writerow(row)

    csv_data = output.getvalue()
    output.close()
    return Response(
        csv_data,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename=opsguard_{resource}.csv"},
    )


@app.get("/api/<resource>")
def list_records(resource):
    if resource not in TABLES:
        return respond_error("Unknown resource", 404)
    cfg = TABLES[resource]
    conn = get_connection()
    cur = conn.cursor(dictionary=True)
    cur.execute(f"SELECT * FROM {cfg['table']} ORDER BY id DESC")
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return jsonify(rows)


@app.post("/api/<resource>")
def create_record(resource):
    if resource not in TABLES:
        return respond_error("Unknown resource", 404)
    cfg = TABLES[resource]
    data = request.get_json(silent=True) or {}
    missing = [field for field in cfg["required"] if data.get(field) in (None, "")]
    if missing:
        return respond_error("Required fields missing: " + ", ".join(missing))

    allowed = cfg["fields"]
    values = {key: data.get(key) for key in allowed if key in data}
    if values.get("operator_id") == "":
        values["operator_id"] = None
    if resource == "sla":
        total = int(values["total_checks"])
        successful = int(values["successful_checks"])
        if total <= 0 or successful < 0 or successful > total:
            return respond_error("Checks must be valid and successful checks cannot exceed total checks.")
        values["actual_uptime"] = round(successful / total * 100, 2)
        values["sla_status"] = "MET" if (
            values["actual_uptime"] >= float(values["target_uptime"]) and
            float(values["avg_response_ms"]) <= float(values["target_response_ms"])
        ) else "BREACHED"
    elif resource == "risks":
        likelihood, impact = int(values["likelihood"]), int(values["impact"])
        if not (1 <= likelihood <= 5 and 1 <= impact <= 5):
            return respond_error("Likelihood and impact must be between 1 and 5.")
        values["risk_score"] = likelihood * impact
        score = values["risk_score"]
        values["risk_level"] = "Low" if score <= 5 else ("Medium" if score <= 14 else "High")

    columns = list(values.keys())
    placeholders = ", ".join(["%s"] * len(columns))
    sql = f"INSERT INTO {cfg['table']} ({', '.join(columns)}) VALUES ({placeholders})"
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(sql, [values[c] for c in columns])
    conn.commit()
    new_id = cur.lastrowid
    cur.close()
    conn.close()
    return jsonify({"success": True, "id": new_id, "message": "Record created successfully"}), 201


@app.put("/api/<resource>/<int:record_id>")
def update_record(resource, record_id):
    if resource not in TABLES:
        return respond_error("Unknown resource", 404)
    cfg = TABLES[resource]
    data = request.get_json(silent=True) or {}
    values = {key: data.get(key) for key in cfg["fields"] if key in data}
    if values.get("operator_id") == "":
        values["operator_id"] = None
    if not values:
        return respond_error("No fields to update")
    if resource == "sla":
        total = int(data.get("total_checks", 1))
        successful = int(data.get("successful_checks", 0))
        if total <= 0 or successful < 0 or successful > total:
            return respond_error("Invalid monitoring check values.")
        values["actual_uptime"] = round(successful / total * 100, 2)
        values["sla_status"] = "MET" if (
            values.get("actual_uptime", 0) >= float(data.get("target_uptime", 0)) and
            float(data.get("avg_response_ms", 0)) <= float(data.get("target_response_ms", 0))
        ) else "BREACHED"
    elif resource == "risks":
        likelihood = int(data.get("likelihood", 1))
        impact = int(data.get("impact", 1))
        if not (1 <= likelihood <= 5 and 1 <= impact <= 5):
            return respond_error("Likelihood and impact must be between 1 and 5.")
        score = likelihood * impact
        values.update({"risk_score": score, "risk_level": "Low" if score <= 5 else ("Medium" if score <= 14 else "High")})

    assignments = ", ".join([f"{key}=%s" for key in values])
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(f"UPDATE {cfg['table']} SET {assignments} WHERE id=%s", list(values.values()) + [record_id])
    conn.commit()
    changed = cur.rowcount
    cur.close()
    conn.close()
    if not changed:
        return respond_error("Record not found", 404)
    return jsonify({"success": True, "message": "Record updated successfully"})


@app.delete("/api/<resource>/<int:record_id>")
def delete_record(resource, record_id):
    if resource not in TABLES:
        return respond_error("Unknown resource", 404)
    conn = get_connection()
    cur = conn.cursor()
    cur.execute(f"DELETE FROM {TABLES[resource]['table']} WHERE id=%s", (record_id,))
    conn.commit()
    deleted = cur.rowcount
    cur.close()
    conn.close()
    if not deleted:
        return respond_error("Record not found", 404)
    return jsonify({"success": True, "message": "Record deleted successfully"})


@app.get("/api/dashboard")
def dashboard():
    conn = get_connection()
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT COUNT(*) AS total FROM cloud_operators")
    operators = cur.fetchone()["total"]
    cur.execute("SELECT COUNT(*) AS total, SUM(sla_status='MET') AS met FROM sla_records")
    sla = cur.fetchone()
    cur.execute("SELECT COUNT(*) AS total, SUM(status='Passed') AS passed FROM compliance_checklists")
    comp = cur.fetchone()
    cur.execute("SELECT COUNT(*) AS total, SUM(status='Completed') AS completed FROM exit_checklists")
    exits = cur.fetchone()
    cur.execute("SELECT COUNT(*) AS total, SUM(risk_level='High') AS high FROM risk_register")
    risks = cur.fetchone()
    cur.close()
    conn.close()
    pct = lambda n, d: round((n or 0) / d * 100, 2) if d else 0
    return jsonify({
        "operators": operators,
        "sla_compliance": pct(sla["met"], sla["total"]),
        "compliance_score": pct(comp["passed"], comp["total"]),
        "exit_readiness": pct(exits["completed"], exits["total"]),
        "total_risks": risks["total"] or 0,
        "high_risks": risks["high"] or 0,
    })


if __name__ == "__main__":
    try:
        init_db()
    except Exception as exc:
        print("Warning during init_db:", exc)
    debug_mode = os.getenv("FLASK_DEBUG", "true").lower() == "true"
    app.run(host="0.0.0.0", port=5000, debug=debug_mode)
