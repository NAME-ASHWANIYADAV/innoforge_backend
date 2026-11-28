## Feature
Pure function to render a Click command's options as a Markdown reference section

## Requirements
R1. Accept a Command instance and return a Markdown string documenting its options (parameters with `is_eager=False` or flags/options)
R2. Each option rendered as a level-3 heading with its option strings, followed by description, default, and type when available
R3. Deterministic output: identical inputs produce byte-identical Markdown; no filesystem, network, or randomness

## Interface
target_file: src/click/markdown.py
def render_options_markdown(command: "click.Command", ctx: "click.Context | None" = None) -> str

## Examples
>>> import click
>>> from click.markdown import render_options_markdown
>>> @click.command()
... @click.option("--verbose", "-v", is_flag=True, help="Enable verbose output")
... @click.option("--count", "-c", type=int, default=3, help="Number of repetitions")
... def greet(verbose, count):
...     pass
>>> ctx = click.Context(greet)
>>> md = render_options_markdown(greet, ctx)
>>> print(md)
## Options
### `--verbose` / `-v`
Enable verbose output
**Default:** `False`
**Type:** `flag`
### `--count` / `-c` <integer>
Number of repetitions
**Default:** `3`
**Type:** `integer`
>>> # Options without help text still render
>>> @click.command()
... @click.option("--quiet", help="")
... def cmd(quiet):
...     pass
>>> md2 = render_options_markdown(cmd, click.Context(cmd))
>>> print(md2)
## Options
### `--quiet`
**Default:** `False`
**Type:** `flag`
>>> # Arguments are excluded; only options (Parameter.param_type_name == "option")
>>> @click.command()
... @click.argument("name")
... @click.option("--upper", is_flag=True, help="Uppercase the name")
... def cmd(name, upper):
...     pass
>>> md3 = render_options_markdown(cmd, click.Context(cmd))
>>> print(md3)
## Options
### `--upper`
Uppercase the name
**Default:** `False`
**Type:** `flag`

## Out of scope
Rendering command arguments, subcommands, or global context settings; HTML or other output formats