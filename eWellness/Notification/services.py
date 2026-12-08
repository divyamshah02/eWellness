import json
import logging
import threading
import urllib.error
import urllib.request

from django.conf import settings
from django.db import close_old_connections, transaction
from django.utils import timezone

from . import compose
from .emails import brand, render
from .models import NotificationDelivery

logger = logging.getLogger(__name__)

RESEND_URL = 'https://api.resend.com/emails'


def email_ready():
    """Emails go out only when the switch is on and a Resend key exists."""
    return bool(settings.EMAIL_NOTIFICATIONS_ENABLED and settings.RESEND_API_KEY)


def send_now(to_email, subject, html, text=''):
    """Send one email immediately and wait for Resend. Returns (ok, provider_id_or_error)."""
    payload = {'from': settings.RESEND_FROM_EMAIL, 'to': [to_email], 'subject': subject, 'html': html}
    if text:
        payload['text'] = text
    support = brand().get('support_email')
    if support:
        payload['reply_to'] = support
    request = urllib.request.Request(RESEND_URL, data=json.dumps(payload).encode(), method='POST', headers={
        'Authorization': f'Bearer {settings.RESEND_API_KEY}', 'Content-Type': 'application/json',
        'User-Agent': 'ewellness/1.0'})
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            return True, json.loads(response.read().decode() or '{}').get('id', '')
    except urllib.error.HTTPError as exc:
        return False, f'{exc.code}: {exc.read().decode(errors="ignore")[:500]}'
    except Exception as exc:
        return False, str(exc)[:500]


def _deliver(delivery_id, subject, html, text):
    close_old_connections()
    try:
        delivery = NotificationDelivery.objects.get(pk=delivery_id)
        delivery.attempts += 1
        ok, info = send_now(delivery.recipient, subject, html, text)
        if ok:
            delivery.status = NotificationDelivery.STATUS_SENT
            delivery.provider_message_id = info
            delivery.sent_at = timezone.now()
        else:
            delivery.status = NotificationDelivery.STATUS_FAILED
            delivery.error = info
        delivery.save()
    except Exception:
        logger.exception('Email delivery crashed')
    finally:
        close_old_connections()


def send_email(user, to_email, subject, content, template=''):
    """Queue one email built from a content dict (see Notification/emails.py).
    Never raises, so a mail problem can never break a booking or payment.
    Returns the NotificationDelivery row (status queued or skipped) or None when nothing was queued."""
    to_email = (to_email or '').strip()
    if not to_email:
        return None
    try:
        html, text = render(content)
        enabled = email_ready()
        delivery = NotificationDelivery.objects.create(
            user=user, recipient=to_email, channel=NotificationDelivery.CHANNEL_EMAIL, template=template,
            message=f'{subject}\n\n{text}',
            status=NotificationDelivery.STATUS_QUEUED if enabled else NotificationDelivery.STATUS_SKIPPED,
            error='' if enabled else 'Email notifications are switched off in settings.py')
        if enabled:
            transaction.on_commit(lambda: threading.Thread(
                target=_deliver, args=(delivery.pk, subject, html, text), daemon=True).start())
        return delivery
    except Exception:
        logger.exception('Could not queue email')
        return None


def _send_all(messages):
    return [send_email(m['user'], m['to'], m['subject'], m['content'], m['template']) for m in messages]


# ---------------------------------------------------------------- activity emails

def booking_confirmed(appointment):
    _send_all(compose.compose_booking_confirmed(appointment))


def booking_approved(appointment):
    _send_all(compose.compose_booking_approved(appointment))


def reschedule_requested(appointment, proposal):
    _send_all(compose.compose_reschedule_requested(appointment, proposal))


def reschedule_answered(appointment, proposal, accepted, reason=''):
    _send_all(compose.compose_reschedule_answered(appointment, proposal, accepted, reason))


def visit_marked(appointment, visited):
    _send_all(compose.compose_visit_marked(appointment, visited))


def report_ready(appointment, released):
    _send_all(compose.compose_report_ready(appointment, released))


def payment_link_email(appointment, url, expires_at):
    """Staff booked on behalf of the customer: send the secure payment link."""
    return _send_all(compose.compose_payment_link(appointment, url, expires_at))[0]


def appointment_rescheduled(appointment, old_when):
    _send_all(compose.compose_rescheduled(appointment, old_when))


def welcome(user):
    _send_all(compose.compose_welcome(user))


def event_registered(registration):
    _send_all(compose.compose_event_registered(registration))


def appointment_cancelled(appointment, refund_pending, refund_amount=None):
    _send_all(compose.compose_cancelled(appointment, refund_pending, refund_amount))
