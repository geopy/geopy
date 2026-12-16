import pytest

from geopy.format import ANGLE_DIRECTIONS, ANGLE_DIRECTIONS_ABBR, format_degrees
from geopy.point import Point


@pytest.mark.parametrize(
    "input, expected",
    [
        (("12", "30", 0), "12 30' 0\""),
        (("12", "30", "30"), "12 30' 30\""),
        (("12", "30", 30.4), "12 30' 30.4\""),
    ],
)
def test_format_simple(input, expected):
    assert format_degrees(Point.parse_degrees(*input)) == expected


# These tests currently fail, because conversion to degrees (as float)
# causes loss in precision (mostly because of divisions by 3):
@pytest.mark.xfail
@pytest.mark.parametrize(
    "input, expected",
    [
        (("13", "20", 0), "13 20' 0\""),  # actual: `13 20' 2.13163e-12"`
        (("-13", "19", 0), "-13 19' 0\""),  # actual: `-13 18' 60"`
    ],
)
def test_format_float_precision(input, expected):
    assert format_degrees(Point.parse_degrees(*input)) == expected


def test_compass_directions_cover_the_full_circle():
    angles = {i * 11.25 for i in range(32)}
    assert set(ANGLE_DIRECTIONS) == set(ANGLE_DIRECTIONS_ABBR) == angles
    assert ANGLE_DIRECTIONS[180] == 'south'
    assert ANGLE_DIRECTIONS_ABBR[270] == 'W'
    assert ANGLE_DIRECTIONS[348.75] == 'north by west'
    assert ANGLE_DIRECTIONS_ABBR[348.75] == 'NbW'
