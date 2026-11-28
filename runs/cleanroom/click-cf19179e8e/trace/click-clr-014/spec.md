## Feature
A pure column-alignment and table-formatting helper that renders lists of rows as aligned text tables with configurable column alignment, padding, and optional headers.

## Requirements
R1. The function accepts an iterable of rows (each row an iterable of strings) and returns a single string with columns aligned by the widest cell in each column.
R2. Optional `headers` argument prepends a header row and a separator line composed of `-` characters matching each column's width.
R3. Optional `align` argument accepts a sequence of alignment specifiers (`"<"` left, `">"` right, `"^"` center) per column; default is left alignment for all columns.
R4. Optional `col_spacing` argument sets the number of spaces between columns (default 2); must be non-negative.
R5. The function is pure and deterministic: identical inputs always produce byte-identical output; no I/O, no randomness, no locale dependence.

## Interface
target_file: src/click/formatting.py
def format_table(rows: cabc.Iterable[cabc.Iterable[str]], *, headers: cabc.Iterable[str] | None = None, align: cabc.Iterable[str] | None = None, col_spacing: int = 2) -> str:

## Examples
>>> from click.formatting import format_table
>>> format_table([["apple", "1"], ["banana", "22"], ["cherry", "333"]])
'apple   1\\nbanana 22\\ncherry 333'
>>> format_table([["apple", "1"], ["banana", "22"]], headers=["Fruit", "Count"])
'Fruit  Count\\n------ -----\\napple   1\\nbanana 22'
>>> format_table([["10", "200"], ["3", "4000"]], align=[">", ">"])
'  10  200\\n   3 4000'
>>> format_table([["a", "b"], ["c", "d"]], col_spacing=4)
'a    b\\nc    d'
>>> format_table([["left", "center", "right"]], align=["<", "^", ">"], headers=["L", "C", "R"])
'L    C      R\\n-    ------ -\\nleft center right'
>>> format_table([])
''
>>> format_table([["only"]], headers=["Col"])
'Col\\n---\\nonly'

## Out of scope
No support for multi-line cells, border characters (box-drawing), streaming output, or ANSI styling.