## Feature
Parse comma-separated key=value pairs into a dictionary

## Requirements
R1. Parse a string of key=value pairs separated by a configurable delimiter into a dict[str, str]
R2. Support custom pair separator and key-value separator via keyword-only arguments
R3. Raise ValueError with descriptive message for malformed pairs missing the key-value separator
R4. Return empty dictionary for empty input string
R5. Preserve all whitespace in keys and values unless caller explicitly strips

## Interface
target_file: src/click/_params.py
def parse_key_value_pairs(value: str, *, pair_sep: str = ",", kv_sep: str = "=") -> dict[str, str]

## Examples
>>> parse_key_value_pairs("a=1,b=2,c=3")
{'a': '1', 'b': '2', 'c': '3'}
>>> parse_key_value_pairs("x=foo;y=bar", pair_sep=";")
{'x': 'foo', 'y': 'bar'}
>>> parse_key_value_pairs("key:value", kv_sep=":")
{'key': 'value'}
>>> parse_key_value_pairs("")
{}
>>> parse_key_value_pairs("a=1,b")
Traceback (most recent call last):
    ...
ValueError: Malformed pair 'b': expected key=value format
>>> parse_key_value_pairs("  k = v  , x = y ", pair_sep=",", kv_sep="=")
{'  k ': ' v  ', ' x ': ' y '}
>>> parse_key_value_pairs("a=1,b=2,", pair_sep=",")
{'a': '1', 'b': '2'}
>>> parse_key_value_pairs("a=1,b=2,c=3", pair_sep=",", kv_sep="=")
{'a': '1', 'b': '2', 'c': '3'}

## Out of scope
Type conversion (values remain strings), nested structures, duplicate key handling (last occurrence wins), quoted separators or escape sequences