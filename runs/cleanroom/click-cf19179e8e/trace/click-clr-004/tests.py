"""Tests for render_options_markdown function."""

import click
from click.markdown import render_options_markdown


class TestRenderOptionsMarkdown:
    """Tests for the render_options_markdown pure function."""

    def test_r1_accepts_command_returns_markdown_with_options(self):
        """What: Function accepts a Command and returns Markdown string.
        How: Create a command with options, call function, verify string output.
        Why: R1 requires accepting Command instance and returning Markdown documenting options."""
        @click.command()
        @click.option("--verbose", "-v", is_flag=True, help="Enable verbose output")
        def cmd(verbose):
            pass

        ctx = click.Context(cmd)
        result = render_options_markdown(cmd, ctx)

        assert isinstance(result, str)
        assert "## Options" in result
        assert "`--verbose` / `-v`" in result
        assert "Enable verbose output" in result
        assert "**Default:** `False`" in result
        assert "**Type:** `flag`" in result

    def test_r2_option_rendered_as_level3_heading_with_details(self):
        """What: Each option rendered as level-3 heading with strings, description, default, type.
        How: Create command with typed option, verify heading level and all detail lines present.
        Why: R2 specifies exact structure: level-3 heading, then description, default, type."""
        @click.command()
        @click.option("--count", "-c", type=int, default=3, help="Number of repetitions")
        def cmd(count):
            pass

        ctx = click.Context(cmd)
        result = render_options_markdown(cmd, ctx)

        lines = result.splitlines()
        assert lines[0] == "## Options"
        assert lines[1] == ""
        assert lines[2] == "### `--count` / `-c` <integer>"
        assert lines[3] == "Number of repetitions"
        assert lines[4] == "**Default:** `3`"
        assert lines[5] == "**Type:** `integer`"

    def test_r2_option_without_help_text_renders_without_description(self):
        """What: Options without help text still render but without description line.
        How: Create option with empty help, verify heading/default/type present, no empty description.
        Why: Example shows option with help=\"\" renders heading, default, type but no blank description."""
        @click.command()
        @click.option("--quiet", help="")
        def cmd(quiet):
            pass

        ctx = click.Context(cmd)
        result = render_options_markdown(cmd, ctx)

        lines = result.splitlines()
        assert lines[0] == "## Options"
        assert lines[1] == ""
        assert lines[2] == "### `--quiet`"
        assert lines[3] == "**Default:** `False`"
        assert lines[4] == "**Type:** `flag`"
        assert len(lines) == 5  # No extra blank/description line

    def test_r2_arguments_excluded_only_options_included(self):
        """What: Arguments are excluded; only options (param_type_name == \"option\") rendered.
        How: Create command with argument and option, verify only option appears in output.
        Why: R2 and examples specify only options documented, not arguments."""
        @click.command()
        @click.argument("name")
        @click.option("--upper", is_flag=True, help="Uppercase the name")
        def cmd(name, upper):
            pass

        ctx = click.Context(cmd)
        result = render_options_markdown(cmd, ctx)

        assert "`name`" not in result
        assert "argument" not in result.lower()
        assert "`--upper`" in result
        assert "Uppercase the name" in result

    def test_r3_deterministic_output_identical_inputs_byte_identical(self):
        """What: Identical inputs produce byte-identical Markdown output.
        How: Call function twice with same command and context, compare byte-for-byte.
        Why: R3 requires deterministic output with no randomness, filesystem, or network."""
        @click.command()
        @click.option("--verbose", "-v", is_flag=True, help="Enable verbose output")
        @click.option("--count", "-c", type=int, default=3, help="Number of repetitions")
        def cmd(verbose, count):
            pass

        ctx1 = click.Context(cmd)
        ctx2 = click.Context(cmd)

        result1 = render_options_markdown(cmd, ctx1)
        result2 = render_options_markdown(cmd, ctx2)

        assert result1 == result2
        assert result1.encode("utf-8") == result2.encode("utf-8")
