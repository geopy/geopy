from functools import partial
from urllib.parse import urlencode

from geopy.exc import GeocoderParseError
from geopy.geocoders.base import DEFAULT_SENTINEL, Geocoder
from geopy.location import Location
from geopy.util import logger

__all__ = ("Addok", )


class Addok(Geocoder):
    """Geocoder for a self-hosted Addok instance.

    Addok is open source software. Choose the server to query and consult
    its operator for terms of use and data attribution requirements.

    HTTP API:
        https://addok.readthedocs.io/en/latest/api/

    Project and license:
        https://github.com/addok/addok

    For example, to query a local instance::

        geocoder = Addok("localhost:7878", scheme="http")
        location = geocoder.geocode("Allée des Étoiles")
    """

    geocode_path = '/search/'
    reverse_path = '/reverse/'

    def __init__(
            self,
            domain,
            *,
            scheme=None,
            timeout=DEFAULT_SENTINEL,
            proxies=DEFAULT_SENTINEL,
            user_agent=None,
            ssl_context=DEFAULT_SENTINEL,
            adapter_factory=None
    ):
        """
        :param str domain: Host of the Addok instance, optionally including
            the port and a path prefix, without the scheme.

        :param str scheme:
            See :attr:`geopy.geocoders.options.default_scheme`.

        :param int timeout:
            See :attr:`geopy.geocoders.options.default_timeout`.

        :param dict proxies:
            See :attr:`geopy.geocoders.options.default_proxies`.

        :param str user_agent:
            See :attr:`geopy.geocoders.options.default_user_agent`.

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
        self.domain = domain.strip('/')
        base_url = '%s://%s' % (self.scheme, self.domain)
        self.geocode_api = base_url + self.geocode_path
        self.reverse_api = base_url + self.reverse_path

    def geocode(
            self,
            query,
            *,
            exactly_one=True,
            timeout=DEFAULT_SENTINEL,
            limit=None,
            autocomplete=None,
            location_bias=None,
            featuretype=None,
            postcode=None
    ):
        """
        Find an address on the configured Addok server.

        :param str query: Address or search text.

        :param bool exactly_one: Return one result or a list of results.

        :param int timeout: Override the instance timeout in seconds.

        :param int limit: Maximum number of results. Set to one when
            ``exactly_one=True``. Otherwise the server default applies
            if omitted.

        :param bool autocomplete: Enable or disable completion of the last
            word. Leave unset to use the server default.

        :param location_bias: Prefer results close to these coordinates.
        :type location_bias: :class:`geopy.point.Point`, list or tuple of
            ``(latitude, longitude)``, or a string such as ``"46.5, 4.5"``.

        :param featuretype: Filter by feature type, e.g. ``'street'``.
            Available types and filters depend on the server configuration.
        :type featuretype: str or list of str

        :param postcode: Filter by postal code, if supported by the server.
        :type postcode: str or list of str

        :rtype: ``None``, :class:`geopy.location.Location` or a list of them, if
            ``exactly_one=False``.
        """
        params = {'q': query}
        if autocomplete is not None:
            params['autocomplete'] = int(autocomplete)
        if location_bias is not None:
            params.update(self._coordinates(location_bias))

        return self._request(self.geocode_api, params, exactly_one, timeout,
                             limit, featuretype, postcode)

    def reverse(
            self,
            query,
            *,
            exactly_one=True,
            timeout=DEFAULT_SENTINEL,
            limit=None,
            featuretype=None,
            postcode=None
    ):
        """
        Find addresses near a point.

        :param query: Coordinates for the reverse search.
        :type query: :class:`geopy.point.Point`, list or tuple of
            ``(latitude, longitude)``, or a string such as ``"46.5, 4.5"``.

        :param bool exactly_one: Return one result or a list of results.

        :param int timeout: Override the instance timeout in seconds.

        :param int limit: Maximum number of results. Set to one when
            ``exactly_one=True``. Request a larger limit explicitly for a
            server which defaults to one reverse result.

        :param featuretype: Filter by feature type, if supported by the server.
        :type featuretype: str or list of str

        :param postcode: Filter by postal code, if supported by the server.
        :type postcode: str or list of str

        :rtype: ``None``, :class:`geopy.location.Location` or a list of them, if
            ``exactly_one=False``.
        """
        params = self._coordinates(query)
        return self._request(self.reverse_api, params, exactly_one, timeout,
                             limit, featuretype, postcode)

    def _coordinates(self, point):
        lat, lon = self._coerce_point_to_string(point).split(',')
        return {'lat': lat, 'lon': lon}

    def _request(self, api, params, exactly_one, timeout, limit, featuretype, postcode):
        if exactly_one or limit is not None:
            params['limit'] = 1 if exactly_one else limit
        if featuretype is not None:
            params['type'] = featuretype
        if postcode is not None:
            params['postcode'] = postcode

        url = '?'.join((api, urlencode(params, doseq=True)))
        logger.debug("%s: %s", self.__class__.__name__, url)
        callback = partial(self._parse_json, exactly_one=exactly_one)
        return self._call_geocoder(url, callback, timeout=timeout)

    def _parse_json(self, response, exactly_one):
        features = response.get('features') if isinstance(response, dict) else None
        if not isinstance(features, list):
            raise GeocoderParseError("Invalid Addok feature collection")
        if not features:
            return None
        if exactly_one:
            return self._parse_feature(features[0])
        return [self._parse_feature(feature) for feature in features]

    def _parse_feature(self, feature):
        try:
            coordinates = feature['geometry']['coordinates']
            label = feature['properties']['label']
            if not isinstance(coordinates, list) or not isinstance(label, str):
                raise GeocoderParseError("Invalid Addok feature")
            lon, lat = coordinates[:2]
            return Location(label, (float(lat), float(lon)), feature)
        except (KeyError, TypeError, ValueError, OverflowError) as error:
            raise GeocoderParseError("Invalid Addok feature") from error
