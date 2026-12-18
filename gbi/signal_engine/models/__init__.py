from gbi.config.settings import AppConfig
from gbi.signal_engine.base import Strategy
from gbi.signal_engine.models.forward_models import DonchianBreakout, LondonNYContinuation
from gbi.signal_engine.models.model_a_bbma import ModelA
from gbi.signal_engine.models.model_a_oa import OASop
from gbi.signal_engine.models.model_b_hybrid import ModelB
from gbi.signal_engine.models.model_c_smc import ModelC
from gbi.signal_engine.models.scalp_models import MomentumImpulse, PyramidAddOn
from gbi.signal_engine.models.session_models import AsiaBreakout, DaySweepReversal, TrendPullback

REGISTRY = {"A_BBMA": ModelA, "A_BBMA_OA": OASop, "B_HYBRID": ModelB, "C_SMC": ModelC, "D_ASIA": AsiaBreakout,
            "E_PULLBACK": TrendPullback, "F_SWEEP": DaySweepReversal,
            "H_DONCHIAN": DonchianBreakout, "I_LDN_NY": LondonNYContinuation,
            "J_MOMENTUM": MomentumImpulse, "K_PYRAMID": PyramidAddOn}


def build_strategy(name: str, app: AppConfig) -> Strategy:
    try:
        return REGISTRY[name](app)
    except KeyError as e:
        raise ValueError(f"Unknown model {name!r}; available: {sorted(REGISTRY)}") from e
