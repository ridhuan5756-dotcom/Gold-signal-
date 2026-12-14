from gbi.config.settings import AppConfig
from gbi.signal_engine.base import Strategy
from gbi.signal_engine.models.model_a_bbma import ModelA
from gbi.signal_engine.models.model_b_hybrid import ModelB
from gbi.signal_engine.models.model_c_smc import ModelC

REGISTRY = {"A_BBMA": ModelA, "B_HYBRID": ModelB, "C_SMC": ModelC}


def build_strategy(name: str, app: AppConfig) -> Strategy:
    try:
        return REGISTRY[name](app)
    except KeyError as e:
        raise ValueError(f"Unknown model {name!r}; available: {sorted(REGISTRY)}") from e
