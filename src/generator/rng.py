"""Deterministic random helpers.

Python only guarantees that ``random.Random(seed).random()`` returns the same
sequence across versions. Helpers such as ``randint``, ``choice``, and
``shuffle`` may change, so every draw here is built on ``random()`` alone.
Callers also avoid libm functions such as ``pow`` and ``exp`` so the output does
not depend on the platform's math library.
"""

from __future__ import annotations

import bisect
import random
from collections.abc import Sequence
from typing import TypeVar

T = TypeVar("T")

# Separate streams keep, for example, the ground truth unchanged when a
# defect rate changes.
STREAMS = {"truth": 1, "defects": 2}


class Rng:
    def __init__(self, seed: int, stream: str) -> None:
        self._random = random.Random(seed * 100 + STREAMS[stream])

    def random(self) -> float:
        return self._random.random()

    def int_between(self, low: int, high: int) -> int:
        """Integer in the closed range [low, high]."""
        return low + int(self._random.random() * (high - low + 1))

    def chance(self, probability: float) -> bool:
        return self._random.random() < probability

    def pick(self, items: Sequence[T]) -> T:
        return items[int(self._random.random() * len(items))]

    def shuffle(self, items: list[T]) -> None:
        for i in range(len(items) - 1, 0, -1):
            j = int(self._random.random() * (i + 1))
            items[i], items[j] = items[j], items[i]


class WeightedChoice:
    """Picks items in proportion to positive integer weights."""

    def __init__(self, items: Sequence[T], weights: Sequence[int]) -> None:
        if len(items) != len(weights) or not items:
            raise ValueError("items and weights must be non-empty and the same length")
        self._items = list(items)
        self._cumulative: list[int] = []
        total = 0
        for weight in weights:
            if weight <= 0:
                raise ValueError("weights must be positive")
            total += weight
            self._cumulative.append(total)

    def pick(self, rng: Rng) -> T:
        target = int(rng.random() * self._cumulative[-1])
        return self._items[bisect.bisect_right(self._cumulative, target)]
