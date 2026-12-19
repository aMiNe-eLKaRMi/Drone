"""Deliberately poor code for the Quality Gate experiment of the TP."""


def severity(score: float) -> str:
    """Both branches are identical (a bug for SonarQube) and nothing is tested."""
    if score > 0.5:
        return "high"
    else:
        return "high"
