## Feature
Duration string parser converting formats like '1h30m' into exact fractional seconds with precise validation errors.

## Requirements
R1. Parse duration strings composed of decimal numbers followed by unit suffixes (d=days, h=hours, m=minutes, s=seconds), in any order, with optional whitespace.
R2. Return total duration as a float representing exact seconds (e.g., '1.5m' → 90.0).
R3. Raise ValueError with messages that quote the bad input, identify the exact problem (empty, unknown unit, missing unit, malformed number), and list valid units.

## Interface
target_file: src/click/duration.py
def parse_duration(value: str) -> float

## Examples
>>> parse_duration('1h30m')
5400.0
>>> parse_duration('30s')
30.0
>>> parse_duration('1d2h3m4s')
93784.0
>>> parse_duration('1.5h')
5400.0
>>> parse_duration('90m')
5400.0
>>> parse_duration('1h 30m')
5400.0
>>> parse_duration(' 1h30m ')
5400.0
>>> parse_duration('0.5s')
0.5
>>> parse_duration('')
Traceback (most recent call last):
    ...
ValueError: Invalid duration '': empty string
>>> parse_duration('1x')
Traceback (most recent call last):
    ...
ValueError: Invalid duration '1x': unknown unit 'x' (expected d, h, m, or s)
>>> parse_duration('5')
Traceback (most recent call last):
    ...
ValueError: Invalid duration '5': missing unit (expected d, h, m, or s)
>>> parse_duration('1h30')
Traceback (most recent call last):
    ...
ValueError: Invalid duration '1h30': missing unit after '30' (expected d, h, m, or s)
>>> parse_duration('1h30z')
Traceback (most recent call last):
    ...
ValueError: Invalid duration '1h30z': unknown unit 'z' (expected d, h, m, or s)
>>> parse_duration('1.2.3h')
Traceback (most recent call last):
    ...
ValueError: Invalid duration '1.2.3h': malformed number '1.2.3'
>>> parse_duration('1h30m1h')
3600.0
>>> parse_duration('1H30M')
Traceback (most recent call last):
    ...
ValueError: Invalid duration '1H30M': unknown unit 'H' (expected d, h, m, or s)

## Out of scope
No support for weeks, months, years, milliseconds, microseconds, or ISO 8601 duration format.