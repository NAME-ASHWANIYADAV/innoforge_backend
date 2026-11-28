## Feature
Pure sanitizer that converts arbitrary command paths into deterministic, filesystem-safe slug strings.

## Requirements
R1. Accept a command as either a string or sequence of strings and return a slug containing only ASCII letters, digits, hyphens, and underscores.
R2. Replace all non-safe characters (whitespace, punctuation, unicode, path separators) with a single hyphen, collapsing consecutive hyphens.
R3. Strip leading/trailing hyphens and enforce a maximum length of 200 characters by truncating at a hyphen boundary.
R4. Produce identical output for semantically equivalent command representations (e.g., string vs. argv list).

## Interface
target_file: src/click/slugify.py
def slugify_command(cmd: str | cabc.Sequence[str], *, max_length: int = 200) -> str

## Examples
>>> slugify_command("git commit -m 'hello world'")
'git-commit-m-hello-world'
>>> slugify_command(["/usr/bin/python", "script.py", "--flag", "value with spaces"])
'usr-bin-python-script-py-flag-value-with-spaces'
>>> slugify_command("  leading/trailing  ")
'leading-trailing'
>>> slugify_command("Café_München -- émoji 🚀 test")
'cafe-munchen-emoji-test'
>>> slugify_command("a" * 250, max_length=50)
'aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa'
>>> slugify_command("")
''
>>> slugify_command(["", "   ", ""])
''
>>> slugify_command("already-safe_slug123")
'already-safe-slug123'
>>> slugify_command("multiple---hyphens===here")
'multiple-hyphens-here'
>>> slugify_command("UPPER lower 123 !@#$%^&*()")
'upper-lower-123'

## Out of scope
Shell quoting, argument parsing, or any I/O operations.