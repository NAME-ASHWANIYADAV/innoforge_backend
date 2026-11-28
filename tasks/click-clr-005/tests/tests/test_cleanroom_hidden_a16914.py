"""Tests for deterministic redaction helper."""
import pytest
from click.redact import redact


class TestRedactBasicFunctionality:
    """R1: Function accepts text and patterns, returns new string with occurrences replaced by mask."""

    def test_single_pattern_replaces_all_occurrences(self):
        """What: Single pattern redacts all occurrences.
        How: Call redact with text containing multiple instances of pattern.
        Why: Spec requires each occurrence replaced by mask token."""
        result = redact("password=secret password=secret", ["secret"])
        assert result == "password=*** password=***"

    def test_multiple_patterns_each_replaced(self):
        """What: Multiple distinct patterns each get redacted.
        How: Call redact with text containing two different patterns.
        Why: Spec shows each pattern replaced independently."""
        result = redact("api_key=abc123&token=xyz789", ["abc123", "xyz789"])
        assert result == "api_key=***&token=***"

    def test_no_match_returns_original_text(self):
        """What: Text without matches returns unchanged.
        How: Call redact with pattern not present in text.
        Why: Spec example shows 'no match here' returns same string."""
        result = redact("no match here", ["missing"])
        assert result == "no match here"

    def test_empty_text_returns_empty_string(self):
        """What: Empty input text returns empty string.
        How: Call redact with empty string and any pattern.
        Why: Spec example shows redact('', ['anything']) returns ''."""
        result = redact("", ["anything"])
        assert result == ""


class TestRedactOrderAndCaseSensitivity:
    """R2: Redaction is case-sensitive, non-overlapping, processes patterns in order; earlier patterns take precedence."""

    def test_earlier_pattern_takes_precedence_over_later(self):
        """What: Earlier pattern in sequence takes precedence when overlapping.
        How: Call redact with overlapping patterns where first matches substring of second.
        Why: Spec example 'overlap test' with ['test', 'overlap'] returns 'overlap ***'."""
        result = redact("overlap test", ["test", "overlap"])
        assert result == "overlap ***"

    def test_case_sensitive_matching(self):
        """What: Matching is case-sensitive.
        How: Call redact with pattern differing only in case from text.
        Why: Spec example shows 'case sensitive' with ['CASE'] returns unchanged."""
        result = redact("case sensitive", ["CASE"])
        assert result == "case sensitive"


class TestRedactConfigurableMask:
    """R3: Mask token configurable via keyword argument, defaults to '***'; function is pure."""

    def test_default_mask_is_three_asterisks(self):
        """What: Default mask token is '***'.
        How: Call redact without mask argument and verify replacement uses '***'.
        Why: Spec defines default mask as '***', shown in examples."""
        result = redact("secret value", ["secret"])
        assert result == "*** value"

    def test_custom_mask_token_used(self):
        """What: Custom mask token replaces patterns when provided.
        How: Call redact with mask='[REDACTED]' and verify replacement uses it.
        Why: Spec example shows mask='[REDACTED]' produces that token."""
        result = redact("password=secret", ["secret"], mask="[REDACTED]")
        assert result == "password=[REDACTED]"

    def test_function_is_pure_no_side_effects(self):
        """What: Function is pure - same inputs always produce same output, no mutation.
        How: Call redact twice with same args, verify identical results and input unchanged.
        Why: Spec states function is pure and has no side effects."""
        text = "api_key=abc123"
        patterns = ["abc123"]
        result1 = redact(text, patterns)
        result2 = redact(text, patterns)
        assert result1 == result2
        assert text == "api_key=abc123"  # input unchanged
