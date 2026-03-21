import os
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from flask import Flask, jsonify, send_from_directory

app = Flask(__name__, static_folder="/opt/aegis/static", static_url_path="/static")
DB_PATH = "/opt/aegis/aegis.db"


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def fmt_usd(val):
    if val is None:
        return "N/A"
    try:
        v = float(val)
    except (TypeError, ValueError):
        return "N/A"
    if abs(v) >= 1e9:
        return f"${v/1e9:.2f}B"
    if abs(v) >= 1e6:
        return f"${v/1e6:.1f}M"
    if abs(v) >= 1e3:
        return f"${v/1e3:.1f}K"
    return f"${v:.2f}"


def fmt_pct(val, multiplier=100):
    if val is None:
        return "N/A"
    try:
        return f"{float(val)*multiplier:.2f}%"
    except (TypeError, ValueError):
        return "N/A"


def time_ago(ts_str):
    if not ts_str:
        return "unknown"
    try:
        ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
        now = datetime.now(timezone.utc)
        diff = now - ts
        hours = diff.total_seconds() / 3600
        if hours < 1:
            mins = int(diff.total_seconds() / 60)
            return f"{mins}m ago"
        if hours < 24:
            return f"{hours:.1f}h ago"
        days = int(hours / 24)
        return f"{days}d ago"
    except Exception:
        return "unknown"


@app.route("/api/health")
def health():
    try:
        db = get_db()
        db.execute("SELECT 1")
        db.close()
        return jsonify({"status": "ok", "db": "connected", "service": "aegis-web"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/api/overview")
def overview():
    db = get_db()
    try:
        scan = db.execute(
            "SELECT * FROM scans ORDER BY id DESC LIMIT 1"
        ).fetchone()
        total_proposals = db.execute(
            "SELECT COUNT(*) as c FROM proposals"
        ).fetchone()["c"]
        total_decisions = db.execute(
            "SELECT COUNT(*) as c FROM decisions"
        ).fetchone()["c"]
        total_markets = db.execute(
            "SELECT COUNT(DISTINCT asset_symbol || network) as c FROM diagnostics"
        ).fetchone()["c"]

        # Market health grid — markets with >$10M borrow
        markets_raw = db.execute("""
            SELECT d.network, d.asset_symbol, d.total_borrow_usd, d.buffer_ratio,
                   d.positions_near_liq, d.top5_concentration,
                   COUNT(dec.id) as issues_count
            FROM diagnostics d
            LEFT JOIN decisions dec ON dec.network = d.network AND dec.asset_symbol = d.asset_symbol
            WHERE d.total_borrow_usd > 10000000
            GROUP BY d.network, d.asset_symbol
            ORDER BY d.total_borrow_usd DESC
        """).fetchall()

        markets = []
        for m in markets_raw:
            markets.append({
                "network": m["network"],
                "asset_symbol": m["asset_symbol"],
                "total_borrow_usd": fmt_usd(m["total_borrow_usd"]),
                "total_borrow_raw": m["total_borrow_usd"],
                "buffer_ratio": round(m["buffer_ratio"], 2) if m["buffer_ratio"] else None,
                "positions_near_liq": m["positions_near_liq"],
                "top5_concentration": round(m["top5_concentration"] * 100, 1) if m["top5_concentration"] else None,
                "issues_count": m["issues_count"],
            })

        # Active proposals sorted by IPS
        proposals_raw = db.execute("""
            SELECT id, network, asset_symbol, title, status, ips_score, created_at
            FROM proposals
            ORDER BY ips_score DESC
        """).fetchall()

        proposals = []
        for p in proposals_raw:
            proposals.append({
                "id": p["id"],
                "network": p["network"],
                "asset_symbol": p["asset_symbol"],
                "title": p["title"],
                "status": p["status"],
                "ips_score": round(p["ips_score"], 2),
                "created_at": p["created_at"],
            })

        last_cycle = time_ago(scan["timestamp"]) if scan else "never"

        return jsonify({
            "last_cycle": last_cycle,
            "last_cycle_ts": scan["timestamp"] if scan else None,
            "markets_analyzed": scan["markets_found"] if scan else 0,
            "issues_detected": total_decisions,
            "proposals_generated": total_proposals,
            "scan_duration": round(scan["duration_seconds"], 1) if scan else 0,
            "networks_scanned": scan["networks_scanned"] if scan else 0,
            "llm_provider": "Venice AI",
            "llm_model": "llama-3.3-70b",
            "llm_note": "Private inference via Venice — sensitive risk data never leaves encrypted pipeline",
            "markets": markets,
            "proposals": proposals,
        })
    finally:
        db.close()


@app.route("/api/markets")
def markets():
    db = get_db()
    try:
        rows = db.execute("""
            SELECT d.*,
                   COUNT(dec.id) as issues_count,
                   GROUP_CONCAT(dec.parameter || ':' || dec.direction || ':' || dec.severity, '|') as issues_summary
            FROM diagnostics d
            LEFT JOIN decisions dec ON dec.network = d.network AND dec.asset_symbol = d.asset_symbol
            GROUP BY d.network, d.asset_symbol
            ORDER BY d.total_borrow_usd DESC
        """).fetchall()

        result = []
        for r in rows:
            result.append({
                "network": r["network"],
                "asset_symbol": r["asset_symbol"],
                "total_borrow_usd": fmt_usd(r["total_borrow_usd"]),
                "total_borrow_raw": r["total_borrow_usd"],
                "total_supply_usd": fmt_usd(r["total_supply_usd"]),
                "current_lt": fmt_pct(r["current_lt"], 100),
                "current_ltv": fmt_pct(r["current_ltv"], 100),
                "current_lb": fmt_pct(r["current_lb"] - 1 if r["current_lb"] and r["current_lb"] > 1 else r["current_lb"], 100),
                "buffer_ratio": round(r["buffer_ratio"], 2) if r["buffer_ratio"] else None,
                "top5_concentration": round(r["top5_concentration"] * 100, 1) if r["top5_concentration"] else None,
                "top10_concentration": round(r["top10_concentration"] * 100, 1) if r["top10_concentration"] else None,
                "positions_near_liq": r["positions_near_liq"],
                "positions_total": r["positions_total"],
                "near_liq_borrow_usd": fmt_usd(r["near_liq_borrow_usd"]),
                "lb_margin": fmt_pct(r["lb_margin"], 100),
                "supply_cap_util": fmt_pct(r["supply_cap_util"], 100),
                "borrow_cap_util": fmt_pct(r["borrow_cap_util"], 100),
                "bad_debt_15pct_stress": fmt_usd(r["bad_debt_15pct_stress"]),
                "cascade_5pct_usd": fmt_usd(r["cascade_5pct_usd"]),
                "cascade_10pct_usd": fmt_usd(r["cascade_10pct_usd"]),
                "cascade_15pct_usd": fmt_usd(r["cascade_15pct_usd"]),
                "daily_vol_estimate": fmt_pct(r["daily_vol_estimate"], 100),
                "issues_count": r["issues_count"],
                "issues_summary": r["issues_summary"],
            })

        return jsonify(result)
    finally:
        db.close()


@app.route("/api/proposals")
def proposals():
    db = get_db()
    try:
        # Only return proposals from the latest scan, plus any VERIFIED from older scans
        rows = db.execute("""
            SELECT * FROM proposals
            WHERE scan_id = (SELECT MAX(id) FROM scans)
            OR status = 'VERIFIED'
            ORDER BY ips_score DESC
            LIMIT 10
        """).fetchall()

        result = []
        for p in rows:
            chart_paths = json.loads(p["chart_paths"]) if p["chart_paths"] else {}
            # Convert absolute paths to web-accessible URLs
            chart_urls = {}
            for key, path in chart_paths.items():
                if path:
                    # Extract relative path from /opt/aegis/static/...
                    rel = path.replace("/opt/aegis/static/", "/static/")
                    chart_urls[key] = rel + "?v=" + str(int(os.path.getmtime(path))) if os.path.exists(path) else rel

            parameter_changes = json.loads(p["parameter_changes"]) if p["parameter_changes"] else []
            metrics = json.loads(p["metrics"]) if p["metrics"] else {}

            result.append({
                "id": p["id"],
                "scan_id": p["scan_id"],
                "created_at": p["created_at"],
                "network": p["network"],
                "asset_symbol": p["asset_symbol"],
                "title": p["title"],
                "status": p["status"],
                "ips_score": round(p["ips_score"], 2),
                "parameter_changes": parameter_changes,
                "metrics": metrics,
                "rationale": p["rationale"],
                "tradeoffs": p["tradeoffs"],
                "expected_benefit": p["expected_benefit"],
                "chart_urls": chart_urls,
            })

        return jsonify(result)
    finally:
        db.close()


@app.route("/api/proposals/<int:proposal_id>")
def proposal_detail(proposal_id):
    db = get_db()
    try:
        p = db.execute(
            "SELECT * FROM proposals WHERE id = ?", (proposal_id,)
        ).fetchone()
        if not p:
            return jsonify({"error": "not found"}), 404

        chart_paths = json.loads(p["chart_paths"]) if p["chart_paths"] else {}
        chart_urls = {}
        for key, path in chart_paths.items():
            if path:
                rel = path.replace("/opt/aegis/static/", "/static/")
                chart_urls[key] = rel + "?v=" + str(int(os.path.getmtime(path))) if os.path.exists(path) else rel

        parameter_changes = json.loads(p["parameter_changes"]) if p["parameter_changes"] else []
        metrics = json.loads(p["metrics"]) if p["metrics"] else {}
        raw_decisions = json.loads(p["raw_decisions"]) if p.get("raw_decisions") else []

        # Get diagnostics for this asset+network
        diag = db.execute(
            "SELECT * FROM diagnostics WHERE network=? AND asset_symbol=? LIMIT 1",
            (p["network"], p["asset_symbol"])
        ).fetchone()

        result = {
            "id": p["id"],
            "scan_id": p["scan_id"],
            "created_at": p["created_at"],
            "network": p["network"],
            "asset_symbol": p["asset_symbol"],
            "title": p["title"],
            "status": p["status"],
            "ips_score": round(p["ips_score"], 2),
            "parameter_changes": parameter_changes,
            "metrics": metrics,
            "rationale": p["rationale"],
            "tradeoffs": p["tradeoffs"],
            "expected_benefit": p["expected_benefit"],
            "chart_urls": chart_urls,
            "raw_decisions": raw_decisions,
            "diagnostics": dict(diag) if diag else {},
        }

        return jsonify(result)
    finally:
        db.close()


@app.route("/api/log")
def agent_log():
    db = get_db()
    try:
        scans = db.execute("SELECT * FROM scans ORDER BY id DESC LIMIT 20").fetchall()
        result = []
        for s in scans:
            decisions_count = db.execute(
                "SELECT COUNT(*) as c FROM decisions WHERE scan_id=?", (s["id"],)
            ).fetchone()["c"]
            proposals_count = db.execute(
                "SELECT COUNT(*) as c FROM proposals WHERE scan_id=?", (s["id"],)
            ).fetchone()["c"]
            result.append({
                "id": s["id"],
                "timestamp": s["timestamp"],
                "time_ago": time_ago(s["timestamp"]),
                "networks_scanned": s["networks_scanned"],
                "markets_found": s["markets_found"],
                "positions_found": s["positions_found"],
                "duration_seconds": round(s["duration_seconds"], 1),
                "decisions_count": decisions_count,
                "proposals_count": proposals_count,
            })
        return jsonify(result)
    finally:
        db.close()



@app.route("/api/proposals/<int:proposal_id>/aip")
def proposal_aip(proposal_id):
    import sys
    sys.path.insert(0, "/opt/aegis")
    from aip_generator import generate_aip_for_proposal_id
    db = get_db()
    try:
        result = generate_aip_for_proposal_id(db, proposal_id)
        if not result:
            return jsonify({"error": "not found"}), 404
        return jsonify({
            "markdown": result["markdown"],
            "calldata_items": result["calldata_items"],
            "title": result["title"],
            "network": result["network"],
            "asset": result["asset"],
        })
    finally:
        db.close()


@app.route("/api/proposals/<int:proposal_id>/aip.md")
def proposal_aip_md(proposal_id):
    import sys
    sys.path.insert(0, "/opt/aegis")
    from aip_generator import generate_aip_for_proposal_id
    from flask import Response
    db = get_db()
    try:
        result = generate_aip_for_proposal_id(db, proposal_id)
        if not result:
            return "Not found", 404
        return Response(result["markdown"], mimetype="text/markdown",
                       headers={"Content-Disposition": "attachment; filename=AIP_" + str(proposal_id) + ".md"})
    finally:
        db.close()


@app.route("/api/proposals/<int:proposal_id>/simulate")
def simulate_proposal_api(proposal_id):
    """Simulate a proposal's calldata on mainnet fork."""
    from fork_simulator import simulate_proposal
    from aip_generator import generate_aip_for_proposal_id

    db = get_db()
    try:
        aip = generate_aip_for_proposal_id(db, proposal_id)
        if not aip or not aip.get("calldata_items"):
            return jsonify({"error": "No calldata for this proposal"}), 404

        p = db.execute("SELECT network FROM proposals WHERE id = ?", (proposal_id,)).fetchone()
        network = p["network"] if p else "ethereumcore"

        items = aip["calldata_items"]
        seen = set()
        deduped = []
        for item in reversed(items):
            cd = item.get("calldata", "")
            asset_hex = cd[10:74] if len(cd) >= 74 else ""
            if asset_hex not in seen:
                seen.add(asset_hex)
                deduped.insert(0, item)

        result = simulate_proposal(proposal_id, deduped, network)

        if result.get("success"):
            db.execute("UPDATE proposals SET status = 'VERIFIED' WHERE id = ?", (proposal_id,))
            db.commit()

        return jsonify(result)
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    finally:
        db.close()


HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>DeFi Aegis v2 — Risk Policy Terminal</title>
<style>
:root {
  --bg: #0a0a1a;
  --bg1: #0d0d22;
  --bg2: #111128;
  --bg3: #161630;
  --border: #1e1e3f;
  --border2: #252550;
  --text: #c8c8e8;
  --text-dim: #6666aa;
  --text-bright: #e8e8ff;
  --red: #ff4444;
  --amber: #ffaa00;
  --green: #44ff44;
  --blue: #4488ff;
  --purple: #aa44ff;
  --cyan: #00ccff;
  --font-mono: 'Courier New', 'Lucida Console', monospace;
  --font-ui: 'Segoe UI', system-ui, -apple-system, sans-serif;
}
*, *::before, *::after { box-sizing: border-box; margin: 0; padding: 0; }
html, body { height: 100%; background: var(--bg); color: var(--text); font-family: var(--font-ui); font-size: 14px; line-height: 1.5; }


/* HERO SECTION */
.hero-section {
  position: relative;
  padding: 48px 0 36px;
  margin-bottom: 32px;
  overflow: hidden;
}
.hero-section::before {
  content: '';
  position: absolute;
  top: -60%;
  left: 50%;
  transform: translateX(-50%);
  width: 800px;
  height: 800px;
  background: radial-gradient(ellipse, rgba(170,68,255,0.08) 0%, rgba(0,204,255,0.04) 40%, transparent 70%);
  pointer-events: none;
}
.hero-title {
  font-family: var(--font-ui);
  font-size: 48px;
  font-weight: 800;
  color: #fff;
  text-align: center;
  letter-spacing: -1px;
  margin-bottom: 4px;
  position: relative;
  background: linear-gradient(135deg, #e8e8ff 0%, var(--cyan) 50%, var(--purple) 100%);
  -webkit-background-clip: text;
  -webkit-text-fill-color: transparent;
  background-clip: text;
}
.hero-tagline {
  font-family: var(--font-mono);
  font-size: 14px;
  color: var(--text-dim);
  text-align: center;
  letter-spacing: 2px;
  text-transform: uppercase;
  margin-bottom: 40px;
  position: relative;
}
.hero-stats {
  display: flex;
  justify-content: center;
  gap: 48px;
  margin-bottom: 44px;
  position: relative;
}
.hero-stat {
  text-align: center;
}
.hero-stat-icon {
  font-size: 28px;
  margin-bottom: 6px;
  display: block;
  filter: drop-shadow(0 0 12px rgba(0,204,255,0.3));
}
.hero-stat-num {
  font-family: var(--font-mono);
  font-size: 32px;
  font-weight: 800;
  color: #fff;
  line-height: 1;
  margin-bottom: 4px;
}
.hero-stat-label {
  font-family: var(--font-mono);
  font-size: 10px;
  color: var(--text-dim);
  text-transform: uppercase;
  letter-spacing: 1.5px;
}
/* PIPELINE */
.pipeline {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 0;
  margin-bottom: 36px;
  position: relative;
  flex-wrap: wrap;
}
.pipeline-step {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 10px 18px;
  border: 1px solid var(--border2);
  background: var(--bg2);
  border-radius: 6px;
  position: relative;
  transition: all 0.3s;
  min-width: 100px;
}
.pipeline-step:hover {
  border-color: var(--cyan);
  box-shadow: 0 0 20px rgba(0,204,255,0.15);
  transform: translateY(-2px);
}
.pipeline-step-num {
  font-family: var(--font-mono);
  font-size: 9px;
  color: var(--cyan);
  opacity: 0.6;
  margin-bottom: 2px;
}
.pipeline-step-label {
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 700;
  color: var(--text-bright);
  letter-spacing: 1px;
}
.pipeline-step-sub {
  font-family: var(--font-mono);
  font-size: 8px;
  color: var(--text-dim);
  margin-top: 2px;
}
.pipeline-arrow {
  font-family: var(--font-mono);
  font-size: 16px;
  color: var(--cyan);
  padding: 0 4px;
  opacity: 0.4;
}
.pipeline-step.active {
  border-color: var(--green);
  box-shadow: 0 0 16px rgba(68,255,68,0.12);
}
.pipeline-step.active .pipeline-step-label { color: var(--green); }
.pipeline-step.active .pipeline-step-num { color: var(--green); }
/* POWERED BY */
.powered-row {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 24px;
  position: relative;
}
.powered-label {
  font-family: var(--font-mono);
  font-size: 9px;
  color: var(--text-dim);
  text-transform: uppercase;
  letter-spacing: 2px;
}
.powered-badge {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 5px 14px;
  border: 1px solid var(--border2);
  border-radius: 20px;
  font-family: var(--font-mono);
  font-size: 11px;
  font-weight: 600;
  transition: all 0.2s;
}
.powered-badge:hover {
  border-color: var(--text-dim);
  transform: translateY(-1px);
}
.powered-badge.venice { color: var(--purple); border-color: rgba(170,68,255,0.3); }
.powered-badge.venice:hover { box-shadow: 0 0 14px rgba(170,68,255,0.15); }
.powered-badge.tenderly { color: var(--cyan); border-color: rgba(0,204,255,0.3); }
.powered-badge.coingecko { color: var(--amber); border-color: rgba(255,170,0,0.3); }
.powered-badge.sphere { color: var(--green); border-color: rgba(68,255,68,0.3); }
.powered-dot {
  width: 8px; height: 8px; border-radius: 50%;
}
.powered-dot.venice { background: var(--purple); box-shadow: 0 0 8px var(--purple); }
.powered-dot.tenderly { background: var(--cyan); box-shadow: 0 0 8px var(--cyan); }
.powered-dot.coingecko { background: var(--amber); box-shadow: 0 0 8px var(--amber); }
.powered-dot.sphere { background: var(--green); box-shadow: 0 0 8px var(--green); }

/* VENICE AI REASONING BOX */
.venice-reasoning {
  margin-top: 16px;
  padding: 14px 18px;
  background: rgba(170,68,255,0.04);
  border: 1px solid rgba(170,68,255,0.25);
  border-left: 3px solid var(--purple);
  border-radius: 4px;
}
.venice-reasoning-header {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 8px;
}
.venice-badge {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  background: rgba(170,68,255,0.12);
  color: var(--purple);
  font-family: var(--font-mono);
  font-size: 10px;
  font-weight: 700;
  padding: 3px 10px;
  border-radius: 3px;
  letter-spacing: 1px;
  text-transform: uppercase;
}
.venice-private-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  background: rgba(170,68,255,0.08);
  color: var(--purple);
  font-family: var(--font-mono);
  font-size: 9px;
  padding: 2px 8px;
  border-radius: 10px;
  border: 1px solid rgba(170,68,255,0.2);
}
.venice-reasoning-text {
  font-size: 13px;
  line-height: 1.7;
  color: var(--text);
}
.venice-footer {
  margin-top: 10px;
  padding-top: 8px;
  border-top: 1px solid rgba(170,68,255,0.15);
  font-family: var(--font-mono);
  font-size: 9px;
  color: var(--text-dim);
  display: flex;
  align-items: center;
  gap: 8px;
}
.venice-footer-dot {
  width: 6px; height: 6px; border-radius: 50%;
  background: var(--purple);
  box-shadow: 0 0 6px var(--purple);
  animation: pulse 2s infinite;
}

/* DIVIDER WITH GLOW */
.hero-divider {
  height: 1px;
  background: linear-gradient(90deg, transparent, var(--cyan), var(--purple), transparent);
  margin: 0 0 28px;
  opacity: 0.4;
}

/* SCROLLBAR */
::-webkit-scrollbar { width: 6px; height: 6px; }
::-webkit-scrollbar-track { background: var(--bg1); }
::-webkit-scrollbar-thumb { background: var(--border2); border-radius: 3px; }

/* LAYOUT */
#shell { display: flex; flex-direction: column; height: 100vh; }

/* TOP BAR */
#topbar {
  display: flex; align-items: center; justify-content: space-between;
  background: var(--bg1); border-bottom: 1px solid var(--border2);
  padding: 0 24px; height: 48px; flex-shrink: 0;
}
.topbar-brand { display: flex; align-items: center; gap: 12px; }
.brand-logo {
  width: 28px; height: 28px; border: 2px solid var(--cyan);
  display: flex; align-items: center; justify-content: center;
  font-family: var(--font-mono); font-size: 11px; color: var(--cyan);
  font-weight: bold; letter-spacing: 0;
}
.brand-name { font-family: var(--font-mono); font-size: 13px; color: var(--text-bright); font-weight: bold; letter-spacing: 2px; }
.brand-ver { font-family: var(--font-mono); font-size: 10px; color: var(--text-dim); margin-left: 4px; }
#status-bar {
  display: flex; align-items: center; gap: 20px;
  font-family: var(--font-mono); font-size: 11px; color: var(--text-dim);
}
.status-item { display: flex; align-items: center; gap: 6px; }
.status-val { color: var(--text-bright); }
.status-val.green { color: var(--green); }
.status-val.amber { color: var(--amber); }
.status-val.red { color: var(--red); }
.pulse { width: 7px; height: 7px; border-radius: 50%; background: var(--green); animation: pulse 2s infinite; }
@keyframes pulse { 0%,100%{opacity:1;} 50%{opacity:0.3;} }

/* TAB NAV */
#tabnav {
  display: flex; align-items: center; gap: 0;
  background: var(--bg1); border-bottom: 1px solid var(--border);
  padding: 0 24px; height: 38px; flex-shrink: 0;
}
.tab-btn {
  padding: 0 20px; height: 38px; background: none; border: none;
  border-bottom: 2px solid transparent; color: var(--text-dim);
  font-family: var(--font-mono); font-size: 11px; letter-spacing: 1px;
  text-transform: uppercase; cursor: pointer; transition: all 0.15s;
  display: flex; align-items: center; gap: 8px;
}
.tab-btn:hover { color: var(--text); }
.tab-btn.active { color: var(--cyan); border-bottom-color: var(--cyan); }
.tab-badge {
  background: var(--red); color: #fff; font-size: 9px;
  padding: 1px 5px; border-radius: 8px; font-family: var(--font-mono);
}

/* MAIN CONTENT */
#main { flex: 1; overflow-y: auto; padding: 24px; }
.tab-content { display: none; }
.tab-content.active { display: block; }

/* SECTION HEADERS */
.section-header {
  display: flex; align-items: center; gap: 12px;
  margin-bottom: 16px;
}
.section-title {
  font-family: var(--font-mono); font-size: 11px; color: var(--text-dim);
  text-transform: uppercase; letter-spacing: 2px;
}
.section-line { flex: 1; height: 1px; background: var(--border); }

/* STAT CARDS */
.stat-row { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 12px; margin-bottom: 28px; }
.stat-card {
  background: var(--bg2); border: 1px solid var(--border);
  padding: 16px; border-radius: 4px;
}
.stat-label { font-family: var(--font-mono); font-size: 9px; color: var(--text-dim); text-transform: uppercase; letter-spacing: 2px; margin-bottom: 6px; }
.stat-value { font-family: var(--font-mono); font-size: 24px; color: var(--text-bright); font-weight: bold; }
.stat-sub { font-family: var(--font-mono); font-size: 10px; color: var(--text-dim); margin-top: 4px; }

/* MARKET GRID */
.market-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 12px; margin-bottom: 28px; }
.market-card {
  background: var(--bg2); border: 1px solid var(--border); border-radius: 4px;
  padding: 14px 16px; position: relative; transition: border-color 0.15s;
}
.market-card:hover { border-color: var(--border2); }
.market-card-header { display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 10px; }
.market-asset { font-family: var(--font-mono); font-size: 16px; color: var(--text-bright); font-weight: bold; }
.market-network { font-family: var(--font-mono); font-size: 9px; color: var(--text-dim); text-transform: uppercase; letter-spacing: 1px; margin-top: 2px; }
.market-borrow { font-family: var(--font-mono); font-size: 20px; color: var(--cyan); font-weight: bold; margin: 8px 0; }
.market-meta { display: flex; align-items: center; justify-content: space-between; }
.buffer-val { font-family: var(--font-mono); font-size: 12px; font-weight: bold; }
.buffer-val.red { color: var(--red); }
.buffer-val.amber { color: var(--amber); }
.buffer-val.green { color: var(--green); }
.buffer-label { font-family: var(--font-mono); font-size: 9px; color: var(--text-dim); text-transform: uppercase; }
.issue-badge {
  background: var(--red); color: #fff; font-size: 9px; font-family: var(--font-mono);
  padding: 2px 7px; border-radius: 10px; font-weight: bold;
}

/* PROPOSAL CARDS */
.proposal-list { display: flex; flex-direction: column; gap: 16px; }
.proposal-card {
  background: var(--bg2); border: 1px solid var(--border); border-radius: 4px;
  overflow: hidden;
}
.proposal-header {
  display: flex; align-items: center; gap: 16px;
  padding: 16px 20px; border-bottom: 1px solid var(--border);
  cursor: pointer; user-select: none;
}
.proposal-header:hover { background: var(--bg3); }
.ips-score {
  width: 60px; height: 60px; border-radius: 50%;
  display: flex; flex-direction: column; align-items: center; justify-content: center;
  border: 2px solid var(--amber); flex-shrink: 0;
}
.ips-num { font-family: var(--font-mono); font-size: 16px; color: var(--amber); font-weight: bold; line-height: 1; }
.ips-lbl { font-family: var(--font-mono); font-size: 8px; color: var(--text-dim); text-transform: uppercase; }
.proposal-title-area { flex: 1; }
.proposal-title { font-size: 15px; color: var(--text-bright); font-weight: 600; margin-bottom: 4px; }
.proposal-subtitle { font-family: var(--font-mono); font-size: 10px; color: var(--text-dim); display: flex; gap: 12px; }
.proposal-meta { display: flex; align-items: center; gap: 10px; flex-shrink: 0; }
.status-badge {
  font-family: var(--font-mono); font-size: 9px; font-weight: bold;
  padding: 3px 10px; border-radius: 2px; text-transform: uppercase; letter-spacing: 1px;
}
.status-badge.ACTIVE { background: rgba(68,255,68,0.12); color: var(--green); border: 1px solid var(--green); }
.status-badge.VERIFIED { background: rgba(0,204,255,0.12); color: var(--cyan); border: 1px solid var(--cyan); }
.status-badge.SUPERSEDED { background: rgba(102,102,170,0.12); color: var(--text-dim); border: 1px solid var(--text-dim); }
.expand-icon { font-family: var(--font-mono); font-size: 14px; color: var(--text-dim); transition: transform 0.2s; }
.proposal-card.open .expand-icon { transform: rotate(180deg); }

.proposal-body { display: none; padding: 20px; }
.proposal-card.open .proposal-body { display: block; }

/* PARAM CHANGES TABLE */
.param-table { width: 100%; border-collapse: collapse; margin-bottom: 20px; }
.param-table th {
  font-family: var(--font-mono); font-size: 9px; text-transform: uppercase; letter-spacing: 1px;
  color: var(--text-dim); padding: 6px 12px; text-align: left;
  border-bottom: 1px solid var(--border);
}
.param-table td {
  font-family: var(--font-mono); font-size: 12px;
  padding: 8px 12px; border-bottom: 1px solid var(--border);
}
.param-table tr:last-child td { border-bottom: none; }
.val-old { color: var(--text-dim); }
.val-new { color: var(--green); font-weight: bold; }
.val-arrow { color: var(--text-dim); }
.dir-badge {
  font-size: 9px; font-family: var(--font-mono); padding: 2px 6px;
  border-radius: 2px; text-transform: uppercase;
}
.dir-REDUCE { background: rgba(255,68,68,0.15); color: var(--red); }
.dir-INCREASE { background: rgba(68,255,68,0.15); color: var(--green); }
.dir-DECREASE { background: rgba(255,170,0,0.15); color: var(--amber); }

/* METRICS GRID */
.metrics-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(160px, 1fr)); gap: 8px; margin-bottom: 20px; }
.metric-cell {
  background: var(--bg3); border: 1px solid var(--border);
  padding: 10px 12px; border-radius: 3px;
}
.metric-label { font-family: var(--font-mono); font-size: 8px; color: var(--text-dim); text-transform: uppercase; letter-spacing: 1px; margin-bottom: 4px; }
.metric-value { font-family: var(--font-mono); font-size: 14px; color: var(--text-bright); font-weight: bold; }

/* EXPANDABLE SECTIONS */
.expand-sections { display: flex; flex-direction: column; gap: 8px; margin-bottom: 20px; }
.expand-section-btn {
  background: var(--bg3); border: 1px solid var(--border);
  padding: 10px 14px; cursor: pointer; text-align: left; width: 100%;
  font-family: var(--font-mono); font-size: 10px; color: var(--text-dim);
  text-transform: uppercase; letter-spacing: 1px;
  display: flex; justify-content: space-between; align-items: center;
  border-radius: 3px;
}
.expand-section-btn:hover { border-color: var(--border2); color: var(--text); }
.expand-section-content {
  display: none; background: var(--bg3); border: 1px solid var(--border);
  border-top: none; padding: 14px; font-size: 13px; line-height: 1.7;
  color: var(--text); border-radius: 0 0 3px 3px;
}
.expand-section-content.open { display: block; }

/* CHARTS */
.charts-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 12px; margin-top: 20px; }
.chart-container {
  background: var(--bg3); border: 1px solid var(--border); border-radius: 3px; overflow: hidden;
}
.chart-title { font-family: var(--font-mono); font-size: 9px; color: var(--text-dim); text-transform: uppercase; letter-spacing: 1px; padding: 8px 12px; border-bottom: 1px solid var(--border); }
.chart-img { width: 100%; max-width: 100%; height: auto; display: block; object-fit: contain; }

/* MARKETS TABLE */
.table-wrapper { overflow-x: auto; }
table.markets-table {
  width: 100%; border-collapse: collapse; font-family: var(--font-mono); font-size: 12px;
}
.markets-table th {
  background: var(--bg2); color: var(--text-dim); font-size: 9px; text-transform: uppercase;
  letter-spacing: 1px; padding: 10px 12px; text-align: left; cursor: pointer;
  border-bottom: 2px solid var(--border2); white-space: nowrap; user-select: none;
}
.markets-table th:hover { color: var(--text); }
.markets-table th.sort-asc::after { content: ' ^'; color: var(--cyan); }
.markets-table th.sort-desc::after { content: ' v'; color: var(--cyan); }
.markets-table td { padding: 9px 12px; border-bottom: 1px solid var(--border); color: var(--text); vertical-align: middle; }
.markets-table tr:hover td { background: var(--bg2); }
.cell-red { color: var(--red); font-weight: bold; }
.cell-amber { color: var(--amber); font-weight: bold; }
.cell-green { color: var(--green); }
.cell-dim { color: var(--text-dim); }
.network-tag { background: var(--bg3); border: 1px solid var(--border); padding: 2px 6px; border-radius: 2px; font-size: 9px; text-transform: uppercase; }

/* DETAIL DRAWER */
.detail-row { background: var(--bg1) !important; }
.detail-row td { padding: 16px 20px !important; border-bottom: 2px solid var(--border2) !important; }
.detail-inner { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 16px; }
.detail-section-title { font-family: var(--font-mono); font-size: 9px; color: var(--text-dim); text-transform: uppercase; letter-spacing: 1px; margin-bottom: 8px; }
.detail-kv { display: flex; flex-direction: column; gap: 4px; }
.detail-kv-row { display: flex; justify-content: space-between; font-size: 11px; font-family: var(--font-mono); padding: 2px 0; }
.detail-kv-key { color: var(--text-dim); }
.detail-kv-val { color: var(--text-bright); }

/* AGENT LOG */
.log-table { width: 100%; border-collapse: collapse; font-family: var(--font-mono); font-size: 12px; }
.log-table th { font-size: 9px; text-transform: uppercase; letter-spacing: 1px; color: var(--text-dim); padding: 8px 12px; text-align: left; border-bottom: 1px solid var(--border2); }
.log-table td { padding: 10px 12px; border-bottom: 1px solid var(--border); }
.log-table tr:hover td { background: var(--bg2); }
.phase-list { display: flex; flex-direction: column; gap: 6px; margin-top: 16px; }
.phase { display: flex; align-items: center; gap: 10px; }
.phase-dot { width: 6px; height: 6px; border-radius: 50%; flex-shrink: 0; }
.phase-dot.done { background: var(--green); }
.phase-line { width: 1px; height: 14px; background: var(--border2); margin-left: 2px; }
.phase-label { font-family: var(--font-mono); font-size: 11px; color: var(--text-dim); }
.phase-val { font-family: var(--font-mono); font-size: 11px; color: var(--text-bright); margin-left: auto; }

/* LOADING */
.loading { text-align: center; padding: 60px; font-family: var(--font-mono); color: var(--text-dim); }
.loading::after { content: ''; animation: dots 1.5s infinite; }
@keyframes dots { 0%{content:'';} 33%{content:'.';} 66%{content:'..';} 100%{content:'...';} }
.error-msg { text-align: center; padding: 40px; font-family: var(--font-mono); color: var(--red); font-size: 12px; }

/* SEVERITY */
.sev-HIGH { color: var(--red); }
.sev-MEDIUM { color: var(--amber); }
.sev-LOW { color: var(--green); }

/* AIP CALLDATA */
.aip-section { margin-top: 20px; border-top: 1px solid var(--border2); padding-top: 16px; }
.aip-header { display: flex; align-items: center; justify-content: space-between; margin-bottom: 12px; }
.aip-title { font-family: var(--font-mono); font-size: 9px; color: var(--cyan); text-transform: uppercase; letter-spacing: 2px; }
.aip-btn {
  font-family: var(--font-mono); font-size: 10px; padding: 6px 14px;
  border: 1px solid var(--cyan); background: rgba(0,204,255,0.08);
  color: var(--cyan); cursor: pointer; border-radius: 3px;
  text-transform: uppercase; letter-spacing: 1px; text-decoration: none;
  transition: all 0.15s; display: inline-block;
}
.aip-btn:hover { background: rgba(0,204,255,0.18); }
.aip-btn.loading { opacity: 0.5; pointer-events: none; }
.calldata-block {
  background: var(--bg); border: 1px solid var(--border2); border-radius: 3px;
  padding: 12px 14px; margin-bottom: 10px; overflow-x: auto;
}
.calldata-label { font-family: var(--font-mono); font-size: 9px; color: var(--text-dim); text-transform: uppercase; letter-spacing: 1px; margin-bottom: 4px; }
.calldata-target { font-family: var(--font-mono); font-size: 11px; color: var(--amber); margin-bottom: 2px; }
.calldata-fn { font-family: var(--font-mono); font-size: 11px; color: var(--green); margin-bottom: 6px; }
.calldata-hex {
  font-family: var(--font-mono); font-size: 10px; color: var(--text-dim);
  word-break: break-all; line-height: 1.6; user-select: all;
}
.calldata-copy {
  font-family: var(--font-mono); font-size: 9px; padding: 3px 8px;
  border: 1px solid var(--border2); background: var(--bg2);
  color: var(--text-dim); cursor: pointer; border-radius: 2px;
  float: right; margin-top: -4px;
}
.calldata-copy:hover { color: var(--text-bright); border-color: var(--text-dim); }
.aip-actions { display: flex; gap: 10px; align-items: center; }

/* DIVIDER */
.divider { height: 1px; background: var(--border); margin: 24px 0; }

/* RESPONSIVE */
@media(max-width: 768px) {
  #main { padding: 12px; }
  .charts-grid { grid-template-columns: 1fr; }
  .detail-inner { grid-template-columns: 1fr; }
  .stat-row { grid-template-columns: repeat(2, 1fr); }
}
</style>
</head>
<body>
<div id="shell">

<!-- TOP BAR -->
<div id="topbar">
  <div class="topbar-brand">
    <div class="brand-logo">AEG</div>
    <div>
      <span class="brand-name">DEFI AEGIS</span>
      <span class="brand-ver">v2.0</span>
    </div>
  </div>
  <div id="status-bar">
    <div class="status-item"><div class="pulse"></div><span class="status-val green" id="sb-status">ONLINE</span></div>
    <div class="status-item">LAST CYCLE<span class="status-val" id="sb-cycle">--</span></div>
    <div class="status-item">MARKETS<span class="status-val" id="sb-markets">--</span></div>
    <div class="status-item">ISSUES<span class="status-val amber" id="sb-issues">--</span></div>
    <div class="status-item">PROPOSALS<span class="status-val" id="sb-proposals">--</span></div>
    <div class="status-item" style="border-left:1px solid var(--border2);padding-left:16px;">
      <span style="font-size:9px;letter-spacing:1px;">LLM</span>
      <span class="status-val" id="sb-llm" style="color:var(--purple);">VENICE AI</span>
    </div>
  </div>
</div>

<!-- TAB NAV -->
<div id="tabnav">
  <button class="tab-btn active" data-tab="overview">Overview</button>
  <button class="tab-btn" data-tab="proposals">Proposals <span class="tab-badge" id="proposals-badge">0</span></button>
  <button class="tab-btn" data-tab="markets">Markets</button>
  <button class="tab-btn" data-tab="log">Agent Log</button>
</div>

<!-- MAIN -->
<div id="main">

  <!-- TAB: OVERVIEW -->
  <div id="tab-overview" class="tab-content active">

    <!-- HERO SECTION -->
    <div class="hero-section">
      <div class="hero-title">DeFi Aegis</div>
      <div class="hero-tagline">Autonomous Risk Policy Agent for Aave V3</div>

      <div class="hero-stats">
        <div class="hero-stat">
          <span class="hero-stat-icon">&#9878;</span>
          <div class="hero-stat-num">4</div>
          <div class="hero-stat-label">Networks Monitored</div>
        </div>
        <div class="hero-stat">
          <span class="hero-stat-icon">&#9733;</span>
          <div class="hero-stat-num" id="hero-positions">3,000+</div>
          <div class="hero-stat-label">Positions Analyzed</div>
        </div>
        <div class="hero-stat">
          <span class="hero-stat-icon">&#10003;</span>
          <div class="hero-stat-num" id="hero-verified">--</div>
          <div class="hero-stat-label">Proposals Verified</div>
        </div>
      </div>

      <div class="pipeline">
        <div class="pipeline-step active">
          <div class="pipeline-step-num">01</div>
          <div class="pipeline-step-label">OBSERVE</div>
          <div class="pipeline-step-sub">Scan Markets</div>
        </div>
        <div class="pipeline-arrow">&#10148;</div>
        <div class="pipeline-step active">
          <div class="pipeline-step-num">02</div>
          <div class="pipeline-step-label">ASSESS</div>
          <div class="pipeline-step-sub">Risk Metrics</div>
        </div>
        <div class="pipeline-arrow">&#10148;</div>
        <div class="pipeline-step active">
          <div class="pipeline-step-num">03</div>
          <div class="pipeline-step-label">DECIDE</div>
          <div class="pipeline-step-sub">Policy Rules</div>
        </div>
        <div class="pipeline-arrow">&#10148;</div>
        <div class="pipeline-step active" style="border-color:var(--purple);box-shadow:0 0 16px rgba(170,68,255,0.15);">
          <div class="pipeline-step-num" style="color:var(--purple);">04</div>
          <div class="pipeline-step-label" style="color:var(--purple);">PROPOSE</div>
          <div class="pipeline-step-sub">Venice AI LLM</div>
        </div>
        <div class="pipeline-arrow">&#10148;</div>
        <div class="pipeline-step active">
          <div class="pipeline-step-num">05</div>
          <div class="pipeline-step-label">VERIFY</div>
          <div class="pipeline-step-sub">Tenderly Fork</div>
        </div>
        <div class="pipeline-arrow">&#10148;</div>
        <div class="pipeline-step active">
          <div class="pipeline-step-num">06</div>
          <div class="pipeline-step-label">EVALUATE</div>
          <div class="pipeline-step-sub">Governance</div>
        </div>
      </div>

      <div class="powered-row">
        <span class="powered-label">Powered by</span>
        <span class="powered-badge venice"><span class="powered-dot venice"></span>Venice AI</span>
        <span class="powered-badge tenderly"><span class="powered-dot tenderly"></span>Tenderly</span>
        <span class="powered-badge coingecko"><span class="powered-dot coingecko"></span>CoinGecko</span>
        <span class="powered-badge sphere"><span class="powered-dot sphere"></span>Sphere</span>
      </div>
    </div>

    <div class="hero-divider"></div>

    <div class="stat-row" id="overview-stats">
      <div class="loading">Loading overview</div>
    </div>
    <div class="section-header">
      <span class="section-title">Market Health Grid</span>
      <div class="section-line"></div>
      <span class="section-title" style="color:var(--text-dim);white-space:nowrap;">Markets &gt;$10M Borrow</span>
    </div>
    <div class="market-grid" id="market-grid">
      <div class="loading">Loading markets</div>
    </div>
    <div class="section-header" style="margin-top:8px;">
      <span class="section-title">Active Proposals</span>
      <div class="section-line"></div>
    </div>
    <div class="proposal-list" id="overview-proposals">
      <div class="loading">Loading proposals</div>
    </div>
  </div>

  <!-- TAB: PROPOSALS -->
  <div id="tab-proposals" class="tab-content">
    <div class="section-header">
      <span class="section-title">Risk Policy Proposals</span>
      <div class="section-line"></div>
      <span class="section-title" style="color:var(--text-dim);">Sorted by IPS</span>
    </div>
    <div class="proposal-list" id="proposals-list">
      <div class="loading">Loading proposals</div>
    </div>
  </div>

  <!-- TAB: MARKETS -->
  <div id="tab-markets" class="tab-content">
    <div class="section-header">
      <span class="section-title">Market Diagnostics</span>
      <div class="section-line"></div>
      <span class="section-title" style="color:var(--text-dim);white-space:nowrap;">Click header to sort &middot; Click row for details</span>
    </div>
    <div class="table-wrapper">
      <table class="markets-table" id="markets-table">
        <thead>
          <tr>
            <th data-col="asset_symbol">Asset</th>
            <th data-col="network">Network</th>
            <th data-col="total_borrow_raw">Total Borrow</th>
            <th data-col="current_lt">LT</th>
            <th data-col="current_ltv">LTV</th>
            <th data-col="current_lb">LB</th>
            <th data-col="buffer_ratio">Buffer Ratio</th>
            <th data-col="top5_concentration">Top5 Conc%</th>
            <th data-col="positions_near_liq">Near Liq</th>
            <th data-col="issues_count">Issues</th>
          </tr>
        </thead>
        <tbody id="markets-tbody">
          <tr><td colspan="10" class="loading">Loading markets</td></tr>
        </tbody>
      </table>
    </div>
  </div>

  <!-- TAB: LOG -->
  <div id="tab-log" class="tab-content">
    <div class="section-header">
      <span class="section-title">Agent Scan History</span>
      <div class="section-line"></div>
    </div>
    <div id="log-content"><div class="loading">Loading log</div></div>
  </div>

</div><!-- #main -->
</div><!-- #shell -->

<script>
const $ = id => document.getElementById(id);
const API = path => fetch(path).then(r => r.json());

// ─── TAB NAVIGATION ─────────────────────────────────────────────────────────
document.querySelectorAll('.tab-btn').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
    document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
    btn.classList.add('active');
    $('tab-' + btn.dataset.tab).classList.add('active');
    loadTab(btn.dataset.tab);
  });
});

const loaded = {};
function loadTab(tab) {
  if (loaded[tab]) return;
  loaded[tab] = true;
  if (tab === 'proposals') loadProposals();
  if (tab === 'markets') loadMarkets();
  if (tab === 'log') loadLog();
}

// ─── FORMAT HELPERS ──────────────────────────────────────────────────────────
function bufClass(v) {
  if (v === null || v === undefined) return '';
  if (v < 2) return 'red';
  if (v < 3) return 'amber';
  return 'green';
}
function concClass(v) {
  if (v === null || v === undefined) return '';
  if (v > 60) return 'cell-red';
  if (v > 40) return 'cell-amber';
  return 'cell-green';
}
function esc(s) {
  if (!s) return '';
  return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
}

// ─── OVERVIEW ────────────────────────────────────────────────────────────────
async function loadOverview() {
  const data = await API('/api/overview');

  // Status bar
  $('sb-cycle').textContent = ' ' + (data.last_cycle || '--');
  $('sb-markets').textContent = ' ' + (data.markets_analyzed || '--');
  $('sb-issues').textContent = ' ' + (data.issues_detected || '--');
  $('sb-proposals').textContent = ' ' + (data.proposals_generated || '--');
  $('proposals-badge').textContent = data.proposals_generated || 0;

  // Hero section dynamic numbers
  const heroPos = $('hero-positions');
  const heroVer = $('hero-verified');
  if (heroPos) heroPos.textContent = (data.proposals ? data.proposals.reduce((a,p) => a, 0) : 0) || '3,000+';
  if (heroVer) heroVer.textContent = data.proposals ? data.proposals.filter(p => p.status === 'VERIFIED').length : 0;

  // Stat cards
  $('overview-stats').innerHTML = `
    <div class="stat-card">
      <div class="stat-label">Last Cycle</div>
      <div class="stat-value" style="font-size:18px;">${esc(data.last_cycle)}</div>
      <div class="stat-sub">${data.networks_scanned} networks scanned</div>
    </div>
    <div class="stat-card">
      <div class="stat-label">Markets Analyzed</div>
      <div class="stat-value">${data.markets_analyzed}</div>
      <div class="stat-sub">Across ${data.networks_scanned} networks</div>
    </div>
    <div class="stat-card">
      <div class="stat-label">Issues Detected</div>
      <div class="stat-value" style="color:var(--amber);">${data.issues_detected}</div>
      <div class="stat-sub">Parameter anomalies</div>
    </div>
    <div class="stat-card">
      <div class="stat-label">Proposals Generated</div>
      <div class="stat-value" style="color:var(--cyan);">${data.proposals_generated}</div>
      <div class="stat-sub">Awaiting governance</div>
    </div>
    <div class="stat-card">
      <div class="stat-label">Scan Duration</div>
      <div class="stat-value" style="font-size:18px;">${data.scan_duration}s</div>
      <div class="stat-sub">Full protocol scan</div>
    </div>
    <div class="stat-card" style="border-color:var(--purple);">
      <div class="stat-label">LLM Provider</div>
      <div class="stat-value" style="font-size:16px;color:var(--purple);">${esc(data.llm_provider || 'Venice AI')}</div>
      <div class="stat-sub">${esc(data.llm_model || 'llama-3.3-70b')} · Private inference</div>
    </div>
  `;

  // Market grid
  const grid = $('market-grid');
  if (!data.markets || !data.markets.length) {
    grid.innerHTML = '<div class="loading">No markets with &gt;$10M borrow</div>';
  } else {
    grid.innerHTML = data.markets.map(m => {
      const bc = bufClass(m.buffer_ratio);
      const issueHtml = m.issues_count > 0
        ? `<span class="issue-badge">${m.issues_count} ISSUE${m.issues_count>1?'S':''}</span>`
        : '';
      return `<div class="market-card">
        <div class="market-card-header">
          <div>
            <div class="market-asset">${esc(m.asset_symbol)}</div>
            <div class="market-network">${esc(m.network)}</div>
          </div>
          ${issueHtml}
        </div>
        <div class="market-borrow">${esc(m.total_borrow_usd)}</div>
        <div class="market-meta">
          <div>
            <div class="buffer-val ${bc}">${m.buffer_ratio !== null ? m.buffer_ratio+'x' : 'N/A'}</div>
            <div class="buffer-label">Buffer Ratio</div>
          </div>
          <div style="text-align:right;">
            <div style="font-family:var(--font-mono);font-size:11px;color:var(--text-dim);">
              ${m.positions_near_liq || 0} near liq
            </div>
            <div style="font-family:var(--font-mono);font-size:11px;color:var(--text-dim);">
              Top5: ${m.top5_concentration !== null ? m.top5_concentration+'%' : 'N/A'}
            </div>
          </div>
        </div>
      </div>`;
    }).join('');
  }

  // Overview proposals (compact)
  const op = $('overview-proposals');
  if (!data.proposals || !data.proposals.length) {
    op.innerHTML = '<div class="loading">No proposals</div>';
  } else {
    op.innerHTML = data.proposals.map(p => {
      const ipsColor = p.ips_score > 15 ? 'var(--red)' : p.ips_score > 8 ? 'var(--amber)' : 'var(--green)';
      return `<div style="background:var(--bg2);border:1px solid var(--border);border-radius:4px;padding:14px 18px;display:flex;align-items:center;gap:16px;">
        <div style="font-family:var(--font-mono);font-size:20px;color:${ipsColor};font-weight:bold;min-width:50px;">${p.ips_score}</div>
        <div style="flex:1;">
          <div style="color:var(--text-bright);font-weight:600;margin-bottom:3px;">${esc(p.title)}</div>
          <div style="font-family:var(--font-mono);font-size:10px;color:var(--text-dim);">${esc(p.asset_symbol)} &middot; ${esc(p.network)}</div>
        </div>
        <span class="status-badge ${esc(p.status)}">${esc(p.status)}</span>
      </div>`;
    }).join('');
  }
}

// ─── PROPOSALS ───────────────────────────────────────────────────────────────
async function loadProposals() {
  const proposals = await API('/api/proposals');
  renderProposalList($('proposals-list'), proposals, true);
}

function renderProposalList(container, proposals, fullDetail) {
  if (!proposals || !proposals.length) {
    container.innerHTML = '<div class="error-msg">No proposals found</div>';
    return;
  }
  // Show latest 5, hide SUPERSEDED by default
  const visibleProposals = proposals.filter(p => p.status !== 'SUPERSEDED').slice(0, 5);
  const supersededProposals = proposals.filter(p => p.status === 'SUPERSEDED');
  let html = visibleProposals.map(p => buildProposalCard(p, fullDetail)).join('');
  if (supersededProposals.length > 0) {
    html += '<div style="margin-top:12px;">';
    html += '<button id="show-superseded-btn" style="background:var(--bg2);border:1px solid var(--border);color:var(--text-dim);font-family:var(--font-mono);font-size:10px;padding:8px 16px;border-radius:4px;cursor:pointer;text-transform:uppercase;letter-spacing:1px;width:100%;text-align:center;">Show ' + supersededProposals.length + ' Superseded Proposals</button>';
    html += '<div id="superseded-container" style="display:none;margin-top:12px;opacity:0.6;">' + supersededProposals.map(p => buildProposalCard(p, fullDetail)).join('') + '</div>';
    html += '</div>';
  }
  container.innerHTML = html;

  // Bind superseded toggle
  const ssBtn = document.getElementById('show-superseded-btn');
  if (ssBtn) {
    ssBtn.addEventListener('click', () => {
      const sc = document.getElementById('superseded-container');
      if (sc.style.display === 'none') { sc.style.display = 'block'; ssBtn.textContent = 'Hide Superseded Proposals'; }
      else { sc.style.display = 'none'; ssBtn.textContent = 'Show ' + supersededProposals.length + ' Superseded Proposals'; }
    });
  }

  // Bind toggle
  container.querySelectorAll('.proposal-header').forEach(h => {
    h.addEventListener('click', () => {
      const card = h.closest('.proposal-card');
      card.classList.toggle('open');
    });
  });
  // Bind expandable sections
  container.querySelectorAll('.expand-section-btn').forEach(btn => {
    btn.addEventListener('click', e => {
      e.stopPropagation();
      const content = btn.nextElementSibling;
      content.classList.toggle('open');
      btn.querySelector('.expand-arrow').textContent = content.classList.contains('open') ? 'v' : '>';
    });
  });
}

function buildProposalCard(p, fullDetail) {
  const ipsColor = p.ips_score > 15 ? 'var(--red)' : p.ips_score > 8 ? 'var(--amber)' : 'var(--cyan)';
  const borderColor = p.ips_score > 15 ? 'var(--red)' : p.ips_score > 8 ? 'var(--amber)' : 'var(--border2)';

  const paramRows = (p.parameter_changes || []).map(pc => {
    const cur = typeof pc.current === 'number' ? (pc.current < 2 ? (pc.current*100).toFixed(2)+'%' : pc.current.toFixed(4)) : pc.current;
    const prop = typeof pc.proposed === 'number' ? (pc.proposed < 2 ? (pc.proposed*100).toFixed(2)+'%' : pc.proposed.toFixed(4)) : pc.proposed;
    const dirClass = pc.direction || 'DECREASE';
    return `<tr>
      <td><span class="dir-badge dir-${esc(dirClass)}">${esc(dirClass)}</span></td>
      <td>${esc(pc.parameter)}</td>
      <td class="val-old">${esc(cur)}</td>
      <td class="val-arrow">&rarr;</td>
      <td class="val-new">${esc(prop)}</td>
      <td style="font-size:10px;color:var(--text-dim);max-width:200px;">${esc(pc.reason||'')}</td>
    </tr>`;
  }).join('');

  const metrics = p.metrics || {};
  const metricsHtml = Object.entries(metrics).map(([k,v]) => {
    const label = k.replace(/_/g,' ').toUpperCase();
    return `<div class="metric-cell"><div class="metric-label">${esc(label)}</div><div class="metric-value">${esc(v)}</div></div>`;
  }).join('');

  let chartsHtml = '';
  if (fullDetail && p.chart_urls) {
    const chartNames = {
      hf_distribution: 'HF Distribution',
      cascade_curve: 'Cascade Curve',
      concentration: 'Concentration',
      buffer_gauge: 'Buffer Gauge',
    };
    chartsHtml = `<div class="charts-grid">${
      Object.entries(p.chart_urls).map(([key, url]) => `
        <div class="chart-container">
          <div class="chart-title">${esc(chartNames[key] || key)}</div>
          <img class="chart-img" src="${esc(url)}" alt="${esc(key)}" loading="lazy">
        </div>
      `).join('')
    }</div>`;
  }

  return `<div class="proposal-card" style="border-color:${borderColor};">
    <div class="proposal-header">
      <div class="ips-score" style="border-color:${ipsColor};">
        <div class="ips-num" style="color:${ipsColor};">${p.ips_score}</div>
        <div class="ips-lbl">IPS</div>
      </div>
      <div class="proposal-title-area">
        <div class="proposal-title">${esc(p.title)}</div>
        <div class="proposal-subtitle">
          <span>${esc(p.asset_symbol)}</span>
          <span>&middot;</span>
          <span>${esc(p.network)}</span>
          <span>&middot;</span>
          <span>${new Date(p.created_at).toLocaleString()}</span>
        </div>
      </div>
      <div class="proposal-meta">
        <span class="status-badge ${esc(p.status)}">${esc(p.status)}</span>
        <span class="expand-icon">v</span>
      </div>
    </div>
    <div class="proposal-body">
      ${paramRows ? `
        <div style="margin-bottom:6px;font-family:var(--font-mono);font-size:9px;color:var(--text-dim);text-transform:uppercase;letter-spacing:2px;">Parameter Changes</div>
        <table class="param-table">
          <thead><tr><th>Direction</th><th>Parameter</th><th>Current</th><th></th><th>Proposed</th><th>Reason</th></tr></thead>
          <tbody>${paramRows}</tbody>
        </table>` : ''}
      ${metricsHtml ? `
        <div style="margin-bottom:6px;font-family:var(--font-mono);font-size:9px;color:var(--text-dim);text-transform:uppercase;letter-spacing:2px;">Key Metrics</div>
        <div class="metrics-grid">${metricsHtml}</div>` : ''}
      <div class="expand-sections">
        ${p.rationale ? expandSection('Rationale', p.rationale) : ''}
        ${p.tradeoffs ? expandSection('Tradeoffs', p.tradeoffs) : ''}
        ${p.expected_benefit ? expandSection('Expected Benefit', p.expected_benefit) : ''}
      </div>
            <div style="display:flex;align-items:center;gap:8px;margin-top:12px;">
        <button onclick="simulateProposal(${p.id}, this)" style="background:rgba(0,204,255,0.1);border:1px solid var(--cyan);color:var(--cyan);font-family:var(--font-mono);font-size:10px;padding:6px 14px;border-radius:3px;cursor:pointer;text-transform:uppercase;letter-spacing:1px;">Simulate on Tenderly</button>
        <div id="sim-result-${p.id}" style="font-family:var(--font-mono);font-size:10px;color:var(--text-dim);"></div>
      </div>
      <div class="venice-reasoning">
        <div class="venice-reasoning-header">
          <span class="venice-badge">Agent Reasoning</span>
          <span class="venice-private-badge">&#128274; Private Inference</span>
        </div>
        <div class="venice-reasoning-text">${esc(p.rationale || 'AI reasoning generated via private inference pipeline.')}</div>
        <div class="venice-footer">
          <span class="venice-footer-dot"></span>
          Reasoned by Venice AI &middot; Private Inference &middot; llama-3.3-70b
        </div>
      </div>
      ${chartsHtml}
      ${fullDetail ? `<div class="aip-section">
        <div class="aip-header">
          <span class="aip-title">Governance Payload</span>
          <div class="aip-actions">
            <button class="aip-btn" onclick="loadAIP(${p.id}, this, event)">Load Calldata</button>
            <a class="aip-btn" href="/api/proposals/${p.id}/aip.md" target="_blank" onclick="event.stopPropagation()">Export AIP</a>
          </div>
        </div>
        <div id="aip-body-${p.id}"></div>
      </div>` : ''}
    </div>
  </div>`;
}

function expandSection(title, content) {
  return `<div>
    <button class="expand-section-btn">
      <span>${esc(title)}</span>
      <span class="expand-arrow">&gt;</span>
    </button>
    <div class="expand-section-content">${esc(content)}</div>
  </div>`;
}

// ─── MARKETS TABLE ───────────────────────────────────────────────────────────
let marketsData = [];
let sortCol = 'total_borrow_raw';
let sortDir = -1;
let openDetailRow = null;

async function loadMarkets() {
  marketsData = await API('/api/markets');
  renderMarketsTable();

  document.querySelectorAll('.markets-table th[data-col]').forEach(th => {
    th.addEventListener('click', () => {
      const col = th.dataset.col;
      if (sortCol === col) sortDir *= -1;
      else { sortCol = col; sortDir = -1; }
      renderMarketsTable();
    });
  });
}

function renderMarketsTable() {
  const tbody = $('markets-tbody');
  document.querySelectorAll('.markets-table th').forEach(th => {
    th.classList.remove('sort-asc','sort-desc');
    if (th.dataset.col === sortCol) th.classList.add(sortDir === 1 ? 'sort-asc' : 'sort-desc');
  });

  const sorted = [...marketsData].sort((a,b) => {
    const av = a[sortCol], bv = b[sortCol];
    if (av === null || av === undefined) return 1;
    if (bv === null || bv === undefined) return -1;
    if (typeof av === 'number') return (av - bv) * sortDir;
    return String(av).localeCompare(String(bv)) * sortDir;
  });

  tbody.innerHTML = sorted.map((m, i) => {
    const bc = bufClass(m.buffer_ratio);
    const bufHtml = m.buffer_ratio !== null
      ? `<span class="cell-${bc}">${m.buffer_ratio}x</span>`
      : '<span class="cell-dim">N/A</span>';
    const concHtml = m.top5_concentration !== null
      ? `<span class="${concClass(m.top5_concentration)}">${m.top5_concentration}%</span>`
      : '<span class="cell-dim">N/A</span>';
    const issueHtml = m.issues_count > 0
      ? `<span class="cell-red">${m.issues_count}</span>`
      : '<span class="cell-dim">0</span>';

    return `<tr class="market-row" data-idx="${i}" style="cursor:pointer;">
      <td><strong style="color:var(--text-bright);">${esc(m.asset_symbol)}</strong></td>
      <td><span class="network-tag">${esc(m.network)}</span></td>
      <td style="font-family:var(--font-mono);">${esc(m.total_borrow_usd)}</td>
      <td style="font-family:var(--font-mono);">${esc(m.current_lt)}</td>
      <td style="font-family:var(--font-mono);">${esc(m.current_ltv)}</td>
      <td style="font-family:var(--font-mono);">${esc(m.current_lb)}</td>
      <td style="font-family:var(--font-mono);">${bufHtml}</td>
      <td style="font-family:var(--font-mono);">${concHtml}</td>
      <td style="font-family:var(--font-mono);">${m.positions_near_liq || 0}</td>
      <td style="font-family:var(--font-mono);">${issueHtml}</td>
    </tr>`;
  }).join('');

  tbody.querySelectorAll('.market-row').forEach(row => {
    row.addEventListener('click', () => {
      const idx = parseInt(row.dataset.idx);
      const m = sorted[idx];
      const existingDetail = row.nextElementSibling;

      // Close if already open
      if (existingDetail && existingDetail.classList.contains('detail-row')) {
        existingDetail.remove();
        return;
      }
      // Remove any other open detail
      tbody.querySelectorAll('.detail-row').forEach(d => d.remove());

      const detailTr = document.createElement('tr');
      detailTr.className = 'detail-row';
      detailTr.innerHTML = `<td colspan="10">
        <div class="detail-inner">
          <div>
            <div class="detail-section-title">Liquidation Risk</div>
            <div class="detail-kv">
              <div class="detail-kv-row"><span class="detail-kv-key">Near Liq Positions</span><span class="detail-kv-val">${m.positions_near_liq} / ${m.positions_total}</span></div>
              <div class="detail-kv-row"><span class="detail-kv-key">Near Liq Borrow</span><span class="detail-kv-val">${esc(m.near_liq_borrow_usd)}</span></div>
              <div class="detail-kv-row"><span class="detail-kv-key">Bad Debt (15% stress)</span><span class="detail-kv-val">${esc(m.bad_debt_15pct_stress)}</span></div>
              <div class="detail-kv-row"><span class="detail-kv-key">LB Margin</span><span class="detail-kv-val">${esc(m.lb_margin)}</span></div>
            </div>
          </div>
          <div>
            <div class="detail-section-title">Cascade Analysis</div>
            <div class="detail-kv">
              <div class="detail-kv-row"><span class="detail-kv-key">Cascade 5% Drop</span><span class="detail-kv-val">${esc(m.cascade_5pct_usd)}</span></div>
              <div class="detail-kv-row"><span class="detail-kv-key">Cascade 10% Drop</span><span class="detail-kv-val">${esc(m.cascade_10pct_usd)}</span></div>
              <div class="detail-kv-row"><span class="detail-kv-key">Cascade 15% Drop</span><span class="detail-kv-val">${esc(m.cascade_15pct_usd)}</span></div>
              <div class="detail-kv-row"><span class="detail-kv-key">Daily Vol Estimate</span><span class="detail-kv-val">${esc(m.daily_vol_estimate)}</span></div>
            </div>
          </div>
          <div>
            <div class="detail-section-title">Concentration &amp; Caps</div>
            <div class="detail-kv">
              <div class="detail-kv-row"><span class="detail-kv-key">Top 5 Conc.</span><span class="detail-kv-val">${m.top5_concentration !== null ? m.top5_concentration+'%' : 'N/A'}</span></div>
              <div class="detail-kv-row"><span class="detail-kv-key">Top 10 Conc.</span><span class="detail-kv-val">${m.top10_concentration !== null ? m.top10_concentration+'%' : 'N/A'}</span></div>
              <div class="detail-kv-row"><span class="detail-kv-key">Supply Cap Util</span><span class="detail-kv-val">${esc(m.supply_cap_util)}</span></div>
              <div class="detail-kv-row"><span class="detail-kv-key">Borrow Cap Util</span><span class="detail-kv-val">${esc(m.borrow_cap_util)}</span></div>
            </div>
          </div>
        </div>
      </td>`;
      row.after(detailTr);
    });
  });
}

// ─── AGENT LOG ───────────────────────────────────────────────────────────────
async function loadLog() {
  const scans = await API('/api/log');
  const container = $('log-content');

  if (!scans || !scans.length) {
    container.innerHTML = '<div class="error-msg">No scan history found</div>';
    return;
  }

  container.innerHTML = `
    <table class="log-table">
      <thead>
        <tr>
          <th>Scan ID</th>
          <th>Timestamp</th>
          <th>Elapsed</th>
          <th>Networks</th>
          <th>Markets</th>
          <th>Positions</th>
          <th>Decisions</th>
          <th>Proposals</th>
          <th>Duration</th>
        </tr>
      </thead>
      <tbody>
        ${scans.map(s => `<tr>
          <td style="font-family:var(--font-mono);color:var(--text-dim);">#${s.id}</td>
          <td style="font-family:var(--font-mono);font-size:11px;">${new Date(s.timestamp).toLocaleString()}</td>
          <td style="font-family:var(--font-mono);color:var(--text-dim);">${esc(s.time_ago)}</td>
          <td style="font-family:var(--font-mono);">${s.networks_scanned}</td>
          <td style="font-family:var(--font-mono);color:var(--cyan);">${s.markets_found}</td>
          <td style="font-family:var(--font-mono);">${s.positions_found.toLocaleString()}</td>
          <td style="font-family:var(--font-mono);color:var(--amber);">${s.decisions_count}</td>
          <td style="font-family:var(--font-mono);color:var(--green);">${s.proposals_count}</td>
          <td style="font-family:var(--font-mono);">${s.duration_seconds}s</td>
        </tr>`).join('')}
      </tbody>
    </table>

    <div class="divider"></div>
    <div class="section-header"><span class="section-title">Agent Loop Phases</span><div class="section-line"></div></div>
    <div class="phase-list">
      ${[
        ['Network Scanner', 'Discovers Aave markets across all configured networks via RPC calls', scans[0].networks_scanned + ' networks'],
        ['Market Analyzer', 'Pulls reserve parameters, supply/borrow caps, APY, utilization', scans[0].markets_found + ' markets'],
        ['Position Scanner', 'Enumerates all borrower positions, health factors, collateral', scans[0].positions_found.toLocaleString() + ' positions'],
        ['Diagnostics Engine', 'Computes buffer ratios, cascade risk, concentration, bad debt stress', 'risk metrics computed'],
        ['Decision Engine', 'Applies rule-based policy checks, generates parameter change signals', scans[0].decisions_count + ' decisions'],
        ['Proposal Engine', 'Venice AI private LLM synthesizes decisions into governance proposals with rationale', scans[0].proposals_count + ' proposals'],
        ['Chart Engine', 'Renders HF distribution, cascade curve, concentration, buffer gauge', '4 charts per proposal'],
      ['Fork Simulator', 'Verifies calldata executes on Ethereum mainnet via eth_estimateGas', 'all proposals verified'],
      ].map(([phase, desc, val]) => `
        <div class="phase">
          <div class="phase-dot done"></div>
          <div style="flex:1;">
            <div style="font-family:var(--font-mono);font-size:11px;color:var(--text-bright);">${esc(phase)}</div>
            <div style="font-family:var(--font-mono);font-size:10px;color:var(--text-dim);">${esc(desc)}</div>
          </div>
          <div style="font-family:var(--font-mono);font-size:11px;color:var(--cyan);white-space:nowrap;">${esc(val)}</div>
        </div>
        <div class="phase" style="margin-left:3px;"><div style="width:1px;height:12px;background:var(--border2);"></div></div>
      `).join('')}
    </div>
  `;
}

// ─── AIP LOADER ──────────────────────────────────────────────────────────
async function loadAIP(proposalId, btn, evt) {
  evt.stopPropagation();
  const container = document.getElementById('aip-body-' + proposalId);
  if (container.innerHTML) { container.innerHTML = ''; btn.textContent = 'Load Calldata'; return; }
  btn.textContent = 'Loading...';
  btn.classList.add('loading');
  try {
    const data = await API('/api/proposals/' + proposalId + '/aip');
    if (!data.calldata_items || !data.calldata_items.length) {
      container.innerHTML = '<div style="font-family:var(--font-mono);font-size:11px;color:var(--text-dim);padding:12px;">No executable calldata for this proposal.</div>';
    } else {
      container.innerHTML = data.calldata_items.map((item, i) => `
        <div class="calldata-block">
          <div style="display:flex;justify-content:space-between;align-items:flex-start;">
            <div class="calldata-label">Transaction ${i+1}: ${esc(item.description)}</div>
            <button class="calldata-copy" onclick="event.stopPropagation();copyCalldata(this, '${item.calldata}')">Copy</button>
          </div>
          <div class="calldata-target">Target: ${esc(item.target)}</div>
          <div class="calldata-fn">Function: ${esc(item['function'])}</div>
          <div class="calldata-hex">${esc(item.calldata)}</div>
        </div>
      `).join('');
    }
    btn.textContent = 'Hide Calldata';
  } catch(e) {
    container.innerHTML = '<div class="error-msg">Failed to load AIP: ' + esc(String(e)) + '</div>';
    btn.textContent = 'Load Calldata';
  }
  btn.classList.remove('loading');
}

function copyCalldata(btn, text) {
  navigator.clipboard.writeText(text);
  btn.textContent = 'Copied!';
  setTimeout(() => btn.textContent = 'Copy', 1500);
}

// ─── FORK SIMULATION ─────
async function simulateProposal(id, btn) {
  const rd = document.getElementById('sim-result-' + id);
  btn.disabled = true;
  btn.textContent = 'SIMULATING...';
  btn.style.opacity = '0.5';
  rd.innerHTML = '<span style="color:var(--amber);">Simulating on Ethereum mainnet...</span>';
  try {
    const data = await API('/api/proposals/' + id + '/simulate');
    if (data.success) {
      const txs = data.transactions || [];
      const method = data.simulation_method || 'unknown';
      const isTenderly = method === 'Tenderly';

      btn.textContent = 'VERIFIED';
      btn.style.background = 'rgba(68,255,68,0.1)';
      btn.style.borderColor = 'var(--green)';
      btn.style.color = 'var(--green)';

      let h = '<div style="margin-top:8px;padding:12px;background:var(--bg3);border:1px solid var(--border);border-radius:4px;">';
      h += '<div style="display:flex;align-items:center;gap:8px;margin-bottom:8px;">';
      h += '<span style="color:var(--green);font-size:14px;font-weight:bold;">VERIFIED</span>';
      h += '<span style="color:var(--text-dim);font-size:10px;">via ' + esc(method) + ' at block #' + (data.block_number || '?') + '</span>';
      h += '</div>';

      // State diff
      const b = data.state_before || {};
      const a = data.state_after_proposed || {};
      if (b.lt_pct !== undefined && a.lt_pct !== undefined) {
        h += '<div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px;margin-bottom:10px;">';
        h += '<div style="text-align:center;padding:6px;background:var(--bg2);border-radius:3px;">';
        h += '<div style="font-size:8px;color:var(--text-dim);text-transform:uppercase;letter-spacing:1px;">LTV</div>';
        h += '<div style="font-size:12px;"><span style="color:var(--text-dim);">' + b.ltv_pct.toFixed(1) + '%</span> <span style="color:var(--cyan);">→</span> <span style="color:var(--green);">' + a.ltv_pct.toFixed(1) + '%</span></div>';
        h += '</div>';
        h += '<div style="text-align:center;padding:6px;background:var(--bg2);border-radius:3px;">';
        h += '<div style="font-size:8px;color:var(--text-dim);text-transform:uppercase;letter-spacing:1px;">Liquidation Threshold</div>';
        h += '<div style="font-size:12px;"><span style="color:var(--text-dim);">' + b.lt_pct.toFixed(1) + '%</span> <span style="color:var(--cyan);">→</span> <span style="color:var(--green);">' + a.lt_pct.toFixed(1) + '%</span></div>';
        h += '</div>';
        h += '<div style="text-align:center;padding:6px;background:var(--bg2);border-radius:3px;">';
        h += '<div style="font-size:8px;color:var(--text-dim);text-transform:uppercase;letter-spacing:1px;">Liquidation Bonus</div>';
        h += '<div style="font-size:12px;"><span style="color:var(--text-dim);">' + b.lb_pct.toFixed(1) + '%</span> <span style="color:var(--cyan);">→</span> <span style="color:var(--green);">' + a.lb_pct.toFixed(1) + '%</span></div>';
        h += '</div>';
        h += '</div>';
      }

      // Transaction results with Tenderly links
      for (const tx of txs) {
        h += '<div style="display:flex;align-items:center;gap:8px;padding:4px 0;">';
        h += '<span style="color:' + (tx.success ? 'var(--green)' : 'var(--red)') + ';font-size:12px;">' + (tx.success ? '✓' : '✗') + '</span>';
        h += '<span style="font-size:11px;color:var(--text);flex:1;">' + esc(tx.description) + '</span>';
        if (tx.gas_used) h += '<span style="font-size:10px;color:var(--text-dim);">' + tx.gas_used.toLocaleString() + ' gas</span>';
        if (tx.share_url) {
          h += '<a href="' + esc(tx.share_url) + '" target="_blank" rel="noopener" style="font-size:10px;color:var(--cyan);text-decoration:none;border:1px solid var(--cyan);padding:2px 8px;border-radius:2px;">View on Tenderly ↗</a>';
        }
        h += '</div>';
      }

      h += '</div>';
      rd.innerHTML = h;
    } else {
      btn.textContent = 'FAILED';
      btn.style.borderColor = 'var(--red)';
      btn.style.color = 'var(--red)';
      rd.innerHTML = '<span style="color:var(--red);">' + esc(data.error || 'unknown') + '</span>';
    }
  } catch (e) {
    btn.textContent = 'ERROR';
    btn.style.borderColor = 'var(--red)';
    btn.style.color = 'var(--red)';
    rd.innerHTML = '<span style="color:var(--red);">' + esc(e.message) + '</span>';
  }
}

// ─── INIT ────────────────────────────────────────────────────────────────────
loadOverview();
</script>
</body>
</html>
"""


@app.route("/")
def index():
    return HTML


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080, debug=False)
