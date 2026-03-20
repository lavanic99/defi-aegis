"""
DeFi Aegis v2 — Configuration
Autonomous Risk Policy Agent for Aave
"""

import os
from pathlib import Path

# Load .env file if present
_env_path = Path(__file__).parent / ".env"
if _env_path.exists():
    for line in _env_path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())

SPHERE_API_BASE = os.environ.get("SPHERE_API_BASE", "")

# Aave networks to monitor
AAVE_NETWORKS = ["ethereumcore", "ethereumprime", "base", "arbitrum"]

# Groq LLM
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
GROQ_MODEL = "llama-3.3-70b-versatile"

# Venice AI LLM (primary — private inference for hackathon track)
VENICE_API_KEY = os.environ.get("VENICE_API_KEY", "")
VENICE_API_BASE = "https://api.venice.ai/api/v1"
VENICE_MODEL = "llama-3.3-70b"

# LLM provider priority: venice -> groq -> fallback
LLM_PROVIDER = "venice"  # "venice" or "groq"


# Scan settings
HEALTH_FACTOR_MAX = 1.5
MIN_POSITION_USD = 50_000

# Diagnostic thresholds
BUFFER_RATIO_MIN = 2.0          # Minimum daily vol moves in buffer
LB_MARGIN_MIN = 0.005           # 0.5% minimum liquidator profit margin
LB_MARGIN_EXCESS = 0.03         # 3% = LB is too generous
CAP_UTIL_HIGH = 0.85            # 85% cap utilization = review
CONCENTRATION_TOP5_HIGH = 0.50  # 50% = too concentrated
CASCADE_10PCT_HIGH = 0.30       # 30% of market at risk = dangerous

# Volatility estimates (daily, as decimal)
VOLATILITY = {
    "eth":          0.040,
    "btc":          0.035,
    "stable_usd":   0.0005,
    "stable_depeg":  0.050,
    "governance":    0.060,
    "lst_basis":     0.003,
    "other":         0.050,
}

# Slippage estimates by position size
SLIPPAGE_TIERS = [
    (1_000_000,     0.001),
    (10_000_000,    0.005),
    (50_000_000,    0.015),
    (200_000_000,   0.030),
    (float("inf"),  0.050),
]

# Chart styling
CHART_BG = "#0a0a1a"
CHART_TEXT = "#e0e0e0"
CHART_GRID = "#1a1a2e"
CHART_RED = "#ff4444"
CHART_AMBER = "#ffaa00"
CHART_GREEN = "#44ff44"
CHART_BLUE = "#4488ff"

DB_PATH = "/opt/aegis/aegis.db"
CHARTS_DIR = "/opt/aegis/static/charts"
COINGECKO_API_KEY = os.environ.get('COINGECKO_API_KEY', '')
