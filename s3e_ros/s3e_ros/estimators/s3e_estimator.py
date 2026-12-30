"""The S3E estimator developed by CLAIR lab: the state, estimated from camera images.

S3E (https://github.com/CLAIR-LAB-TECHNION/s3e) asks a vision-language model one yes/no
question per grounded predicate and reads the probability of the answer from the model's
token probabilities.  This class adapts it to the ``StateEstimator`` interface: Janeway's
variables become S3E's predicates, and S3E's answers become a distribution over each
variable's state domain.

The ``s3e`` package is imported only when an ``S3EEstimator`` is created, so the simulated
estimator runs without it.
"""

import logging
import math
from typing import Any, Callable

from s3e_ros.estimator import (
    NO_OPTION_SELECTED,
    Estimate,
    Feature,
    StateEstimator,
    is_boolean,
)

log = logging.getLogger(__name__)


class S3EEstimator(StateEstimator):
    """Asks S3E about every plan variable, given the latest camera images.

    Constructor arguments:
      image_source      Callable returning the latest observation, ``(capture_time,
                        images)``: wall-clock epoch seconds and a list of PIL images that
                        show the same moment (one per camera).  None if there is none.
      model             The vision-language model: a Hugging Face model id, an
                        ``OpenAI/<model>`` id, or an ``s3e.VLMBackend``.
      query_templates   ``{predicate: question}``, e.g. ``{"on-table": "Is the {0} on the
                        table?"}``.  ``{0}`` is the variable's object, ``{1}`` the value
                        (multi-valued variables only).
      batch_size        Questions per forward pass.  Larger is faster and needs more memory.
      vlm_kwargs        Arguments for the model's constructor (only with a model id).
    """

    def __init__(self, image_source: Callable[[], tuple[float, list] | None], *,
                 model: Any, query_templates: dict[str, str], batch_size: int = 8,
                 vlm_kwargs: dict | None = None):
        from s3e import SemanticStateEstimator, TemplateTranslator

        self._image_source = image_source
        self._query_templates = dict(query_templates)
        # Loads the model (and downloads it on first use).
        self._s3e = SemanticStateEstimator(
            [], vlm=model, translator=TemplateTranslator(self._query_templates),
            batch_size=batch_size, vlm_kwargs=vlm_kwargs)
        self._features: list[Feature] = []                   # set by set_features
        self._asked_features: list[Feature] | None = None    # what S3E is set up for
        # {variable: {value: predicate}}; a boolean variable has the one value True.
        self._predicates: dict[str, dict[Any, str]] = {}

    def set_features(self, features: list[Feature]) -> None:
        # Called from another thread than estimate(): only store the list here, so the
        # questions never change in the middle of a frame.
        self._features = list(features)

    def estimate(self) -> Estimate | None:
        # 1. Capture: the latest images, and when they were taken.
        features = self._features
        if not features:
            return None
        observation = self._image_source()
        if observation is None:
            return None
        capture_time, images = observation
        if features is not self._asked_features:
            self._prepare_questions(features)

        # 2. Ask S3E every predicate about this one scene.
        predictions = self._s3e.estimate(images)

        # 3. A distribution per variable.  None (not detected) without an answer: S3E then
        #    gives an uninformative 0.5, which must not be collapsed to a value.
        probability_distribution: dict[str, dict[Any, float] | None] = {}
        for feature in features:
            predicates = self._predicates.get(feature.variable)
            if not predicates or not all(
                    predictions[predicate].has_answer for predicate in predicates.values()):
                probability_distribution[feature.variable] = None
                continue
            probabilities = {value: float(predictions[predicate].probability)
                             for value, predicate in predicates.items()}
            if is_boolean(feature):
                probability_distribution[feature.variable] = {
                    False: 1.0 - probabilities[True], True: probabilities[True]}
            else:
                probability_distribution[feature.variable] = at_most_one(probabilities)
        return Estimate(capture_time=capture_time,
                        probability_distribution=probability_distribution)

    def _prepare_questions(self, features: list[Feature]) -> None:
        """Set up S3E's predicates for a new plan's variables."""
        self._predicates = {}
        for feature in features:
            object_name, _, predicate_name = feature.variable.rpartition(".")
            if predicate_name not in self._query_templates:
                log.error("No query template for predicate %r: %s will never be detected. "
                          "Add one to the environment's query templates file.",
                          predicate_name, feature.variable)
                continue
            if is_boolean(feature):
                self._predicates[feature.variable] = {
                    True: grounded_predicate(predicate_name, object_name)}
            else:
                self._predicates[feature.variable] = {
                    value: grounded_predicate(predicate_name, object_name, value)
                    for value in feature.values}
        self._s3e.set_predicates([
            predicate for predicates in self._predicates.values()
            for predicate in predicates.values()])
        self._asked_features = features


def grounded_predicate(name: str, *arguments: Any) -> str:
    """S3E's predicate string, e.g. ``on-table(red block)``.

    The arguments are what S3E puts into the question, so the hyphens and underscores of
    PDDL object names become spaces.
    """
    words = [str(argument).replace("-", " ").replace("_", " ") for argument in arguments]
    return f"{name}({','.join(words)})"


def at_most_one(probabilities: dict[Any, float]) -> dict[Any, float] | None:
    """Join separate "is it this value?" answers into one distribution.

    A multi-valued variable has one value or none (``NO_OPTION_SELECTED``).  Taking the
    answers as independent, each outcome weighs the probability that exactly its answer is
    yes (none: that all are no).  None if the answers contradict each other completely.
    """
    weights = {
        value: probability * math.prod(
            1.0 - other_probability for other, other_probability in probabilities.items()
            if other != value)
        for value, probability in probabilities.items()
    }
    weights[NO_OPTION_SELECTED] = math.prod(1.0 - p for p in probabilities.values())
    total = sum(weights.values())
    if total <= 0.0:
        return None
    return {value: weight / total for value, weight in weights.items()}
