from unittest.mock import patch

import pytest

from geopy import open_location_code as olc
from geopy.point import Point


def test_missing_dependency(monkeypatch):
    monkeypatch.setattr(olc, "_olc", None)
    with pytest.raises(ImportError, match=r"geopy\[openlocationcode\]"):
        olc.encode((0, 0))
    with pytest.raises(ImportError, match=r"geopy\[openlocationcode\]"):
        olc.decode("6FG22222+22")


@pytest.mark.skipif(olc._olc is None, reason="openlocationcode is not installed")
class TestOpenLocationCode:

    def test_encode(self):
        point = Point(47.36559, 8.524997, 1)
        assert olc.encode(point) == "8FVC9G8F+6X"
        assert olc.encode("47.36559, 8.524997", code_length=11) == "8FVC9G8F+6XQ"
        assert olc.encode((47.36559, 8.524997), code_length=4) == "8FVC0000+"

    def test_decode(self):
        area = olc.decode("8fvc9g8f+6x")
        assert area.southwest == Point(47.3655, 8.524875)
        assert area.northeast == Point(47.365625, 8.525)
        assert area.code_length == 10
        assert olc.decode("8FVC0000+") == (Point(47, 8), Point(48, 9), 4)

    def test_extra_digits(self):
        code = "8FVC9G8F+6XQ2222"
        assert olc.decode(code + "X") == olc.decode(code)
        with pytest.raises(ValueError):
            olc.decode(code + "!")

    def test_antimeridian(self):
        # The float immediately west of 180 belongs in the last eastern cell.
        code = olc.encode((12.34, 179.99999999999997))
        assert code == "7V4X8XRX+2X"
        assert olc.decode(code).northeast.longitude == 180
        for lon in (-540, -180, 180, 540):
            assert olc.encode((12.34, lon)) == "724282R2+22"

    @pytest.mark.parametrize("length", [2, 4, 6, 8, 10, 11, 12, 13, 14, 15])
    def test_boundaries(self, length):
        for lat, lon in [
            (-90, -180), (90, 0), (89.99999999999999, 179.99999999999997),
            (-1e-15, -1e-15), (0, 0), (0.000125, 0.000125),
        ]:
            code = olc.encode((lat, lon), code_length=length)
            sw, ne, precision = olc.decode(code)
            assert precision == length
            assert sw.latitude <= lat < ne.latitude or lat == ne.latitude == 90
            assert sw.longitude <= lon < ne.longitude
            assert olc.encode(sw, code_length=length) == code

    @pytest.mark.parametrize("length", [True, 0, 1, 3, 5, 7, 9, 16, 10.0, "10", None])
    def test_invalid_length(self, length):
        with pytest.raises(ValueError, match="code_length"):
            olc.encode((0, 0), code_length=length)

    def test_invalid_point(self):
        with pytest.warns(UserWarning), pytest.raises(ValueError):
            olc.encode((90.1, 0))
        with pytest.raises(ValueError):
            olc.encode((0, float("nan")))

    @pytest.mark.parametrize(
        "code",
        [None, b"8FVC9G8F+6X", "", "9G8F+6X", "+", "8F002345+", "8FVC0000+22",
         "8FVC9G8F+6", "XXXXXXXX+XX", "8FVC9G8F+6!"],
    )
    def test_invalid_code(self, code):
        with pytest.raises(ValueError):
            olc.decode(code)

    @pytest.mark.parametrize("bad_code", ["?", "6FG22222+22", "7H000000+"])
    def test_incorrect_encoder_result(self, bad_code):
        with patch.object(olc._olc, "encode", return_value=bad_code) as encode:
            with pytest.raises(ValueError):
                olc.encode((12.34, 56.78))
        encode.assert_called_once()
