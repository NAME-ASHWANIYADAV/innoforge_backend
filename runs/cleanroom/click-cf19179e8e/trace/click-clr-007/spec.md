## Feature
Add a pure shell-quoting helper for formatting command invocations as display strings.

## Requirements
R1. Accept a sequence of strings representing a command and its arguments and return a single string with each argument properly shell-quoted for POSIX-like shells.
R2. Handle empty input by returning an empty string.
R3. Quote arguments containing spaces, tabs, newlines, quotes (single/double), backslashes, dollar signs, backticks, glob characters, and other shell metacharacters.
R4. Leave "simple" arguments (alphanumerics plus `@%_-+=:,./`) unquoted for readability.
R5. Be deterministic and pure: identical inputs always produce byte-identical outputs.

## Interface
target_file: src/click/shelling.py
def quote_command(argv: cabc.Sequence[str]) -> str

## Examples
>>> quote_command([])
''
>>> quote_command(['echo', 'hello'])
'echo hello'
>>> quote_command(['echo', 'hello world'])
"echo 'hello world'"
>>> quote_command(['ls', '-la', '/path/with spaces'])
"ls -la '/path/with spaces'"
>>> quote_command(['cmd', 'arg with "double" quotes'])
'cmd \'arg with "double" quotes\''
>>> quote_command(["python", "-c", "print('single')"])
"python -c 'print(\\'single\\')'"
>>> quote_command(['sh', '-c', 'echo $HOME'])
"sh -c 'echo \\$HOME'"
>>> quote_command(['empty', '', 'after'])
"empty '' after"
>>> quote_command(['tab\there', 'newline\nhere'])
"'tab\there' 'newline\nhere'"
>>> quote_command(['special*?[]{}()|&;<>'])
"'special*?[]{}()|&;<>'"

## Out of scope
Windows cmd.exe / PowerShell quoting styles; argument parsing or validation; execution of commands.