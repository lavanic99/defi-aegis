"""Slippage model — loads from private models/ directory."""
from model_loader import slippage as _m
for attr in dir(_m):
    if not attr.startswith('_'):
        globals()[attr] = getattr(_m, attr)
