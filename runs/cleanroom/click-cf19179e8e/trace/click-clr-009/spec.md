## Feature
Pure helper to compare two argv-style argument lists and emit a stable, deterministic unified diff text.

## Requirements
R1. Accept two sequences of strings (old, new) and return a single string containing a unified diff with 3 lines of context.
R2. Treat each argument as an atomic line; do not split arguments further.
R3. Output must be byte-identical for identical inputs across runs; no timestamps, paths, or dynamic markers.
R4. Use standard unified diff header format (`--- old`, `+++ new`, `@@ -start,count +start,count @@`) with a fixed dummy timestamp `1970-01-01 00:00:00`.
R5. Raise TypeError if either argument is not a sequence of strings.

## Interface
target_file: src/click/argdiff.py
def diff_argv(old: cabc.Sequence[str], new: cabc.Sequence[str], *, context: int = 3) -> str

## Examples
>>> from click.argdiff import diff_argv
>>> diff_argv([], [])
'--- old\t1970-01-01 00:00:00\n+++ new\t1970-01-01 00:00:00\n@@ -0,0 +0,0 @@\n'
>>> diff_argv(['cmd', '--flag', 'arg'], ['cmd', '--flag', 'arg'])
'--- old\t1970-01-01 00:00:00\n+++ new\t1970-01-01 00:00:00\n@@ -1,3 +1,3 @@\n cmd\n --flag\n arg\n'
>>> diff_argv(['cmd', '--verbose', 'old.txt'], ['cmd', '--quiet', 'new.txt'])
'--- old\t1970-01-01 00:00:00\n+++ new\t1970-01-01 00:00:00\n@@ -1,3 +1,3 @@\n cmd\n--- verbose\n+++ quiet\n-old.txt\n+new.txt\n'
>>> diff_argv(['a', 'b', 'c', 'd', 'e'], ['a', 'b', 'x', 'd', 'e'], context=1)
'--- old\t1970-01-01 00:00:00\n+++ new\t1970-01-01 00:00:00\n@@ -2,3 +2,3 @@\n b\n-c\n+x\n d\n'
>>> diff_argv(['cmd'], ['cmd', '--new-flag'])
'--- old\t1970-01-01 00:00:00\n+++ new\t1970-01-01 00:00:00\n@@ -1,1 +1,2 @@\n cmd\n+--new-flag\n'
>>> diff_argv(('a', 'b'), ['a', 'c'])
'--- old\t1970-01-01 00:00:00\n+++ new\t1970-01-01 00:00:00\n@@ -1,2 +1,2 @@\n a\n-b\n+c\n'
>>> diff_argv(['arg'], 123)
Traceback (most recent call last):
    ...
TypeError: Expected sequence of strings for 'new', got int

## Out of scope
Semantic argument parsing (flag/value pairing), colorized output, or diffing of structured config objects.