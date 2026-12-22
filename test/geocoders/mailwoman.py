from urllib.parse import parse_qs, urlparse

import pytest

from geopy.adapters import AdapterHTTPError, BaseAsyncAdapter, BaseSyncAdapter
from geopy.exc import (
    GeocoderAuthenticationFailure,
    GeocoderQueryError,
    GeocoderRateLimited,
    GeocoderTimedOut,
)
from geopy.geocoders import Mailwoman, get_geocoder_for_service
from geopy.location import Location
from geopy.point import Point
from test.geocoders.util import BaseTestGeocoder, env

SAMPLE_SEARCH_RESPONSE = {
    "type": "FeatureCollection",
    "timeStamp": "2026-12-22T00:00:00Z",
    "numberReturned": 2,
    "features": [
        {
            "type": "Feature",
            "geometry": {
                "type": "Point",
                "coordinates": [-122.0840575, 37.4219999],
            },
            "properties": {
                "display_name": (
                    "1600 Amphitheatre Parkway, Mountain View, CA 94043"
                ),
                "score": 0.98,
                "collection_id": "addresses",
                "kind": "address",
                "components": {
                    "house_number": "1600",
                    "street": "Amphitheatre Parkway",
                    "locality": "Mountain View",
                    "region": "CA",
                    "postcode": "94043",
                    "country_code": "US",
                },
            },
        },
        {
            "type": "Feature",
            "geometry": {
                "type": "Point",
                "coordinates": [-122.0838511, 37.3860517],
            },
            "properties": {
                "display_name": "Mountain View, California, United States",
                "score": 0.85,
                "collection_id": "places",
                "place_id": "wof:85922583",
                "placetype": "locality",
            },
        },
    ],
}

SAMPLE_3D_SEARCH_RESPONSE = {
    "type": "FeatureCollection",
    "numberReturned": 1,
    "features": [
        {
            "type": "Feature",
            "geometry": {
                "type": "Point",
                "coordinates": [139.767125, 35.681236, 42.5],
            },
            "properties": {
                "display_name": "Tokyo Station, Chiyoda, Tokyo",
                "score": 0.95,
                "collection_id": "spatial-id",
            },
        }
    ],
}

SAMPLE_REVERSE_RESPONSE = {
    "lat": 37.422,
    "lon": -122.084,
    "containment": "polygon",
    "hierarchy": [
        {
            "id": 85922583,
            "name": "Mountain View",
            "placetype": "locality",
            "country": "US",
            "lat": 37.386052,
            "lon": -122.083851,
            "distanceKm": 4.0,
        },
        {
            "id": 102087579,
            "name": "Santa Clara County",
            "placetype": "county",
            "country": "US",
            "lat": 37.233325,
            "lon": -121.696272,
            "distanceKm": 40.1,
        },
        {
            "id": 85688637,
            "name": "California",
            "placetype": "region",
            "country": "US",
            "lat": 37.25022,
            "lon": -119.75126,
            "distanceKm": 207.4,
        },
        {
            "id": 85633793,
            "name": "United States",
            "placetype": "country",
            "country": "US",
            "lat": 39.78373,
            "lon": -100.445882,
            "distanceKm": 1912.0,
        },
    ],
}


def _make_recording_sync_adapter(response=None, error=None):
    calls = []

    class RecordingSyncAdapter(BaseSyncAdapter):
        def get_json(self, url, *, timeout, headers):
            calls.append((url, timeout, headers))
            if error is not None:
                raise error
            return response

        def get_text(self, url, *, timeout, headers):  # pragma: no cover
            raise NotImplementedError

    return RecordingSyncAdapter, calls


def _make_recording_async_adapter(response=None, error=None):
    calls = []

    class RecordingAsyncAdapter(BaseAsyncAdapter):
        async def get_json(self, url, *, timeout, headers):
            calls.append((url, timeout, headers))
            if error is not None:
                raise error
            return response

        async def get_text(self, url, *, timeout, headers):  # pragma: no cover
            raise NotImplementedError

    return RecordingAsyncAdapter, calls


class TestMailwomanUnit:

    def test_get_geocoder_for_service(self):
        assert get_geocoder_for_service("mailwoman") is Mailwoman

    def test_init_defaults_and_options(self):
        adapter_cls, _ = _make_recording_sync_adapter()
        geocoder = Mailwoman(adapter_factory=adapter_cls)
        assert geocoder.domain == "localhost:9895"
        assert geocoder.geocode_api == "https://localhost:9895/search"
        assert geocoder.reverse_api == "https://localhost:9895/reverse"
        assert "X-API-Key" not in geocoder.headers

        custom = Mailwoman(
            domain="geocoder.example.com/",
            api_key="secret-token",
            scheme="http",
            user_agent="my_app/1.0",
            adapter_factory=adapter_cls,
        )
        assert custom.domain == "geocoder.example.com"
        assert custom.geocode_api == "http://geocoder.example.com/search"
        assert custom.reverse_api == "http://geocoder.example.com/reverse"
        assert custom.headers["X-API-Key"] == "secret-token"
        assert custom.headers["User-Agent"] == "my_app/1.0"

    def test_geocode_single(self):
        adapter_cls, calls = _make_recording_sync_adapter(SAMPLE_SEARCH_RESPONSE)
        geocoder = Mailwoman(
            domain="localhost:9895",
            scheme="http",
            api_key="test-key",
            adapter_factory=adapter_cls,
        )
        result = geocoder.geocode(
            "1600 Amphitheatre Parkway, Mountain View, CA 94043"
        )

        assert isinstance(result, Location)
        assert result.address == (
            "1600 Amphitheatre Parkway, Mountain View, CA 94043"
        )
        assert result.latitude == pytest.approx(37.4219999)
        assert result.longitude == pytest.approx(-122.0840575)
        assert result.altitude == 0.0
        assert result.raw == SAMPLE_SEARCH_RESPONSE["features"][0]

        assert len(calls) == 1
        url, _, headers = calls[0]
        parsed = urlparse(url)
        assert parsed.scheme == "http"
        assert parsed.netloc == "localhost:9895"
        assert parsed.path == "/search"
        params = parse_qs(parsed.query)
        assert params == {
            "q": ["1600 Amphitheatre Parkway, Mountain View, CA 94043"],
            "f": ["json"],
            "limit": ["1"],
        }
        assert headers["X-API-Key"] == "test-key"

    def test_geocode_multiple_and_parameters(self):
        adapter_cls, calls = _make_recording_sync_adapter(SAMPLE_SEARCH_RESPONSE)
        geocoder = Mailwoman(scheme="http", adapter_factory=adapter_cls)
        results = geocoder.geocode(
            "Mountain View",
            exactly_one=False,
            limit=5,
            bbox=[Point(37.0, -122.5), Point(38.0, -121.5)],
            include_positions=True,
            include_iso19160_4=True,
            position_preference="rooftop",
            profile="legal",
        )

        assert isinstance(results, list)
        assert len(results) == 2
        assert results[1].address == "Mountain View, California, United States"
        assert results[1].latitude == pytest.approx(37.3860517)
        assert results[1].longitude == pytest.approx(-122.0838511)

        parsed = urlparse(calls[0][0])
        params = parse_qs(parsed.query)
        assert params == {
            "q": ["Mountain View"],
            "f": ["json"],
            "limit": ["5"],
            "bbox": ["-122.5,37.0,-121.5,38.0"],
            "include_positions": ["true"],
            "include_iso19160_4": ["true"],
            "position_preference": ["rooftop"],
            "profile": ["legal"],
        }

    def test_geocode_3d_altitude_conversion(self):
        adapter_cls, _ = _make_recording_sync_adapter(SAMPLE_3D_SEARCH_RESPONSE)
        geocoder = Mailwoman(scheme="http", adapter_factory=adapter_cls)
        result = geocoder.geocode("Tokyo Station")

        assert isinstance(result, Location)
        assert result.latitude == pytest.approx(35.681236)
        assert result.longitude == pytest.approx(139.767125)
        assert result.altitude == pytest.approx(0.0425)

    def test_geocode_empty_returns_none(self):
        for payload in (None, {"type": "FeatureCollection", "features": []}):
            adapter_cls, _ = _make_recording_sync_adapter(payload)
            geocoder = Mailwoman(scheme="http", adapter_factory=adapter_cls)
            assert geocoder.geocode("nowhere") is None
            assert geocoder.geocode("nowhere", exactly_one=False) is None

    def test_reverse_single(self):
        adapter_cls, calls = _make_recording_sync_adapter(
            SAMPLE_REVERSE_RESPONSE
        )
        geocoder = Mailwoman(scheme="http", adapter_factory=adapter_cls)
        result = geocoder.reverse(Point(37.422, -122.084))

        assert isinstance(result, Location)
        assert result.address == (
            "Mountain View, Santa Clara County, California, United States"
        )
        assert result.latitude == pytest.approx(37.386052)
        assert result.longitude == pytest.approx(-122.083851)
        assert result.raw == SAMPLE_REVERSE_RESPONSE

        parsed = urlparse(calls[0][0])
        assert parsed.path == "/reverse"
        params = parse_qs(parsed.query)
        assert params == {"lat": ["37.422"], "lon": ["-122.084"]}

    def test_reverse_multiple_layers_and_limit(self):
        adapter_cls, calls = _make_recording_sync_adapter(
            SAMPLE_REVERSE_RESPONSE
        )
        geocoder = Mailwoman(scheme="http", adapter_factory=adapter_cls)
        results = geocoder.reverse(
            "37.422, -122.084",
            exactly_one=False,
            layers=["locality", "region", "country"],
            limit=3,
        )

        assert isinstance(results, list)
        assert len(results) == 4
        assert results[0].address == "Mountain View"
        assert results[0].raw == SAMPLE_REVERSE_RESPONSE["hierarchy"][0]
        assert results[2].address == "California"

        params = parse_qs(urlparse(calls[0][0]).query)
        assert params == {
            "lat": ["37.422"],
            "lon": ["-122.084"],
            "layers": ["locality,region,country"],
            "limit": ["3"],
        }

        geocoder.reverse("37.422, -122.084", layers="locality,country")
        params_str = parse_qs(urlparse(calls[1][0]).query)
        assert params_str["layers"] == ["locality,country"]

    def test_reverse_validation_and_empty(self):
        adapter_cls, _ = _make_recording_sync_adapter(
            {"lat": 0.0, "lon": 0.0, "containment": "approximate", "hierarchy": []}
        )
        geocoder = Mailwoman(scheme="http", adapter_factory=adapter_cls)

        assert geocoder.reverse((0.0, 0.0)) is None
        assert geocoder.reverse((0.0, 0.0), exactly_one=False) is None

        with pytest.raises(ValueError):
            geocoder.reverse("not a coordinate")

        with pytest.raises(ValueError):
            geocoder.reverse((37.422, -122.084), layers=123)

    @pytest.mark.parametrize(
        "status_code,expected_exc",
        [
            (400, GeocoderQueryError),
            (401, GeocoderAuthenticationFailure),
            (429, GeocoderRateLimited),
            (503, GeocoderTimedOut),
        ],
    )
    def test_http_error_mapping(self, status_code, expected_exc):
        err = AdapterHTTPError(
            "HTTP error",
            status_code=status_code,
            headers={"retry-after": "5"},
            text='{"error": "failed"}',
        )
        adapter_cls, _ = _make_recording_sync_adapter(error=err)
        geocoder = Mailwoman(scheme="http", adapter_factory=adapter_cls)
        with pytest.raises(expected_exc):
            geocoder.geocode("1600 Amphitheatre Parkway")

    async def test_async_adapter_geocode_and_reverse(self):
        search_adapter, _ = _make_recording_async_adapter(SAMPLE_SEARCH_RESPONSE)
        async with Mailwoman(
            scheme="http", adapter_factory=search_adapter
        ) as geocoder:
            result = await geocoder.geocode("Mountain View, CA")
            assert isinstance(result, Location)
            assert result.latitude == pytest.approx(37.4219999)

        reverse_adapter, _ = _make_recording_async_adapter(
            SAMPLE_REVERSE_RESPONSE
        )
        async with Mailwoman(
            scheme="http", adapter_factory=reverse_adapter
        ) as geocoder:
            rev = await geocoder.reverse(Point(37.422, -122.084))
            assert isinstance(rev, Location)
            assert "Mountain View" in rev.address


class TestMailwoman(BaseTestGeocoder):

    delta = 0.05

    @classmethod
    def make_geocoder(cls, **kwargs):
        return Mailwoman(
            domain=env["MAILWOMAN_DOMAIN"],
            api_key=env.get("MAILWOMAN_KEY"),
            **kwargs,
        )

    async def test_geocode(self):
        await self.geocode_run(
            {"query": "1600 Amphitheatre Parkway, Mountain View, CA 94043"},
            {"latitude": 37.422, "longitude": -122.084},
        )

    async def test_reverse(self):
        await self.reverse_run(
            {"query": Point(37.422, -122.084)},
            {"latitude": 37.386, "longitude": -122.084},
        )

    async def test_bbox(self):
        await self.geocode_run(
            {
                "query": "Mountain View",
                "bbox": [[37.0, -122.5], [38.0, -121.5]],
            },
            {"latitude": 37.386, "longitude": -122.084},
        )
