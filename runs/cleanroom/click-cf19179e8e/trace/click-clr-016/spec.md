## Feature
A pure function that renders a Click command's options as a Markdown reference section

## Requirements
R1. Accept a Click Command object and return a Markdown string documenting its options with names, help text, defaults, and required status
R2. Support configurable heading level for the top-level "Options" section
R3. Optionally include hidden options (those with `hidden=True`)
R4. Produce deterministic, byte-identical output for identical inputs

## Interface
target_file: src/click/markdown.py
def render_options_markdown(command: click.Command, *, heading_level: int = 2, include_hidden: bool = False) -> str:

## Examples
>>> import click
>>> @click.command()
... @click.option('--verbose', '-v', is_flag=True, help='Enable verbose output.')
... @click.option('--output', '-o', required=True, help='Output file path.')
... @click.option('--count', default=10, help='Number of iterations.')
... def cmd(verbose, output, count):
...     pass
...
>>> print(render_options_markdown(cmd))
## Options

### `--verbose` / `-v`
Enable verbose output.

**Default:** `False`

### `--output` / `-o`
Output file path.

**Required:** Yes

### `--count`
Number of iterations.

**Default:** `10`

>>> print(render_options_markdown(cmd, heading_level=3))
### Options

#### `--verbose` / `-v`
Enable verbose output.

**Default:** `False`

#### `--output` / `-o`
Output file path.

**Required:** Yes

#### `--count`
Number of iterations.

**Default:** `10`

>>> @click.command()
... @click.option('--secret', hidden=True, help='Hidden option.')
... @click.option('--visible', help='Visible option.')
... def cmd2(secret, visible):
...     pass
...
>>> print(render_options_markdown(cmd2, include_hidden=True))
## Options

### `--secret`
Hidden option.

### `--visible`
Visible option.

>>> print(render_options_markdown(cmd2, include_hidden=False))
## Options

### `--visible`
Visible option.

>>> @click.command()
... @click.option('--flag/--no-flag', default=True, help='A boolean flag.')
... def cmd3(flag):
...     pass
...
>>> print(render_options_markdown(cmd3))
## Options

### `--flag` / `--no-flag`
A boolean flag.

**Default:** `True`

>>> @click.command()
... @click.option('--choice', type=click.Choice(['a', 'b', 'c']), default='a', help='Pick one.')
... def cmd4(choice):
...     pass
...
>>> print(render_options_markdown(cmd4))
## Options

### `--choice`
Pick one.

**Default:** `a`

**Choices:** `a`, `b`, `c`

## Out of scope
Rendering command arguments, subcommands, or global context settings; generating full command reference pages with usage and examples.