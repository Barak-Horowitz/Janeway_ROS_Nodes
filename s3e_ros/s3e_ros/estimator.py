"""The state-estimator interface shared by the real S3E and the simulator.

An estimator turns its latest observation into a probability distribution over
each feature's state domain.  ``None`` for a feature means it was **not
detected**: the observation carries no data on it (e.g. the camera is turned
away).  Absent is not a state value, and it never reaches the state layer.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

# The state of a multi-valued variable when none of its values holds, e.g.
# ``robot1.holding = NO_OPTION_SELECTED``: the robot is known to hold nothing.
NO_OPTION_SELECTED = "NO_OPTION_SELECTED"


@dataclass
class Feature:
    variable: str
    values: list
    initial: Any


@dataclass
class Estimate:
    capture_time: float                                          # wall-clock epoch seconds
    probability_distribution: dict[str, dict[Any, float] | None]  # None = not detected


class StateEstimator(ABC):
    @abstractmethod
    def set_features(self, features: list[Feature]) -> None:
        ...

    @abstractmethod
    def estimate(self) -> Estimate | None:
        """Estimate from the latest observation, or None if there is none yet."""


def is_boolean(feature: Feature) -> bool:
    values = list(feature.values)
    return bool(values) and all(isinstance(v, bool) for v in values)


def state_domain(feature: Feature) -> list:
    """The values a variable's state can take.

    A boolean variable is ``[False, True]``.  A multi-valued variable is its
    plan ``values`` plus ``NO_OPTION_SELECTED`` (none of the values holds).
    """
    if is_boolean(feature):
        return [False, True]
    return list(feature.values) + [NO_OPTION_SELECTED]


def same_value(a: Any, b: Any) -> bool:
    """Equality that keeps types apart (bool is an int subclass: 1 != True here)."""
    return type(a) is type(b) and a == b
