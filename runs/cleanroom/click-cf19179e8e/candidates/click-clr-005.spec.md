## Feature
Deterministic redaction helper for masking sensitive values in command output strings.

## Requirements
R1. The function accepts a text string and a sequence of literal substrings to redact, returning a new string with each occurrence replaced by a fixed mask token.
R2. Redaction is case-sensitive, non-overlapping, and processes patterns in the order given; earlier patterns take precedence.
R3. The mask token is configurable via a keyword argument and defaults to `"***"`; the function is pure and has no side effects.

## Interface
target_file: src/click/redact.py
def redact(text: str, patterns: cabc.Sequence[str], *, mask: str = "***") -> str:

## Examples
>>> redact("User password=secret123 logged in", ["secret123"])
'User password=*** logged in'
>>> redact("api_key=abc123&token=xyz789", ["abc123", "xyz789"])
'api_key=***&token=***'
>>> redact("password=secret password=secret", ["secret"], mask="[REDACTED]")
'password=[REDACTED] password=[REDACTED]'
>>> redact("overlap test", ["test", "overlap"])
'overlap ***'
>>> redact("no match here", ["missing"])
'no match here'
>>> redact("", ["anything"])
''
>>> redact("case sensitive", ["CASE"])
'case sensitive'

## Out of scope
Regex patterns, streaming/chunked redaction, integration with Click's echo or progress bars.