"""Shared test settings.

Hypothesis (the random-input library) is told to use the same examples on every run,
so a test never fails "by luck" in CI. A real bug it finds is still reported.
"""
from hypothesis import HealthCheck, settings

settings.register_profile(
    "project", max_examples=75, deadline=None, derandomize=True,
    suppress_health_check=[HealthCheck.too_slow],
)
settings.load_profile("project")
