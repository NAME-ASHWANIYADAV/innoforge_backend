import pytest
import click
from click.validation import validate_range, validate_choice, validate_length


class TestValidateRange:
    """Tests for validate_range function."""

    @pytest.mark.parametrize(
        "value,min_value,max_value,min_open,max_open,expected_error",
        [
            # Success cases
            (5, 0, 10, False, False, None),
            (0, 0, 10, False, False, None),
            (10, 0, 10, False, False, None),
            (5, 0, 5, False, True, None),
            (1, 0, 5, True, False, None),
            # Error cases - min only
            (-1, 0, None, False, False, "Value must be >= 0"),
            (0, 0, None, True, False, "Value must be > 0"),
            # Error cases - max only
            (11, None, 10, False, False, "Value must be <= 10"),
            (10, None, 10, False, True, "Value must be < 10"),
            # Error cases - both bounds
            (11, 0, 10, False, False, "Value must be between 0 and 10."),
            (10, 0, 10, True, True, "Value must be between 0 and 10 (exclusive)."),
        ],
    )
    def test_validate_range(self, value, min_value, max_value, min_open, max_open, expected_error):
        """What: validate_range returns value or raises BadParameter with exact message.
        How: Parametrized cases covering all bound combinations and open/closed intervals.
        Why: Ensures precise error messages per spec for CLI validation feedback.
        """
        if expected_error is None:
            assert validate_range(value, min_value, max_value, min_open, max_open) == value
        else:
            with pytest.raises(click.BadParameter) as exc_info:
                validate_range(value, min_value, max_value, min_open, max_open)
            assert str(exc_info.value) == expected_error


class TestValidateChoice:
    """Tests for validate_choice function."""

    @pytest.mark.parametrize(
        "value,choices,case_sensitive,expected_error",
        [
            # Success cases
            ("apple", ["apple", "banana", "cherry"], True, None),
            ("APPLE", ["apple", "banana", "cherry"], False, None),
            (2, [1, 2, 3], True, None),
            # Error cases - string choices (quoted in message)
            ("durian", ["apple", "banana", "cherry"], True, "Invalid choice: durian. Choose from 'apple', 'banana', 'cherry'."),
            ("durian", ["apple", "banana", "cherry"], False, "Invalid choice: durian. Choose from 'apple', 'banana', 'cherry'."),
            # Error cases - non-string choices (not quoted)
            (4, [1, 2, 3], True, "Invalid choice: 4. Choose from 1, 2, 3."),
        ],
    )
    def test_validate_choice(self, value, choices, case_sensitive, expected_error):
        """What: validate_choice returns value or raises BadParameter with exact message.
        How: Parametrized cases covering case sensitivity and choice quoting rules.
        Why: Ensures precise error messages per spec for CLI choice validation.
        """
        if expected_error is None:
            assert validate_choice(value, choices, case_sensitive) == value
        else:
            with pytest.raises(click.BadParameter) as exc_info:
                validate_choice(value, choices, case_sensitive)
            assert str(exc_info.value) == expected_error


class TestValidateLength:
    """Tests for validate_length function."""

    @pytest.mark.parametrize(
        "value,min_len,max_len,expected_error",
        [
            # Success cases
            ("hello", 3, 10, None),
            ([1, 2, 3, 4], 2, 5, None),
            # Error cases - min only
            ([1, 2], 3, None, "Length must be >= 3"),
            ("hi", 3, None, "Length must be >= 3"),
            # Error cases - max only
            ("hello", None, 3, "Length must be <= 3"),
            ([1, 2, 3, 4], None, 3, "Length must be <= 3"),
            # Error cases - both bounds
            ("hello", 2, 4, "Length must be between 2 and 4."),
            ([1, 2, 3, 4, 5], 2, 4, "Length must be between 2 and 4."),
        ],
    )
    def test_validate_length(self, value, min_len, max_len, expected_error):
        """What: validate_length returns value or raises BadParameter with exact message.
        How: Parametrized cases covering strings, sequences, and all bound combinations.
        Why: Ensures precise error messages per spec for CLI length validation.
        """
        if expected_error is None:
            assert validate_length(value, min_len, max_len) == value
        else:
            with pytest.raises(click.BadParameter) as exc_info:
                validate_length(value, min_len, max_len)
            assert str(exc_info.value) == expected_error
