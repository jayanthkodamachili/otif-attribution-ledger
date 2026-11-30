"""Public package surface for otif-attribution-ledger.

Exposes YAML SLA policy validation, seeded 50,000-PO multi-hop network
generation, ANSI SQL causal OTIF attribution, vendor scorecard rank reversal
auditing, and compound-blame sensitivity evaluation.
"""

from otif_attribution_ledger.config import OtifConfig, OtifValidationError, load_policy

__all__ = ["OtifConfig", "OtifValidationError", "load_policy"]
__version__ = "1.0.0"
