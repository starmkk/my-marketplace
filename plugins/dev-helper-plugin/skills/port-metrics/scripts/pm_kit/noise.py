"""A↔A 잡음 블록 쌍 수 사전 산정 — 파일럿 Δ% 의 경험 분포로 계산(난수 없음).

판정 도구가 아님: 결과 k 를 동결 전에 `validity.abba_pairs` 로 정하는 근거일 뿐.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
from math import comb, isfinite

PAIR_COUNTS = (3, 5, 7, 9, 11)
MIN_DELTAS = 6


@dataclass(frozen=True)
class NoiseRow:
    """쌍 수 k 일 때 「|k쌍 중앙값| ≤ 허용폭」 성립 확률."""

    k: int
    probability: Fraction


@dataclass(frozen=True)
class NoisePlan:
    """쌍 수별 성립 확률과 신뢰 수준을 채우는 최소 k(없으면 None = 허용폭 부족)."""

    n_deltas: int
    limit_pct: float
    confidence: float
    rows: tuple[NoiseRow, ...]
    min_k: int | None


def _median_at_most(k: int, share: Fraction) -> Fraction:
    """k 개 독립 추출의 중앙값이 기준 이하일 확률(share = 기준 이하인 값의 비율)."""
    need = (k + 1) // 2
    return sum(
        (comb(k, j) * share**j * (1 - share) ** (k - j) for j in range(need, k + 1)),
        Fraction(0),
    )


def plan_pairs(deltas: Sequence[float], limit_pct: float, confidence: float) -> NoisePlan:
    """파일럿 쌍별 Δ% → k ∈ {3,5,7,9,11} 의 성립 확률·최소 k.

    쌍별 Δ% 를 경험 분포에서 독립 추출한다고 보고 k쌍 중앙값(가운데 순서 통계량)이
    [−limit_pct, +limit_pct] 에 들 확률을 이항식으로 정확히 계산함. 경계값은 성립(≤).
    """
    values = [float(value) for value in deltas]
    if len(values) < MIN_DELTAS:
        raise ValueError(f"파일럿 Δ% {len(values)}쌍 — {MIN_DELTAS}쌍 이상이어야 함")
    if not all(isfinite(value) for value in values):
        raise ValueError("파일럿 Δ% 에 유한하지 않은 값")
    if not isfinite(limit_pct) or limit_pct <= 0:
        raise ValueError(f"허용폭 {limit_pct} — 0 보다 커야 함")
    if not 0 < confidence < 1:
        raise ValueError(f"신뢰 수준 {confidence} — 0 과 1 사이여야 함")
    n = len(values)
    at_most_upper = Fraction(sum(value <= limit_pct for value in values), n)
    below_lower = Fraction(sum(value < -limit_pct for value in values), n)
    rows = tuple(
        NoiseRow(k, _median_at_most(k, at_most_upper) - _median_at_most(k, below_lower))
        for k in PAIR_COUNTS
    )
    passing = [row.k for row in rows if row.probability >= Fraction(confidence)]
    return NoisePlan(n, limit_pct, confidence, rows, passing[0] if passing else None)
