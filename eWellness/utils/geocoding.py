"""Google Geocoding API, called from the server so the key never reaches the browser.

Only the Geocoding API has to be enabled on the key. Every answer is cached for a day (search text, and coordinates
rounded to about 100 m) so repeated typing and repeated visits do not cost extra requests."""
import hashlib
import json
import logging
import re
import urllib.parse
import urllib.request

from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)

GEOCODE_URL = 'https://maps.googleapis.com/maps/api/geocode/json'
CACHE_SECONDS = 24 * 60 * 60
COUNTRY = 'IN'


def enabled():
    return bool(settings.GOOGLE_MAPS_API_KEY)


def _request(params):
    """Returns the list of results, or None when Google could not be reached or rejected the request."""
    query = {**params, 'key': settings.GOOGLE_MAPS_API_KEY, 'language': 'en'}
    try:
        with urllib.request.urlopen(f'{GEOCODE_URL}?{urllib.parse.urlencode(query)}', timeout=6) as response:
            payload = json.loads(response.read().decode())
    except Exception:
        logger.warning('Geocoding request failed', exc_info=True)
        return None
    status = payload.get('status')
    if status == 'ZERO_RESULTS':
        return []
    if status != 'OK':
        # REQUEST_DENIED, OVER_QUERY_LIMIT and similar. The message tells the owner what to fix in Google Cloud.
        logger.warning('Geocoding returned %s: %s', status, payload.get('error_message', ''))
        return None
    return payload.get('results', [])


def _cached(namespace, raw_key, params):
    key = f'geo:{namespace}:' + hashlib.sha1(raw_key.encode()).hexdigest()
    hit = cache.get(key)
    if hit is not None:
        return hit
    results = _request(params)
    if results is not None:
        cache.set(key, results, CACHE_SECONDS)
    return results or []


def short_label(result):
    """'Navrangpura, Ahmedabad' from a Google result, instead of the long formatted address."""
    parts = {}
    for component in result.get('address_components', []):
        for kind in component.get('types', []):
            parts.setdefault(kind, component.get('long_name', ''))
    area = parts.get('sublocality_level_1') or parts.get('sublocality') or parts.get('neighborhood') or parts.get('route')
    city = parts.get('locality') or parts.get('administrative_area_level_2') or parts.get('administrative_area_level_1')
    label = ', '.join(dict.fromkeys(p for p in (area, city) if p))
    if not label:
        label = ', '.join(p.strip() for p in result.get('formatted_address', '').split(',')[:2])
    return label[:120]


def pincode_of(text):
    """The 6 digit Indian pincode in what the customer typed ('380015' or '380 015'), else an empty string."""
    compact = re.sub(r'\s+', '', text or '')
    return compact if re.fullmatch(r'[1-9]\d{5}', compact) else ''


def search(text, limit=5):
    """Places matching an area, locality, landmark or pincode typed by the customer."""
    text = (text or '').strip()[:100]
    if not enabled() or len(text) < 3:
        return []
    pincode = pincode_of(text)
    if pincode:
        # The postal_code component is Google's exact pincode lookup; plain text can match a street number instead.
        results = _cached('pincode', pincode, {'components': f'postal_code:{pincode}|country:{COUNTRY}', 'region': COUNTRY.lower()})
        found = []
        for result in results[:1]:
            point = result.get('geometry', {}).get('location') or {}
            if 'lat' in point and 'lng' in point:
                place = short_label(result)
                found.append({
                    'label': f'{place} - {pincode}' if place else f'Pincode {pincode}',
                    'address': result.get('formatted_address', ''),
                    'lat': round(point['lat'], 6), 'lng': round(point['lng'], 6),
                })
        return found
    results = _cached('search', text.lower(), {'address': text, 'components': f'country:{COUNTRY}', 'region': COUNTRY.lower()})
    found = []
    for result in results[:limit]:
        point = result.get('geometry', {}).get('location') or {}
        if 'lat' not in point or 'lng' not in point:
            continue
        found.append({
            'label': short_label(result) or text, 'address': result.get('formatted_address', ''),
            'lat': round(point['lat'], 6), 'lng': round(point['lng'], 6),
        })
    return found


def reverse(lat, lng):
    """A short place name for coordinates, or an empty string when none is available."""
    if not enabled():
        return ''
    lat, lng = round(float(lat), 3), round(float(lng), 3)
    results = _cached('reverse', f'{lat},{lng}', {
        'latlng': f'{lat},{lng}', 'result_type': 'sublocality|neighborhood|locality|administrative_area_level_2'})
    return short_label(results[0]) if results else ''
