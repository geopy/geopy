"""Offline conversion between coordinates and full Open Location Codes."""

from typing import NamedTuple

from geopy.point import Point

try:
    from openlocationcode import openlocationcode as _olc
except ModuleNotFoundError as exc:
    if exc.name != "openlocationcode":
        raise
    _olc = None

__all__ = ("OpenLocationCodeArea", "decode", "encode")

# A ten-digit cell spans 1/8000 degree. Each of the five remaining
# digits subdivides the cell into five rows and four columns.
_LAT_SCALE = 8000 * 5 ** 5
_LON_SCALE = 8000 * 4 ** 5
_LENGTHS = (2, 4, 6, 8, 10, 11, 12, 13, 14, 15)


class OpenLocationCodeArea(NamedTuple):
    """
    The ``southwest`` and ``northeast`` corners of the cell as
    :class:`geopy.point.Point` instances, and its significant digit
    count ``code_length``.

    The south and west edges belong to the cell. The north and east
    edges belong to adjacent cells, except that the top row includes
    the North Pole. The easternmost cells retain an east edge of 180°.
    """

    southwest: Point
    northeast: Point
    code_length: int


def _require_dependency():
    if _olc is None:
        raise ImportError(
            'Open Location Codes require openlocationcode. '
            'Install it with `pip install "geopy[openlocationcode]"`.'
        )


def _cell_center(value, scale):
    # Multiplication can round a coordinate just below a grid edge up
    # to that edge. Compare the original value in degrees to decide.
    edge = round(value * scale)
    return (edge + (0.5 if value >= edge / scale else -0.5)) / scale


def _corner(lat, lon):
    # Remove rounding errors from the backend's separate grid additions.
    return Point(round(lat * _LAT_SCALE) / _LAT_SCALE,
                 round(lon * _LON_SCALE) / _LON_SCALE)


def encode(point, *, code_length=10):
    """
    Return the full Open Location Code of the cell containing ``point``.

    :param point: A :class:`geopy.point.Point`, coordinate pair, or string
        accepted by ``Point``. Altitude is ignored. Longitude 180° is
        equivalent to -180°.
    :param int code_length: Significant digits, excluding padding and the
        separator. Valid lengths are 2, 4, 6, 8 and 10 through 15.
    :raises ValueError: If the requested length is invalid.
    :rtype: str
    """
    _require_dependency()
    if not isinstance(code_length, int) or code_length not in _LENGTHS:
        raise ValueError("code_length must be 2, 4, 6, 8 or 10 to 15")

    point = Point(point)
    lat = point.latitude
    lon = -180 if point.longitude == 180 else point.longitude
    # openlocationcode 1.0.1 can round a boundary coordinate into the next
    # cell or past +90/+180. Every precision shares the finest grid, so
    # encode the center of the containing 15-digit cell exactly once.
    y = 90 - 0.5 / _LAT_SCALE if lat == 90 else _cell_center(lat, _LAT_SCALE)
    code = _olc.encode(y, _cell_center(lon, _LON_SCALE), code_length)
    sw, ne, length = decode(code)
    if (length != code_length or len(code) != max(length, 8) + 1
            or not (sw.latitude <= lat < ne.latitude or lat == ne.latitude == 90)
            or not sw.longitude <= lon < ne.longitude):
        raise ValueError("Encoder did not return the requested cell")
    return code


def decode(code):
    """
    Return the area covered by a full Open Location Code.

    :param str code: A case-insensitive full code. Digits beyond the
        fifteenth are checked for validity but add no precision.
    :raises ValueError: For malformed or short codes. Short codes require
        a reference location.
    :rtype: :class:`geopy.open_location_code.OpenLocationCodeArea`
    """
    _require_dependency()
    # The backend accepts misplaced padding such as "8F002345+".
    # Padding is only valid immediately before a final separator.
    if (not isinstance(code, str) or not code.isascii()
            or "0" in code.rstrip("+").rstrip("0") or not _olc.isFull(code)):
        raise ValueError("Expected a full Open Location Code")
    area = _olc.decode(code)
    return OpenLocationCodeArea(
        _corner(area.latitudeLo, area.longitudeLo),
        _corner(area.latitudeHi, area.longitudeHi),
        area.codeLength,
    )
