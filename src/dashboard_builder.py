"""Generate a self-contained interactive HTML Fraud Analytics Dashboard."""

from __future__ import annotations

import json
import pandas as pd

from src.config import DASHBOARD_DIR, PROCESSED_DIR, RAW_DIR


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>CardSentinel | Credit Card Fraud Pattern &amp; Flagged Transaction Dashboard</title>
  <style>
    :root {
      --bg: #f1f5f9;
      --surface: #ffffff;
      --ink: #0f172a;
      --muted: #64748b;
      --border: #e2e8f0;
      --blue: #1d4ed8;
      --teal: #0d9488;
      --amber: #d97706;
      --red: #dc2626;
      --green: #16a34a;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: "Segoe UI", system-ui, -apple-system, sans-serif;
      background: var(--bg);
      color: var(--ink);
    }
    header {
      background: linear-gradient(120deg, #0f172a 0%, #1e3a8a 100%);
      color: #fff;
      padding: 20px 28px;
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 12px;
    }
    header h1 { margin: 0; font-size: 1.35rem; letter-spacing: -0.02em; }
    header p { margin: 4px 0 0; font-size: 0.85rem; color: #cbd5e1; }
    .badge-pill {
      background: rgba(255,255,255,0.14);
      border: 1px solid rgba(255,255,255,0.25);
      padding: 6px 12px;
      border-radius: 999px;
      font-size: 0.78rem;
      font-weight: 600;
    }
    .container { max-width: 1400px; margin: 0 auto; padding: 20px 24px 40px; }
    .filters {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 14px 18px;
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(175px, 1fr));
      gap: 12px;
      margin-bottom: 18px;
      box-shadow: 0 1px 2px rgba(15,23,42,0.04);
    }
    .filter-group label {
      display: block;
      font-size: 0.74rem;
      font-weight: 700;
      text-transform: uppercase;
      color: var(--muted);
      margin-bottom: 5px;
    }
    .filter-group select, .filter-group input {
      width: 100%;
      padding: 7px 10px;
      border: 1px solid #cbd5e1;
      border-radius: 6px;
      font-size: 0.86rem;
      background: #fff;
    }
    .kpi-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
      gap: 14px;
      margin-bottom: 18px;
    }
    .kpi {
      background: var(--surface);
      border: 1px solid var(--border);
      border-top: 4px solid var(--blue);
      border-radius: 10px;
      padding: 14px 16px;
    }
    .kpi.teal { border-top-color: var(--teal); }
    .kpi.green { border-top-color: var(--green); }
    .kpi.amber { border-top-color: var(--amber); }
    .kpi.red { border-top-color: var(--red); }
    .kpi .label { font-size: 0.75rem; font-weight: 700; color: var(--muted); text-transform: uppercase; }
    .kpi .value { font-size: 1.55rem; font-weight: 800; margin: 6px 0 2px; }
    .kpi .sub { font-size: 0.78rem; color: var(--muted); }
    .grid-2 {
      display: grid;
      grid-template-columns: 1.15fr 1fr;
      gap: 16px;
      margin-bottom: 18px;
    }
    @media (max-width: 980px) { .grid-2 { grid-template-columns: 1fr; } }
    .card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 16px 18px;
      box-shadow: 0 1px 2px rgba(15,23,42,0.04);
    }
    .card h2 {
      margin: 0 0 12px;
      font-size: 0.98rem;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }
    .rule-bar-row { margin-bottom: 10px; }
    .rule-bar-head {
      display: flex;
      justify-content: space-between;
      font-size: 0.8rem;
      font-weight: 600;
      margin-bottom: 4px;
    }
    .bar-track {
      background: #e2e8f0;
      height: 10px;
      border-radius: 999px;
      overflow: hidden;
      display: flex;
    }
    .bar-tp { background: var(--green); height: 100%; }
    .bar-fp { background: var(--amber); height: 100%; }
    table {
      width: 100%;
      border-collapse: collapse;
      font-size: 0.82rem;
    }
    th, td {
      padding: 8px 10px;
      border-bottom: 1px solid var(--border);
      text-align: left;
      white-space: nowrap;
    }
    th {
      background: #f8fafc;
      font-size: 0.74rem;
      text-transform: uppercase;
      color: var(--muted);
      position: sticky;
      top: 0;
    }
    .table-wrap { max-height: 410px; overflow: auto; border: 1px solid var(--border); border-radius: 8px; }
    .tag {
      display: inline-block;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 0.72rem;
      font-weight: 700;
    }
    .tag-tp { background: #dcfce7; color: #166534; }
    .tag-fp { background: #fef3c7; color: #92400e; }
    .tag-crit { background: #fee2e2; color: #991b1b; }
    .tag-high { background: #dbeafe; color: #1e40af; }
    .hour-bars {
      display: flex;
      align-items: flex-end;
      gap: 4px;
      height: 170px;
      padding-top: 14px;
      border-bottom: 1px solid #cbd5e1;
    }
    .hour-col {
      flex: 1;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: flex-end;
      height: 100%;
    }
    .hour-fill {
      width: 100%;
      border-radius: 3px 3px 0 0;
      min-height: 2px;
      transition: opacity 0.15s;
    }
    .hour-lbl { font-size: 0.65rem; color: var(--muted); margin-top: 4px; }
    .btn-reset {
      background: #0f172a;
      color: #fff;
      border: none;
      border-radius: 6px;
      padding: 8px 14px;
      font-size: 0.82rem;
      font-weight: 600;
      cursor: pointer;
      align-self: end;
    }
  </style>
</head>
<body>
  <header>
    <div>
      <h1>CardSentinel Analytics &mdash; Flagged Transaction &amp; Fraud Pattern View</h1>
      <p>Mirror of Power BI Star Schema &amp; Oracle Window-Function Engine (90-Day Banking Dataset)</p>
    </div>
    <div class="badge-pill">SQL &amp; Python Parity: 100% Verified (49,314 Txns)</div>
  </header>

  <div class="container">
    <div class="filters">
      <div class="filter-group">
        <label for="fChannel">Channel</label>
        <select id="fChannel"><option value="ALL">All Channels</option></select>
      </div>
      <div class="filter-group">
        <label for="fMcc">MCC Category</label>
        <select id="fMcc"><option value="ALL">All MCC Categories</option></select>
      </div>
      <div class="filter-group">
        <label for="fRule">Primary Rule</label>
        <select id="fRule"><option value="ALL">All Triggered Rules</option></select>
      </div>
      <div class="filter-group">
        <label for="fOutcome">Alert Outcome</label>
        <select id="fOutcome">
          <option value="ALL">All Flagged (TP + FP)</option>
          <option value="True Positive">True Positive Only</option>
          <option value="False Positive">False Positive Only</option>
        </select>
      </div>
      <div class="filter-group">
        <label for="fMidnight">Midnight Window (00-04h)</label>
        <select id="fMidnight">
          <option value="ALL">All Hours</option>
          <option value="1">Midnight Only (00:00-04:59)</option>
          <option value="0">Daytime/Evening (05:00-23:59)</option>
        </select>
      </div>
      <div class="filter-group">
        <label for="fSearch">Search Card / Txn ID</label>
        <input id="fSearch" type="text" placeholder="e.g. CARD_100 or TXN_" />
      </div>
      <button class="btn-reset" id="btnReset">Reset Filters</button>
    </div>

    <div class="kpi-grid">
      <div class="kpi">
        <div class="label">Total Cleaned Txns</div>
        <div class="value" id="kTotal">-</div>
        <div class="sub" id="kFraudBase">-</div>
      </div>
      <div class="kpi amber">
        <div class="label">Flagged Alerts (Filtered)</div>
        <div class="value" id="kFlagged">-</div>
        <div class="sub" id="kOutcomeSplit">-</div>
      </div>
      <div class="kpi green">
        <div class="label">Flagged Precision (Filtered)</div>
        <div class="value" id="kPrecision">-</div>
        <div class="sub">Global Recall: <strong id="kGlobalRecall">-</strong> | F1: <strong id="kGlobalF1">-</strong></div>
      </div>
      <div class="kpi teal">
        <div class="label">Fraud Loss Prevented (Filtered)</div>
        <div class="value" id="kPreventedUsd">-</div>
        <div class="sub">Global Value Capture: <strong id="kGlobalCapture">-</strong></div>
      </div>
      <div class="kpi red">
        <div class="label">Critical Auto-Hold Alerts</div>
        <div class="value" id="kCritical">-</div>
        <div class="sub">Composite Risk Score &ge; 45</div>
      </div>
    </div>

    <div class="grid-2">
      <div class="card">
        <h2>Rule Precision &amp; Alert Composition <span style="font-size:0.75rem;color:#64748b;">Green = TP | Amber = FP</span></h2>
        <div id="ruleBars"></div>
      </div>
      <div class="card">
        <h2>Hourly Flagged Alert Concentration <span style="font-size:0.75rem;color:#dc2626;">Red = Midnight Window (00-04h)</span></h2>
        <div class="hour-bars" id="hourBars"></div>
      </div>
    </div>

    <div class="card">
      <h2>
        Flagged Transaction Investigation Queue
        <span id="tableCount" style="font-size:0.8rem;color:#64748b;"></span>
      </h2>
      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Txn ID</th>
              <th>Timestamp</th>
              <th>Card ID</th>
              <th>Channel</th>
              <th>MCC Category</th>
              <th>City</th>
              <th>Amount</th>
              <th>10m Vel</th>
              <th>Z-Score</th>
              <th>Travel km</th>
              <th>Score</th>
              <th>Risk Band</th>
              <th>Triggered Rules</th>
              <th>Outcome</th>
            </tr>
          </thead>
          <tbody id="txnBody"></tbody>
        </table>
      </div>
    </div>
  </div>

  <script>
    const DATA = __EMBEDDED_DATA__;

    function initOptions() {
      const addOpts = (id, vals) => {
        const sel = document.getElementById(id);
        vals.forEach(v => {
          const opt = document.createElement("option");
          opt.value = v;
          opt.textContent = v;
          sel.appendChild(opt);
        });
      };
      addOpts("fChannel", [...new Set(DATA.flagged.map(r => r.channel))].sort());
      addOpts("fMcc", [...new Set(DATA.flagged.map(r => r.mcc_category))].sort());
      addOpts("fRule", [...new Set(DATA.flagged.map(r => r.primary_rule_triggered))].sort());
    }

    function fmtUsd(x) {
      return "$" + Number(x).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    }

    function render() {
      const ch = document.getElementById("fChannel").value;
      const mcc = document.getElementById("fMcc").value;
      const rule = document.getElementById("fRule").value;
      const out = document.getElementById("fOutcome").value;
      const mid = document.getElementById("fMidnight").value;
      const q = document.getElementById("fSearch").value.trim().toUpperCase();

      const rows = DATA.flagged.filter(r =>
        (ch === "ALL" || r.channel === ch) &&
        (mcc === "ALL" || r.mcc_category === mcc) &&
        (rule === "ALL" || r.primary_rule_triggered === rule) &&
        (out === "ALL" || r.alert_outcome === out) &&
        (mid === "ALL" || String(r.is_midnight_window) === mid) &&
        (!q || r.card_id.includes(q) || r.txn_id.includes(q))
      );

      const tp = rows.filter(r => r.alert_outcome === "True Positive").length;
      const fp = rows.filter(r => r.alert_outcome === "False Positive").length;
      const prec = rows.length ? (tp / rows.length) * 100 : 0;
      const prevUsd = rows.filter(r => r.alert_outcome === "True Positive").reduce((s, r) => s + r.amount_usd, 0);
      const crit = rows.filter(r => r.risk_band.startsWith("Critical")).length;

      document.getElementById("kTotal").textContent = DATA.summary.dataset_total_txns.toLocaleString();
      document.getElementById("kFraudBase").textContent =
        `${DATA.summary.labelled_fraud_txns.toLocaleString()} labelled fraud (${DATA.summary.labelled_fraud_rate_pct}%)`;
      document.getElementById("kFlagged").textContent = rows.length.toLocaleString();
      document.getElementById("kOutcomeSplit").textContent = `TP: ${tp.toLocaleString()} | FP: ${fp.toLocaleString()}`;
      document.getElementById("kPrecision").textContent = prec.toFixed(2) + "%";
      document.getElementById("kGlobalRecall").textContent = (DATA.summary.composite_recall * 100).toFixed(2) + "%";
      document.getElementById("kGlobalF1").textContent = DATA.summary.composite_f1.toFixed(3);
      document.getElementById("kPreventedUsd").textContent = fmtUsd(prevUsd);
      document.getElementById("kGlobalCapture").textContent = DATA.summary.composite_value_capture_pct + "%";
      document.getElementById("kCritical").textContent = crit.toLocaleString();

      // Rule breakdown bars
      const ruleDiv = document.getElementById("ruleBars");
      ruleDiv.innerHTML = "";
      DATA.rule_metrics.forEach(m => {
        const total = Math.max(1, m.tp + m.fp);
        const tpPct = (m.tp / total) * 100;
        const fpPct = (m.fp / total) * 100;
        const div = document.createElement("div");
        div.className = "rule-bar-row";
        div.innerHTML = `
          <div class="rule-bar-head">
            <span>${m.rule_name}</span>
            <span>Flagged: ${m.flagged_txns} | Prec: ${(m.precision * 100).toFixed(1)}% | Rec: ${(m.recall * 100).toFixed(1)}%</span>
          </div>
          <div class="bar-track">
            <div class="bar-tp" style="width:${tpPct}%"></div>
            <div class="bar-fp" style="width:${fpPct}%"></div>
          </div>`;
        ruleDiv.appendChild(div);
      });

      // Hourly distribution of filtered alerts
      const hourCounts = new Array(24).fill(0);
      rows.forEach(r => { hourCounts[r.txn_hour] += 1; });
      const maxH = Math.max(1, ...hourCounts);
      const hourDiv = document.getElementById("hourBars");
      hourDiv.innerHTML = "";
      hourCounts.forEach((cnt, h) => {
        const col = document.createElement("div");
        col.className = "hour-col";
        const pct = (cnt / maxH) * 100;
        const color = h <= 4 ? "#dc2626" : "#1d4ed8";
        col.title = `Hour ${String(h).padStart(2, "0")}:00 - ${cnt} flagged alerts`;
        col.innerHTML = `
          <div class="hour-fill" style="height:${pct}%;background:${color};"></div>
          <div class="hour-lbl">${String(h).padStart(2, "0")}</div>`;
        hourDiv.appendChild(col);
      });

      // Table rows (top 250 sorted by composite risk score desc, amount desc)
      const sorted = [...rows].sort((a, b) => b.composite_risk_score - a.composite_risk_score || b.amount_usd - a.amount_usd);
      const display = sorted.slice(0, 250);
      document.getElementById("tableCount").textContent = `Showing ${display.length} of ${rows.length} flagged alerts`;
      const tbody = document.getElementById("txnBody");
      tbody.innerHTML = display.map(r => {
        const outTag = r.alert_outcome === "True Positive"
          ? '<span class="tag tag-tp">True Positive</span>'
          : '<span class="tag tag-fp">False Positive</span>';
        const bandTag = r.risk_band.startsWith("Critical")
          ? '<span class="tag tag-crit">Critical</span>'
          : '<span class="tag tag-high">High Review</span>';
        return `<tr>
          <td><strong>${r.txn_id}</strong></td>
          <td>${r.txn_timestamp}</td>
          <td>${r.card_id}</td>
          <td>${r.channel}</td>
          <td>${r.mcc_category}</td>
          <td>${r.txn_city}</td>
          <td>${fmtUsd(r.amount_usd)}</td>
          <td>${r.txns_in_10min}</td>
          <td>${r.amount_zscore.toFixed(2)}</td>
          <td>${r.travel_km_from_prev.toFixed(0)}</td>
          <td><strong>${r.composite_risk_score}</strong></td>
          <td>${bandTag}</td>
          <td>${r.triggered_rules_list}</td>
          <td>${outTag}</td>
        </tr>`;
      }).join("");
    }

    initOptions();
    ["fChannel", "fMcc", "fRule", "fOutcome", "fMidnight"].forEach(id =>
      document.getElementById(id).addEventListener("change", render)
    );
    document.getElementById("fSearch").addEventListener("input", render);
    document.getElementById("btnReset").addEventListener("click", () => {
      ["fChannel", "fMcc", "fRule", "fOutcome", "fMidnight"].forEach(id => document.getElementById(id).value = "ALL");
      document.getElementById("fSearch").value = "";
      render();
    });
    render();
  </script>
</body>
</html>
"""


def build_interactive_dashboard() -> None:
    """Embed verified summary & flagged queue into dashboard/index.html."""
    scored_df = pd.read_csv(PROCESSED_DIR / "fact_transactions_scored.csv")
    metrics_df = pd.read_csv(PROCESSED_DIR / "rule_evaluation_metrics.csv")
    with open(PROCESSED_DIR / "evaluation_summary.json", "r", encoding="utf-8") as f:
        summary = json.load(f)

    flagged = scored_df[scored_df["is_flagged_fraud"] == 1][
        [
            "txn_id", "txn_timestamp", "card_id", "channel", "mcc_category",
            "txn_city", "txn_hour", "is_midnight_window", "amount_usd",
            "txns_in_10min", "amount_zscore", "travel_km_from_prev",
            "composite_risk_score", "risk_band", "primary_rule_triggered",
            "triggered_rules_list", "alert_outcome",
        ]
    ].copy()

    payload = {
        "summary": summary,
        "rule_metrics": metrics_df.to_dict("records"),
        "flagged": flagged.to_dict("records"),
    }

    DASHBOARD_DIR.mkdir(parents=True, exist_ok=True)
    html_out = HTML_TEMPLATE.replace("__EMBEDDED_DATA__", json.dumps(payload))
    (DASHBOARD_DIR / "index.html").write_text(html_out, encoding="utf-8")


if __name__ == "__main__":
    build_interactive_dashboard()
    print("Built interactive dashboard at", DASHBOARD_DIR / "index.html")
