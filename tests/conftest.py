"""Shared test configuration: Hypothesis profiles.

Select a profile with ``HYPOTHESIS_PROFILE=ci`` (the default is ``dev``).
"""

import os

from hypothesis import HealthCheck, settings

settings.register_profile("dev", max_examples=100)
settings.register_profile(
    "ci", max_examples=1000, deadline=None, suppress_health_check=[HealthCheck.too_slow]
)
settings.load_profile(os.environ.get("HYPOTHESIS_PROFILE", "dev"))
