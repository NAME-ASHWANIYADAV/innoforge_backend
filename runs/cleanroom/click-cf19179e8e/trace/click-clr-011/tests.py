import pytest
from click.slugify import slugify_command


class TestSlugifyCommand:
    """Tests for the slugify_command pure sanitizer."""

    def test_r1_accepts_string_or_sequence_returns_safe_chars(self):
        """
        What: R1 - Function accepts both string and sequence inputs, returns only ASCII letters, digits, hyphens, underscores.
        How: Call with string and list forms of the same command; verify output charset and example pins.
        Why: Validates the primary input contract and allowed output character set per spec.
        """
        # String input example
        assert slugify_command("git commit -m 'hello world'") == "git-commit-m-hello-world"
        # Sequence input example
        assert slugify_command(["/usr/bin/python", "script.py", "--flag", "value with spaces"]) == "usr-bin-python-script-py-flag-value-with-spaces"
        # Output charset: only a-z, 0-9, hyphen, underscore (examples show underscore normalized to hyphen)
        out = slugify_command("already-safe_slug123")
        assert out == "already-safe-slug123"
        assert all(c.islower() or c.isdigit() or c in "-_" for c in out)

    def test_r2_replaces_non_safe_chars_collapses_hyphens(self):
        """
        What: R2 - All non-safe chars (whitespace, punctuation, unicode, path separators) become single hyphen; consecutive hyphens collapse.
        How: Feed strings with varied unsafe characters; assert exact example outputs.
        Why: Ensures deterministic replacement and collapsing behavior per spec.
        """
        # Whitespace and punctuation
        assert slugify_command("UPPER lower 123 !@#$%^&*()") == "upper-lower-123"
        # Path separators and mixed punctuation
        assert slugify_command("multiple---hyphens===here") == "multiple-hyphens-here"
        # Unicode normalization and emoji removal
        assert slugify_command("Café_München -- émoji 🚀 test") == "cafe-munchen-emoji-test"

    def test_r3_strips_leading_trailing_hyphens(self):
        """
        What: R3 - Leading and trailing hyphens are stripped from the result.
        How: Provide inputs that would generate leading/trailing hyphens; assert stripped output.
        Why: Guarantees clean slug boundaries without manual trimming.
        """
        assert slugify_command("  leading/trailing  ") == "leading-trailing"
        assert slugify_command("") == ""
        assert slugify_command(["", "   ", ""]) == ""

    def test_r3_truncates_at_hyphen_boundary_max_length(self):
        """
        What: R3 - Output length respects max_length (default 200) by truncating at a hyphen boundary.
        How: Use a long repeating string with custom max_length; verify exact truncated length and boundary.
        Why: Prevents mid-word cuts and enforces the hard length limit.
        """
        long_input = "a" * 250
        result = slugify_command(long_input, max_length=50)
        assert result == "a" * 50
        assert len(result) == 50
        # Default max_length=200
        result_default = slugify_command("a" * 250)
        assert len(result_default) == 200

    def test_r4_semantic_equivalence_string_vs_argv(self):
        """
        What: R4 - Semantically equivalent string and argv list produce identical slugs.
        How: Compare slugify_command(string) vs slugify_command(argv_list) for the same command.
        Why: Ensures consistent identifiers regardless of how the command is represented.
        """
        cmd_str = "git commit -m 'hello world'"
        cmd_argv = ["git", "commit", "-m", "hello world"]
        assert slugify_command(cmd_str) == slugify_command(cmd_argv)
        # Additional equivalence from examples
        assert slugify_command("/usr/bin/python script.py --flag 'value with spaces'") == slugify_command(["/usr/bin/python", "script.py", "--flag", "value with spaces"])
