## Feature
Validation helper that ensures a string value matches one of a set of allowed choices, raising a precise ValueError with the allowed options listed on mismatch.

## Requirements
R1. Return the input value unchanged when it exactly matches one of the allowed choices (case-sensitive by default).
R2. Raise ValueError with message "Invalid value '{value}'. Allowed choices: {choices}." when the value is not in the allowed set, where choices are formatted as a comma-separated list of single-quoted strings.
R3. When case_sensitive=False, perform case-insensitive matching but return the canonical choice from the allowed list (preserving its original casing).

## Interface
target_file: src/click/validation.py
def validate_choice(value: str, choices: cabc.Sequence[str], *, case_sensitive: bool = True) -> str

## Examples
>>> validate_choice("foo", ["foo", "bar", "baz"])
'foo'
>>> validate_choice("FOO", ["foo", "bar", "baz"], case_sensitive=False)
'foo'
>>> validate_choice("qux", ["foo", "bar", "baz"])
Traceback (most recent call last):
    ...
ValueError: Invalid value 'qux'. Allowed choices: 'foo', 'bar', 'baz'.
>>> validate_choice("FOO", ["foo", "bar", "baz"])
Traceback (most recent call last):
    ...
ValueError: Invalid value 'FOO'. Allowed choices: 'foo', 'bar', 'baz'.
>>> validate_choice("BaR", ["foo", "bar", "baz"], case_sensitive=False)
'bar'

## Out of scope
Numeric range validation, regex pattern validation, or validation of non-string types.