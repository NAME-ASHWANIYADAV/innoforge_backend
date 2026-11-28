import pytest
from click.prefix_resolver import (
    resolve_command_prefix,
    AmbiguousPrefixError,
    NoMatchPrefixError,
)


class TestResolveCommandPrefix:
    """Tests for resolve_command_prefix pure function."""

    def test_unique_prefix_match_returns_full_command(self):
        """R1: Unique prefix match returns the full command name."""
        # How: Call with a prefix matching exactly one command.
        # Why: Verifies the core success path for unambiguous prefixes.
        result = resolve_command_prefix("ins", ["install", "update", "remove"])
        assert result == "install"

    def test_no_match_raises_no_match_prefix_error(self):
        """R2: No matching command raises NoMatchPrefixError with pinned message."""
        # How: Call with a prefix that matches nothing.
        # Why: Ensures the exact exception type and message format are enforced.
        with pytest.raises(NoMatchPrefixError) as exc:
            resolve_command_prefix("foo", ["install", "update"])
        assert str(exc.value) == "No command matches prefix 'foo'"

    def test_multiple_matches_raises_ambiguous_prefix_error(self):
        """R3: Multiple matches raise AmbiguousPrefixError with sorted matches."""
        # How: Call with a prefix matching two commands.
        # Why: Checks exception type, message wording, and lexicographic sorting.
        with pytest.raises(AmbiguousPrefixError) as exc:
            resolve_command_prefix("ins", ["install", "inspect", "update"])
        assert str(exc.value) == "Ambiguous prefix 'ins': matches ['install', 'inspect']"

    def test_matching_is_case_sensitive(self):
        """R4: Prefix matching respects case; 'Ins' != 'ins'."""
        # How: Provide commands differing only by case and use a lower-case prefix.
        # Why: Spec mandates case-sensitive matching; this guards against accidental lowercasing.
        result = resolve_command_prefix("ins", ["Install", "update"])
        assert result == "Install"

    def test_empty_prefix_single_command_returns_that_command(self):
        """R4: Empty prefix matches all; with one command it returns it."""
        # How: Call with empty string and a single-element command list.
        # Why: Empty string is explicitly a valid prefix per spec.
        result = resolve_command_prefix("", ["only"])
        assert result == "only"

    def test_empty_prefix_multiple_commands_raises_ambiguous(self):
        """R4: Empty prefix with multiple commands raises AmbiguousPrefixError."""
        # How: Call with empty string and multiple commands.
        # Why: Empty prefix matches all, so >1 command is ambiguous.
        with pytest.raises(AmbiguousPrefixError) as exc:
            resolve_command_prefix("", ["a", "b"])
        assert str(exc.value) == "Ambiguous prefix '': matches ['a', 'b']"

    def test_function_is_pure_and_deterministic(self):
        """R5: Identical inputs always yield identical outputs (including exceptions)."""
        # How: Call the function twice with the same arguments and compare results.
        # Why: Purity is a stated requirement; this detects hidden state or randomness.
        args = ("in", ["install", "inspect", "init"])
        first = resolve_command_prefix(*args)
        second = resolve_command_prefix(*args)
        assert first is second  # same string object (interned) or equal
        assert first == second

        # Also verify exception messages are identical across calls
        with pytest.raises(AmbiguousPrefixError) as exc1:
            resolve_command_prefix(*args)
        with pytest.raises(AmbiguousPrefixError) as exc2:
            resolve_command_prefix(*args)
        assert str(exc1.value) == str(exc2.value)
