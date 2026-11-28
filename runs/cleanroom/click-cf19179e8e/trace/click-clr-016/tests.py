"""Tests for render_options_markdown function."""
import click
from click.markdown import render_options_markdown


class TestRenderOptionsMarkdown:
    """Tests for the render_options_markdown function."""

    def test_renders_options_with_names_help_defaults_and_required_status(self):
        """R1: Accept a Click Command and return Markdown with option details.

        How: Create a command with various option types and verify the output
        contains names, help text, defaults, and required status.

        Why: The core requirement is documenting all option metadata in Markdown.
        """
        @click.command()
        @click.option('--verbose', '-v', is_flag=True, help='Enable verbose output.')
        @click.option('--output', '-o', required=True, help='Output file path.')
        @click.option('--count', default=10, help='Number of iterations.')
        def cmd(verbose, output, count):
            pass

        markdown = render_options_markdown(cmd)

        assert '## Options' in markdown
        assert '`--verbose` / `-v`' in markdown
        assert 'Enable verbose output.' in markdown
        assert '**Default:** `False`' in markdown
        assert '`--output` / `-o`' in markdown
        assert 'Output file path.' in markdown
        assert '**Required:** Yes' in markdown
        assert '`--count`' in markdown
        assert 'Number of iterations.' in markdown
        assert '**Default:** `10`' in markdown

    def test_configurable_heading_level_for_top_level_section(self):
        """R2: Support configurable heading level for the top-level Options section.

        How: Call with heading_level=3 and verify both main and option headings
        use the correct level.

        Why: Users need to embed the output at different document depths.
        """
        @click.command()
        @click.option('--test', help='Test option.')
        def cmd(test):
            pass

        markdown = render_options_markdown(cmd, heading_level=3)

        assert markdown.startswith('### Options\n')
        assert '#### `--test`' in markdown

    def test_include_hidden_option_includes_hidden_options(self):
        """R3: Optionally include hidden options when include_hidden=True.

        How: Create command with hidden and visible options, test both modes.

        Why: Hidden options are internal/advanced; docs may need to expose them.
        """
        @click.command()
        @click.option('--secret', hidden=True, help='Hidden option.')
        @click.option('--visible', help='Visible option.')
        def cmd(secret, visible):
            pass

        markdown_excluded = render_options_markdown(cmd, include_hidden=False)
        markdown_included = render_options_markdown(cmd, include_hidden=True)

        assert '`--secret`' not in markdown_excluded
        assert '`--visible`' in markdown_excluded
        assert '`--secret`' in markdown_included
        assert 'Hidden option.' in markdown_included

    def test_produces_deterministic_byte_identical_output(self):
        """R4: Produce deterministic, byte-identical output for identical inputs.

        How: Call function twice with same command and parameters, compare bytes.

        Why: Deterministic output enables caching, testing, and reproducible builds.
        """
        @click.command()
        @click.option('--alpha', help='First option.')
        @click.option('--beta', help='Second option.')
        def cmd(alpha, beta):
            pass

        output1 = render_options_markdown(cmd, heading_level=2, include_hidden=False)
        output2 = render_options_markdown(cmd, heading_level=2, include_hidden=False)

        assert output1 == output2
        assert output1.encode('utf-8') == output2.encode('utf-8')

    def test_renders_boolean_flag_with_both_forms_and_default(self):
        """R1: Render boolean flags showing both --flag and --no-flag forms.

        How: Create command with boolean flag option, verify both forms appear.

        Why: Click's flag/--no-flag syntax is a common pattern needing documentation.
        """
        @click.command()
        @click.option('--flag/--no-flag', default=True, help='A boolean flag.')
        def cmd(flag):
            pass

        markdown = render_options_markdown(cmd)

        assert '`--flag` / `--no-flag`' in markdown
        assert 'A boolean flag.' in markdown
        assert '**Default:** `True`' in markdown

    def test_renders_choice_type_with_choices_list(self):
        """R1: Render Choice type options with their allowed choices.

        How: Create command with Choice type option, verify choices are listed.

        Why: Choice constraints are critical for users to know valid values.
        """
        @click.command()
        @click.option('--choice', type=click.Choice(['a', 'b', 'c']), default='a', help='Pick one.')
        def cmd(choice):
            pass

        markdown = render_options_markdown(cmd)

        assert '`--choice`' in markdown
        assert 'Pick one.' in markdown
        assert '**Default:** `a`' in markdown
        assert '**Choices:** `a`, `b`, `c`' in markdown
