"""Severity ensemble helpers and needs_review flag."""

SEVERITY_RANK = {"low": 0, "medium": 1, "high": 2}


def severity_rank(severity: str | None) -> int:
    return SEVERITY_RANK.get((severity or "medium").lower(), 1)


def severities_agree(rule_severity: str | None, ai_severity: str | None) -> bool:
    return severity_rank(rule_severity) == severity_rank(ai_severity)


def compute_needs_review(rule_severity: str | None, ai_severity: str | None) -> bool:
    """True when rule and AI severity disagree by more than one bucket."""
    return abs(severity_rank(rule_severity) - severity_rank(ai_severity)) > 1
