"""Proposal engine — loads from private models/ directory."""
from model_loader import proposal_engine as _m
generate_proposals = _m.generate_proposals
# Re-export anything else that might be needed
for attr in dir(_m):
    if not attr.startswith('_'):
        globals()[attr] = getattr(_m, attr)
