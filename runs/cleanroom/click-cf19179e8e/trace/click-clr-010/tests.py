"""Tests for serialize_params in src/click/_serialization.py."""

import pytest

from src.click._serialization import serialize_params


class TestSerializeParams:
    """Tests for the serialize_params function."""

    def test_keys_sorted_alphabetically(self):
        """What: Output JSON has keys sorted alphabetically.
        How: Pass mapping with unsorted keys, check output order.
        Why: R1 requires sorted keys for deterministic caching keys."""
        result = serialize_params({"b": 2, "a": 1, "c": 3})
        assert result == '{"a":1,"b":2,"c":3}'

    def test_deterministic_output_across_runs(self):
        """What: Identical input produces byte-identical output.
        How: Call function twice with same input, compare results.
        Why: R2 requires deterministic serialization for caching."""
        params = {"z": "hello", "a": [1, 2], "m": {"nested": True}}
        first = serialize_params(params)
        second = serialize_params(params)
        assert first == second
        assert first == '{"a":[1,2],"m":{"nested":true},"z":"hello"}'

    def test_supports_standard_json_types(self):
        """What: All standard JSON types serialize correctly.
        How: Pass mapping with str, int, float, bool, None, list, nested dict.
        Why: R3 requires support for all standard JSON-serializable types."""
        params = {
            "string": "value",
            "integer": 42,
            "float": 3.14,
            "boolean": True,
            "null": None,
            "list": [1, "two", False],
            "nested": {"key": "value", "num": 0},
        }
        result = serialize_params(params)
        # Keys sorted: boolean, float, integer, list, nested, null, string
        expected = (
            '{"boolean":true,"float":3.14,"integer":42,"list":[1,"two",false],'
            '"nested":{"key":"value","num":0},"null":null,"string":"value"}'
        )
        assert result == expected

    def test_raises_typeerror_for_non_serializable_value(self):
        """What: TypeError raised with clear message for non-serializable values.
        How: Pass mapping containing a set, catch TypeError, check message.
        Why: R4 requires clear error identifying the problematic key and value."""
        with pytest.raises(TypeError) as exc_info:
            serialize_params({"x": {1, 2, 3}})
        assert "Value for key 'x' is not JSON serializable" in str(exc_info.value)
        assert "{1, 2, 3}" in str(exc_info.value)

    def test_empty_mapping_returns_empty_object(self):
        """What: Empty mapping serializes to empty JSON object.
        How: Pass empty dict, verify output.
        Why: Edge case from examples, ensures baseline behavior."""
        assert serialize_params({}) == "{}"
