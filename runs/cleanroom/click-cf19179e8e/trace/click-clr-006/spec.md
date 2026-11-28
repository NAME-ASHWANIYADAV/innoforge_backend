## Feature
A pure parser that validates environment-variable mapping declarations (e.g., `KEY=VALUE`, `KEY=${OTHER}`) and reports precise syntax errors with location information.

## Requirements
R1. Parse a single declaration string into a structured result containing key, raw value, and any variable references found in the value.
R2. Validate syntax: key must be non-empty ASCII letters/digits/underscore starting with letter/underscore; value may contain `${VAR}` references which must have valid variable names.
R3. Report exact errors with 1-based line/column positions and descriptive messages for: empty key, invalid key characters, unclosed brace in reference, empty reference name, invalid reference characters.
R4. Support parsing multiple declarations from a multi-line string, returning a list of results with per-line error tracking.

## Interface
target_file: src/click/envvar_mapping.py
def parse_declaration(decl: str, *, line: int = 1, column: int = 1) -> dict[str, t.Any]
def parse_declarations(text: str) -> list[dict[str, t.Any]]

## Examples
>>> parse_declaration("FOO=bar")
{'key': 'FOO', 'raw_value': 'bar', 'references': [], 'errors': []}
>>> parse_declaration("FOO=${BAR}")
{'key': 'FOO', 'raw_value': '${BAR}', 'references': ['BAR'], 'errors': []}
>>> parse_declaration("FOO=${BAR} and ${BAZ}")
{'key': 'FOO', 'raw_value': '${BAR} and ${BAZ}', 'references': ['BAR', 'BAZ'], 'errors': []}
>>> parse_declaration("=value")
{'key': '', 'raw_value': 'value', 'references': [], 'errors': [{'line': 1, 'column': 1, 'message': 'empty key'}]}
>>> parse_declaration("1INVALID=value")
{'key': '1INVALID', 'raw_value': 'value', 'references': [], 'errors': [{'line': 1, 'column': 1, 'message': "key must start with letter or underscore"}]}
>>> parse_declaration("KEY=value${}")
{'key': 'KEY', 'raw_value': 'value${}', 'references': [], 'errors': [{'line': 1, 'column': 7, 'message': 'empty variable reference'}]}
>>> parse_declaration("KEY=value${123}")
{'key': 'KEY', 'raw_value': 'value${123}', 'references': [], 'errors': [{'line': 1, 'column': 7, 'message': "variable reference must start with letter or underscore"}]}
>>> parse_declaration("KEY=value${UNCLOSED")
{'key': 'KEY', 'raw_value': 'value${UNCLOSED}', 'references': [], 'errors': [{'line': 1, 'column': 7, 'message': 'unclosed variable reference'}]}
>>> parse_declarations("FOO=bar\nBAR=${FOO}\n=invalid\nKEY=${}")
[{'key': 'FOO', 'raw_value': 'bar', 'references': [], 'errors': []}, {'key': 'BAR', 'raw_value': '${FOO}', 'references': ['FOO'], 'errors': []}, {'key': '', 'raw_value': 'invalid', 'references': [], 'errors': [{'line': 3, 'column': 1, 'message': 'empty key'}]}, {'key': 'KEY', 'raw_value': '${}', 'references': [], 'errors': [{'line': 4, 'column': 5, 'message': 'empty variable reference'}]}]

## Out of scope
No environment variable expansion, no file I/O, no shell-style quoting, no default values syntax.