# FIXTURE visible smoke tests (subset; the graded majority is hidden grader-side).
import pytest

from acme.limiter import TokenBucketLimiter


def test_acquire_deducts():
    limiter = TokenBucketLimiter(rate=1.0, capacity=4, clock=lambda: 0.0)
    assert limiter.acquire(3) is True
    assert limiter.acquire(2) is False


def test_over_capacity_raises():
    limiter = TokenBucketLimiter(rate=1.0, capacity=4)
    with pytest.raises(ValueError):
        limiter.acquire(5)
