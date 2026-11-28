## Feature
A pure function that serializes a mapping of parameter names to values into a compact, sorted, stable JSON string for deterministic caching, logging, or identification.

## Requirements
R1. Accept a mapping of string keys to JSON-serializable values and return a JSON string with keys sorted alphabetically.
R2. Produce byte-identical output for identical input across all runs (deterministic key order, no whitespace variation).
R3. Support standard JSON types: str, int, float, bool, None, list, dict (nested).
R4. Raise TypeError with a clear message when a value is not JSON-serializable.

## Interface
target_file: src/click/_serialization.py
def serialize_params(params: cabc.Mapping[str, t.Any]) -> str

## Examples
>>> serialize_params({"b": 2, "a": 1})
'{"a":1,"b":2}'
>>> serialize_params({"z": "hello", "a": [1, 2], "m": {"nested": True}})
'{"a":[1,2],"m":{"nested":true},"z":"hello"}'
>>> serialize_params({})
'{}'
>>> serialize_params({"flag": True, "count": 0, "name": None})
'{"count":0,"flag":true,"name":null}'
>>> serialize_params({"x": {1, 2, 3}})
Traceback (most recent call last):
    ...
TypeError: Value for key 'x' is not JSON serializable: {1, 2, 3}

## Out of scope
No support for custom encoders, pretty-printing, or non-string keys.