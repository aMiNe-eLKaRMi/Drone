"""Compatibility and validation for vision_msgs detection hypotheses."""
import math


def get_detection_score(result):
    """Return a finite probability, or None for unsupported/malformed messages."""
    hypothesis = getattr(result, 'hypothesis', result)
    try:
        score = float(getattr(hypothesis, 'score', None))
    except (TypeError, ValueError, OverflowError):
        return None
    return score if math.isfinite(score) and 0.0 <= score <= 1.0 else None


def get_detection_class(result):
    hypothesis = getattr(result, 'hypothesis', result)
    return str(getattr(hypothesis, 'class_id', getattr(hypothesis, 'id', 'unknown')))


def set_detection_hypothesis(result, class_id, score):
    hypothesis = getattr(result, 'hypothesis', result)
    if not hasattr(hypothesis, 'score') or not hasattr(hypothesis, 'class_id'):
        return False
    try:
        score = float(score)
    except (TypeError, ValueError, OverflowError):
        return False
    if not math.isfinite(score) or not 0.0 <= score <= 1.0:
        return False
    hypothesis.class_id = str(class_id)
    hypothesis.score = float(score)
    return True
