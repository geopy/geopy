import collections.abc
from functools import partial
from urllib.parse import urlencode

from geopy.geocoders.base import DEFAULT_SENTINEL, Geocoder
from geopy.location import Location
from geopy.util import logger

__all__ = ("Mailwoman",)


class Mailwoman(Geocoder):
    """Mailwoman geocoder.

    Mailwoman is a calibrated, retrieval-augmented postal-address parser and
    geocoder that resolves addresses against open gazetteer and address-point
    layers via an HTTP and OGC API server (``mailwoman serve``).

    Documentation at:
        https://mailwoman.post
        https://github.com/sister-software/mailwoman

    License and terms of service at:
        https://github.com/sister-software/mailwoman#license
        https://mailwoman.post/privacy
    """

    geocode_path = '/search'
    reverse_path = '/reverse'

    def __init__(
            self,
            domain='localhost:9895',
            api_key=None,
            *,
            timeout=DEFAULT_SENTINEL,
            proxies=DEFAULT_SENTINEL,
            user_agent=None,
            scheme=None,
            ssl_context=DEFAULT_SENTINEL,
            adapter_factory=None
    ):
        """
        :param str domain: Domain (and optional port) where the target
            Mailwoman API server is hosted. Defaults to ``'localhost:9895'``
            (the default port of ``mailwoman serve``).

        :param str api_key: Optional API key sent in the ``X-API-Key`` request
            header when authenticating against a protected Mailwoman server.

        :param int timeout:
            See :attr:`geopy.geocoders.options.default_timeout`.

        :param dict proxies:
            See :attr:`geopy.geocoders.options.default_proxies`.

        :param str user_agent:
            See :attr:`geopy.geocoders.options.default_user_agent`.

        :param str scheme:
            See :attr:`geopy.geocoders.options.default_scheme`.
            Pass ``'http'`` when connecting to a local ``mailwoman serve``
            instance without TLS.

        :type ssl_context: :class:`ssl.SSLContext`
        :param ssl_context:
            See :attr:`geopy.geocoders.options.default_ssl_context`.

        :param callable adapter_factory:
            See :attr:`geopy.geocoders.options.default_adapter_factory`.
        """
        super().__init__(
            scheme=scheme,
            timeout=timeout,
            proxies=proxies,
            user_agent=user_agent,
            ssl_context=ssl_context,
            adapter_factory=adapter_factory,
        )

        self.api_key = api_key
        if self.api_key:
            self.headers['X-API-Key'] = self.api_key
        self.domain = domain.strip('/')

        self.geocode_api = (
            '%s://%s%s' % (self.scheme, self.domain, self.geocode_path)
        )
        self.reverse_api = (
            '%s://%s%s' % (self.scheme, self.domain, self.reverse_path)
        )

    def geocode(
            self,
            query,
            *,
            exactly_one=True,
            timeout=DEFAULT_SENTINEL,
            limit=None,
            bbox=None,
            include_positions=False,
            include_iso19160_4=False,
            position_preference=None,
            profile=None
    ):
        """
        Return a location point by address.

        :param str query: The address or query you wish to geocode.

        :param bool exactly_one: Return one result or a list of results, if
            available.

        :param int timeout: Time, in seconds, to wait for the geocoding service
            to respond before raising a :class:`geopy.exc.GeocoderTimedOut`
            exception. Set this only if you wish to override, on this call
            only, the value set during the geocoder's initialization.

        :param int limit: Maximum number of results to return (1 to 50).
            Reset to ``1`` when ``exactly_one`` is ``True``.

        :type bbox: list or tuple of 2 items of :class:`geopy.point.Point` or
            ``(latitude, longitude)`` or ``"%(latitude)s, %(longitude)s"``.
        :param bbox: Bounding box to restrict search results within.
            Example: ``[Point(22, 180), Point(-22, -180)]``.

        :param bool include_positions: Include ranked address-point candidate
            positions in each returned feature's ``properties``.

        :param bool include_iso19160_4: Include ISO 19160-4 / UPU S42
            delivery-point address elements under ``properties['iso19160_4']``.

        :param str position_preference: Preferred address-point placement
            class (e.g. ``'entrance'``, ``'rooftop'``, ``'parcel'``,
            ``'access'``).

        :param str profile: Response profile (e.g. ``'functional'`` or
            ``'legal'``).

        :rtype: ``None``, :class:`geopy.location.Location` or a list of them, if
            ``exactly_one=False``.
        """
        params = {
            'q': query,
            'f': 'json',
        }
        if limit is not None:
            params['limit'] = int(limit)
        if exactly_one:
            params['limit'] = 1
        if bbox:
            params['bbox'] = self._format_bounding_box(
                bbox, "%(lon1)s,%(lat1)s,%(lon2)s,%(lat2)s"
            )
        if include_positions:
            params['include_positions'] = 'true'
        if include_iso19160_4:
            params['include_iso19160_4'] = 'true'
        if position_preference:
            params['position_preference'] = position_preference
        if profile:
            params['profile'] = profile

        url = "?".join((self.geocode_api, urlencode(params)))
        logger.debug("%s.geocode: %s", self.__class__.__name__, url)
        callback = partial(self._parse_search_json, exactly_one=exactly_one)
        return self._call_geocoder(url, callback, timeout=timeout)

    def reverse(
            self,
            query,
            *,
            exactly_one=True,
            timeout=DEFAULT_SENTINEL,
            layers=None,
            limit=None
    ):
        """
        Return an address by location point.

        :param query: The coordinates for which you wish to obtain the
            containing administrative hierarchy.
        :type query: :class:`geopy.point.Point`, list or tuple of ``(latitude,
            longitude)``, or string as ``"%(latitude)s, %(longitude)s"``.

        :param bool exactly_one: Return one :class:`geopy.location.Location`
            summarizing the administrative hierarchy (with the deepest place's
            coordinates and full response in ``raw``), or a deepest-first list
            of :class:`geopy.location.Location` objects for each hierarchy
            entry.

        :param int timeout: Time, in seconds, to wait for the geocoding service
            to respond before raising a :class:`geopy.exc.GeocoderTimedOut`
            exception. Set this only if you wish to override, on this call
            only, the value set during the geocoder's initialization.

        :type layers: str or iterable of str
        :param layers: Restrict the returned hierarchy to these Who's On First
            placetypes, such as ``'locality,region,country'`` or
            ``['locality', 'region', 'country']``.

        :param int limit: Maximum number of hierarchy entries to return,
            deepest-first (1 to 64).

        :rtype: ``None``, :class:`geopy.location.Location` or a list of them, if
            ``exactly_one=False``.
        """
        try:
            lat, lon = self._coerce_point_to_string(query).split(',')
        except ValueError:
            raise ValueError("Must be a coordinate pair or Point")

        params = {
            'lat': lat,
            'lon': lon,
        }
        if layers:
            if isinstance(layers, str):
                params['layers'] = layers
            elif isinstance(layers, collections.abc.Iterable):
                params['layers'] = ','.join(layers)
            else:
                raise ValueError(
                    "layers must be a string or an iterable of strings"
                )
        if limit is not None:
            params['limit'] = int(limit)

        url = "?".join((self.reverse_api, urlencode(params)))
        logger.debug("%s.reverse: %s", self.__class__.__name__, url)
        callback = partial(self._parse_reverse_json, exactly_one=exactly_one)
        return self._call_geocoder(url, callback, timeout=timeout)

    def _parse_feature(self, feature):
        coords = feature.get('geometry', {}).get('coordinates', [])
        longitude = float(coords[0])
        latitude = float(coords[1])
        if len(coords) >= 3 and coords[2] is not None:
            # GeoJSON / Mailwoman altitude_m is in meters; geopy Point uses km.
            point = (latitude, longitude, float(coords[2]) / 1000.0)
        else:
            point = (latitude, longitude)
        properties = feature.get('properties') or {}
        address = properties.get('display_name') or ''
        return Location(address, point, feature)

    def _parse_search_json(self, response, exactly_one=True):
        if response is None:
            return None
        features = response.get('features')
        if not features:
            return None
        if exactly_one:
            return self._parse_feature(features[0])
        return [self._parse_feature(feature) for feature in features]

    def _parse_reverse_json(self, response, exactly_one=True):
        if response is None:
            return None
        hierarchy = response.get('hierarchy')
        if not hierarchy:
            return None
        if exactly_one:
            deepest = hierarchy[0]
            names = [place['name'] for place in hierarchy if place.get('name')]
            address = ', '.join(names)
            latitude = (
                float(deepest['lat'])
                if deepest.get('lat') is not None
                else float(response['lat'])
            )
            longitude = (
                float(deepest['lon'])
                if deepest.get('lon') is not None
                else float(response['lon'])
            )
            return Location(address, (latitude, longitude), response)
        return [
            Location(
                place.get('name') or '',
                (float(place['lat']), float(place['lon'])),
                place,
            )
            for place in hierarchy
        ]
