"""
DeFi Aegis v2 — Chart Engine
Professional-grade matplotlib charts for governance proposals.
"""

import os
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
import matplotlib.patheffects as pe
from matplotlib.patches import FancyBboxPatch
from config import CHARTS_DIR


# ── Color Palette ──
BG_DARK = "#0c0c1d"
BG_CARD = "#12122a"
TEXT_PRIMARY = "#e8e8f0"
TEXT_SECONDARY = "#8888aa"
GRID_COLOR = "#1e1e3a"
RED = "#ff4466"
RED_LIGHT = "#ff446630"
AMBER = "#ffbb33"
AMBER_LIGHT = "#ffbb3330"
GREEN = "#33ff88"
GREEN_LIGHT = "#33ff8830"
BLUE = "#4499ff"
BLUE_LIGHT = "#4499ff30"
PURPLE = "#aa66ff"
CYAN = "#33ddff"
ACCENT = "#6644ff"


def setup_style():
    plt.rcParams.update({
        "figure.facecolor": BG_DARK,
        "axes.facecolor": BG_CARD,
        "axes.edgecolor": GRID_COLOR,
        "axes.labelcolor": TEXT_SECONDARY,
        "axes.labelsize": 10,
        "axes.titlesize": 14,
        "axes.titleweight": "bold",
        "text.color": TEXT_PRIMARY,
        "xtick.color": TEXT_SECONDARY,
        "ytick.color": TEXT_SECONDARY,
        "xtick.labelsize": 9,
        "ytick.labelsize": 9,
        "grid.color": GRID_COLOR,
        "grid.alpha": 0.5,
        "grid.linewidth": 0.5,
        "font.family": "sans-serif",
        "figure.dpi": 150,
        "savefig.bbox": "tight",
        "savefig.pad_inches": 0.3,
    })


def fmt_usd(val):
    if val >= 1e9: return f"${val/1e9:.1f}B"
    if val >= 1e6: return f"${val/1e6:.1f}M"
    if val >= 1e3: return f"${val/1e3:.0f}K"
    return f"${val:.0f}"


def add_watermark(ax):
    ax.text(0.98, 0.02, "DeFi Aegis", transform=ax.transAxes,
            fontsize=8, color=TEXT_SECONDARY, alpha=0.4,
            ha="right", va="bottom", style="italic")


def generate_hf_distribution(conn, scan_id, network, asset, proposal_dir):
    """Health factor distribution — gradient bars with glow effect."""
    setup_style()

    positions = conn.execute("""
        SELECT health_factor, total_borrow_usd FROM positions
        WHERE scan_id = ? AND network = ? AND supplied_assets LIKE ?
        AND health_factor > 0
    """, (scan_id, network, f"%{asset}%")).fetchall()

    if not positions:
        return None

    labels = ["1.0 – 1.05", "1.05 – 1.10", "1.10 – 1.20", "1.20 – 1.30", "1.30 – 1.50"]
    ranges = [(1.0, 1.05), (1.05, 1.10), (1.10, 1.20), (1.20, 1.30), (1.30, 1.50)]
    values = []
    counts = []
    for lo, hi in ranges:
        bucket_positions = [p for p in positions if lo <= p["health_factor"] < hi]
        values.append(sum(p["total_borrow_usd"] for p in bucket_positions))
        counts.append(len(bucket_positions))

    colors = [RED, RED, AMBER, GREEN, GREEN]
    glow_colors = [RED_LIGHT, RED_LIGHT, AMBER_LIGHT, GREEN_LIGHT, GREEN_LIGHT]

    fig, ax = plt.subplots(figsize=(9, 5))

    # Background glow bars
    bars_bg = ax.bar(labels, values, color=glow_colors, width=0.7, zorder=1)
    # Main bars
    bars = ax.bar(labels, values, color=colors, width=0.5, zorder=2, 
                  edgecolor=[c + "80" for c in colors], linewidth=1)

    max_val = max(values) if max(values) > 0 else 1
    for bar, val, count in zip(bars, values, counts):
        if val > 0:
            ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + max_val * 0.03,
                    fmt_usd(val), ha="center", va="bottom", fontsize=10,
                    fontweight="bold", color=TEXT_PRIMARY)
            ax.text(bar.get_x() + bar.get_width()/2, bar.get_height() + max_val * 0.09,
                    f"{count} pos", ha="center", va="bottom", fontsize=8,
                    color=TEXT_SECONDARY)

    ax.set_title(f"Health Factor Distribution  ·  {asset}  ·  {network}", pad=15)
    ax.set_xlabel("Health Factor Range")
    ax.set_ylabel("Total Borrow at Risk")
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: fmt_usd(x)))
    ax.grid(axis="y", alpha=0.3)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    add_watermark(ax)

    path = os.path.join(proposal_dir, "hf_distribution.png")
    fig.savefig(path)
    plt.close(fig)
    return path


def generate_cascade_curve(conn, scan_id, network, asset, proposal_dir):
    """Liquidation cascade curve — smooth area chart with gradient fill."""
    setup_style()

    positions = conn.execute("""
        SELECT health_factor, total_borrow_usd FROM positions
        WHERE scan_id = ? AND network = ? AND supplied_assets LIKE ?
        AND health_factor > 0
    """, (scan_id, network, f"%{asset}%")).fetchall()

    if not positions:
        return None

    drops = np.arange(0, 31, 0.5)
    cascade = []
    for drop_pct in drops:
        factor = 1 - drop_pct / 100.0
        at_risk = sum(p["total_borrow_usd"] for p in positions
                      if p["health_factor"] * factor < 1.0)
        cascade.append(at_risk)

    total_borrow = sum(p["total_borrow_usd"] for p in positions)

    fig, ax = plt.subplots(figsize=(9, 5))

    # Gradient fill using multiple layers
    ax.fill_between(drops, cascade, alpha=0.15, color=RED, zorder=1)
    ax.fill_between(drops, cascade, alpha=0.1, color=RED, zorder=1)
    # Main line with glow
    ax.plot(drops, cascade, color=RED, linewidth=2.5, zorder=3,
            path_effects=[pe.withStroke(linewidth=5, foreground=RED_LIGHT)])

    # Total borrow reference
    ax.axhline(y=total_borrow, color=AMBER, linestyle="--", alpha=0.6, linewidth=1, zorder=2)
    ax.text(29, total_borrow * 1.03, f"Total: {fmt_usd(total_borrow)}",
            ha="right", va="bottom", fontsize=9, color=AMBER, fontweight="bold")

    # Highlight 10% and 15% markers
    for pct, col in [(10, AMBER), (15, RED)]:
        idx = int(pct / 0.5)
        val = cascade[idx]
        ax.plot(pct, val, "o", color=col, markersize=8, zorder=4)
        ax.annotate(f"{pct}% drop\n{fmt_usd(val)}", xy=(pct, val),
                    xytext=(pct + 2, val + total_borrow * 0.08),
                    fontsize=9, color=col, fontweight="bold",
                    arrowprops=dict(arrowstyle="->", color=col, lw=1.2),
                    zorder=5)

    ax.set_title(f"Liquidation Cascade Curve  ·  {asset}  ·  {network}", pad=15)
    ax.set_xlabel("Collateral Price Drop (%)")
    ax.set_ylabel("Cumulative Borrow Liquidated")
    ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: fmt_usd(x)))
    ax.set_xlim(0, 30)
    ax.set_ylim(0, max(max(cascade) * 1.15, total_borrow * 1.1))
    ax.grid(alpha=0.3)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    add_watermark(ax)

    path = os.path.join(proposal_dir, "cascade_curve.png")
    fig.savefig(path)
    plt.close(fig)
    return path


def generate_concentration(conn, scan_id, network, asset, proposal_dir):
    """Top 10 borrower concentration — horizontal bars with percentage labels."""
    setup_style()

    positions = conn.execute("""
        SELECT wallet_address, total_borrow_usd FROM positions
        WHERE scan_id = ? AND network = ? AND supplied_assets LIKE ?
        ORDER BY total_borrow_usd DESC LIMIT 10
    """, (scan_id, network, f"%{asset}%")).fetchall()

    if not positions:
        return None

    total_all = conn.execute("""
        SELECT SUM(total_borrow_usd) FROM positions
        WHERE scan_id = ? AND network = ? AND supplied_assets LIKE ?
    """, (scan_id, network, f"%{asset}%")).fetchone()[0] or 1

    labels = [f"{p['wallet_address'][:6]}...{p['wallet_address'][-4:]}" for p in positions]
    values = [p["total_borrow_usd"] for p in positions]
    pcts = [v / total_all * 100 for v in values]

    # Reverse for bottom-to-top display
    labels = labels[::-1]
    values = values[::-1]
    pcts = pcts[::-1]

    # Color gradient from blue to purple
    n = len(labels)
    colors = [BLUE if i >= n - 3 else PURPLE if i >= n - 6 else CYAN for i in range(n)]

    fig, ax = plt.subplots(figsize=(9, 5))

    bars = ax.barh(labels, values, color=colors, height=0.6,
                   edgecolor=[c + "80" for c in colors], linewidth=0.8)

    max_val = max(values) if values else 1
    for bar, val, pct in zip(bars, values, pcts):
        ax.text(bar.get_width() + max_val * 0.02, bar.get_y() + bar.get_height()/2,
                f"{fmt_usd(val)}  ({pct:.1f}%)", ha="left", va="center",
                fontsize=9, color=TEXT_PRIMARY, fontweight="bold")

    # Add cumulative line
    top5_pct = sum(pcts[-5:])
    ax.text(0.98, 0.95, f"Top 5 = {top5_pct:.0f}% of market",
            transform=ax.transAxes, ha="right", va="top",
            fontsize=11, fontweight="bold",
            color=RED if top5_pct > 50 else AMBER if top5_pct > 30 else GREEN,
            bbox=dict(boxstyle="round,pad=0.4", facecolor=BG_DARK, edgecolor=GRID_COLOR))

    ax.set_title(f"Borrower Concentration  ·  {asset}  ·  {network}", pad=15)
    ax.set_xlabel("Borrow Position Size (USD)")
    ax.xaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: fmt_usd(x)))
    ax.grid(axis="x", alpha=0.3)
    ax.set_axisbelow(True)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    add_watermark(ax)

    path = os.path.join(proposal_dir, "concentration.png")
    fig.savefig(path)
    plt.close(fig)
    return path


def generate_buffer_gauge(diag, proposed_lt, proposal_dir):
    """Buffer adequacy gauge — semicircular gauge with before/after comparison."""
    setup_style()

    asset = diag["asset_symbol"]
    network = diag["network"] if "network" in diag.keys() else ""
    vol = diag["daily_vol_estimate"] or 0.03
    buffer_current = diag["buffer_ratio"] or 0
    current_lt = diag["current_lt"] or 0
    buffer_proposed = buffer_current + (current_lt - proposed_lt) / vol if vol > 0 else buffer_current
    minimum = 2.0

    # Cap display values for sensible visualization
    display_max = 10.0
    buf_cur_display = min(buffer_current, display_max)
    buf_prop_display = min(buffer_proposed, display_max)
    buf_cur_capped = buffer_current > display_max
    buf_prop_capped = buffer_proposed > display_max

    fig, axes = plt.subplots(1, 2, figsize=(9, 5))

    for idx, (ax, val, val_raw, capped, label, is_proposed) in enumerate([
        (axes[0], buf_cur_display, buffer_current, buf_cur_capped, "CURRENT", False),
        (axes[1], buf_prop_display, buffer_proposed, buf_prop_capped, "PROPOSED", True),
    ]):
        ax.set_aspect("equal")
        ax.set_xlim(-1.4, 1.4)
        ax.set_ylim(-0.4, 1.5)
        ax.axis("off")

        # Draw semicircle background segments
        theta_zones = [
            (0, 0.4, RED, "CRITICAL"),       # 0-2x
            (0.4, 0.6, AMBER, "LOW"),         # 2-3x
            (0.6, 0.8, "#66cc44", "OK"),      # 3-4x
            (0.8, 1.0, GREEN, "STRONG"),       # 4-5x+
        ]
        for t_start, t_end, color, zone_label in theta_zones:
            theta = np.linspace(np.pi * (1 - t_start), np.pi * (1 - t_end), 50)
            # Outer arc
            x_outer = 1.15 * np.cos(theta)
            y_outer = 1.15 * np.sin(theta)
            # Inner arc
            x_inner = 0.75 * np.cos(theta[::-1])
            y_inner = 0.75 * np.sin(theta[::-1])
            ax.fill(np.concatenate([x_outer, x_inner]),
                    np.concatenate([y_outer, y_inner]),
                    color=color, alpha=0.15)

        # Draw gauge arc (filled to current value)
        if val_raw > 0:
            fill_frac = min(max(val_raw, 0) / 5.0, 1.0)  # 5x = full gauge
            theta_fill = np.linspace(np.pi, np.pi * (1 - fill_frac), 100)
            x_outer = 1.12 * np.cos(theta_fill)
            y_outer = 1.12 * np.sin(theta_fill)
            x_inner = 0.78 * np.cos(theta_fill[::-1])
            y_inner = 0.78 * np.sin(theta_fill[::-1])

            # Color based on value
            if val_raw < 1.5:
                fill_color = RED
            elif val_raw < 2.0:
                fill_color = "#ff6633"
            elif val_raw < 3.0:
                fill_color = AMBER
            elif val_raw < 4.0:
                fill_color = "#66cc44"
            else:
                fill_color = GREEN

            ax.fill(np.concatenate([x_outer, x_inner]),
                    np.concatenate([y_outer, y_inner]),
                    color=fill_color, alpha=0.8)

            # Glow effect
            ax.fill(np.concatenate([x_outer, x_inner]),
                    np.concatenate([y_outer, y_inner]),
                    color=fill_color, alpha=0.2)

        # Needle
        if val_raw > -999:  # Always show needle
            needle_frac = min(max(val_raw, 0) / 5.0, 1.0)
            needle_angle = np.pi * (1 - needle_frac)
            nx = 0.95 * np.cos(needle_angle)
            ny = 0.95 * np.sin(needle_angle)
            ax.plot([0, nx], [0, ny], color=TEXT_PRIMARY, linewidth=2, solid_capstyle="round")
            ax.plot(nx, ny, "o", color=TEXT_PRIMARY, markersize=5)
            ax.plot(0, 0, "o", color=TEXT_SECONDARY, markersize=8, zorder=5)

        # Minimum threshold marker at 2.0x
        thresh_angle = np.pi * (1 - 2.0 / 5.0)
        tx = 1.25 * np.cos(thresh_angle)
        ty = 1.25 * np.sin(thresh_angle)
        ax.plot(1.18 * np.cos(thresh_angle), 1.18 * np.sin(thresh_angle),
                "v", color=AMBER, markersize=8, zorder=6)
        ax.text(tx, ty + 0.08, "MIN", ha="center", va="bottom",
                fontsize=7, color=AMBER, fontweight="bold")

        # Scale labels
        for tick_val in [0, 1, 2, 3, 4, 5]:
            t_angle = np.pi * (1 - tick_val / 5.0)
            lx = 1.32 * np.cos(t_angle)
            ly = 1.32 * np.sin(t_angle)
            ax.text(lx, ly, f"{tick_val}x", ha="center", va="center",
                    fontsize=7, color=TEXT_SECONDARY)

        # Value display
        val_str = f"{val_raw:.1f}x" if not capped else f"{val_raw:.0f}x"
        if val_raw < 2.0:
            val_color = RED
        elif val_raw < 3.0:
            val_color = AMBER
        else:
            val_color = GREEN

        ax.text(0, -0.15, val_str, ha="center", va="center",
                fontsize=22, fontweight="bold", color=val_color)

        # Label
        label_color = TEXT_SECONDARY if not is_proposed else CYAN
        ax.text(0, -0.35, label, ha="center", va="center",
                fontsize=10, fontweight="bold", color=label_color,
                )

    # Title
    fig.suptitle(f"Buffer Adequacy  ·  {asset}  ·  {network}",
                 fontsize=14, fontweight="bold", color=TEXT_PRIMARY, y=0.98)

    # Subtitle with volatility info
    fig.text(0.5, 0.92, f"Daily Volatility: {vol*100:.2f}%  |  Min Safe: {minimum:.0f}x  |  Scale: 0-5x daily vol moves",
             ha="center", fontsize=8, color=TEXT_SECONDARY)

    # Arrow between gauges
    fig.text(0.5, 0.45, "→", ha="center", va="center",
             fontsize=28, color=CYAN, fontweight="bold")

    # Delta indicator
    delta = buffer_proposed - buffer_current
    delta_color = GREEN if delta > 0 else RED
    delta_sign = "+" if delta > 0 else ""
    fig.text(0.5, 0.35, f"{delta_sign}{delta:.1f}x",
             ha="center", va="center", fontsize=12, fontweight="bold", color=delta_color)

    plt.tight_layout(rect=[0, 0, 1, 0.90])
    add_watermark(axes[1])

    path = os.path.join(proposal_dir, "buffer_gauge.png")
    fig.savefig(path)
    plt.close(fig)
    return path


def generate_all_charts(conn, scan_id, diag, proposed_lt, proposal_id):
    """Generate all charts for a proposal."""
    proposal_dir = os.path.join(CHARTS_DIR, str(proposal_id))
    os.makedirs(proposal_dir, exist_ok=True)

    network = diag["network"]
    asset = diag["asset_symbol"]

    charts = {}
    charts["hf_distribution"] = generate_hf_distribution(conn, scan_id, network, asset, proposal_dir)
    charts["cascade_curve"] = generate_cascade_curve(conn, scan_id, network, asset, proposal_dir)
    charts["concentration"] = generate_concentration(conn, scan_id, network, asset, proposal_dir)
    charts["buffer_gauge"] = generate_buffer_gauge(diag, proposed_lt, proposal_dir)

    return {k: v for k, v in charts.items() if v is not None}
