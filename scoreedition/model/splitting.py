"""Compatibility alias for :mod:`scoreedition.model.split`."""

from .split import (
    SplitError,
    SplitPlan,
    SplitRequest,
    SplitVoice,
    apply_splits,
    build_halves,
    coerce_cut,
    half_meter,
    normalize_requests,
    plan_split,
    rewrite_repeats,
    split_line,
    split_measure,
    split_measures,
    split_score,
)

__all__ = [
    "SplitError", "SplitPlan", "SplitRequest", "SplitVoice",
    "apply_splits", "build_halves", "coerce_cut", "half_meter",
    "normalize_requests", "plan_split", "rewrite_repeats", "split_line",
    "split_measure", "split_measures", "split_score",
]
