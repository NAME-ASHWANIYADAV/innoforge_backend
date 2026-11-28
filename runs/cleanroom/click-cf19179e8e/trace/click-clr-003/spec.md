## Feature
Validation helpers for option values that raise precise, exactly-worded Click exceptions

## Requirements
R1. Provide `validate_range(value, min_value=None, max_value=None, min_open=False, max_open=False)` that accepts a numeric value and optional bounds, returns the value if within bounds, otherwise raises `click.BadParameter` with message "Value must be >= {min}" / "Value must be > {min}" / "Value must be <= {max}" / "Value must be < {max}" / "Value must be between {min} and {max}" / "Value must be between {min} and {max} (exclusive)" as appropriate.
R2. Provide `validate_choice(value, choices, case_sensitive=True)` that accepts a value and a sequence of allowed choices, returns the value if in choices (respecting case sensitivity), otherwise raises `click.BadParameter` with message "Invalid choice: {value}. Choose from {choices}." where choices are comma-space separated and quoted if strings.
R3. Provide `validate_length(value, min_len=None, max_len=None)` that accepts a sequence/string and optional length bounds, returns the value if length within bounds, otherwise raises `click.BadParameter` with message "Length must be >= {min}" / "Length must be <= {max}" / "Length must be between {min} and {max}." as appropriate.

## Interface
target_file: src/click/validation.py
def validate_range(value: t.Any, min_value: t.Optional[t.SupportsRichComparison] = None, max_value: t.Optional[t.SupportsRichComparison] = None, min_open: bool = False, max_open: bool = False) -> t.Any
def validate_choice(value: t.Any, choices: cabc.Sequence[t.Any], case_sensitive: bool = True) -> t.Any
def validate_length(value: t.Any, min_len: t.Optional[int] = None, max_len: t.Optional[int] = None) -> t.Any

## Examples
>>> from click.validation import validate_range
>>> validate_range(5, min_value=0, max_value=10)
5
>>> validate_range(5, min_value=0, max_value=5, max_open=True)
Traceback (most recent call last):
    ...
click.BadParameter: Value must be < 5
>>> validate_range(-1, min_value=0)
Traceback (most recent call last):
    ...
click.BadParameter: Value must be >= 0
>>> validate_range(10, min_value=0, max_value=5)
Traceback (most recent call last):
    ...
click.BadParameter: Value must be between 0 and 5.
>>> validate_range(10, min_value=0, max_value=5, min_open=True, max_open=True)
Traceback (most recent call last):
    ...
click.BadParameter: Value must be between 0 and 5 (exclusive).
>>> from click.validation import validate_choice
>>> validate_choice("apple", ["apple", "banana", "cherry"])
'apple'
>>> validate_choice("APPLE", ["apple", "banana", "cherry"], case_sensitive=False)
'APPLE'
>>> validate_choice("durian", ["apple", "banana", "cherry"])
Traceback (most recent call last):
    ...
click.BadParameter: Invalid choice: durian. Choose from 'apple', 'banana', 'cherry'.
>>> validate_choice(2, [1, 2, 3])
2
>>> validate_choice(4, [1, 2, 3])
Traceback (most recent call last):
    ...
click.BadParameter: Invalid choice: 4. Choose from 1, 2, 3.
>>> from click.validation import validate_length
>>> validate_length("hello", min_len=3, max_len=10)
'hello'
>>> validate_length([1, 2], min_len=3)
Traceback (most recent call last):
    ...
click.BadParameter: Length must be >= 3
>>> validate_length("hello", max_len=3)
Traceback (most recent call last):
    ...
click.BadParameter: Length must be <= 3
>>> validate_length("hello", min_len=2, max_len=4)
Traceback (most recent call last):
    ...
click.BadParameter: Length must be between 2 and 4.

## Out of scope
No filesystem, network, or datetime validation; no custom exception classes; no locale-aware formatting.