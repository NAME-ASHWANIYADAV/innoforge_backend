import pytest
from click.masking import redact_mapping


class TestRedactMapping:
    """Tests for deterministic redaction of sensitive keys in structured mappings."""

    def test_recursive_traversal_redacts_nested_sensitive_keys(self):
        """R1: Recursively traverse mappings and sequences, redacting matching keys.

        What: Nested mappings and sequences are traversed; sensitive keys at any depth are redacted.
        How: Pass a deeply nested structure with sensitive keys at multiple levels.
        Why: Ensures the function doesn't stop at the first level of nesting.
        """
        data = {
            "password": "top",
            "config": {
                "api_key": "middle",
                "servers": [
                    {"token": "deep1"},
                    {"secret": "deep2"},
                ],
            },
        }
        result = redact_mapping(data)

        assert result["password"] == "***"
        assert result["config"]["api_key"] == "***"
        assert result["config"]["servers"][0]["token"] == "***"
        assert result["config"]["servers"][1]["secret"] == "***"

    def test_default_sensitive_keys_redacted_without_configuration(self):
        """R2: Sensible default sensitive key patterns are applied when not overridden.

        What: Default patterns (password, token, secret, api_key, etc.) redact matching keys.
        How: Use keys from the default list without passing sensitive_keys.
        Why: Verifies the built-in defaults work out of the box.
        """
        data = {
            "password": "p",
            "token": "t",
            "secret": "s",
            "api_key": "ak",
            "apikey": "ak2",
            "auth": "a",
            "credential": "c",
            "key": "k",
            "private": "pr",
            "public": "keep",
        }
        result = redact_mapping(data)

        for key in ("password", "token", "secret", "api_key", "apikey", "auth", "credential", "key", "private"):
            assert result[key] == "***"
        assert result["public"] == "keep"

    def test_custom_sensitive_keys_override_defaults(self):
        """R2: Configurable sensitive_keys parameter replaces default patterns.

        What: Passing sensitive_keys uses only the provided patterns.
        How: Provide a custom tuple and verify defaults are no longer matched.
        Why: Ensures the parameter fully controls the pattern set.
        """
        data = {"password": "p", "custom_secret": "cs"}
        result = redact_mapping(data, sensitive_keys=("custom_secret",))

        assert result["password"] == "p"
        assert result["custom_secret"] == "***"

    def test_case_insensitive_matching_by_default(self):
        """R3: Key matching is case-insensitive by default.

        What: Keys matching patterns in any case are redacted when case_sensitive=False.
        How: Use varying case for default sensitive keys without enabling case_sensitive.
        Why: Confirms the default behavior ignores case.
        """
        data = {"Password": "p", "TOKEN": "t", "Secret": "s", "Api_Key": "ak"}
        result = redact_mapping(data)

        assert result["Password"] == "***"
        assert result["TOKEN"] == "***"
        assert result["Secret"] == "***"
        assert result["Api_Key"] == "***"

    def test_case_sensitive_matching_when_enabled(self):
        """R3: case_sensitive=True makes key matching case-sensitive.

        What: Only exact-case matches are redacted when case_sensitive=True.
        How: Enable case_sensitive and use keys that differ only in case.
        Why: Verifies the option toggles strict case matching.
        """
        data = {"password": "p", "Password": "P", "TOKEN": "t"}
        result = redact_mapping(data, case_sensitive=True)

        assert result["password"] == "***"
        assert result["Password"] == "P"
        assert result["TOKEN"] == "t"

    def test_original_structure_preserved_and_input_immutable(self):
        """R4: Return a new data structure; preserve non-sensitive values exactly.

        What: Input is not mutated; output is a new dict with same structure and non-sensitive values.
        How: Pass a dict, capture result, verify input unchanged and non-sensitive values identical.
        Why: Guarantees safe logging without side effects on original data.
        """
        original = {"password": "secret", "username": "admin", "count": 42}
        original_id = id(original)
        result = redact_mapping(original)

        assert id(result) != original_id
        assert original["password"] == "secret"
        assert result["password"] == "***"
        assert result["username"] == "admin"
        assert result["count"] == 42

    def test_sequence_types_preserved_in_nested_structures(self):
        """R5: Lists and tuples are preserved as their original types when nested.

        What: Sequence containers (list, tuple) keep their type after redaction.
        How: Nest mappings inside both list and tuple; check output types.
        Why: Ensures structural fidelity for downstream consumers expecting specific types.
        """
        data = {
            "list_items": [{"password": "a"}, {"token": "b"}],
            "tuple_items": ({"secret": "x"}, {"api_key": "y"}),
        }
        result = redact_mapping(data)

        assert isinstance(result["list_items"], list)
        assert isinstance(result["tuple_items"], tuple)
        assert result["list_items"][0]["password"] == "***"
        assert result["list_items"][1]["token"] == "***"
        assert result["tuple_items"][0]["secret"] == "***"
        assert result["tuple_items"][1]["api_key"] == "***"

    def test_custom_mask_string_used_for_redaction(self):
        """R2: The mask parameter controls the replacement string.

        What: Custom mask value replaces sensitive values instead of default '***'.
        How: Pass mask='[REDACTED]' and verify it appears in output.
        Why: Allows callers to customize log output format.
        """
        data = {"password": "secret"}
        result = redact_mapping(data, mask="[REDACTED]")

        assert result["password"] == "[REDACTED]"
