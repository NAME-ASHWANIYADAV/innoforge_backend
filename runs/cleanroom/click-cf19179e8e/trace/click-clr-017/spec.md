## Feature
Deterministic redaction of sensitive keys in structured mappings (dicts, JSON-like data) for safe logging of command output.

## Requirements
R1. Recursively traverse mappings and sequences, redacting values whose keys match sensitive patterns.
R2. Support configurable sensitive key patterns with sensible defaults (password, token, secret, api_key, etc.).
R3. Case-insensitive key matching by default with option for case-sensitive matching.
R4. Preserve original structure and non-sensitive values exactly; return a new data structure (immutable input).
R5. Handle nested mappings within sequences (lists, tuples) and preserve sequence types.

## Interface
target_file: src/click/masking.py
def redact_mapping(data: cabc.Mapping[str, t.Any], *, sensitive_keys: cabc.Sequence[str] = ("password", "token", "secret", "api_key", "apikey", "auth", "credential", "key", "private"), mask: str = "***", case_sensitive: bool = False) -> dict[str, t.Any]

## Examples
>>> redact_mapping({"password": "secret123", "username": "admin"})
{'password': '***', 'username': 'admin'}

>>> redact_mapping({"api_key": "abc123", "data": {"token": "xyz789"}})
{'api_key': '***', 'data': {'token': '***'}}

>>> redact_mapping({"Password": "secret", "TOKEN": "abc"}, case_sensitive=True)
{'Password': 'secret', 'TOKEN': 'abc'}

>>> redact_mapping({"items": [{"secret": "a"}, {"public": "b"}]})
{'items': [{'secret': '***'}, {'public': 'b'}]}

>>> redact_mapping({"creds": ({"password": "x"}, {"token": "y"})})
{'creds': ({'password': '***'}, {'token': '***'})}

>>> redact_mapping({"custom_secret": "value"}, sensitive_keys=("custom_secret",))
{'custom_secret': '***'}

## Out of scope
Text-based pattern redaction (covered by existing redact), streaming/chunked processing, or cryptographic hashing of values.