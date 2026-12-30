"""S3EEstimator with a fake vision-language model: no GPU, no ROS.

    pip install s3e==0.6.1 pytest
    python3 -m pytest test          # from the s3e_ros package's folder
"""

from types import SimpleNamespace

import numpy as np
import pytest

pytest.importorskip("s3e")
from PIL import Image  # noqa: E402
from s3e import VLMBackend, VLMOutput  # noqa: E402

from s3e_ros.estimator import NO_OPTION_SELECTED, Feature  # noqa: E402
from s3e_ros.estimators import s3e_estimator  # noqa: E402
from s3e_ros.estimators.s3e_estimator import S3EEstimator, at_most_one  # noqa: E402
from s3e_ros.images import image_message_to_pil  # noqa: E402

TEMPLATES = {
    "on-table": "Is the {0} on the table?",
    "robot-gripper-empty": "Is the gripper empty?",
    "in-bin": "Is the {0} in the {1}?",
}
IMAGES = [Image.new("RGB", (4, 4)), Image.new("RGB", (4, 4))]


class FakeVLM(VLMBackend):
    """Answers with the given P(yes) per question; None gives no answer at all."""

    def __init__(self, yes_probabilities):
        self.yes_probabilities = yes_probabilities
        self.questions = []
        self.images = None

    def query(self, images, prompt, system_prompt=None, generate=False,
              interest_tokens=None, **inference_kwargs):
        self.questions.append(prompt)
        self.images = images
        yes = self.yes_probabilities[prompt]
        probabilities = {} if yes is None else {"yes": yes, "no": 1.0 - yes}
        return VLMOutput(
            token_probs={token: probabilities.get(token, 0.0) for token in interest_tokens})


def make_estimator(vlm, observation=(12.5, IMAGES)):
    return S3EEstimator(lambda: observation, model=vlm, query_templates=TEMPLATES)


def boolean(variable):
    return Feature(variable, [False, True], False)


def test_boolean_variables():
    vlm = FakeVLM({"Is the red block on the table?": 0.9, "Is the gripper empty?": 0.2})
    estimator = make_estimator(vlm)
    estimator.set_features([boolean("red-block.on-table"), boolean("ur5e.robot-gripper-empty")])
    estimate = estimator.estimate()
    assert estimate.capture_time == 12.5
    assert estimate.probability_distribution["red-block.on-table"] == pytest.approx(
        {False: 0.1, True: 0.9})
    assert estimate.probability_distribution["ur5e.robot-gripper-empty"] == pytest.approx(
        {False: 0.8, True: 0.2})
    assert vlm.images == IMAGES


def test_multi_valued_variable():
    vlm = FakeVLM({"Is the red in the red bin?": 0.9, "Is the red in the blue bin?": 0.2})
    estimator = make_estimator(vlm)
    estimator.set_features([Feature("red.in-bin", ["red_bin", "blue_bin"], False)])
    distribution = estimator.estimate().probability_distribution["red.in-bin"]
    # weights: red_bin 0.9 * 0.8, blue_bin 0.2 * 0.1, none 0.1 * 0.8
    assert distribution == pytest.approx(
        {"red_bin": 0.72 / 0.82, "blue_bin": 0.02 / 0.82, NO_OPTION_SELECTED: 0.08 / 0.82})


def test_contradicting_answers_are_not_detected():
    assert at_most_one({"a": 1.0, "b": 1.0}) is None
    assert at_most_one({"a": 0.0, "b": 0.0}) == {"a": 0.0, "b": 0.0, NO_OPTION_SELECTED: 1.0}


@pytest.mark.filterwarnings("ignore::s3e.UnmatchedAnswerWarning")
def test_no_answer_is_not_detected():
    vlm = FakeVLM({"Is the red block on the table?": None, "Is the gripper empty?": 0.7})
    estimator = make_estimator(vlm)
    estimator.set_features([boolean("red-block.on-table"), boolean("ur5e.robot-gripper-empty")])
    distribution = estimator.estimate().probability_distribution
    assert distribution["red-block.on-table"] is None
    assert distribution["ur5e.robot-gripper-empty"][True] == pytest.approx(0.7)


def test_predicate_without_a_question(monkeypatch):
    # Not caplog: ROS's launch pytest plugin replaces the logger class, and caplog misses it.
    errors = []
    monkeypatch.setattr(s3e_estimator.log, "error", lambda *args: errors.append(args))
    vlm = FakeVLM({"Is the gripper empty?": 0.7})
    estimator = make_estimator(vlm)
    estimator.set_features([boolean("red-block.is-shiny"), boolean("ur5e.robot-gripper-empty")])
    for _ in range(2):
        distribution = estimator.estimate().probability_distribution
        assert distribution["red-block.is-shiny"] is None
        assert distribution["ur5e.robot-gripper-empty"] is not None
    assert len(errors) == 1     # once per plan, not once per frame


def test_nothing_to_estimate():
    vlm = FakeVLM({})
    assert make_estimator(vlm).estimate() is None                      # no plan yet
    estimator = make_estimator(vlm, observation=None)                  # no images yet
    estimator.set_features([boolean("red-block.on-table")])
    assert estimator.estimate() is None
    assert vlm.questions == []


def test_new_plan_changes_the_questions():
    vlm = FakeVLM({"Is the red block on the table?": 0.9, "Is the blue block on the table?": 0.3})
    estimator = make_estimator(vlm)
    estimator.set_features([boolean("red-block.on-table")])
    estimator.estimate()
    estimator.set_features([boolean("blue-block.on-table")])
    assert set(estimator.estimate().probability_distribution) == {"blue-block.on-table"}
    assert vlm.questions == ["Is the red block on the table?", "Is the blue block on the table?"]


@pytest.mark.parametrize("encoding", ["rgb8", "bgr8"])
def test_image_message(encoding):
    pixels = np.arange(2 * 3 * 3, dtype=np.uint8).reshape(2, 3, 3)
    sent = pixels if encoding == "rgb8" else pixels[:, :, ::-1]
    padding = np.full((2, 2), 255, dtype=np.uint8)
    data = np.hstack([sent.reshape(2, 9), padding]).tobytes()
    message = SimpleNamespace(encoding=encoding, height=2, width=3, step=11, data=data)
    assert np.array_equal(np.asarray(image_message_to_pil(message)), pixels)


def test_image_message_with_another_encoding():
    with pytest.raises(ValueError, match="16UC1"):
        image_message_to_pil(SimpleNamespace(encoding="16UC1"))
