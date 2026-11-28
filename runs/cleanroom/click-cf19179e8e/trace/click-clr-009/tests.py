"""Tests for click.argdiff.diff_argv."""

import pytest
from click.argdiff import diff_argv


class TestDiffArgv:
    """Tests for the diff_argv helper."""

    def test_identical_sequences_return_empty_diff_with_header(self) -> None:
        """R1/R4: Identical inputs yield a unified diff header with no changes.

        How: Call diff_argv with two equal lists and assert the exact header format.
        Why: Verifies the function returns a proper unified diff structure even when
        there are no differences, including the fixed timestamp.
        """
        result = diff_argv(["cmd", "--flag", "arg"], ["cmd", "--flag", "arg"])
        expected = (
            "--- old\t1970-01-01 00:00:00\n"
            "+++ new\t1970-01-01 00:00:00\n"
            "@@ -1,3 +1,3 @@\n"
            " cmd\n"
            " --flag\n"
            " arg\n"
        )
        assert result == expected

    def test_different_sequences_show_changes_with_context(self) -> None:
        """R1/R2/R4: Changes are shown with context lines and correct hunk header.

        How: Diff two lists with substitutions and verify the unified diff output.
        Why: Confirms arguments are treated as atomic lines and the diff format
        matches the specification exactly.
        """
        result = diff_argv(
            ["cmd", "--verbose", "old.txt"], ["cmd", "--quiet", "new.txt"]
        )
        expected = (
            "--- old\t1970-01-01 00:00:00\n"
            "+++ new\t1970-01-01 00:00:00\n"
            "@@ -1,3 +1,3 @@\n"
            " cmd\n"
            "--- verbose\n"
            "+++ quiet\n"
            "-old.txt\n"
            "+new.txt\n"
        )
        assert result == expected

    def test_context_parameter_controls_context_lines(self) -> None:
        """R1: The context keyword argument controls lines of context shown.

        How: Diff with context=1 and verify only one context line appears.
        Why: Ensures the context parameter is respected and not hardcoded.
        """
        result = diff_argv(
            ["a", "b", "c", "d", "e"], ["a", "b", "x", "d", "e"], context=1
        )
        expected = (
            "--- old\t1970-01-01 00:00:00\n"
            "+++ new\t1970-01-01 00:00:00\n"
            "@@ -2,3 +2,3 @@\n"
            " b\n"
            "-c\n"
            "+x\n"
            " d\n"
        )
        assert result == expected

    def test_arguments_treated_as_atomic_lines_no_splitting(self) -> None:
        """R2: Each argument is a single diff line; embedded spaces are not split.

        How: Diff arguments containing spaces and verify they appear as single lines.
        Why: Guarantees the function does not split arguments on whitespace.
        """
        result = diff_argv(["cmd", "arg with spaces"], ["cmd", "other arg"])
        assert "arg with spaces" in result
        assert "other arg" in result
        # Each argument appears on its own line (prefixed by space/-/+)
        lines = result.splitlines()
        arg_lines = [ln for ln in lines if ln.startswith((" ", "-", "+")) and "arg" in ln]
        assert len(arg_lines) == 2

    def test_output_is_deterministic_across_runs(self) -> None:
        """R3: Identical inputs produce byte-identical output on every call.

        How: Call diff_argv twice with the same inputs and compare results.
        Why: Ensures no timestamps, randomness, or dynamic markers leak into output.
        """
        old = ["cmd", "--flag", "value"]
        new = ["cmd", "--flag", "other"]
        first = diff_argv(old, new)
        second = diff_argv(old, new)
        assert first == second
        assert first.encode() == second.encode()

    def test_header_uses_fixed_dummy_timestamp(self) -> None:
        """R4: Unified diff header contains the fixed timestamp '1970-01-01 00:00:00'.

        How: Check the header lines for the exact timestamp string.
        Why: Confirms the timestamp is static and not the current time.
        """
        result = diff_argv([], [])
        assert "--- old\t1970-01-01 00:00:00" in result
        assert "+++ new\t1970-01-01 00:00:00" in result

    def test_type_error_for_non_sequence_old_argument(self) -> None:
        """R5: TypeError raised when 'old' is not a sequence of strings.

        How: Pass an integer as 'old' and expect TypeError with a descriptive message.
        Why: Validates input type checking for the first argument.
        """
        with pytest.raises(TypeError, match=r"Expected sequence of strings for 'old', got int"):
            diff_argv(123, ["a", "b"])

    def test_type_error_for_non_sequence_new_argument(self) -> None:
        """R5: TypeError raised when 'new' is not a sequence of strings.

        How: Pass an integer as 'new' and expect TypeError with a descriptive message.
        Why: Validates input type checking for the second argument.
        """
        with pytest.raises(TypeError, match=r"Expected sequence of strings for 'new', got int"):
            diff_argv(["a", "b"], 123)

    def test_type_error_for_sequence_containing_non_strings(self) -> None:
        """R5: TypeError raised when a sequence contains non-string elements.

        How: Pass a list containing an integer and expect TypeError.
        Why: Ensures elements are validated as strings, not just the container type.
        """
        with pytest.raises(TypeError, match=r"Expected sequence of strings for 'old'"):
            diff_argv(["a", 1], ["a", "b"])
