from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import pytest

from geopy.exc import GeocoderParseError
from geopy.geocoders import Addok, get_geocoder_for_service
from geopy.point import Point
from test.geocoders.base import DummyAsyncAdapter, DummySyncAdapter


def feature(label, lon, lat):
    return {
        'type': 'Feature',
        'properties': {'label': label, 'score': 0.87},
        'geometry': {'type': 'Point', 'coordinates': [lon, lat]},
    }


@pytest.fixture
def geocoder():
    return Addok('example.org:8080/addresses/', scheme='http', timeout=4,
                 user_agent='addok-test', adapter_factory=DummySyncAdapter)


def test_geocode(geocoder):
    assert get_geocoder_for_service('Addok') is Addok
    first = feature('Allée des Étoiles', 2.5, 46.5)
    second = feature('Place des Lumières', -2, 45)
    with patch.object(geocoder.adapter, 'get_json') as request:
        request.return_value = {'features': [first, second]}
        result = geocoder.geocode('Étoiles & Lune', exactly_one=False, limit=2,
                                  autocomplete=False, location_bias=Point(46, -2, 7),
                                  featuretype=['street', 'city'], postcode='01234',
                                  timeout=9)

    (url,), kwargs = request.call_args
    parts = urlsplit(url)
    assert (parts.scheme, parts.netloc, parts.path) == (
        'http', 'example.org:8080', '/addresses/search/'
    )
    assert parse_qs(parts.query) == {
        'q': ['Étoiles & Lune'], 'limit': ['2'], 'autocomplete': ['0'],
        'lat': ['46.0'], 'lon': ['-2.0'], 'type': ['street', 'city'],
        'postcode': ['01234'],
    }
    assert kwargs['timeout'] == 9
    assert kwargs['headers']['User-Agent'] == 'addok-test'
    assert [loc.raw for loc in result] == [first, second]
    assert result[0].address == 'Allée des Étoiles'
    assert result[0].point == Point(46.5, 2.5)


def test_reverse(geocoder):
    first = feature('Place des Lumières', 4.5, 46.5)
    with patch.object(geocoder.adapter, 'get_json') as request:
        request.return_value = {'features': [first, feature('Other', 5, 46)]}
        result = geocoder.reverse('46.5, 4.5', limit=3, featuretype='street',
                                  postcode=['01234', '01235'])

    (url,), kwargs = request.call_args
    parts = urlsplit(url)
    assert parts.path == '/addresses/reverse/'
    assert parse_qs(parts.query) == {
        'lat': ['46.5'], 'lon': ['4.5'], 'limit': ['1'],
        'type': ['street'], 'postcode': ['01234', '01235'],
    }
    assert kwargs['timeout'] == 4
    assert result.raw == first
    assert result.point == Point(46.5, 4.5)


@pytest.mark.parametrize('exactly_one', [True, False])
def test_no_results(geocoder, exactly_one):
    with patch.object(geocoder.adapter, 'get_json') as request:
        request.return_value = {'features': []}
        assert geocoder.geocode('Unknown', exactly_one=exactly_one) is None
        query = parse_qs(urlsplit(request.call_args.args[0]).query)
        assert query == ({'q': ['Unknown'], 'limit': ['1']} if exactly_one
                         else {'q': ['Unknown']})
        assert geocoder.reverse((46, 4), exactly_one=exactly_one) is None


@pytest.mark.parametrize('response', [
    [],
    {'features': {}},
    {'features': [{'geometry': {'coordinates': [2]}}]},
    {'features': [feature('Invalid', 2, None)]},
    {'features': [feature(None, 2, 3)]},
])
def test_malformed_response(geocoder, response):
    with patch.object(geocoder.adapter, 'get_json') as request:
        request.return_value = response
        with pytest.raises(GeocoderParseError):
            geocoder.geocode('Invalid')


async def test_reverse_async():
    geocoder = Addok('example.org', adapter_factory=DummyAsyncAdapter)
    with patch.object(geocoder.adapter, 'get_json') as request:
        request.return_value = {
            'features': [feature('First', 5, 46), feature('Second', 4, 47)],
        }
        results = await geocoder.reverse((46, 5), exactly_one=False, limit=2)
    assert [loc.address for loc in results] == ['First', 'Second']
    assert parse_qs(urlsplit(request.call_args.args[0]).query)['limit'] == ['2']
