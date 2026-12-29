import pytest
from nutrition_tools.validation import normalize_phone, number_in_range, parse_date


@pytest.mark.parametrize(
    "raw",
    [
        "+5511900000001",
        "5511900000001",
        "+55 (11) 90000-0001",
        "5511900000001@s.whatsapp.net",
        "5511900000001:12@s.whatsapp.net",
    ],
)
def test_phone_spellings_share_one_identity(raw):
    assert normalize_phone(raw) == "+5511900000001"


@pytest.mark.parametrize("raw", ["", "abc", "123", "1" * 16, None])
def test_phone_rejects_non_numbers(raw):
    with pytest.raises(ValueError, match="phone"):
        normalize_phone(raw)


@pytest.mark.parametrize("value", [0, -5, 11, float("nan"), float("inf"), None, "abc"])
def test_number_in_range_rejects(value):
    with pytest.raises(ValueError, match="quantity"):
        number_in_range("quantity", value, 1, 10)


def test_number_in_range_accepts_bounds_and_numeric_strings():
    assert [number_in_range("q", v, 1, 10) for v in (1, 10, "2.5")] == [1.0, 10.0, 2.5]


def test_parse_date_reports_expected_format():
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        parse_date("29/04/2026")
