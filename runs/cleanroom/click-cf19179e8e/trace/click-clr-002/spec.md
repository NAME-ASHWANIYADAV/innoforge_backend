## Feature
Pure text-formatting helpers for CLI output: table rendering, column layout, and text indentation.

## Requirements
R1. `format_table` renders a list of rows (and optional headers) into a fixed-width, space-padded table string with configurable per-column alignment and column spacing.
R2. `columnize` arranges a sequence of strings into a multi-column layout that fits within a given terminal width, filling columns top-to-bottom then left-to-right.
R3. `indent` prepends a prefix to every line of a string (optionally skipping the first line) and preserves trailing newlines exactly.

## Interface
target_file: src/click/formatting.py
def format_table(rows: list[list[str]], *, headers: list[str] | None = None, col_spacing: int = 2, align: list[str] | str | None = None) -> str
def columnize(items: list[str], *, width: int = 80, col_spacing: int = 2) -> str
def indent(text: str, prefix: str, *, first_line: bool = True) -> str

## Examples
>>> format_table([["Alice", "30", "Engineer"], ["Bob", "25", "Designer"]], headers=["Name", "Age", "Role"])
'Name  Age  Role\\nAlice 30   Engineer\\nBob   25   Designer'
>>> format_table([["Alice", "30"], ["Bob", "25"]], headers=["Name", "Age"], align=["left", "right"], col_spacing=3)
'Name   Age\\nAlice   30\\nBob     25'
>>> format_table([["x", "y"]], align="center", col_spacing=1)
'x y'
>>> columnize(["a", "bb", "ccc", "dddd"], width=10, col_spacing=2)
'a    ccc\\nbb   dddd'
>>> columnize(["one", "two", "three"], width=15, col_spacing=1)
'one  three\\ntwo'
>>> indent("line1\\nline2\\n", ">> ")
'>> line1\\n>> line2\\n'
>>> indent("line1\\nline2", ">> ", first_line=False)
'line1\\n>> line2'
>>> indent("", ">> ")
''
>>> format_table([], headers=["A", "B"])
'A  B'
>>> columnize([], width=80)
''

## Out of scope
No markdown/HTML/ANSI output, no streaming/chunked rendering, no interactive width detection.