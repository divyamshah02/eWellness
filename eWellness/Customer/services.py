import math
import re
from decimal import Decimal

from django.core.cache import cache
from django.db.models import Min, Q
from django.templatetags.static import static
from django.urls import reverse
from django.utils import timezone

from Appointment.models import Appointment, RescheduleRequest
from Catalog.models import VendorService
from Core.models import PlatformSetting, ServiceCategory
from Events.models import Event, EventRegistration
from Payment.models import PaymentLink
from utils import geocoding
from utils.exceptions import ServiceError
from Vendor.models import Vendor

SESSION_LOCATION_KEY = 'ew_location'
AREAS_CACHE_KEY = 'customer:service-areas'
AREAS_CACHE_SECONDS = 300
# A care center area this close to the customer is good enough to name their position when Google is not set up.
AREA_LABEL_RADIUS_KM = 5

UPCOMING_STATUSES = ['pending_payment', 'awaiting_vendor', 'confirmed', 'reschedule_pending']

COVER_BY_VENDOR_CATEGORY = {
    'hospital': 'hospital',
    'clinic': 'clinic',
    'diagnostic_centre': 'diagnostic_centre',
    'dental_clinic': 'dental_clinic',
    'eye_care_centre': 'eye_care_centre',
}
BANNER_BY_EVENT_TYPE = {'yoga': 'yoga', 'webinar': 'webinar'}


def haversine_km(lat1, lng1, lat2, lng2):
    radius = 6371.0
    d_lat = math.radians(lat2 - lat1)
    d_lng = math.radians(lng2 - lng1)
    a = math.sin(d_lat / 2) ** 2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(d_lng / 2) ** 2
    return radius * 2 * math.asin(math.sqrt(a))


# ---------------------------------------------------------------- location (kept in the session)

def _area_directory():
    """Every area that has live care centers, built from the care centers themselves: no hard coded city list.

    A care center's area is its landmark, else its second address line, else its city. The position of an area is the
    average of its care centers."""
    cached = cache.get(AREAS_CACHE_KEY)
    if cached is not None:
        return cached
    rows = (Vendor.objects.filter(active=True, approval_status='approved', latitude__isnull=False, longitude__isnull=False)
            .values_list('latitude', 'longitude', 'landmark', 'address_line2', 'city', 'pincode'))
    groups = {}
    for lat, lng, landmark, line2, city, pincode in rows:
        city = (city or '').strip()
        name = (landmark or line2 or city or '').strip()
        if not name:
            continue
        group = groups.setdefault((name.lower(), city.lower()), {
            'name': name, 'city': city, 'lat': 0.0, 'lng': 0.0, 'count': 0, 'pincodes': set()})
        group['lat'] += float(lat)
        group['lng'] += float(lng)
        group['count'] += 1
        if pincode:
            group['pincodes'].add(pincode.strip())
    areas = []
    for group in groups.values():
        same = group['city'].lower() == group['name'].lower() or not group['city']
        areas.append({
            'name': group['name'], 'city': group['city'], 'label': group['name'] if same else f"{group['name']}, {group['city']}",
            'lat': round(group['lat'] / group['count'], 6), 'lng': round(group['lng'] / group['count'], 6),
            'count': group['count'], 'pincodes': sorted(group['pincodes']),
        })
    areas.sort(key=lambda a: (-a['count'], a['label'].lower()))
    cache.set(AREAS_CACHE_KEY, areas, AREAS_CACHE_SECONDS)
    return areas


def service_areas(limit=12):
    """The quick picks on the location sheet: the busiest areas that have care centers."""
    return [{k: v for k, v in a.items() if k != 'pincodes'} for a in _area_directory()[:limit]]


def search_places(text):
    """Places for the search box on the location sheet.

    Areas that have care centers are matched from our own data (name, city or pincode), so it works without Google.
    When a Google key is set, real places from the Geocoding API are added below them."""
    text = (text or '').strip()[:100]
    enabled = geocoding.enabled()
    if len(text) < 2:
        return {'results': [], 'google_enabled': enabled}
    needle = text.lower()
    digits = re.sub(r'\s+', '', text)
    by_pincode = digits.isdigit()
    results = []
    if not by_pincode or len(digits) >= 3:
        for area in _area_directory():
            matched_pins = [p for p in area['pincodes'] if p.startswith(digits)] if by_pincode else []
            if by_pincode and not matched_pins:
                continue
            if not by_pincode and needle not in area['label'].lower():
                continue
            count = f"{area['count']} care center{'s' if area['count'] != 1 else ''} here"
            results.append({
                'label': area['label'], 'address': f"{matched_pins[0]} - {count}" if matched_pins else count,
                'lat': area['lat'], 'lng': area['lng'], 'source': 'area'})
            if len(results) >= 4:
                break
    seen = {r['label'].lower() for r in results}
    # A half typed pincode is not worth a Google request; ask once all 6 digits are in.
    ask_google = not by_pincode or bool(geocoding.pincode_of(text))
    for place in (geocoding.search(text) if ask_google else []):
        if place['label'].lower() not in seen:
            seen.add(place['label'].lower())
            results.append({**place, 'source': 'search'})
    return {'results': results[:8], 'google_enabled': enabled}


def label_for_coordinates(lat, lng):
    """A readable name for a pin. Google when it is set up, else the closest area with care centers, else a plain label."""
    label = geocoding.reverse(lat, lng)
    if label:
        return label
    areas = _area_directory()
    if areas:
        nearest = min(areas, key=lambda a: haversine_km(lat, lng, a['lat'], a['lng']))
        if haversine_km(lat, lng, nearest['lat'], nearest['lng']) <= AREA_LABEL_RADIUS_KM:
            return nearest['label']
    return 'Current location'


def get_session_location(request):
    return request.session.get(SESSION_LOCATION_KEY)


def save_session_location(request, lat, lng, label='', source='gps'):
    location = {
        'lat': round(float(lat), 6),
        'lng': round(float(lng), 6),
        'label': (label or '').strip() or label_for_coordinates(lat, lng),
        'source': source,
    }
    request.session[SESSION_LOCATION_KEY] = location
    return location


# ---------------------------------------------------------------- serializers

def _money(value):
    if value is None:
        return None
    value = Decimal(value)
    return int(value) if value == value.to_integral_value() else float(value)


def category_href(category):
    """Where a home tile leads: the care center search, a coming soon page, or the events page."""
    if category.kind == category.KIND_COMING_SOON:
        return reverse('customer-coming-soon', kwargs={'code': category.code})
    if category.kind == category.KIND_EVENTS:
        return f"{reverse('customer-events')}?group={category.events_group}" if category.events_group else reverse('customer-events')
    return f"{reverse('customer-nearby')}?category={category.code}"


def serialize_category(category):
    return {
        'id': category.id,
        'code': category.code,
        'name': category.name,
        'description': category.short_description,
        'icon': category.icon,
        'is_bookable': category.is_bookable,
        'kind': category.kind,
        'href': category_href(category),
    }


def serialize_vendor(vendor, origin=None):
    distance = None
    if origin and vendor.latitude is not None and vendor.longitude is not None:
        distance = round(haversine_km(origin[0], origin[1], float(vendor.latitude), float(vendor.longitude)), 1)
    cover_key = COVER_BY_VENDOR_CATEGORY.get(vendor.category, 'clinic')
    min_price = getattr(vendor, 'min_price', None)
    return {
        'id': vendor.id,
        'name': vendor.name,
        'category': vendor.category,
        'category_label': vendor.get_category_display(),
        'area': vendor.landmark or vendor.address_line2 or vendor.city,
        'city': vendor.city,
        'distance_km': distance,
        'min_price': _money(min_price),
        'is_ipd_hospital': vendor.is_ipd_hospital,
        'emergency_available': vendor.emergency_available,
        'cashless_available': vendor.cashless_available,
        'accreditations': vendor.accreditations,
        'cover': static(f'img/covers/{cover_key}.png'),
        'service_categories': [{'code': c.code, 'name': c.name} for c in vendor.service_categories.all()],
    }


def serialize_doctor(service):
    """Doctor details and the consultation a doctor belongs to, or None for an ordinary test."""
    if not service.parent_id:
        return None
    return {
        'name': service.doctor_name or service.name, 'qualification': service.doctor_qualification,
        'experience_years': service.doctor_experience_years, 'registration_no': service.doctor_registration_no,
        'languages': service.doctor_languages, 'about': service.description,
        'group_id': service.parent_id, 'group_name': service.parent.name,
        'group_description': service.parent.description,
    }


def serialize_service(service, origin=None):
    vendor = service.vendor
    distance = None
    if origin and vendor.latitude is not None and vendor.longitude is not None:
        distance = round(haversine_km(origin[0], origin[1], float(vendor.latitude), float(vendor.longitude)), 1)
    price = service.customer_price
    discount = 0
    if service.mrp and price and service.mrp > price:
        discount = int(round((service.mrp - price) / service.mrp * 100))
    return {
        'id': service.id,
        'name': service.display_name,
        'doctor': serialize_doctor(service),
        'service_type': service.service_type,
        'service_type_label': service.get_service_type_display(),
        'vendor_id': vendor.id,
        'vendor_name': vendor.name,
        'area': vendor.landmark or vendor.address_line2 or vendor.city,
        'distance_km': distance,
        'mrp': _money(service.mrp) if discount else None,
        'price': _money(price),
        'gst_percent': float(service.gst_percent or 0),
        'discount_percent': discount,
        'fasting_required': service.fasting_required,
        'home_collection': service.home_collection_available,
        'report_tat_hours': service.report_tat_hours,
        'category': service.service_category.name,
        'is_featured': service.is_featured,
    }


def serialize_event(event):
    start = timezone.localtime(event.start_datetime)
    banner_key = BANNER_BY_EVENT_TYPE.get(event.event_type, 'health_camp')
    return {
        'id': event.id,
        'title': event.title,
        'event_type': event.event_type,
        'event_type_label': event.get_event_type_display(),
        'mode': event.mode,
        'mode_label': event.get_mode_display(),
        'day': start.strftime('%d'),
        'month': start.strftime('%b').upper(),
        'weekday': start.strftime('%a'),
        'time': start.strftime('%I:%M %p').lstrip('0'),
        'venue': event.venue_name or ('Online' if event.mode == 'online' else event.city),
        'city': event.city,
        'is_paid': event.is_paid,
        'price': _money(event.price) if event.is_paid else 0,
        'payable_amount': _money(event.payable_amount) if event.is_paid else 0,
        'gst_percent': _money(event.gst_percent) if event.is_paid else 0,
        'price_includes_gst': event.price_includes_gst,
        'short_description': event.short_description,
        'speaker_name': event.speaker_name,
        'seats_left': event.seats_left,
        'open': event.is_open_for_registration,
        'capacity': event.capacity,
        'banner': static(f'img/events/{banner_key}.png'),
    }


def serialize_appointment(appointment):
    return {
        'id': appointment.id,
        'reference': appointment.reference_number,
        'vendor_name': appointment.vendor.name,
        'service_category': appointment.service_category.name,
        'patient_name': appointment.patient_name,
        'date': appointment.scheduled_date.isoformat(),
        'day': appointment.scheduled_date.strftime('%d'),
        'month': appointment.scheduled_date.strftime('%b').upper(),
        'weekday': appointment.scheduled_date.strftime('%A'),
        'time': appointment.start_time.strftime('%I:%M %p').lstrip('0'),
        'status': appointment.status,
        'status_label': appointment.get_status_display(),
  'needs_payment': appointment.status == 'pending_payment',
  }


def _short_time(value):
    return value.strftime('%I:%M %p').lstrip('0')


def customer_pending_approvals(user):
    """Times a partner proposed that the customer still has to accept or decline."""
    rows = (
        RescheduleRequest.objects
        .filter(appointment__customer=user, appointment__status=Appointment.STATUS_RESCHEDULE_PENDING,
                status=RescheduleRequest.STATUS_PENDING, requested_by_role='vendor')
        .select_related('appointment', 'appointment__vendor', 'appointment__service_category')
        .order_by('-created_at')
    )
    seen, result = set(), []
    for row in rows:
        if row.appointment_id in seen:
            continue
        seen.add(row.appointment_id)
        item = serialize_appointment(row.appointment)
        item.update({
            'old_label': f'{row.old_date:%a, %d %b} at {_short_time(row.old_start_time)}',
            'new_label': f'{row.new_date:%a, %d %b} at {_short_time(row.new_start_time)}',
            'reason': row.reason,
        })
        result.append(item)
    return result


# ---------------------------------------------------------------- queries

def _live_vendors():
    live_service = Q(services__status='approved', services__active=True, services__is_group=False) & (
        Q(services__parent__isnull=True) | Q(services__parent__status='approved', services__parent__active=True))
    return (
        Vendor.objects.filter(active=True, approval_status='approved')
        .exclude(latitude__isnull=True).exclude(longitude__isnull=True)
        .annotate(min_price=Min('services__customer_price', filter=live_service))
        .prefetch_related('service_categories')
    )


def nearby_vendors(origin, radius_km, limit=None, category_code=None):
    lat, lng = origin
    lat_delta = radius_km / 111.0
    lng_delta = radius_km / (111.0 * max(math.cos(math.radians(lat)), 0.2))
    queryset = _live_vendors().filter(
        latitude__gte=lat - lat_delta, latitude__lte=lat + lat_delta,
        longitude__gte=lng - lng_delta, longitude__lte=lng + lng_delta,
    )
    if category_code:
        queryset = queryset.filter(service_categories__code=category_code)

    ranked = []
    for vendor in queryset:
        distance = haversine_km(lat, lng, float(vendor.latitude), float(vendor.longitude))
        if distance <= radius_km:
            ranked.append((distance, vendor))
    ranked.sort(key=lambda pair: (pair[0], pair[1].display_order))
    vendors = [vendor for _, vendor in ranked]
    return vendors[:limit] if limit else vendors


def customer_refunds(user):
    """Cancelled bookings that had a payment, with where each refund stands, newest first."""
    from Payment.refunds import refund_summary

    rows = (Appointment.objects.filter(customer=user, status=Appointment.STATUS_CANCELLED, amount_paid__gt=0)
            .select_related('vendor').prefetch_related('refunds').order_by('-cancelled_at', '-id')[:20])
    result = []
    for a in rows:
        summary = refund_summary(a)
        result.append({
            'id': a.id, 'reference': a.reference_number, 'vendor_name': a.vendor.name,
            'cancelled_on': timezone.localtime(a.cancelled_at).strftime('%d %b %Y') if a.cancelled_at else '',
            'paid': _money(a.amount_paid), 'charge': _money(summary['charge']), 'amount': _money(summary['amount']),
            'state': summary['state'], 'label': summary['label'], 'transaction_ref': summary['reference'],
            'completed_on': timezone.localtime(summary['completed_at']).strftime('%d %b %Y') if summary['completed_at'] else '',
        })
    return result


def serialize_profile(user):
    config = PlatformSetting.get_solo()
    counts = Appointment.objects.filter(customer=user)
    return {
        'refunds': customer_refunds(user),
        'first_name': user.first_name, 'last_name': user.last_name, 'full_name': user.full_name,
        'email': user.email, 'mobile': user.contact_number, 'customer_id': user.user_id,
        'initial': (user.first_name or 'U')[:1].upper(),
        'member_since': user.created_at.strftime('%b %Y'),
        'upcoming_count': counts.filter(status__in=UPCOMING_STATUSES, scheduled_date__gte=timezone.localdate()).count(),
        'total_count': counts.exclude(status__in=['pending_payment', 'expired']).count(),
        'support': {'phone': config.support_phone, 'whatsapp': config.support_whatsapp, 'email': config.support_email},
    }


def update_profile(user, first_name, last_name, email):
    user.first_name, user.last_name, user.email = first_name.strip(), last_name.strip(), email.strip()
    user.save(update_fields=['first_name', 'last_name', 'email', 'updated_at'])
    return serialize_profile(user)


def _my_registration(reg, origin):
    link = None
    if reg.status == EventRegistration.STATUS_PENDING_PAYMENT:
        link = reg.payment_links.filter(status=PaymentLink.STATUS_ACTIVE).order_by('-created_at').first()
        if link and not link.is_usable:
            link = None
    return {
        'id': reg.id, 'ref': reg.registration_ref, 'status': reg.status, 'status_label': reg.get_status_display(),
        'payment_status': reg.payment_status, 'participants': reg.participants, 'amount': _money(reg.amount),
        'pay_url': f'{origin}/pay/{link.token}/?open_tab=true' if link else '',
        'can_cancel': reg.status in (EventRegistration.STATUS_PENDING_PAYMENT, EventRegistration.STATUS_WAITLISTED)
        or (reg.status == EventRegistration.STATUS_REGISTERED and reg.payment_status != EventRegistration.PAYMENT_PAID),
    }


def list_events(user=None, origin=''):
    events = list(Event.objects.filter(active=True, status='published', end_datetime__gte=timezone.now()).order_by('start_datetime')[:30])
    config = PlatformSetting.get_solo()
    mine = {}
    if user is not None:
        rows = (EventRegistration.objects.filter(customer=user, event__in=events)
                .exclude(status=EventRegistration.STATUS_CANCELLED).prefetch_related('payment_links'))
        mine = {r.event_id: _my_registration(r, origin) for r in rows}
    data = []
    for event in events:
        item = serialize_event(event)
        item['registration'] = mine.get(event.id)
        data.append(item)
    return {
        'events': data,
        'support': {'phone': config.support_phone, 'whatsapp': config.support_whatsapp, 'email': config.support_email},
    }


def register_for_event(user, event_id, participants, origin):
    """Customer books their own seat. Free events confirm straight away, paid events return a payment link."""
    from Console.services import events as event_services

    result = event_services.register_customer(user, event_id, user.pk, participants, origin)
    reg = EventRegistration.objects.get(pk=result['registration']['id'])
    return {'registration': _my_registration(reg, origin), 'pay_url': result['pay_url']}


def cancel_event_registration(user, registration_id):
    reg = EventRegistration.objects.filter(pk=registration_id, customer=user).first()
    if not reg or not _my_registration(reg, '')['can_cancel']:
        raise ServiceError('This registration can no longer be cancelled here. Please contact support.')
    from Console.services import events as event_services

    event_services.cancel_registration(user, reg.pk, 'Cancelled by customer')
    return {'cancelled': True}


def build_overview(request):
    user = request.user
    config = PlatformSetting.get_solo()
    location = get_session_location(request)
    categories = [serialize_category(c) for c in ServiceCategory.objects.filter(active=True).order_by('display_order', 'name')]

    approvals = customer_pending_approvals(user)
    waiting_ids = [a['id'] for a in approvals]
    upcoming = (
        Appointment.objects.filter(customer=user, status__in=UPCOMING_STATUSES, scheduled_date__gte=timezone.localdate())
        .exclude(id__in=waiting_ids)
        .select_related('vendor', 'service_category').order_by('scheduled_date', 'start_time').first()
    )
    events = Event.objects.filter(active=True, status='published', end_datetime__gte=timezone.now()).order_by('start_datetime')[:8]

    payload = {
        'needs_location': location is None,
        'location': location,
        'radius_km': config.nearby_search_radius_km,
        'categories': categories,
        'vendors': [],
        'services': [],
        'events': [serialize_event(e) for e in events],
        'needs_approval': approvals,
        'upcoming_appointment': serialize_appointment(upcoming) if upcoming else None,
        'support': {'phone': config.support_phone, 'whatsapp': config.support_whatsapp},
    }
    if location is None:
        return payload

    origin = (location['lat'], location['lng'])
    vendors = nearby_vendors(origin, config.nearby_search_radius_km, limit=12)
    payload['vendors'] = [serialize_vendor(v, origin) for v in vendors]

    if vendors:
        services = (
            VendorService.objects.live().filter(vendor__in=vendors)
            .select_related('vendor', 'service_category', 'parent')
            .order_by('-is_featured', 'display_order', 'customer_price')[:40]
        )
        distances = {v.id: haversine_km(origin[0], origin[1], float(v.latitude), float(v.longitude)) for v in vendors}
        picked, seen_vendors = [], {}
        for service in sorted(services, key=lambda s: (not s.is_featured, distances[s.vendor_id])):
            if seen_vendors.get(service.vendor_id, 0) >= 2:
                continue
            seen_vendors[service.vendor_id] = seen_vendors.get(service.vendor_id, 0) + 1
            picked.append(serialize_service(service, origin))
            if len(picked) >= 8:
                break
        payload['services'] = picked
    return payload


PINCODE_NEARBY_KM = 8


def _vendor_hit(vendor, origin, note=''):
    item = serialize_vendor(vendor, origin)
    return {
        'type': 'vendor', 'id': item['id'], 'vendor_id': item['id'], 'title': item['name'],
        'subtitle': f"{item['category_label']} \u00b7 {item['area']}{note}", 'distance_km': item['distance_km'], 'price': None,
    }


def _search_by_pincode(query, digits, origin):
    """Care centers in a pincode first, then (once all 6 digits are typed) the ones close to that pincode.

    The centre of a pincode is the average of its care centers, or Google's answer when no care center has that pincode."""
    payload = {'query': query, 'pincode': digits, 'results': []}
    if len(digits) < 3:
        return payload
    inside = list(_live_vendors().filter(pincode__startswith=digits).order_by('display_order', 'name')[:8])
    results = [_vendor_hit(v, origin, f' \u00b7 {v.pincode}') for v in inside]

    full = geocoding.pincode_of(digits)
    if full:
        if inside:
            centre = (sum(float(v.latitude) for v in inside) / len(inside), sum(float(v.longitude) for v in inside) / len(inside))
        else:
            found = geocoding.search(full, limit=1)
            centre = (found[0]['lat'], found[0]['lng']) if found else None
        if centre:
            taken = {v.id for v in inside}
            for vendor in nearby_vendors(centre, PINCODE_NEARBY_KM, limit=8):
                if vendor.id not in taken:
                    results.append(_vendor_hit(vendor, origin, f' \u00b7 Near {full}'))
    payload['results'] = results[:12]
    return payload


def search(request, query):
    query = (query or '').strip()
    if len(query) < 2:
        return {'query': query, 'results': []}

    location = get_session_location(request)
    origin = (location['lat'], location['lng']) if location else None

    digits = re.sub(r'\s+', '', query)
    if digits.isdigit():
        return _search_by_pincode(query, digits, origin)

    vendors = (
        _live_vendors().filter(
            Q(name__icontains=query) | Q(landmark__icontains=query) | Q(address_line2__icontains=query) | Q(city__icontains=query)
        ).order_by('display_order', 'name')[:5]
    )
    services = (
        VendorService.objects.live()
        .filter(vendor__active=True, vendor__approval_status='approved')
        .filter(Q(name__icontains=query) | Q(doctor_name__icontains=query) | Q(parent__name__icontains=query))
        .select_related('vendor', 'service_category', 'parent').order_by('customer_price')[:20]
    )

    results = []
    for vendor in vendors:
        item = serialize_vendor(vendor, origin)
        results.append({
            'type': 'vendor', 'id': item['id'], 'vendor_id': item['id'], 'title': item['name'],
            'subtitle': f"{item['category_label']} \u00b7 {item['area']}", 'distance_km': item['distance_km'], 'price': None,
        })
    for service in services:
        item = serialize_service(service, origin)
        doctor = item['doctor']
        # A doctor is found by name: the doctor leads, with the consultation and care center beneath.
        title = doctor['name'] if doctor else item['name']
        place = f"{item['vendor_name']} \u00b7 {item['area']}"
        results.append({
            'type': 'service', 'kind': 'doctor' if doctor else 'service', 'id': item['id'], 'vendor_id': item['vendor_id'],
            'title': title, 'subtitle': f"{doctor['group_name']} \u00b7 {place}" if doctor else place,
            'distance_km': item['distance_km'], 'price': item['price'],
        })
    if origin:
        results.sort(key=lambda r: (r['distance_km'] is None, r['distance_km'] or 0))
    return {'query': query, 'results': results[:12]}
