"""
Example Decision Engine (stub)

Replace this with your own implementation in models/decision_engine.py

Your decision engine must implement:
    run_decisions(conn, scan_id, timestamp) -> None
    
It should analyze diagnostics and generate parameter change recommendations
stored in the decisions table with: parameter, direction, severity, IPS score.
"""

def run_decisions(conn, scan_id, timestamp):
    """
    Run rule-based policy checks on diagnostics.
    
    This stub flags markets with buffer_ratio < 2.0.
    Replace with your proprietary rules for production use.
    """
    print("  [STUB] Using example decision engine")
    
    diagnostics = conn.execute(
        "SELECT * FROM diagnostics WHERE scan_id = ?", (scan_id,)
    ).fetchall()
    
    count = 0
    for d in diagnostics:
        if d["buffer_ratio"] and d["buffer_ratio"] < 2.0:
            conn.execute("""
                INSERT INTO decisions (scan_id, timestamp, network, asset_symbol,
                    parameter, direction, current_value, proposed_value, severity, ips_score, reason)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)
            """, (
                scan_id, timestamp, d["network"], d["asset_symbol"],
                "liquidation_threshold", "DECREASE",
                d["current_lt"], d["current_lt"] * 0.97,
                "MEDIUM", 5.0,
                "Buffer ratio below minimum threshold"
            ))
            count += 1
    
    conn.commit()
    print(f"  [STUB] Generated {count} decisions")
