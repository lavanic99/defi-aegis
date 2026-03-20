"""
Example Proposal Engine (stub)

Replace this with your own implementation in models/proposal_engine.py

Your proposal engine must implement:
    generate_proposals(conn, scan_id, timestamp) -> None
    
It should take top decisions by IPS score and generate governance-ready 
proposals using the LLM client (Venice AI for private inference).
"""

from llm_client import call_llm

def generate_proposals(conn, scan_id, timestamp):
    """
    Generate governance proposals from decisions.
    
    This stub creates a basic proposal for the top decision.
    Replace with your proprietary proposal generation for production use.
    """
    print("  [STUB] Using example proposal engine")
    
    top = conn.execute("""
        SELECT * FROM decisions WHERE scan_id = ? ORDER BY ips_score DESC LIMIT 1
    """, (scan_id,)).fetchone()
    
    if not top:
        print("  [STUB] No decisions to propose")
        return
    
    # Example LLM call via Venice AI (private inference)
    result = call_llm(
        system_prompt="You are a DeFi risk analyst. Write a brief governance proposal.",
        user_prompt=f"Propose changing {top['parameter']} for {top['asset_symbol']} on {top['network']}. Reason: {top['reason']}",
        json_mode=True,
    )
    
    import json
    conn.execute("""
        INSERT INTO proposals (scan_id, created_at, network, asset_symbol, title, status,
            ips_score, parameter_changes, metrics, rationale, tradeoffs, expected_benefit, chart_paths, raw_decisions)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, (
        scan_id, timestamp, top["network"], top["asset_symbol"],
        result.get("title", f"Adjust {top['asset_symbol']} parameters"),
        "ACTIVE", top["ips_score"],
        json.dumps([]), json.dumps({}),
        result.get("rationale", ""),
        result.get("tradeoffs", ""),
        result.get("expected_benefit", ""),
        json.dumps({}), json.dumps([])
    ))
    conn.commit()
    print(f"  [STUB] Generated 1 proposal for {top['asset_symbol']}")
