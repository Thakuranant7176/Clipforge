"""Detection scoring (product spec section 8). Pure functions, no I/O."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Mapping, Optional

SIGNALS = ("chat", "speech", "audio", "visual", "unexpected")
DEFAULT_WEIGHTS = {"chat": 25.0, "speech": 25.0, "audio": 20.0, "visual": 15.0, "unexpected": 15.0}
DEFAULT_CANDIDATE_THRESHOLD = 75.0
DEFAULT_HIGH_THRESHOLD = 90.0
# Corroboration rule (derived from spec 7E, see 04_TECHNICAL_DECISIONS D-007).
CORROBORATION_FLOOR = 50.0
CORROBORATION_MIN_SIGNALS = 2
SNAPSHOT_SCHEMA = 1


class ScoringError(ValueError):
    pass


@dataclass(frozen=True)
class DetectionProfile:
    name: str = "Balanced (default)"
    weights: Mapping[str, float] = field(default_factory=lambda: dict(DEFAULT_WEIGHTS))
    candidate_threshold: float = DEFAULT_CANDIDATE_THRESHOLD
    high_threshold: float = DEFAULT_HIGH_THRESHOLD

    def validate(self) -> None:
        validate_weights(self.weights)
        validate_thresholds(self.candidate_threshold, self.high_threshold)


# Presets: only the thresholds differ. Balanced is the exact spec default.
# Conservative/Sensitive numbers are PROPOSALS (user may change them).
PRESETS = {
    "Conservative": DetectionProfile("Conservative", dict(DEFAULT_WEIGHTS), 82.0, 93.0),
    "Balanced": DetectionProfile("Balanced (default)"),
    "Sensitive": DetectionProfile("Sensitive", dict(DEFAULT_WEIGHTS), 65.0, 85.0),
}


def validate_weights(weights: Mapping[str, float]) -> None:
    if set(weights) != set(SIGNALS):
        raise ScoringError(f"weights must define exactly {SIGNALS}")
    for k, v in weights.items():
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0:
            raise ScoringError(f"weight {k!r} must be a finite number >= 0")
    if sum(weights.values()) <= 0:
        raise ScoringError("weights must not all be zero")


def validate_thresholds(candidate: float, high: float) -> None:
    for n, v in (("candidate", candidate), ("high", high)):
        if not math.isfinite(v) or not 0 <= v <= 100:
            raise ScoringError(f"{n} threshold must be within 0..100")
    if not high > candidate:
        raise ScoringError("high-priority threshold must be greater than candidate threshold")


def normalize_weights(weights: Mapping[str, float],
                      available: Optional[set] = None) -> dict:
    """Return fractions summing to 1.0 over `available` signals only.

    Unavailable signals are removed and their weight is redistributed
    proportionally (spec: unavailable != negative evidence).
    """
    validate_weights(weights)
    avail = set(SIGNALS) if available is None else set(available)
    if not avail <= set(SIGNALS):
        raise ScoringError("unknown signal in available set")
    total = sum(weights[s] for s in avail)
    if total <= 0:
        raise ScoringError("no weighted signal available to score this candidate")
    return {s: (weights[s] / total if s in avail else 0.0) for s in SIGNALS}


@dataclass(frozen=True)
class ScoreResult:
    total: float
    priority: str  # "below_threshold" | "normal" | "high"
    effective_weights: dict
    contributions: dict
    available: tuple
    priority_cap_reason: Optional[str]
    snapshot: dict


def score_candidate(profile: DetectionProfile,
                    signals: Mapping[str, Optional[float]]) -> ScoreResult:
    profile.validate()
    avail = set()
    for s in SIGNALS:
        v = signals.get(s)
        if v is None:
            continue
        if not math.isfinite(v) or not 0 <= v <= 100:
            raise ScoringError(f"signal {s!r} must be within 0..100 or None")
        avail.add(s)
    eff = normalize_weights(profile.weights, avail)
    contrib = {s: round(eff[s] * signals[s], 4) if s in avail else 0.0 for s in SIGNALS}
    total = round(sum(contrib.values()), 2)  # classify on the value the user sees

    if total < profile.candidate_threshold:
        priority, cap = "below_threshold", None
    elif total >= profile.high_threshold:
        corroborating = sum(1 for s in avail if signals[s] >= CORROBORATION_FLOOR)
        if corroborating >= CORROBORATION_MIN_SIGNALS:
            priority, cap = "high", None
        else:
            priority = "normal"
            cap = (f"capped from high: only {corroborating} independent signal(s) "
                   f">= {CORROBORATION_FLOOR:g}; need {CORROBORATION_MIN_SIGNALS}")
    else:
        priority, cap = "normal", None

    snapshot = {
        "schema": SNAPSHOT_SCHEMA,
        "profile": profile.name,
        "raw_weights": dict(profile.weights),
        "effective_weights": eff,
        "candidate_threshold": profile.candidate_threshold,
        "high_threshold": profile.high_threshold,
        "available_signals": sorted(avail),
        "corroboration": {"floor": CORROBORATION_FLOOR, "min_signals": CORROBORATION_MIN_SIGNALS},
    }
    return ScoreResult(total, priority, eff, contrib, tuple(sorted(avail)), cap, snapshot)
