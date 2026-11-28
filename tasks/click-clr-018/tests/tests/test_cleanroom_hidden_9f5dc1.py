import pytest
from click.envvar import parse_envvar_mapping, EnvVarError


class TestParseEnvvarMapping:
    """Tests for parse_envvar_mapping function."""

    def test_accepts_string_and_sequence_input(self):
        """What: Parse newline-separated string and sequence of strings.
        How: Call with a multiline string and a list; compare mappings.
        Why: R1 requires both input forms to produce identical results."""
        string_result, _ = parse_envvar_mapping("FOO=bar\nBAZ=qux")
        list_result, _ = parse_envvar_mapping(["FOO=bar", "BAZ=qux"])
        assert string_result == list_result == {"FOO": "bar", "BAZ": "qux"}

    def test_custom_separator_configurable(self):
        """What: Use a custom separator instead of default '='.
        How: Pass sep=":" and declare KEY:value pairs.
        Why: R1 specifies separator is configurable via sep parameter."""
        mapping, errors = parse_envvar_mapping(["FOO:bar", "BAZ:qux"], sep=":")
        assert mapping == {"FOO": "bar", "BAZ": "qux"}
        assert errors == []

    def test_invalid_names_rejected(self):
        """What: Reject names starting with digit or empty.
        How: Parse declarations with '1INVALID=value' and '=value'.
        Why: R2 enforces POSIX rules: non-empty, no leading digit."""
        mapping, errors = parse_envvar_mapping(["1INVALID=value", "=value"])
        assert mapping == {}
        assert len(errors) == 2
        assert errors[0].code == "INVALID_NAME"
        assert "1INVALID" in errors[0].message
        assert errors[1].code == "INVALID_NAME"
        assert "(empty)" in errors[1].message

    def test_valid_names_accepted(self):
        """What: Accept lowercase, underscore, alphanumeric names.
        How: Parse 'lowercase=value', '_PRIVATE=value', 'VALID123=value'.
        Why: R2 allows A-Z, a-z, 0-9, _ not starting with digit."""
        mapping, errors = parse_envvar_mapping(
            ["lowercase=value", "_PRIVATE=value", "VALID123=value"]
        )
        assert mapping == {
            "lowercase": "value",
            "_PRIVATE": "value",
            "VALID123": "value",
        }
        assert errors == []

    def test_duplicate_keys_reported_by_default(self):
        """What: Detect duplicate keys and report error; first value wins.
        How: Parse ['FOO=bar', 'FOO=baz'] without allow_duplicates.
        Why: R3 requires duplicate detection with first-wins behavior."""
        mapping, errors = parse_envvar_mapping(["FOO=bar", "FOO=baz"])
        assert mapping == {"FOO": "bar"}
        assert len(errors) == 1
        assert errors[0].index == 1
        assert errors[0].code == "DUPLICATE"
        assert errors[0].declaration == "FOO=baz"

    def test_allow_duplicates_last_wins(self):
        """What: Allow duplicates when flag set; last value wins.
        How: Parse ['FOO=bar', 'FOO=baz'] with allow_duplicates=True.
        Why: R3 specifies last value wins when duplicates allowed."""
        mapping, errors = parse_envvar_mapping(
            ["FOO=bar", "FOO=baz"], allow_duplicates=True
        )
        assert mapping == {"FOO": "baz"}
        assert errors == []

    def test_missing_required_reported_index_minus_one(self):
        """What: Report missing required variables with index=-1.
        How: Parse ['FOO=bar'] with required=['FOO', 'BAZ'].
        Why: R4 mandates index=-1 for missing required variables."""
        mapping, errors = parse_envvar_mapping(["FOO=bar"], required=["FOO", "BAZ"])
        assert mapping == {"FOO": "bar"}
        assert len(errors) == 1
        assert errors[0].index == -1
        assert errors[0].code == "MISSING_REQUIRED"
        assert "BAZ" in errors[0].message
        assert errors[0].declaration == ""

    def test_bare_key_means_empty_value(self):
        """What: Bare key (no separator) yields empty string value.
        How: Parse ['FOO'] and ['KEY'] with default separator.
        Why: R6 specifies bare keys map to empty string."""
        mapping, errors = parse_envvar_mapping(["FOO", "KEY"])
        assert mapping == {"FOO": "", "KEY": ""}
        assert errors == []

    def test_trailing_separator_means_empty_value(self):
        """What: Trailing separator (KEY= or KEY:) yields empty value.
        How: Parse ['KEY='] with default sep and ['FOO:'] with sep=':'.
        Why: R6 requires trailing separator to mean empty value."""
        mapping1, _ = parse_envvar_mapping(["KEY="])
        mapping2, _ = parse_envvar_mapping(["FOO:"], sep=":")
        assert mapping1 == {"KEY": ""}
        assert mapping2 == {"FOO": ""}

    def test_error_structure_is_namedtuple_with_fields(self):
        """What: Errors are EnvVarError namedtuples with correct fields.
        How: Trigger an error and inspect the namedtuple structure.
        Why: R5 defines return type as tuple[dict, list[EnvVarError]]."""
        _, errors = parse_envvar_mapping(["1BAD=value"])
        err = errors[0]
        assert isinstance(err, EnvVarError)
        assert err.index == 0
        assert err.code == "INVALID_NAME"
        assert isinstance(err.message, str)
        assert err.declaration == "1BAD=value"
