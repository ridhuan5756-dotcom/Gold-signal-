"""Persist comparison results so live performance can later be checked against them."""
from __future__ import annotations

import dataclasses
import hashlib
import json

from gbi.config.settings import AppConfig
from gbi.database.db import Database
from gbi.research_engine.compare import Comparison


def params_version(app: AppConfig) -> str:
    blob = json.dumps(dataclasses.asdict(app), sort_keys=True, default=str)
    return "p-" + hashlib.sha1(blob.encode()).hexdigest()[:10]


def save_comparison(db: Database, c: Comparison, app: AppConfig, synthetic: bool) -> str:
    """Store one backtest_runs row per model x style (OOS metrics + CI + verdict) and the exact parameter snapshot."""
    ver = params_version(app)
    db.save_params(ver, dataclasses.asdict(app))
    for cell in c.cells:
        m = cell.seg["test"]
        db.save_backtest(cell.model, cell.style, c.data_label,
                         {"params_version": ver},
                         {"synthetic": synthetic, "oos": m, "boot": cell.test_boot, "verdict": cell.verdict,
                          "range": [str(c.data_range[0]), str(c.data_range[1])]}, [])
    return ver
