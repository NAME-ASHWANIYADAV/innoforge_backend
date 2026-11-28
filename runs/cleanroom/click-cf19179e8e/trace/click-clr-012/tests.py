"""Tests for parse_duration in src.click.duration."""
import pytest

from src.click.duration import parse_duration


class TestParseDuration:
    """Tests for the duration string parser."""

    # R1: units in any order
    def test_parse_units_any_order(self):
        """What: Parsing works regardless of unit order.
        How: Provide duration string with units in non-standard order.
        Why: Spec requires units can appear in any order."""
        assert parse_duration("30m1h") == 5400.0
        assert parse_duration("4s3m2h1d") == 93784.0

    # R1: optional whitespace
    def test_parse_with_whitespace(self):
        """What: Whitespace is ignored anywhere in the string.
        How: Provide strings with leading, trailing, and internal whitespace.
        Why: Spec explicitly allows optional whitespace."""
        assert parse_duration(" 1h30m ") == 5400.0
        assert parse_duration("1h 30m") == 5400.0
        assert parse_duration("\t1h\n30m\r") == 5400.0

    # R2: return exact fractional seconds (includes decimals)
    def test_parse_decimal_numbers(self):
        """What: Decimal numbers produce exact fractional seconds.
        How: Parse strings with decimal points in various positions.
        Why: Spec requires exact float seconds, e.g. '1.5m' → 90.0."""
        assert parse_duration("1.5h") == 5400.0
        assert parse_duration("0.5s") == 0.5
        assert parse_duration("90m") == 5400.0
        assert parse_duration("1d2h3m4s") == 93784.0

    # R3: empty string error
    def test_parse_empty_string_raises(self):
        """What: Empty string raises ValueError with quoted input.
        How: Call parse_duration with empty string and check exception.
        Why: Spec pins exact error message for empty input."""
        with pytest.raises(ValueError) as exc:
            parse_duration("")
        assert str(exc.value) == "Invalid duration '': empty string"

    # R3: unknown unit error
    def test_parse_unknown_unit_raises(self):
        """What: Unknown unit raises ValueError quoting bad input and unit.
        How: Parse string with invalid unit suffix and verify message.
        Why: Spec pins exact message format listing valid units."""
        with pytest.raises(ValueError) as exc:
            parse_duration("1x")
        assert str(exc.value) == "Invalid duration '1x': unknown unit 'x' (expected d, h, m, or s)"

    # R3: missing unit (bare number)
    def test_parse_missing_unit_raises(self):
        """What: Number without unit raises ValueError identifying problem.
        How: Parse bare number and check error mentions missing unit.
        Why: Spec pins message for missing unit case."""
        with pytest.raises(ValueError) as exc:
            parse_duration("5")
        assert str(exc.value) == "Invalid duration '5': missing unit (expected d, h, m, or s)"

    # R3: missing unit after number (trailing digits)
    def test_parse_missing_unit_after_number_raises(self):
        """What: Trailing digits without unit raises specific error.
        How: Parse string ending with digits and verify message quotes the number.
        Why: Spec pins distinct message for 'missing unit after N' case."""
        with pytest.raises(ValueError) as exc:
            parse_duration("1h30")
        assert str(exc.value) == "Invalid duration '1h30': missing unit after '30' (expected d, h, m, or s)"

    # R3: malformed number error
    def test_parse_malformed_number_raises(self):
        """What: Malformed decimal raises ValueError quoting the bad number.
        How: Parse string with multiple decimal points and check message.
        Why: Spec pins exact message for malformed number case."""
        with pytest.raises(ValueError) as exc:
            parse_duration("1.2.3h")
        assert str(exc.value) == "Invalid duration '1.2.3h': malformed number '1.2.3'"

    # Example: case sensitivity (units are lowercase only)
    def test_parse_case_sensitive_units(self):
        """What: Uppercase units are rejected as unknown.
        How: Parse string with uppercase unit and verify error.
        Why: Example shows '1H30M' fails with unknown unit 'H'."""
        with pytest.raises(ValueError) as exc:
            parse_duration("1H30M")
        assert "unknown unit 'H'" in str(exc.value)

    # Example: duplicate units - last occurrence wins
    def test_parse_duplicate_units_last_wins(self):
        """What: Repeated unit uses last value (per example behavior).
        How: Parse string with same unit twice and check result.
        Why: Example '1h30m1h' → 3600.0 shows last '1h' overrides."""
        assert parse_duration("1h30m1h") == 3600.0
