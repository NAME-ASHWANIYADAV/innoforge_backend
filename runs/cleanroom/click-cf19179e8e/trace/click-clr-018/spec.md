## Feature
A pure parser that validates environment-variable mapping declarations (KEY=value, KEY:, or bare KEY) and returns structured errors with exact positions and machine-readable codes.

## Requirements
R1. Accept declarations as a single string (newline-separated) or sequence of strings; parse each into key/value using `=` as default separator (configurable).
R2. Validate variable names against POSIX rules: non-empty, only A-Z, a-z, 0-9, _, not starting with a digit.
R3. Detect duplicate keys unless `allow_duplicates=True`; last value wins when allowed.
R4. Check for required variables; report missing ones as errors with index=-1.
R5. Return a tuple `(mapping, errors)` where `mapping` is `dict[str, str]` and `errors` is a list of `EnvVarError` namedtuples `(index, code, message, declaration)`.
R6. Support bare keys (no separator) meaning empty string value; support trailing separator (KEY= or KEY:) meaning empty value.

## Interface
target_file: src/click/envvar.py
from typing import NamedTuple
class EnvVarError(NamedTuple):
    index: int
    code: str
    message: str
    declaration: str

def parse_envvar_mapping(
    declarations: str | cabc.Sequence[str],
    *,
    required: cabc.Sequence[str] = (),
    allow_duplicates: bool = False,
    sep: str = "=",
) -> tuple[dict[str, str], list[EnvVarError]]:

## Examples
>>> from click.envvar import parse_envvar_mapping, EnvVarError
>>> parse_envvar_mapping(["FOO=bar", "BAZ=qux"])
({'FOO': 'bar', 'BAZ': 'qux'}, [])
>>> parse_envvar_mapping("FOO=bar\nBAZ=qux")
({'FOO': 'bar', 'BAZ': 'qux'}, [])
>>> parse_envvar_mapping(["FOO=bar", "FOO=baz"])
({'FOO': 'bar'}, [EnvVarError(index=1, code='DUPLICATE', message='Duplicate key: FOO', declaration='FOO=baz')])
>>> parse_envvar_mapping(["FOO=bar", "FOO=baz"], allow_duplicates=True)
({'FOO': 'baz'}, [])
>>> parse_envvar_mapping(["1INVALID=value"])
({}, [EnvVarError(index=0, code='INVALID_NAME', message="Invalid variable name: 1INVALID (must start with letter or underscore)", declaration='1INVALID=value')])
>>> parse_envvar_mapping(["VALID_NAME=value", "ALSO_VALID=value"])
({'VALID_NAME': 'value', 'ALSO_VALID': 'value'}, [])
>>> parse_envvar_mapping(["FOO=bar"], required=["FOO", "BAZ"])
({'FOO': 'bar'}, [EnvVarError(index=-1, code='MISSING_REQUIRED', message='Required variable not provided: BAZ', declaration='')])
>>> parse_envvar_mapping(["FOO"])
({'FOO': ''}, [])
>>> parse_envvar_mapping(["FOO:"], sep=":")
({'FOO': ''}, [])
>>> parse_envvar_mapping(["=value"])
({}, [EnvVarError(index=0, code='INVALID_NAME', message='Invalid variable name: (empty)', declaration='=value')])
>>> parse_envvar_mapping(["KEY=value=with=equals"])
({'KEY': 'value=with=equals'}, [])
>>> parse_envvar_mapping(["lowercase=value"])
({'lowercase': 'value'}, [])
>>> parse_envvar_mapping(["_PRIVATE=value"])
({'_PRIVATE': 'value'}, [])
>>> parse_envvar_mapping(["KEY="])
({'KEY': ''}, [])
>>> parse_envvar_mapping(["KEY"], required=["KEY"])
({'KEY': ''}, [])
>>> parse_envvar_mapping([], required=["REQUIRED"])
({}, [EnvVarError(index=-1, code='MISSING_REQUIRED', message='Required variable not provided: REQUIRED', declaration='')])

## Out of scope
No shell-style variable expansion (${VAR}), no type coercion, no reading from actual environment or files.