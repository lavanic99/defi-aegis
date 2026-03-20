"""
DeFi Aegis v2 — Market Analyzer
Fetches Aave market parameters from Sphere API.
Handles paginated responses.
"""

from config import AAVE_NETWORKS
from api import fetch_aave_markets


def safe_float(val):
    try:
        return float(val) if val is not None else None
    except (ValueError, TypeError):
        return None


def parse_market(raw, network):
    return {
        "network": network,
        "asset_symbol": raw.get("underlying_symbol", raw.get("symbol", "?")),
        "asset_address": raw.get("underlying_address", ""),
        "ltv": safe_float(raw.get("ltv", raw.get("loan_to_value"))),
        "liquidation_threshold": safe_float(raw.get("liquidation_threshold")),
        "liquidation_bonus": safe_float(raw.get("liquidation_bonus")),
        "supply_cap": safe_float(raw.get("supply_cap")),
        "borrow_cap": safe_float(raw.get("borrow_cap")),
        "total_supply_usd": safe_float(raw.get("total_supply_usd")),
        "total_borrow_usd": safe_float(raw.get("total_borrow_usd")),
        "supply_apy": safe_float(raw.get("supply_apy", raw.get("supply_rate"))),
        "borrow_apy": safe_float(raw.get("borrow_apy", raw.get("borrow_rate"))),
        "reserve_factor": safe_float(raw.get("reserve_factor")),
        "utilization_rate": safe_float(raw.get("utilization_rate")),
        "emode_category": int(raw.get("emode_category", 0) or 0),
    }


def fetch_all_markets():
    all_markets = []
    for network in AAVE_NETWORKS:
        print(f"  Fetching markets for aave/{network}...")
        raw_markets = fetch_aave_markets(network)
        count = 0
        for raw in raw_markets:
            parsed = parse_market(raw, network)
            if parsed["total_borrow_usd"] and parsed["total_borrow_usd"] > 0:
                all_markets.append(parsed)
                count += 1
        print(f"    -> {len(raw_markets)} markets, {count} with active borrows")
    return all_markets


def store_markets(conn, scan_id, timestamp, markets):
    for m in markets:
        conn.execute("""
            INSERT OR REPLACE INTO market_snapshots
            (scan_id, timestamp, network, asset_symbol, asset_address,
             ltv, liquidation_threshold, liquidation_bonus,
             supply_cap, borrow_cap, total_supply_usd, total_borrow_usd,
             supply_apy, borrow_apy, reserve_factor, utilization_rate, emode_category)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            scan_id, timestamp, m["network"], m["asset_symbol"], m["asset_address"],
            m["ltv"], m["liquidation_threshold"], m["liquidation_bonus"],
            m["supply_cap"], m["borrow_cap"], m["total_supply_usd"], m["total_borrow_usd"],
            m["supply_apy"], m["borrow_apy"], m["reserve_factor"], m["utilization_rate"],
            m["emode_category"],
        ))
    conn.commit()
    return len(markets)
