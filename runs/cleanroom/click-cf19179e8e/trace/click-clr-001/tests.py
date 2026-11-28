"""Tests for click.paramtypes: KeyValueParamType and ByteSizeParamType."""

import pytest
from click import BadParameter, Context, Parameter
from click.paramtypes import (
    KEY_VALUE,
    BYTE_SIZE,
    KeyValueParamType,
    ByteSizeParamType,
)


@pytest.fixture
def click_context():
    """Provide a minimal Click context and parameter for conversion calls."""
    param = Parameter([])
    ctx = Context(param)
    return ctx, param


class TestKeyValueParamType:
    """Tests for KeyValueParamType parsing comma-separated key=value pairs."""

    def test_basic_parsing(self, click_context):
        """What: Parse standard 'key=value,key=value' strings into dict.
        How: Call KEY_VALUE.convert with a typical input string.
        Why: Validates the primary use case from R1 and the first example."""
        ctx, param = click_context
        result = KEY_VALUE.convert("a=1,b=2", param, ctx)
        assert result == {"a": "1", "b": "2"}

    def test_empty_and_whitespace_stripping(self, click_context):
        """What: Handle empty string and strip whitespace around pairs and values.
        How: Convert empty string and a string with spaces around separators.
        Why: Covers R1's stripping behavior and the empty/whitespace examples."""
        ctx, param = click_context
        assert KEY_VALUE.convert("", param, ctx) == {}
        result = KEY_VALUE.convert("  x = 10 , y = 20  ", param, ctx)
        assert result == {"x": "10", "y": "20"}

    def test_invalid_format_raises_bad_parameter(self, click_context):
        """What: Raise BadParameter when a pair lacks the key-value separator.
        How: Convert a string with no '=' and assert the exception.
        Why: Matches the 'single' example and R1's error requirement."""
        ctx, param = click_context
        with pytest.raises(BadParameter, match=r"Invalid key-value pair: 'single'"):
            KEY_VALUE.convert("single", param, ctx)

    def test_duplicate_keys_last_wins(self, click_context):
        """What: Later duplicate keys overwrite earlier ones.
        How: Convert 'a=1,a=2' and verify the final value.
        Why: Matches the duplicate key example in the spec."""
        ctx, param = click_context
        result = KEY_VALUE.convert("a=1,a=2", param, ctx)
        assert result == {"a": "2"}

    def test_custom_separators(self, click_context):
        """What: Support configurable pair and key-value separators.
        How: Instantiate KeyValueParamType with pair_sep=';' and kv_sep=':'.
        Why: Validates R1's configurable separators and the custom example."""
        ctx, param = click_context
        custom = KeyValueParamType(pair_sep=";", kv_sep=":")
        result = custom.convert("foo:bar;baz:qux", param, ctx)
        assert result == {"foo": "bar", "baz": "qux"}


class TestByteSizeParamType:
    """Tests for ByteSizeParamType parsing human-readable byte sizes."""

    def test_binary_units_default(self, click_context):
        """What: Parse binary (1024-based) units KB, MB, GB, TB, PB and floats.
        How: Convert various unit strings using the default BYTE_SIZE instance.
        Why: Covers R2's binary mode and the majority of the binary examples."""
        ctx, param = click_context
        assert BYTE_SIZE.convert("100", param, ctx) == 100
        assert BYTE_SIZE.convert("1KB", param, ctx) == 1024
        assert BYTE_SIZE.convert("1MB", param, ctx) == 1048576
        assert BYTE_SIZE.convert("1GB", param, ctx) == 1073741824
        assert BYTE_SIZE.convert("1TB", param, ctx) == 1099511627776
        assert BYTE_SIZE.convert("1PB", param, ctx) == 1125899906842624
        assert BYTE_SIZE.convert("1.5KB", param, ctx) == 1536
        assert BYTE_SIZE.convert("2.5MB", param, ctx) == 2621440
        assert BYTE_SIZE.convert("0", param, ctx) == 0

    def test_decimal_units_si(self, click_context):
        """What: Parse decimal (1000-based) SI units when binary=False.
        How: Instantiate ByteSizeParamType(binary=False) and convert KB/MB.
        Why: Validates R2's decimal mode and the SI examples."""
        ctx, param = click_context
        decimal = ByteSizeParamType(binary=False)
        assert decimal.convert("1KB", param, ctx) == 1000
        assert decimal.convert("1MB", param, ctx) == 1000000
        assert decimal.convert("1GB", param, ctx) == 1000000000
        assert decimal.convert("1.5KB", param, ctx) == 1500

    def test_negative_value_raises_bad_parameter(self, click_context):
        """What: Raise BadParameter for negative byte sizes.
        How: Convert '-1' and assert the exception message.
        Why: Matches the '-1' example and R2's non-negative requirement."""
        ctx, param = click_context
        with pytest.raises(BadParameter, match=r"Byte size must be non-negative, got -1"):
            BYTE_SIZE.convert("-1", param, ctx)

    def test_case_insensitive_and_whitespace(self, click_context):
        """What: Accept case-insensitive units and ignore surrounding whitespace.
        How: Convert lowercase '1k' and padded '  2.5  MB  '.
        Why: Covers R2's case-insensitivity and the whitespace examples."""
        ctx, param = click_context
        assert BYTE_SIZE.convert("1k", param, ctx) == 1024
        assert BYTE_SIZE.convert("  2.5  MB  ", param, ctx) == 2621440


class TestParamTypeIntegration:
    """Tests for Click ParamType integration: metavar and constants."""

    def test_get_metavar_strings(self, click_context):
        """What: Return correct metavar strings for help text.
        How: Call get_metavar on KEY_VALUE, BYTE_SIZE, and a decimal instance.
        Why: Validates R3's metavar exposure and the exact example strings."""
        ctx, param = click_context
        assert KEY_VALUE.get_metavar(param) == "KEY=VALUE,KEY=VALUE,..."
        assert BYTE_SIZE.get_metavar(param) == "BYTES|KB|MB|GB|TB|PB"
        decimal = ByteSizeParamType(binary=False)
        assert decimal.get_metavar(param) == "BYTES|KB|MB|GB|TB|PB (decimal)"

    def test_preinstantiated_constants_exist(self):
        """What: Module exposes KEY_VALUE and BYTE_SIZE constants.
        How: Import and verify they are instances of the correct types.
        Why: Ensures R3's pre-instantiated constants are available for users."""
        assert isinstance(KEY_VALUE, KeyValueParamType)
        assert isinstance(BYTE_SIZE, ByteSizeParamType)
        # Default configurations match examples
        assert KEY_VALUE.pair_sep == ","
        assert KEY_VALUE.kv_sep == "="
        assert KEY_VALUE.strip is True
        assert BYTE_SIZE.binary is True
