## Problem
The `serialize_params` function converts a mapping of parameters into a canonical string representation. The output must be deterministic, use alphabetical key ordering, and support all standard JSON-serializable value types. Invalid values that cannot be serialized must cause an explicit error.

## Requirements
R1. Calling the function multiple times with identical input produces exactly the same output string.
R2. An empty mapping returns the string representation of an empty JSON object.
R3. Keys in the output appear in ascending alphabetical order.
R4. Providing a value that cannot be serialized to JSON raises a TypeError.
R5. All standard JSON types (strings, numbers, booleans, null, arrays, objects) are correctly serialized.

## Interface
- `def serialize_params(params: cabc.Mapping[str, t.Any]) -> str` (in `cleanroom/serialization.py`)

## Out of scope
Custom serialization hooks, non-string keys, or streaming output are not supported.
