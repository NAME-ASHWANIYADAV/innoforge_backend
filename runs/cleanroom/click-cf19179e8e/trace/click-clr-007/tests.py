"""Tests for click.shelling.quote_command."""
import pytest
from click.shelling import quote_command


class TestQuoteCommand:
    """Tests for the quote_command shell-quoting helper."""

    def test_r1_basic_quoting_and_simple_args_unquoted(self):
        """What: quote_command joins argv with spaces, quoting only when needed.
        How: Call with a mix of simple and complex arguments; assert exact output.
        Why: R1 requires proper POSIX quoting; R4 requires simple args stay unquoted.
        """
        assert quote_command(["echo", "hello"]) == "echo hello"
        assert quote_command(["ls", "-la", "/path/with spaces"]) == "ls -la '/path/with spaces'"

    def test_r2_empty_input_returns_empty_string(self):
        """What: Empty sequence yields empty string.
        How: Call quote_command with [] and assert ''.
        Why: R2 pins this exact behavior.
        """
        assert quote_command([]) == ""

    def test_r3_spaces_tabs_newlines_trigger_quoting(self):
        """What: Arguments containing spaces, tabs, or newlines are single-quoted.
        How: Pass args with each whitespace type; assert they are quoted.
        Why: R3 requires quoting for these characters.
        """
        assert quote_command(["echo", "hello world"]) == "echo 'hello world'"
        assert quote_command(["tab\there"]) == "'tab\there'"
        assert quote_command(["newline\nhere"]) == "'newline\nhere'"

    def test_r3_single_and_double_quotes_are_handled(self):
        """What: Arguments with single or double quotes are quoted and escaped.
        How: Pass args containing each quote style; assert correct escaping.
        Why: R3 requires handling both quote types.
        """
        # Double quotes inside -> single-quoted, no escaping needed inside single quotes
        assert quote_command(['cmd', 'arg with "double" quotes']) == 'cmd \'arg with "double" quotes\''
        # Single quotes inside -> single-quoted with '\'' escaping
        assert quote_command(["python", "-c", "print('single')"]) == "python -c 'print(\\'single\\')'"

    def test_r3_backslash_dollar_backtick_are_escaped(self):
        """What: Backslashes, dollar signs, and backticks are escaped inside quotes.
        How: Pass args containing each; assert they are escaped in output.
        Why: R3 requires handling these shell metacharacters.
        """
        # Dollar sign -> escaped as \$ inside single quotes
        assert quote_command(['sh', '-c', 'echo $HOME']) == "sh -c 'echo \\$HOME'"
        # Backtick -> escaped as \` inside single quotes
        assert quote_command(["echo", "`date`"]) == "echo '\\`date\\`'"
        # Backslash -> escaped as \\ inside single quotes
        assert quote_command(["echo", "C:\\path"]) == "echo 'C:\\\\path'"

    def test_r3_glob_and_other_metacharacters_are_quoted(self):
        """What: Glob chars and other shell metacharacters trigger quoting.
        How: Pass an arg with * ? [ ] { } ( ) | & ; < >; assert single-quoted.
        Why: R3 requires quoting for these characters.
        """
        assert quote_command(['special*?[]{}()|&;<>']) == "'special*?[]{}()|&;<>'"

    def test_r4_simple_chars_remain_unquoted(self):
        """What: Alphanumerics plus @%_-+=:,./ stay unquoted.
        How: Pass args composed only of these chars; assert no quotes in output.
        Why: R4 defines the exact "simple" character set for readability.
        """
        simple = "abc123@%_-+=:,./"
        assert quote_command([simple, "another-simple_arg"]) == f"{simple} another-simple_arg"

    def test_r5_deterministic_pure_function(self):
        """What: Identical inputs always produce byte-identical outputs.
        How: Call quote_command twice with same input; assert results are identical.
        Why: R5 requires determinism and purity.
        """
        argv = ["cmd", "arg with spaces", "another$arg", "'quotes'"]
        out1 = quote_command(argv)
        out2 = quote_command(argv)
        assert out1 is not out2  # separate string objects
        assert out1 == out2
        assert out1.encode() == out2.encode()  # byte-identical
