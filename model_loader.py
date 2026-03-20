"""
DeFi Aegis v2 — Model Loader

Loads risk models from the private  directory.
This directory is gitignored — risk models never leave the server.

The agent is a skeleton: plug in your own risk models and data sources,
and Venice AI reasons over them privately to produce public governance proposals.

Architecture:
  models/                    <-- PRIVATE (gitignored)
    diagnostics.py           <-- Your buffer ratio, cascade, bad debt formulas
    decision_engine.py       <-- Your rules, thresholds, IPS scoring
    proposal_engine.py       <-- Your LLM prompts, bad debt impact model
    volatility.py            <-- Your volatility data source & computation
    slippage.py              <-- Your slippage data source & interpolation

  models_example/            <-- PUBLIC (committed to repo)
    diagnostics.py           <-- Stub with basic formulas for reference
    decision_engine.py       <-- Stub with example rules
    proposal_engine.py       <-- Stub with example prompts
    volatility.py            <-- Stub with static fallbacks
    slippage.py              <-- Stub with tier-based estimates

If models/ exists, private models are loaded.
Otherwise, falls back to models_example/ stubs.
"""

import importlib
import importlib.util
import sys
from pathlib import Path


def _load_module(name: str):
    """Load a risk model module: private first, then example fallback."""
    private_path = Path(__file__).parent / "models" / f"{name}.py"
    example_path = Path(__file__).parent / "models_example" / f"{name}.py"

    if private_path.exists():
        spec = importlib.util.spec_from_file_location(f"models.{name}", str(private_path))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    elif example_path.exists():
        spec = importlib.util.spec_from_file_location(f"models_example.{name}", str(example_path))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        print(f"  [WARN] Using example stub for {name} — no private model found")
        return mod
    else:
        raise ImportError(f"No model found for {name} (checked models/ and models_example/)")


# Load all risk model modules
diagnostics = _load_module("diagnostics")
decision_engine = _load_module("decision_engine")
proposal_engine = _load_module("proposal_engine")
volatility = _load_module("volatility")
slippage = _load_module("slippage")

# Re-export the key functions for easy access
compute_diagnostics = diagnostics.compute_diagnostics
run_decisions = decision_engine.run_decisions
generate_proposals = proposal_engine.generate_proposals
refresh_volatilities = volatility.refresh_volatilities
refresh_slippage_cache = getattr(slippage, "refresh_slippage_cache", None) or getattr(slippage, "refresh_slippage_curves", lambda: None)
