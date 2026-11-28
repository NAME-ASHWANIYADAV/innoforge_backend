## Feature
A pure function `resolve_command_prefix` that expands an unambiguous command-name prefix against a fixed list of commands, raising distinct exceptions for ambiguous or missing matches.

## Requirements
R1. When the prefix matches exactly one command in the list (as a prefix), return that full command name.
R2. When the prefix matches no commands, raise `NoMatchPrefixError` with message `f"No command matches prefix {prefix!r}"`.
R3. When the prefix matches multiple commands, raise `AmbiguousPrefixError` with message `f"Ambiguous prefix {prefix!r}: matches {sorted_matches}"` where `sorted_matches` is the lexicographically sorted list of matching commands.
R4. Matching is case-sensitive; the empty string is a valid prefix that matches all commands.
R5. The function is pure and deterministic: identical inputs always produce identical outputs (including exception type and message).

## Interface
target_file: src/click/prefix_resolver.py
class AmbiguousPrefixError(click.exceptions.ClickException):
    ...
class NoMatchPrefixError(click.exceptions.ClickException):
    ...
def resolve_command_prefix(prefix: str, commands: cabc.Sequence[str]) -> str:

## Examples
>>> from click.prefix_resolver import resolve_command_prefix
>>> resolve_command_prefix("ins", ["install", "update", "remove"])
'install'
>>> resolve_command_prefix("install", ["install", "update"])
'install'
>>> resolve_command_prefix("ins", ["install", "inspect", "update"])
Traceback (most recent call last):
...
click.prefix_resolver.AmbiguousPrefixError: Ambiguous prefix 'ins': matches ['install', 'inspect']
>>> resolve_command_prefix("foo", ["install", "update"])
Traceback (most recent call last):
...
click.prefix_resolver.NoMatchPrefixError: No command matches prefix 'foo'
>>> resolve_command_prefix("", ["only"])
'only'
>>> resolve_command_prefix("", ["a", "b"])
Traceback (most recent call last):
...
click.prefix_resolver.AmbiguousPrefixError: Ambiguous prefix '': matches ['a', 'b']

## Out of scope
Case-insensitive matching, fuzzy/levenshtein matching, alias maps, or integration with Click's Command/Group hierarchy.