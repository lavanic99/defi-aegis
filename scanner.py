"""
DeFi Aegis v2 — Position Scanner
Fetches at-risk positions from Sphere API (Aave only).
Handles paginated responses.
"""

import json
from config import AAVE_NETWORKS, HEALTH_FACTOR_MAX, MIN_POSITION_USD
from api import fetch_aave_users


# ── Asset classification ──

ETH_VARIANTS = {
    "weth", "wsteth", "weeth", "rseth", "ezeth", "oseth",
    "reth", "cbeth", "teth", "wrseth", "meth", "sweth",
}
BTC_VARIANTS = {"wbtc", "cbbtc", "tbtc", "sbtc", "lbtc", "ebtc", "fbtc"}
STABLECOINS = {
    "usdc", "usdt", "dai", "usde", "susde", "pyusd",
    "usds", "susds", "rlusd", "usdtb", "gho", "lusd",
    "musd", "frax", "crvusd", "usdg",
}
GOVERNANCE = {
    "aave", "link", "crv", "arb", "comp", "uni", "mkr",
    "snx", "ldo", "rpl", "bal", "1inch", "sushi", "ens",
}


def classify_asset(symbol):
    s = symbol.lower()
    if s.startswith("pt-") or s.startswith("syrup"):
        return "stable_usd"
    if s in ETH_VARIANTS:
        return "eth"
    if s in BTC_VARIANTS:
        return "btc"
    if s in STABLECOINS:
        return "stable_usd"
    if s in GOVERNANCE:
        return "governance"
    return "other"


def get_dominant_collateral_class(supplied):
    class_usd = {}
    total = 0
    for s in supplied:
        usd = abs(float(s.get("supply_usd", 0)))
        cls = classify_asset(s.get("underlying_symbol", ""))
        class_usd[cls] = class_usd.get(cls, 0) + usd
        total += usd
    if total == 0:
        return "other"
    return max(class_usd, key=class_usd.get)


def format_usd(v):
    try:
        v = float(v)
        if v >= 1e9: return f"${v/1e9:.2f}B"
        if v >= 1e6: return f"${v/1e6:.2f}M"
        if v >= 1e3: return f"${v/1e3:.1f}K"
        return f"${v:.0f}"
    except:
        return "$?"


def summarize_assets(positions):
    if not positions:
        return "none"
    parts = []
    for p in positions:
        sym = p.get("underlying_symbol", "?")
        usd_key = "supply_usd" if "supply_usd" in p else "borrow_usd"
        usd = format_usd(p.get(usd_key, 0))
        parts.append(f"{sym}({usd})")
    return ", ".join(parts)


def scan_positions(conn, scan_id, timestamp):
    """Scan all networks for at-risk positions."""
    total_positions = 0
    for network in AAVE_NETWORKS:
        print(f"  Scanning positions for aave/{network}...")
        users = fetch_aave_users(network, params={
            "order_by": "health_factor",
            "health_rate_max": HEALTH_FACTOR_MAX,
            "total_borrow_usd__gte": MIN_POSITION_USD,
        })
        count = 0
        for user in users:
            hf = user.get("health_factor")
            if hf is None:
                continue
            hf_val = float(hf)
            if hf_val <= 0 or hf_val > HEALTH_FACTOR_MAX:
                continue
            total_borrow = float(user.get("total_borrow_usd", 0))
            if total_borrow < MIN_POSITION_USD:
                continue

            supplied = user.get("supplied", [])
            borrowed = user.get("borrowed", [])
            dom_class = get_dominant_collateral_class(supplied)

            conn.execute("""
                INSERT INTO positions
                (scan_id, timestamp, network, wallet_address, health_factor,
                 total_supply_usd, total_collateral_usd, total_borrow_usd,
                 supplied_assets, borrowed_assets, position_type,
                 supplied_json, borrowed_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                scan_id, timestamp, network,
                user["wallet_address"], hf_val,
                float(user.get("total_supply_usd", 0)),
                float(user.get("total_collateral_usd", 0)),
                total_borrow,
                summarize_assets(supplied),
                summarize_assets(borrowed),
                dom_class,
                json.dumps(supplied),
                json.dumps(borrowed),
            ))
            count += 1

        conn.commit()
        total_positions += count
        print(f"    -> {count} at-risk positions (fetched {len(users)} from API)")
    return total_positions
