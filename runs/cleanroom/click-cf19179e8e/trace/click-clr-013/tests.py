import pytest
from src.click._params import parse_key_value_pairs


class TestParseKeyValuePairs:
    """Tests for parse_key_value_pairs function."""

    def test_parses_default_comma_equals_pairs_into_dict(self):
        """What: Parse comma-separated key=value pairs with defaults.
        How: Call with a simple string using default separators.
        Why: R1 - default behavior must produce correct dict[str, str]."""
        result = parse_key_value_pairs("a=1,b=2,c=3")
        assert result == {"a": "1", "b": "2", "c": "3"}

    def test_supports_custom_pair_separator(self):
        """What: Accept custom pair separator via keyword-only argument.
        How: Pass pair_sep=";" and verify semicolon-delimited pairs parse.
        Why: R2 - pair_sep must be configurable and keyword-only."""
        result = parse_key_value_pairs("x=foo;y=bar", pair_sep=";")
        assert result == {"x": "foo", "y": "bar"}

    def test_supports_custom_key_value_separator(self):
        """What: Accept custom key-value separator via keyword-only argument.
        How: Pass kv_sep=":" and verify colon-delimited key/value parses.
        Why: R2 - kv_sep must be configurable and keyword-only."""
        result = parse_key_value_pairs("key:value", kv_sep=":")
        assert result == {"key": "value"}

    def test_raises_value_error_for_malformed_pair(self):
        """What: Raise ValueError with descriptive message for missing kv_sep.
        How: Pass a pair without the key-value separator and check exception.
        Why: R3 - malformed input must fail fast with clear message."""
        with pytest.raises(ValueError, match=r"Malformed pair 'b': expected key=value format"):
            parse_key_value_pairs("a=1,b")

    def test_returns_empty_dict_for_empty_input(self):
        """What: Return empty dictionary for empty input string.
        How: Call with "" and verify empty dict is returned.
        Why: R4 - empty input is a valid edge case that must not error."""
        result = parse_key_value_pairs("")
        assert result == {}

    def test_preserves_whitespace_in_keys_and_values(self):
        """What: Preserve all whitespace unless caller explicitly strips.
        How: Parse string with spaces around separators and in keys/values.
        Why: R5 - function must not strip whitespace automatically."""
        result = parse_key_value_pairs("  k = v  , x = y ", pair_sep=",", kv_sep="=")
        assert result == {"  k ": " v  ", " x ": " y "}

    def test_handles_trailing_pair_separator_gracefully(self):
        """What: Ignore empty pair from trailing separator.
        How: Parse string ending with pair_sep and verify no empty key.
        Why: Example shows trailing comma should not produce error or empty entry."""
        result = parse_key_value_pairs("a=1,b=2,", pair_sep=",")
        assert result == {"a": "1", "b": "2"}
