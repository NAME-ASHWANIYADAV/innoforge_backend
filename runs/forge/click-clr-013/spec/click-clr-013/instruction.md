## Problem
The system needs to parse structured text strings containing key-value pairs into a dictionary for further processing. Input strings use configurable delimiters to separate pairs from each other and keys from values. The parser must handle various edge cases including empty input, custom separators, whitespace preservation, and malformed data.

## Requirements
R1. When given an empty string, the parser returns an empty dictionary.
R2. When given a string with pairs separated by commas and keys separated from values by equals signs, the parser returns a dictionary with each key mapped to its corresponding value.
R3. When given a string with a custom pair separator, the parser correctly splits the input into individual pairs using that separator.
R4. When given a string with a custom key-value separator, the parser correctly splits each pair into key and value using that separator.
R5. When a pair separator appears at the end of the input string, the parser handles it gracefully without producing an error or empty entry.
R6. When keys or values contain leading, trailing, or internal whitespace, the parser preserves that whitespace exactly as provided.
R7. When a pair cannot be split into exactly two components using the key-value separator, the parser raises a ValueError.

## Interface
- def parse_key_value_pairs(value: str, *, pair_sep: str = ",", kv_sep: str = "=") -> dict[str, str] (src/parser.py)

## Out of scope
Handling of quoted values, escape sequences, or duplicate key resolution.
