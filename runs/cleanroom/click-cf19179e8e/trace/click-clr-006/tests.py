"""Tests for envvar_mapping parser - validates declaration syntax and variable references."""
import pytest
from click.envvar_mapping import parse_declaration, parse_declarations


class TestParseDeclaration:
    """Tests for parse_declaration function."""

    def test_valid_declaration_no_references(self):
        """What: Parse KEY=VALUE with no variable references.
        How: Call parse_declaration with simple assignment.
        Why: R1 - basic parsing must extract key, raw_value, empty references, no errors."""
        result = parse_declaration("FOO=bar")
        assert result == {
            "key": "FOO",
            "raw_value": "bar",
            "references": [],
            "errors": [],
        }

    def test_valid_declaration_single_reference(self):
        """What: Parse KEY=${VAR} with one variable reference.
        How: Call parse_declaration with single reference in value.
        Why: R1 - must capture reference name in references list."""
        result = parse_declaration("FOO=${BAR}")
        assert result == {
            "key": "FOO",
            "raw_value": "${BAR}",
            "references": ["BAR"],
            "errors": [],
        }

    def test_valid_declaration_multiple_references(self):
        """What: Parse value containing multiple ${VAR} references.
        How: Call parse_declaration with multiple references in value.
        Why: R1 - must capture all reference names in order."""
        result = parse_declaration("FOO=${BAR} and ${BAZ}")
        assert result == {
            "key": "FOO",
            "raw_value": "${BAR} and ${BAZ}",
            "references": ["BAR", "BAZ"],
            "errors": [],
        }

    def test_empty_key_error(self):
        """What: Reject declaration with empty key (=value).
        How: Call parse_declaration with empty key.
        Why: R2/R3 - must report empty key error at line 1, column 1."""
        result = parse_declaration("=value")
        assert result == {
            "key": "",
            "raw_value": "value",
            "references": [],
            "errors": [{"line": 1, "column": 1, "message": "empty key"}],
        }

    def test_invalid_key_start_character(self):
        """What: Reject key starting with digit (1INVALID=value).
        How: Call parse_declaration with key starting with digit.
        Why: R2/R3 - must report key must start with letter/underscore at column 1."""
        result = parse_declaration("1INVALID=value")
        assert result == {
            "key": "1INVALID",
            "raw_value": "value",
            "references": [],
            "errors": [
                {"line": 1, "column": 1, "message": "key must start with letter or underscore"}
            ],
        }

    def test_empty_variable_reference(self):
        """What: Reject empty reference ${} in value.
        How: Call parse_declaration with empty brace reference.
        Why: R2/R3 - must report empty variable reference at brace position."""
        result = parse_declaration("KEY=value${}")
        assert result == {
            "key": "KEY",
            "raw_value": "value${}",
            "references": [],
            "errors": [{"line": 1, "column": 7, "message": "empty variable reference"}],
        }

    def test_invalid_reference_start_character(self):
        """What: Reject reference starting with digit (${123}).
        How: Call parse_declaration with invalid reference name.
        Why: R2/R3 - must report variable reference must start with letter/underscore."""
        result = parse_declaration("KEY=value${123}")
        assert result == {
            "key": "KEY",
            "raw_value": "value${123}",
            "references": [],
            "errors": [
                {
                    "line": 1,
                    "column": 7,
                    "message": "variable reference must start with letter or underscore",
                }
            ],
        }

    def test_unclosed_variable_reference(self):
        """What: Reject unclosed reference (${UNCLOSED).
        How: Call parse_declaration with missing closing brace.
        Why: R2/R3 - must report unclosed variable reference at opening brace."""
        result = parse_declaration("KEY=value${UNCLOSED")
        assert result == {
            "key": "KEY",
            "raw_value": "value${UNCLOSED}",
            "references": [],
            "errors": [{"line": 1, "column": 7, "message": "unclosed variable reference"}],
        }


class TestParseDeclarations:
    """Tests for parse_declarations function."""

    def test_multiple_declarations_with_errors(self):
        """What: Parse multi-line string with valid and invalid declarations.
        How: Call parse_declarations with 4 lines including errors.
        Why: R4 - must return list with per-line results and correct line numbers in errors."""
        text = "FOO=bar\nBAR=${FOO}\n=invalid\nKEY=${}"
        result = parse_declarations(text)
        assert result == [
            {"key": "FOO", "raw_value": "bar", "references": [], "errors": []},
            {"key": "BAR", "raw_value": "${FOO}", "references": ["FOO"], "errors": []},
            {
                "key": "",
                "raw_value": "invalid",
                "references": [],
                "errors": [{"line": 3, "column": 1, "message": "empty key"}],
            },
            {
                "key": "KEY",
                "raw_value": "${}",
                "references": [],
                "errors": [{"line": 4, "column": 5, "message": "empty variable reference"}],
            },
        ]
