"""Builds the content of every email. Pure functions: nothing here touches the database or the network,
so the same code serves real sending and `manage.py send_test_emails`.

Each compose_* function returns a list of messages:
    {'role': 'customer' | 'vendor', 'user': User or None, 'to': address, 'subject': str, 'content': dict, 'template': str}
"""
from decimal import Decimal, InvalidOperation
from urllib.parse import quote_plus

from django.conf import settings
from django.utils import timezone

from .emails import brand


# ---------------------------------------------------------------- small helpers

def _text(obj, name):
    return str(getattr(obj, name, '') or '').strip()


def _url(path):
    return settings.SITE_BASE_URL.rstrip('/') + path


def _money(value):
    try:
        return f'\u20b9{Decimal(value):,.2f}'
    except (InvalidOperation, TypeError, ValueError):
        return str(value)


def _positive(value):
    try:
        return Decimal(value) > 0
    except (InvalidOperation, TypeError, ValueError):
        return False


def _first_name(user):
    return _text(user, 'first_name') or 'there'


def _status(appointment):
    getter = getattr(appointment, 'get_status_display', None)
    return getter() if callable(getter) else _text(appointment, 'status')


def _day_and_time(appointment):
    day = f'{appointment.scheduled_date:%a, %d %b %Y}'
    start = f'{appointment.start_time:%I:%M %p}'
    end = getattr(appointment, 'end_time', None)
    return day, (f'{start} to {end:%I:%M %p}' if end else start)


def _place(appointment):
    """The branch the patient visits, falling back to the main partner record."""
    return getattr(appointment, 'branch', None) or appointment.vendor


def _place_name(appointment):
    vendor = appointment.vendor
    branch = getattr(appointment, 'branch', None)
    branch_name = _text(branch, 'name') if branch else ''
    return f'{vendor.name} ({branch_name})' if branch_name and branch_name != vendor.name else vendor.name


def _address(place):
    street = ', '.join(p for p in (_text(place, 'address_line1'), _text(place, 'address_line2')) if p)
    area = ', '.join(p for p in (_text(place, 'city'), f'{_text(place, "state")} {_text(place, "pincode")}'.strip()) if p)
    landmark = _text(place, 'landmark')
    return '\n'.join(p for p in (street, f'Near {landmark}' if landmark else '', area) if p)


def _maps_url(appointment):
    place = _place(appointment)
    lat, lng = getattr(place, 'latitude', None), getattr(place, 'longitude', None)
    if lat is not None and lng is not None:
        return f'https://www.google.com/maps/search/?api=1&query={lat},{lng}'
    query = ' '.join(filter(None, [appointment.vendor.name, _address(place).replace('\n', ' ')]))
    return f'https://www.google.com/maps/search/?api=1&query={quote_plus(query)}' if query else ''


def _phone(appointment):
    return _text(_place(appointment), 'contact_number') or _text(appointment.vendor, 'contact_number')


def _patient(appointment):
    customer = appointment.customer
    name = _text(appointment, 'patient_name') or _text(customer, 'full_name') or _text(customer, 'contact_number')
    extra = ', '.join(p for p in (
        f'{appointment.patient_age} yrs' if getattr(appointment, 'patient_age', None) else '',
        _text(appointment, 'patient_gender').title()) if p)
    return f'{name} ({extra})' if extra else name


def _test_rows(appointment):
    rows = []
    for item in appointment.items.all():
        quantity = getattr(item, 'quantity', 1)
        label = f'{item.service_name} x {quantity}' if quantity > 1 else item.service_name
        rows.append((label, _money(item.total_amount)))
    return rows


def _test_names(appointment):
    return ', '.join(i.service_name for i in appointment.items.all())


def _vendor_contact(appointment):
    vendor = appointment.vendor
    user = getattr(vendor, 'user', None)
    return user, (_text(vendor, 'email') or (_text(user, 'email') if user else ''))


def _vendor_greeting(appointment):
    vendor = appointment.vendor
    return _text(vendor, 'contact_person_name') or vendor.name


def _appointment_rows(appointment):
    day, time = _day_and_time(appointment)
    return [('Booking reference', appointment.reference_number), ('Status', _status(appointment)),
            ('Date', day), ('Time', time), ('Patient', _patient(appointment))]


def _where_rows(appointment):
    return [('Care Center', _place_name(appointment)), ('Address', _address(_place(appointment))),
            ('Phone', _phone(appointment))]


def _view_actions(appointment, with_directions=True):
    actions = [('View booking', _url(f'/customer/appointment/{appointment.pk}/'), 'primary')]
    maps = _maps_url(appointment) if with_directions else ''
    if maps:
        actions.append(('Get directions', maps, 'secondary'))
    return actions


def _message(role, user, to, subject, content, template):
    return {'role': role, 'user': user, 'to': to, 'subject': subject, 'content': content, 'template': template}


def _customer_message(appointment, subject, content, template):
    customer = appointment.customer
    return _message('customer', customer, _text(customer, 'email'), subject, content, template)


def _vendor_message(appointment, subject, content, template):
    user, email = _vendor_contact(appointment)
    content = {'reason': f'You are receiving this email because {appointment.vendor.name} is a partner on {brand()["name"]}.',
               **content}
    return _message('vendor', user, email, subject, content, template)


# ---------------------------------------------------------------- emails

def compose_booking_confirmed(appointment):
    ref, customer = appointment.reference_number, appointment.customer
    day, time = _day_and_time(appointment)
    early = getattr(settings, 'EMAIL_ARRIVE_EARLY_MINUTES', 10)
    payment_rows = []
    if _positive(getattr(appointment, 'base_amount', 0)):
        payment_rows += [('Tests', _money(appointment.base_amount)), ('GST', _money(appointment.gst_amount))]
    payment_rows.append(('Total paid', _money(appointment.amount_paid)))

    awaiting = _text(appointment, 'status') == 'awaiting_vendor'
    customer_content = {
        'preheader': f'Payment of {_money(appointment.amount_paid)} received. {appointment.vendor.name} will confirm your slot for {day} at {time}.'
                     if awaiting else f'Payment of {_money(appointment.amount_paid)} received. {appointment.vendor.name}, {day} at {time}.',
        'badge': ('Awaiting care center approval', 'warning') if awaiting else ('Payment received', 'success'),
        'heading': 'Payment received, awaiting approval' if awaiting else 'Your booking is confirmed',
        'intro': ([f'Hi {_first_name(customer)}, thank you for choosing {brand()["name"]}. We have received your payment '
                   f'and sent your appointment request to {appointment.vendor.name}. Your appointment is not booked yet: '
                   'it is booked once they approve the slot, and we will email you the moment they do.']
                  if awaiting else
                  [f'Hi {_first_name(customer)}, thank you for booking with {brand()["name"]}. We have received your payment '
                   f'and your slot at {appointment.vendor.name} is confirmed.']),
        'highlight': ('Amount paid', _money(appointment.amount_paid), f'Booking reference {ref}'),
        'actions': _view_actions(appointment),
        'sections': [('Appointment', _appointment_rows(appointment)),
                     ('Where to go', _where_rows(appointment)),
                     ('Tests booked', _test_rows(appointment)),
                     ('Payment summary', payment_rows)],
        'steps': (['The care center reviews your booking and approves the slot. Check the latest status any time under My bookings.']
                  if awaiting else []) + [
                  f'On the day, reach the care center about {early} minutes early and show your booking reference.',
                  'After your visit the care center uploads your report. We will email you as soon as it is ready.'],
        'tips': list(getattr(settings, 'EMAIL_BOOKING_TIPS', [])),
    }
    vendor_content = {
        'preheader': f'New booking {ref} for {day} at {time}. Please review and accept.',
        'badge': ('Action needed', 'warning'),
        'heading': 'New appointment to approve',
        'intro': [f'Hi {_vendor_greeting(appointment)}, a patient has paid for an appointment at {_place_name(appointment)}. '
                  'It is not booked until you approve it. Open Approvals in your partner dashboard to review it.'],
        'actions': [('Review and approve', _url(f'/vendor/appointment/{appointment.pk}/'), 'primary')],
        'sections': [('Appointment', [('Booking reference', ref), ('Date', day), ('Time', time)]),
                     ('Patient', [('Name', _patient(appointment)), ('Mobile', _text(appointment, 'patient_mobile') or _text(customer, 'contact_number')),
                                  ('Notes from patient', _text(appointment, 'customer_notes'))]),
                     ('Tests to perform', [(i.service_name, f'x {getattr(i, "quantity", 1)}') for i in appointment.items.all()])],
        'steps': ['Approve the appointment so it is booked for the patient, or suggest another time if you cannot take this slot.',
                  'Mark the visit as completed or not visited after the patient arrives.',
                  'Upload the report once it is ready.'],
    }
    subject = (f'Booking {ref} received: awaiting {appointment.vendor.name} approval' if awaiting
               else f'Booking {ref} confirmed: payment received')
    return [_customer_message(appointment, subject, customer_content, 'booking_customer'),
            _vendor_message(appointment, f'New booking {ref} for {day}', vendor_content, 'booking_vendor')]


def compose_booking_approved(appointment):
    ref, customer = appointment.reference_number, appointment.customer
    day, time = _day_and_time(appointment)
    early = getattr(settings, 'EMAIL_ARRIVE_EARLY_MINUTES', 10)
    fasting = any(getattr(getattr(i, 'service', None), 'fasting_required', False) for i in appointment.items.all())
    steps = [f'Reach {appointment.vendor.name} about {early} minutes early and show your booking reference {ref}.']
    if fasting:
        steps.insert(0, 'One or more of your tests need fasting. Follow the preparation notes on your booking page.')
    steps.append('After your visit the care center uploads your report. We will email you as soon as it is ready.')
    content = {
        'preheader': f'{appointment.vendor.name} approved your slot on {day} at {time}.',
        'badge': ('Approved', 'success'),
        'heading': 'Your appointment is approved',
        'intro': [f'Hi {_first_name(customer)}, good news. {_place_name(appointment)} has approved your appointment. '
                  'It is now booked and your slot is confirmed.'],
        'highlight': ('Your slot', f'{day}, {time}', f'Booking reference {ref}'),
        'actions': _view_actions(appointment),
        'sections': [('Appointment', _appointment_rows(appointment)),
                     ('Where to go', _where_rows(appointment)),
                     ('Tests booked', _test_rows(appointment))],
        'steps': steps,
        'tips': list(getattr(settings, 'EMAIL_BOOKING_TIPS', [])),
    }
    return [_customer_message(appointment, f'Appointment {ref} approved for {day}', content, 'booking_approved_customer')]


def compose_visit_marked(appointment, visited):
    ref, customer = appointment.reference_number, appointment.customer
    day, time = _day_and_time(appointment)
    if visited:
        customer_content = {
            'preheader': f'Your visit to {appointment.vendor.name} is marked as completed.',
            'badge': ('Visit completed', 'success'),
            'heading': 'Thanks for visiting',
            'intro': [f'Hi {_first_name(customer)}, your visit to {appointment.vendor.name} on {day} was marked as completed.'],
            'sections': [('Visit details', [('Booking reference', ref), ('Date', day), ('Time', time),
                                            ('Care Center', _place_name(appointment)), ('Tests', _test_names(appointment))])],
            'steps': ['The care center prepares and uploads your report.',
                      'We email you the moment it is released, then you can view it under My bookings.'],
            'actions': [('View booking', _url(f'/customer/appointment/{appointment.pk}/'), 'primary')],
        }
        heading, vendor_note = 'Visit completed', 'was marked as visited.'
    else:
        customer_content = {
            'preheader': f'Booking {ref} was marked as not visited.',
            'badge': ('Visit missed', 'warning'),
            'heading': 'We missed you',
            'intro': [f'Hi {_first_name(customer)}, your appointment on {day} at {time} with {appointment.vendor.name} was marked as not visited.'],
            'note': ('warning', 'If you did visit, or you think this is a mistake, please contact support and quote your booking reference.'),
            'sections': [('Booking details', [('Booking reference', ref), ('Date', day), ('Time', time), ('Care Center', _place_name(appointment))])],
            'actions': [('View booking', _url(f'/customer/appointment/{appointment.pk}/'), 'primary')],
        }
        heading, vendor_note = 'Visit missed', 'was marked as not visited.'
    vendor_content = {
        'preheader': f'Booking {ref} {vendor_note}',
        'badge': (heading, 'success' if visited else 'warning'),
        'heading': heading,
        'intro': [f'Booking {ref} for {_patient(appointment)} on {day} at {time} {vendor_note}'],
        'actions': [('Open booking', _url(f'/vendor/appointment/{appointment.pk}/'), 'primary')],
        'show_help': False,
    }
    return [_customer_message(appointment, f'{heading}: booking {ref}', customer_content, 'visit_customer'),
            _vendor_message(appointment, f'{heading}: booking {ref}', vendor_content, 'visit_vendor')]


def compose_report_ready(appointment, released):
    ref, customer = appointment.reference_number, appointment.customer
    day, _time = _day_and_time(appointment)
    messages = []
    if released:
        content = {
            'preheader': f'The report for booking {ref} is ready to view.',
            'badge': ('Report ready', 'success'),
            'heading': 'Your report is ready',
            'intro': [f'Hi {_first_name(customer)}, the report for your visit to {appointment.vendor.name} on {day} is now available.'],
            'note': ('info', 'For your privacy the report is not attached to this email. Log in with your registered mobile number to view or download it.'),
            'actions': [('View report', _url(f'/customer/appointment/{appointment.pk}/'), 'primary')],
            'sections': [('Booking details', [('Booking reference', ref), ('Care Center', _place_name(appointment)),
                                              ('Visit date', day), ('Tests', _test_names(appointment))])],
            'steps': ['Log in with your registered mobile number.', 'Open this booking under My bookings.',
                      'View the report online or download a copy.'],
        }
        messages.append(_customer_message(appointment, f'Your report is ready: {ref}', content, 'report_customer'))
    vendor_content = {
        'preheader': f'Report for booking {ref} submitted.',
        'badge': ('Report submitted', 'success' if released else 'info'),
        'heading': 'Report submitted',
        'intro': [f'Your report for booking {ref} ({_patient(appointment)}) was submitted'
                  + ('.' if released else ' and is waiting for approval from our team. The patient is notified once it is approved.')],
        'actions': [('Open booking', _url(f'/vendor/appointment/{appointment.pk}/'), 'primary')],
        'show_help': False,
    }
    messages.append(_vendor_message(appointment, f'Report submitted: {ref}', vendor_content, 'report_vendor'))
    return messages


def compose_payment_link(appointment, url, expires_at):
    ref, customer = appointment.reference_number, appointment.customer
    day, time = _day_and_time(appointment)
    expiry = timezone.localtime(expires_at).strftime('%d %b %Y, %I:%M %p')
    content = {
        'preheader': f'Pay {_money(appointment.total_amount)} before {expiry} to confirm your slot at {appointment.vendor.name}.',
        'badge': ('Payment pending', 'warning'),
        'heading': 'Complete your booking',
        'intro': [f'Hi {_first_name(customer)}, our team has booked an appointment for you. Pay securely online to confirm it.'],
        'highlight': ('Amount to pay', _money(appointment.total_amount), f'Booking reference {ref}'),
        'note': ('warning', f'Please pay before {expiry}. After that the slot is released and the link stops working.'),
        'actions': [(f'Pay {_money(appointment.total_amount)} now', url, 'primary')],
        'link_fallback': True,
        'sections': [('Appointment', [('Date', day), ('Time', time), ('Patient', _patient(appointment))]),
                     ('Where to go', _where_rows(appointment)),
                     ('Tests booked', _test_rows(appointment))],
        'steps': ['Open the secure payment link and pay online.', 'You get a confirmation email straight after payment.',
                  'Visit the care center on the booked date and time.'],
        'reason': 'You are receiving this email because our team booked an appointment on your behalf. '
                  'If you were not expecting it, ignore this email or contact support.',
    }
    return [_customer_message(appointment, f'Complete your booking {ref}', content, 'payment_link_customer')]


def compose_rescheduled(appointment, old_when):
    ref, customer = appointment.reference_number, appointment.customer
    day, time = _day_and_time(appointment)
    customer_content = {
        'preheader': f'Booking {ref} moved to {day} at {time}.',
        'badge': ('Rescheduled', 'info'),
        'heading': 'Your appointment has a new time',
        'intro': [f'Hi {_first_name(customer)}, your booking with {appointment.vendor.name} has been moved. Your payment is unaffected.'],
        'sections': [('Schedule', [('Previous time', old_when), ('New date', day), ('New time', time)]),
                     ('Booking details', [('Booking reference', ref), ('Patient', _patient(appointment)), ('Tests', _test_names(appointment))]),
                     ('Where to go', _where_rows(appointment))],
        'note': ('info', 'If the new time does not work for you, contact support and we will help you find another slot.'),
        'actions': _view_actions(appointment),
    }
    vendor_content = {
        'preheader': f'Booking {ref} moved to {day} at {time}.',
        'badge': ('Rescheduled', 'info'),
        'heading': 'A booking was rescheduled',
        'intro': [f'Booking {ref} was moved by our team.'],
        'sections': [('Schedule', [('Previous time', old_when), ('New date', day), ('New time', time)]),
                     ('Patient', [('Name', _patient(appointment))])],
        'actions': [('Open booking', _url(f'/vendor/appointment/{appointment.pk}/'), 'primary')],
        'show_help': False,
    }
    return [_customer_message(appointment, f'Appointment {ref} rescheduled', customer_content, 'reschedule_customer'),
            _vendor_message(appointment, f'Booking {ref} rescheduled', vendor_content, 'reschedule_vendor')]


def _when(day, start):
    return f'{day:%a, %d %b %Y} at {start:%I:%M %p}'


def _proposal_rows(proposal):
    rows = [('Current time', _when(proposal.old_date, proposal.old_start_time)),
            ('Requested time', _when(proposal.new_date, proposal.new_start_time))]
    reason = _text(proposal, 'reason')
    return rows + ([('Reason', reason)] if reason else [])


def compose_reschedule_requested(appointment, proposal):
    ref, customer = appointment.reference_number, appointment.customer
    rows = _proposal_rows(proposal)
    detail = ('Booking details', [('Booking reference', ref), ('Patient', _patient(appointment)), ('Tests', _test_names(appointment))])
    if _text(proposal, 'requested_by_role') == 'vendor':
        content = {
            'preheader': f'{appointment.vendor.name} is not available at your time and proposed {_when(proposal.new_date, proposal.new_start_time)}.',
            'badge': ('Your approval needed', 'warning'),
            'heading': 'New time proposed for your appointment',
            'intro': [f'Hi {_first_name(customer)}, {appointment.vendor.name} is not available at your original time, so they proposed a new one. '
                      'Accept it to confirm right away, or suggest another time that suits you.'],
            'actions': [('Review new time', _url(f'/customer/appointment/{appointment.pk}/'), 'primary')],
            'sections': [('Proposed change', rows), detail, ('Where to go', _where_rows(appointment))],
            'note': ('info', 'If the new time does not suit you, choose Suggest another time. The care center will approve it and we will email you.'),
        }
        return [_customer_message(appointment, f'Action needed: new time proposed for {ref}', content, 'reschedule_proposed_customer')]
    customer_content = {
        'preheader': f'Your request is with {appointment.vendor.name}. Your current slot stays booked until they approve.',
        'badge': ('Request sent', 'info'),
        'heading': 'Reschedule request sent',
        'intro': [f'Hi {_first_name(customer)}, we have sent your new time to {appointment.vendor.name}. '
                  'Your current slot stays booked until they approve it, and we will email you their answer.'],
        'actions': _view_actions(appointment, with_directions=False),
        'sections': [('Your request', rows), detail],
    }
    vendor_content = {
        'preheader': f'Booking {ref}: patient asked for {_when(proposal.new_date, proposal.new_start_time)}.',
        'badge': ('Action needed', 'warning'),
        'heading': 'Another time suggested by the patient' if proposal.is_counter else 'Reschedule request to approve',
        'intro': [f'Hi {_vendor_greeting(appointment)}, the patient on booking {ref} cannot make the time you proposed and suggested another. '
                  'Approve it to confirm, or suggest a different time.'
                  if proposal.is_counter else
                  f'Hi {_vendor_greeting(appointment)}, the patient on booking {ref} has asked for a new time. '
                  'The current slot stays booked until you approve or decline. The old time is shown below for reference.'],
        'actions': [('Review request', _url(f'/vendor/appointment/{appointment.pk}/'), 'primary')],
        'sections': [('Requested change', rows), ('Patient', [('Name', _patient(appointment))])],
        'show_help': False,
    }
    return [_customer_message(appointment, f'Reschedule request sent for {ref}', customer_content, 'reschedule_requested_customer'),
            _vendor_message(appointment, f'Approve reschedule request for {ref}', vendor_content, 'reschedule_requested_vendor')]


def compose_reschedule_answered(appointment, proposal, accepted, reason=''):
    ref, customer = appointment.reference_number, appointment.customer
    day, time = _day_and_time(appointment)
    reason = (reason or '').strip()
    by_vendor = _text(proposal, 'requested_by_role') == 'vendor'
    if by_vendor:
        outcome = 'accepted' if accepted else 'kept the original time'
        content = {
            'preheader': f'Booking {ref}: the patient {outcome}.',
            'badge': ('Time updated', 'success') if accepted else ('Original time kept', 'info'),
            'heading': 'Patient accepted the new time' if accepted else 'Patient kept the original time',
            'intro': [f'The patient on booking {ref} {outcome}.'],
            'actions': [('Open booking', _url(f'/vendor/appointment/{appointment.pk}/'), 'primary')],
            'sections': [('Appointment', [('Date', day), ('Time', time), ('Patient', _patient(appointment))])],
            'show_help': False,
        }
        return [_vendor_message(appointment, f'Reschedule {"accepted" if accepted else "declined"} for {ref}', content, 'reschedule_answered_vendor')]
    if accepted:
        content = {
            'preheader': f'{appointment.vendor.name} approved your new time: {day} at {time}.',
            'badge': ('Approved', 'success'),
            'heading': 'Your new time is confirmed',
            'intro': [f'Hi {_first_name(customer)}, {appointment.vendor.name} approved your request. Your appointment has moved.'],
            'highlight': ('Your new slot', f'{day}, {time}', f'Booking reference {ref}'),
            'actions': _view_actions(appointment),
            'sections': [('Schedule', [('Previous time', _when(proposal.old_date, proposal.old_start_time)), ('New time', f'{day} at {time}')]),
                         ('Where to go', _where_rows(appointment))],
        }
        return [_customer_message(appointment, f'New time approved for {ref}', content, 'reschedule_approved_customer')]
    content = {
        'preheader': f'{appointment.vendor.name} could not move your appointment. Your original slot is unchanged.',
        'badge': ('Not approved', 'warning'),
        'heading': 'Your original time still stands',
        'intro': [f'Hi {_first_name(customer)}, {appointment.vendor.name} could not move your appointment. '
                  'Your original slot is unchanged.'] + ([f'Reason from the care center: {reason}'] if reason else []),
        'actions': _view_actions(appointment),
        'sections': [('Your appointment', _appointment_rows(appointment)), ('Where to go', _where_rows(appointment))],
        'note': ('info', 'You can request another time from your booking page, or contact the care center directly.'),
    }
    return [_customer_message(appointment, f'Reschedule not approved for {ref}', content, 'reschedule_declined_customer')]


def compose_welcome(user):
    name = brand()['name']
    content = {
        'preheader': f'Welcome to {name}. Your account is ready.',
        'badge': ('Account created', 'success'),
        'heading': f'Welcome to {name}',
        'intro': [f'Hi {_first_name(user)}, your account is ready. Book lab tests and health check-ups at trusted care centers '
                  'and get your reports here as soon as they are ready.'],
        'actions': [('Book a test', _url('/app/'), 'primary')],
        'sections': [('Your account', [('Registered mobile', _text(user, 'contact_number')), ('Email', _text(user, 'email'))])],
        'steps': ['Choose a care center and a test.', 'Pick a time and pay securely online.',
                  'The care center confirms your slot and we email you.', 'Your report appears under My bookings.'],
        'reason': f'You are receiving this email because an account was created on {name} with this email address.',
    }
    return [_message('customer', user, _text(user, 'email'), f'Welcome to {name}', content, 'welcome')]


def compose_event_registered(registration):
    event, customer = registration.event, registration.customer
    start = timezone.localtime(event.start_datetime)
    day, time = f'{start:%a, %d %b %Y}', f'{start:%I:%M %p}'
    paid = _positive(registration.amount)
    where = []
    if event.mode in ('offline', 'hybrid'):
        where += [('Venue', _text(event, 'venue_name')), ('Address', _text(event, 'venue_address')), ('City', _text(event, 'city'))]
    if event.mode in ('online', 'hybrid'):
        where.append(('Joining link', _text(event, 'meeting_link') or 'We will email the link before the event'))
    actions = [('View my events', _url('/customer/events/'), 'primary')]
    if event.mode in ('online', 'hybrid') and _text(event, 'meeting_link'):
        actions.append(('Join online', event.meeting_link, 'secondary'))
    if event.mode in ('offline', 'hybrid') and (event.latitude and event.longitude):
        actions.append(('Get directions', f'https://www.google.com/maps/search/?api=1&query={event.latitude},{event.longitude}', 'secondary'))
    rows = [('Registration reference', registration.registration_ref), ('Event', event.title),
            ('Type', event.get_event_type_display()), ('Date', day), ('Time', time),
            ('Participants', str(registration.participants)), ('Host', _text(event, 'speaker_name'))]
    content = {
        'preheader': f'You are registered for {event.title} on {day} at {time}.',
        'badge': ('Registered', 'success'),
        'heading': 'Your event registration is confirmed',
        'intro': [f'Hi {_first_name(customer)}, you are registered for {event.title}.'
                  + (f' We have received your payment of {_money(registration.amount)}.' if paid else ' This event is free for you.')],
        'highlight': ('Starts', f'{day}, {time}', f'Registration reference {registration.registration_ref}'),
        'actions': actions,
        'sections': [('Event', rows), ('Where', where)] + ([('Payment', [('Total paid', _money(registration.amount))])] if paid else []),
        'steps': ['Join a few minutes early so you do not miss the start.',
                  'Keep this email handy. Your registration reference is your proof of entry.'],
    }
    return [_message('customer', customer, _text(customer, 'email'), f'Registered: {event.title} on {day}', content, 'event_registered_customer')]


def compose_cancelled(appointment, refund_pending, refund_amount=None):
    ref, customer = appointment.reference_number, appointment.customer
    day, time = _day_and_time(appointment)
    reason = _text(appointment, 'cancellation_reason')
    if refund_amount is not None:
        refund = Decimal(refund_amount)
    else:
        refund = Decimal(appointment.amount_paid) - Decimal(appointment.amount_refunded or 0)
    charge = Decimal(getattr(appointment, 'cancellation_charge', 0) or 0)
    by_customer = getattr(appointment, 'cancelled_by_role', '') == 'customer'
    rows = [('Booking reference', ref), ('Care Center', _place_name(appointment)), ('Date', day), ('Time', time),
            ('Tests', _test_names(appointment)), ('Reason', reason)]
    if charge > 0:
        rows.append(('Cancellation charge', _money(charge)))
    sections = [('Cancelled booking', rows)]
    intro = [f'Hi {_first_name(customer)}, your booking {ref} with {appointment.vendor.name} on {day} was cancelled.']
    if refund_pending and refund > 0:
        sections.append(('Refund', [('Refund amount', _money(refund)), ('Refund to', 'Original payment method'),
                                    ('Expected in', getattr(settings, 'EMAIL_REFUND_TIMELINE', '5 to 7 working days'))]))
        note = ('success', f'A refund of {_money(refund)} has been started. It usually reaches you within '
                           f'{getattr(settings, "EMAIL_REFUND_TIMELINE", "5 to 7 working days")}, depending on your bank.')
    else:
        note = None
    customer_content = {
        'preheader': f'Booking {ref} was cancelled.',
        'badge': ('Cancelled', 'danger'),
        'heading': 'Your booking was cancelled',
        'intro': intro, 'sections': sections,
        'actions': [('Book again', _url('/customer/home/'), 'primary')],
    }
    if note:
        customer_content['note'] = note
    vendor_content = {
        'preheader': f'Booking {ref} on {day} was cancelled.',
        'badge': ('Cancelled', 'danger'),
        'heading': 'A booking was cancelled',
        'intro': [f'Booking {ref} on {day} at {time} was cancelled by {"the customer" if by_customer else "our team"}. '
                  'The slot is free again and you do not need to do anything.'],
        'sections': [('Cancelled booking', [('Booking reference', ref), ('Patient', _patient(appointment)), ('Reason', reason)])],
        'show_help': False,
    }
    return [_customer_message(appointment, f'Booking {ref} cancelled', customer_content, 'cancel_customer'),
            _vendor_message(appointment, f'Booking {ref} cancelled', vendor_content, 'cancel_vendor')]
