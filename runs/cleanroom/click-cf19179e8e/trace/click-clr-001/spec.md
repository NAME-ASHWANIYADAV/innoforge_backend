## Feature
New parameter types for parsing structured strings: comma-separated key=value pairs into dict, and human-readable byte sizes (e.g., "1KB", "2MB") into integers.

## Requirements
R1. Provide `KeyValueParamType` parsing "key1=val1,key2=val2" into `dict[str, str]`, with configurable separators and whitespace stripping.
R2. Provide `ByteSizeParamType` parsing "100", "1KB", "2.5MB" into `int` bytes, supporting both binary (1024) and decimal (1000) units, case-insensitive.
R3. Both types must be usable as Click parameter types via `click.ParamType` subclassing and expose pre-instantiated constants `KEY_VALUE` and `BYTE_SIZE`.

## Interface
target_file: src/click/paramtypes.py
class KeyValueParamType(click.ParamType):
    def __init__(self, pair_sep: str = ",", kv_sep: str = "=", strip: bool = True) -> None:
    def convert(self, value: str, param: click.Parameter | None, ctx: click.Context | None) -> dict[str, str]:
    def get_metavar(self, param: click.Parameter) -> str:
class ByteSizeParamType(click.ParamType):
    def __init__(self, binary: bool = True) -> None:
    def convert(self, value: str, param: click.Parameter | None, ctx: click.Context | None) -> int:
    def get_metavar(self, param: click.Parameter) -> str:
KEY_VALUE: KeyValueParamType
BYTE_SIZE: ByteSizeParamType

## Examples
>>> from click.paramtypes import KeyValueParamType, ByteSizeParamType, KEY_VALUE, BYTE_SIZE
>>> from click import Context, Parameter
>>> ctx = Context(Parameter([]))
>>> param = Parameter([])
>>> 
>>> # KeyValueParamType basics
>>> KEY_VALUE.convert("a=1,b=2", param, ctx)
{'a': '1', 'b': '2'}
>>> KEY_VALUE.convert("", param, ctx)
{}
>>> KEY_VALUE.convert("  x = 10 , y = 20  ", param, ctx)
{'x': '10', 'y': '20'}
>>> KEY_VALUE.convert("single", param, ctx)
Traceback (most recent call last):
...
click.BadParameter: Invalid key-value pair: 'single'. Expected format 'key=value'.
>>> KEY_VALUE.convert("a=1,a=2", param, ctx)
{'a': '2'}
>>> 
>>> # KeyValueParamType custom separators
>>> custom = KeyValueParamType(pair_sep=";", kv_sep=":")
>>> custom.convert("foo:bar;baz:qux", param, ctx)
{'foo': 'bar', 'baz': 'qux'}
>>> 
>>> # ByteSizeParamType binary (default)
>>> BYTE_SIZE.convert("100", param, ctx)
100
>>> BYTE_SIZE.convert("1KB", param, ctx)
1024
>>> BYTE_SIZE.convert("1MB", param, ctx)
1048576
>>> BYTE_SIZE.convert("1GB", param, ctx)
1073741824
>>> BYTE_SIZE.convert("1TB", param, ctx)
1099511627776
>>> BYTE_SIZE.convert("  2.5  MB  ", param, ctx)
2621440
>>> BYTE_SIZE.convert("1k", param, ctx)
1024
>>> BYTE_SIZE.convert("0", param, ctx)
0
>>> BYTE_SIZE.convert("-1", param, ctx)
Traceback (most recent call last):
...
click.BadParameter: Byte size must be non-negative, got -1
>>> BYTE_SIZE.convert("1PB", param, ctx)
1125899906842624
>>> BYTE_SIZE.convert("1.5KB", param, ctx)
1536
>>> 
>>> # ByteSizeParamType decimal (SI units)
>>> decimal = ByteSizeParamType(binary=False)
>>> decimal.convert("1KB", param, ctx)
1000
>>> decimal.convert("1MB", param, ctx)
1000000
>>> decimal.convert("1GB", param, ctx)
1000000000
>>> decimal.convert("1.5KB", param, ctx)
1500
>>> 
>>> # Metavar for help text
>>> KEY_VALUE.get_metavar(param)
'KEY=VALUE,KEY=VALUE,...'
>>> BYTE_SIZE.get_metavar(param)
'BYTES|KB|MB|GB|TB|PB'
>>> decimal.get_metavar(param)
'BYTES|KB|MB|GB|TB|PB (decimal)'

## Out of scope
Nested structures, JSON parsing, or validation of key/value schemas beyond basic splitting.