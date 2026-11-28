"""Tests for validate_choice helper."""
import pytest
from click.validation import validate_choice


class TestValidateChoice:
    """Validation helper ensuring a string matches allowed choices."""

    def test_exact_match_returns_value_unchanged(self):
        """R1: Exact case-sensitive match returns the input value unchanged."""
        # What: validate_choice returns the value when it exactly matches a choice.
        # How: Call with a value present in choices using default case_sensitive=True.
        # Why: Default behavior must be case-sensitive pass-through for exact matches.
        assert validate_choice("foo", ["foo", "bar", "baz"]) == "foo"
        assert validate_choice("bar", ["foo", "bar", "baz"]) == "bar"
        assert validate_choice("baz", ["foo", "bar", "baz"]) == "baz"

    def test_invalid_value_raises_valueerror_with_formatted_message(self):
        """R2: Non-matching value raises ValueError with precise message format."""
        # What: ValueError is raised with message listing allowed choices in single quotes.
        # How: Call with a value not in choices and assert the exact error message.
        # Why: Error message format is part of the public contract (byte-for-byte).
        with pytest.raises(ValueError) as exc:
            validate_choice("qux", ["foo", "bar", "baz"])
        assert str(exc.value) == "Invalid value 'qux'. Allowed choices: 'foo', 'bar', 'baz'."

    def test_case_insensitive_match_returns_canonical_choice(self):
        """R3: case_sensitive=False matches case-insensitively but returns canonical choice."""
        # What: Case-insensitive match returns the choice from the list with its original casing.
        # How: Call with uppercase input against lowercase choices, case_sensitive=False.
        # Why: Canonical casing from the allowed list must be preserved on match.
        assert validate_choice("FOO", ["foo", "bar", "baz"], case_sensitive=False) == "foo"
        assert validate_choice("BaR", ["foo", "bar", "baz"], case_sensitive=False) == "bar"

    def test_case_insensitive_match_preserves_mixed_case_choices(self):
        """R3: Canonical choice preserves original casing when choices have mixed case."""
        # What: When choices contain mixed case, the matched choice's exact casing is returned.
        # How: Call with lowercase input against mixed-case choices, case_sensitive=False.
        # Why: The function must return the choice as provided, not normalized to lower/upper.
        assert validate_choice("foo", ["Foo", "Bar", "Baz"], case_sensitive=False) == "Foo"
        assert validate_choice("BAR", ["Foo", "Bar", "Baz"], case_sensitive=False) == "Bar"

    def test_case_sensitive_rejects_different_case(self):
        """R1/R3: Default case_sensitive=True rejects same letters with different case."""
        # What: Case-sensitive mode treats different-cased strings as distinct values.
        # How: Call with uppercase input against lowercase choices, default case_sensitive.
        # Why: Default behavior must be strictly case-sensitive per R1.
        with pytest.raises(ValueError) as exc:
            validate_choice("FOO", ["foo", "bar", "baz"])
        assert str(exc.value) == "Invalid value 'FOO'. Allowed choices: 'foo', 'bar', 'baz'."

    def test_error_message_formats_choices_as_comma_separated_single_quoted(self):
        """R2: Error message formats choices exactly as comma-separated single-quoted strings."""
        # What: The allowed choices list in the error uses ', ' join with single quotes.
        # How: Trigger error with various choice list lengths and verify formatting.
        # Why: Message format is pinned; spacing and quoting must match exactly.
        with pytest.raises(ValueError) as exc:
            validate_choice("x", ["a"])
        assert str(exc.value) == "Invalid value 'x'. Allowed choices: 'a'."

        with pytest.raises(ValueError) as exc:
            validate_choice("x", ["a", "b"])
        assert str(exc.value) == "Invalid value 'x'. Allowed choices: 'a', 'b'."

        with pytest.raises(ValueError) as exc:
            validate_choice("x", ["a", "b", "c", "d"])
        assert str(exc.value) == "Invalid value 'x'. Allowed choices: 'a', 'b', 'c', 'd'."
