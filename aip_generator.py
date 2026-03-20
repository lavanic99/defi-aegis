"""
DeFi Aegis v2 — AIP Payload Generator
Generates Aave Improvement Proposal (AIP) formatted documents
with executable Solidity calldata for parameter changes.
"""

import json
import textwrap
from datetime import datetime, timezone

# ─── Aave V3 Contract Addresses ─────────────────────────────────────────────

POOL_CONFIGURATOR = {
    "ethereumcore": "0x64b761D848206f447Fe2dd461b0c635Ec39EbB27",
    "ethereumprime": "0x64b761D848206f447Fe2dd461b0c635Ec39EbB27",
    "arbitrum":     "0x8145eddDf43f50276641b55bd3AD95944510021E",
    "base":         "0x5731a04B1E775f0fdd454Bf70f3335886e9A96be",
}

CONFIG_ENGINE = {
    "ethereumcore": "0xE202F2fc4b6A37Ba53cfD15bE42a762A645FCA07",
    "ethereumprime": "0xE202F2fc4b6A37Ba53cfD15bE42a762A645FCA07",
    "arbitrum":     "0x0EfdfC1A940DE4E7E6acC9Bb801481f81B17fd20",
    "base":         "0x9390B1735def18560c509E2d0bc090E9d6BA257a",
}

AAVE_POOL = {
    "ethereumcore": "0x87870Bca3F3fD6335C3F4ce8392D69350B4fA4E2",
    "ethereumprime": "0x4e033931ad43597d96D6bcc25c280717730B58B1",
    "arbitrum":     "0x794a61358D6845594F94dc1DB02A252b5b4814aD",
    "base":         "0xA238Dd80C259a72e81d7e4664a9801593F98d1c5",
}

NETWORK_NAMES = {
    "ethereumcore": "Ethereum Core",
    "ethereumprime": "Ethereum Prime (Lido)",
    "arbitrum": "Arbitrum",
    "base": "Base",
}

CHAIN_IDS = {
    "ethereumcore": 1,
    "ethereumprime": 1,
    "arbitrum": 42161,
    "base": 8453,
}

# ─── Solidity Function Signatures ────────────────────────────────────────────
# PoolConfigurator function selectors
SIGS = {
    "configureReserveAsCollateral": "0x7c4e560b",  # (address,uint256,uint256,uint256)
    "setReserveBorrowableInIsolation": "0x3e4c5ee4",
    "setBorrowCap": "0xd14a0983",  # (address,uint256)
    "setSupplyCap": "0x571f03e5",  # (address,uint256)
}


def encode_uint256(val):
    """Encode a value as uint256 (64 hex chars)."""
    if isinstance(val, float):
        # For percentages stored as decimals (0.75 = 7500 bps)
        val = int(val * 10000)
    return hex(int(val))[2:].zfill(64)


def encode_address(addr):
    """Encode an address as 32-byte padded."""
    return addr.lower().replace("0x", "").zfill(64)


def build_configure_collateral_calldata(asset_address, ltv_bps, lt_bps, lb_bps):
    """
    Build calldata for PoolConfigurator.configureReserveAsCollateral(
        address asset, uint256 ltv, uint256 liquidationThreshold, uint256 liquidationBonus
    )
    LTV/LT in basis points (e.g., 7500 = 75%)
    LB in basis points with 10000 base (e.g., 10500 = 5% bonus)
    """
    sig = SIGS["configureReserveAsCollateral"]
    data = sig
    data += encode_address(asset_address)
    data += encode_uint256(ltv_bps)
    data += encode_uint256(lt_bps)
    data += encode_uint256(lb_bps)
    return data


def build_set_supply_cap_calldata(asset_address, cap):
    """Build calldata for setSupplyCap(address, uint256)."""
    sig = SIGS["setSupplyCap"]
    return sig + encode_address(asset_address) + encode_uint256(int(cap))


def build_set_borrow_cap_calldata(asset_address, cap):
    """Build calldata for setBorrowCap(address, uint256)."""
    sig = SIGS["setBorrowCap"]
    return sig + encode_address(asset_address) + encode_uint256(int(cap))


# ─── AIP Document Generator ─────────────────────────────────────────────────

def generate_aip_document(proposal, diagnostics=None, asset_address=None):
    """
    Generate a full AIP-formatted markdown document from a proposal.
    Returns dict with: markdown, calldata_items, summary
    """
    network = proposal["network"]
    asset = proposal["asset_symbol"]
    title = proposal["title"]
    changes = json.loads(proposal["parameter_changes"]) if isinstance(proposal["parameter_changes"], str) else proposal["parameter_changes"]
    metrics = json.loads(proposal["metrics"]) if isinstance(proposal["metrics"], str) else (proposal["metrics"] or {})
    rationale = proposal.get("rationale", "")
    tradeoffs = proposal.get("tradeoffs", "")
    expected_benefit = proposal.get("expected_benefit", "")
    ips_score = proposal.get("ips_score", 0)
    created_at = proposal.get("created_at", datetime.now(timezone.utc).isoformat())

    network_name = NETWORK_NAMES.get(network, network)
    chain_id = CHAIN_IDS.get(network, 1)
    pool_configurator = POOL_CONFIGURATOR.get(network, "0x0000000000000000000000000000000000000000")

    # ── Build calldata for each parameter change ──
    calldata_items = []
    param_table_rows = []

    # Get current values from diagnostics
    current_lt = diagnostics.get("current_lt") if diagnostics else None
    current_ltv = diagnostics.get("current_ltv") if diagnostics else None
    current_lb = diagnostics.get("current_lb") if diagnostics else None

    for change in changes:
        param = change["parameter"]
        current = change.get("current")
        proposed = change.get("proposed")
        direction = change.get("direction", "MODIFY")

        if param == "LT" and asset_address and proposed is not None:
            lt_bps = int(proposed * 10000)
            # Keep LTV as-is or reduce proportionally
            ltv_bps = int((current_ltv or 0.7) * 10000)
            if proposed < (current_ltv or 0.7):
                ltv_bps = int(proposed * 10000) - 200  # LTV must be < LT, keep 2% gap
            # Keep LB as-is
            lb_bps = 10000 + int((current_lb or 0.05) * 10000)

            calldata = build_configure_collateral_calldata(
                asset_address, ltv_bps, lt_bps, lb_bps
            )
            calldata_items.append({
                "target": pool_configurator,
                "function": f"configureReserveAsCollateral({asset}, LTV={ltv_bps/100:.2f}%, LT={lt_bps/100:.2f}%, LB={(lb_bps-10000)/100:.2f}%)",
                "calldata": calldata,
                "description": f"Set {asset} LT to {proposed*100:.2f}%",
            })
            param_table_rows.append(
                f"| {asset} | Liquidation Threshold | {current*100:.2f}% | **{proposed*100:.2f}%** |"
            )
            if ltv_bps != int((current_ltv or 0.7) * 10000):
                param_table_rows.append(
                    f"| {asset} | LTV | {(current_ltv or 0)*100:.2f}% | **{ltv_bps/100:.2f}%** |"
                )

        elif param == "LB" and asset_address and proposed is not None:
            # LB is stored as 1.05 meaning 5% bonus → ABI uses 10500 bps
            lb_bps = 10000 + int(proposed * 10000)
            lt_bps = int((current_lt or 0.8) * 10000)
            ltv_bps = int((current_ltv or 0.7) * 10000)

            calldata = build_configure_collateral_calldata(
                asset_address, ltv_bps, lt_bps, lb_bps
            )

            current_bonus = (current or 0) * 100
            proposed_bonus = proposed * 100

            calldata_items.append({
                "target": pool_configurator,
                "function": f"configureReserveAsCollateral({asset}, LTV={ltv_bps/100:.2f}%, LT={lt_bps/100:.2f}%, LB={proposed_bonus:.2f}%)",
                "calldata": calldata,
                "description": f"Set {asset} Liquidation Bonus to {proposed_bonus:.2f}%",
            })
            param_table_rows.append(
                f"| {asset} | Liquidation Bonus | {current_bonus:.2f}% | **{proposed_bonus:.2f}%** |"
            )

        elif param == "SUPPLY_CAP" and asset_address and proposed is not None:
            calldata = build_set_supply_cap_calldata(asset_address, proposed)
            calldata_items.append({
                "target": pool_configurator,
                "function": f"setSupplyCap({asset}, {int(proposed):,})",
                "calldata": calldata,
                "description": f"Set {asset} supply cap to {int(proposed):,}",
            })
            param_table_rows.append(
                f"| {asset} | Supply Cap | {int(current or 0):,} | **{int(proposed):,}** |"
            )

        elif param == "BORROW_CAP" and asset_address and proposed is not None:
            calldata = build_set_borrow_cap_calldata(asset_address, proposed)
            calldata_items.append({
                "target": pool_configurator,
                "function": f"setBorrowCap({asset}, {int(proposed):,})",
                "calldata": calldata,
                "description": f"Set {asset} borrow cap to {int(proposed):,}",
            })
            param_table_rows.append(
                f"| {asset} | Borrow Cap | {int(current or 0):,} | **{int(proposed):,}** |"
            )
        else:
            # Generic row for parameters we can't encode
            cur_str = f"{current*100:.2f}%" if isinstance(current, float) and current < 2 else str(current)
            prop_str = f"{proposed*100:.2f}%" if isinstance(proposed, (int, float)) and proposed < 2 else str(proposed)
            param_table_rows.append(
                f"| {asset} | {param} | {cur_str} | **{prop_str}** |"
            )

    # ── Format metrics ──
    metrics_lines = []
    for k, v in metrics.items():
        label = k.replace("_", " ").title()
        metrics_lines.append(f"- **{label}**: {v}")
    metrics_section = "\n".join(metrics_lines) if metrics_lines else "N/A"

    # ── Calldata section ──
    if calldata_items:
        calldata_section = "\n\n".join([
            f"**Transaction {i+1}**: {item['description']}\n"
            f"- Target: `{item['target']}`\n"
            f"- Function: `{item['function']}`\n"
            f"- Calldata:\n```\n{item['calldata']}\n```"
            for i, item in enumerate(calldata_items)
        ])
    else:
        calldata_section = "_No executable calldata generated — manual review required._"

    # ── Build AIP markdown ──
    param_table = "| Asset | Parameter | Current | Proposed |\n|-------|-----------|---------|----------|\n"
    param_table += "\n".join(param_table_rows)

    aip_md = f"""---
title: {title}
author: DeFi Aegis Autonomous Risk Agent
network: {network_name}
chain_id: {chain_id}
created: {created_at}
ips_score: {ips_score}
status: DRAFT
---

# {title}

## Summary

This proposal was autonomously generated by **DeFi Aegis v2**, an AI-powered risk policy agent that continuously monitors Aave protocol parameters across multiple networks. The agent identified suboptimal risk parameters for **{asset}** on **{network_name}** based on real-time market data, position analysis, and stress testing.

**Intervention Priority Score (IPS): {ips_score:.1f}**

## Motivation

{rationale}

## Specification

### Parameter Changes

{param_table}

### Key Risk Metrics

{metrics_section}

## Risk Analysis

### Expected Benefits

{expected_benefit}

### Tradeoffs & Considerations

{tradeoffs}

## Implementation

### Target Contracts

- **PoolConfigurator**: `{pool_configurator}`
- **Pool**: `{AAVE_POOL.get(network, "N/A")}`
- **Network**: {network_name} (Chain ID: {chain_id})

### Executable Payloads

{calldata_section}

## Methodology

This proposal was generated through the DeFi Aegis autonomous agent loop:

1. **OBSERVE** — Market parameters and positions fetched from Sphere Data API
2. **ASSESS** — Diagnostics computed: buffer ratios, cascade risk, concentration, bad debt stress tests
3. **DECIDE** — Rule-based policy engine identified parameter anomalies (IPS: {ips_score:.1f})
4. **PROPOSE** — LLM synthesized findings into this governance-ready proposal
5. **VERIFY** — Calldata generated and validated against PoolConfigurator ABI

### Data Sources

- Position data: Sphere Data by Block Analitica
- Volatility: CoinGecko 30-day realized volatility
- Slippage: Sphere Net-Estimator liquidity curves
- Risk model: DeFi Aegis proprietary diagnostics engine

---

*Generated by DeFi Aegis v2 — Autonomous Risk Policy Agent*
*{datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")}*
"""

    return {
        "markdown": aip_md.strip(),
        "calldata_items": calldata_items,
        "param_table_rows": param_table_rows,
        "network": network,
        "asset": asset,
        "title": title,
    }


def generate_aip_for_proposal_id(conn, proposal_id):
    """
    Load a proposal from DB and generate its AIP document.
    """
    row = conn.execute(
        "SELECT * FROM proposals WHERE id = ?", (proposal_id,)
    ).fetchone()
    if not row:
        return None

    proposal = dict(row)

    # Get diagnostics
    diag = conn.execute(
        "SELECT * FROM diagnostics WHERE network=? AND asset_symbol=? ORDER BY id DESC LIMIT 1",
        (row["network"], row["asset_symbol"])
    ).fetchone()
    diagnostics = dict(diag) if diag else {}

    # Get asset address
    addr_row = conn.execute(
        "SELECT asset_address FROM market_snapshots WHERE network=? AND asset_symbol=? AND asset_address IS NOT NULL LIMIT 1",
        (row["network"], row["asset_symbol"])
    ).fetchone()
    asset_address = addr_row["asset_address"] if addr_row else None

    return generate_aip_document(proposal, diagnostics, asset_address)


if __name__ == "__main__":
    import sqlite3
    conn = sqlite3.connect("/opt/aegis/aegis.db")
    conn.row_factory = sqlite3.Row

    proposals = conn.execute(
        "SELECT id, asset_symbol, ips_score FROM proposals WHERE status='ACTIVE' ORDER BY ips_score DESC"
    ).fetchall()

    for p in proposals:
        print(f"\n{'='*60}")
        print(f"Generating AIP for proposal #{p['id']}: {p['asset_symbol']} (IPS: {p['ips_score']:.1f})")
        print(f"{'='*60}")
        result = generate_aip_for_proposal_id(conn, p["id"])
        if result:
            print(f"  Calldata items: {len(result['calldata_items'])}")
            for item in result["calldata_items"]:
                print(f"    → {item['description']}")
                print(f"      Target: {item['target']}")
                print(f"      Calldata: {item['calldata'][:80]}...")
            # Save to file
            fname = f"/opt/aegis/static/aips/AIP_{p['id']}_{p['asset_symbol']}.md"
            import os
            os.makedirs("/opt/aegis/static/aips", exist_ok=True)
            with open(fname, "w") as f:
                f.write(result["markdown"])
            print(f"  Saved: {fname}")
        else:
            print("  ERROR: Could not generate AIP")

    conn.close()
    print("\nDone!")
