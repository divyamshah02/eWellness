"""Send every E-Wellness email to one inbox using temporary data. Nothing is written to the database.

    python manage.py send_test_emails you@example.com            send all emails
    python manage.py send_test_emails you@example.com --only booking_confirmed payment_link
    python manage.py send_test_emails --list                     show the available emails
    python manage.py send_test_emails --preview-dir /tmp/mails   write .html files only, no sending

The receiver can also be set once as EMAIL_TEST_RECIPIENT in settings.py / the environment.
Sending needs EMAIL_NOTIFICATIONS_ENABLED=true and RESEND_API_KEY. While you test with the shared
sender onboarding@resend.dev, Resend only delivers to the email address of your own Resend account.
"""
import time
from datetime import date, datetime, time as dtime, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from Notification import compose
from Notification.emails import render
from Notification.services import email_ready, send_now


def _demo_appointment(**overrides):
    customer = SimpleNamespace(
        first_name='Test', email='customer@example.com', full_name='Test Customer', contact_number='9876500001')
    vendor = SimpleNamespace(
        name='Sabarmati Care Hospital', email='partner@example.com', user=None, contact_number='07927550000',
        contact_person_name='Dr. Mehta', address_line1='12, Ashram Road', address_line2='Near Income Tax Circle',
        landmark='Gandhi Ashram', city='Ahmedabad', state='Gujarat', pincode='380009',
        latitude=Decimal('23.034500'), longitude=Decimal('72.572000'))
    items = [
        SimpleNamespace(service_name='Complete Blood Count (CBC)', quantity=1, total_amount=Decimal('165.20')),
        SimpleNamespace(service_name='Lipid Profile', quantity=1, total_amount=Decimal('165.20')),
    ]
    data = dict(
        pk=1, reference_number='EWA-261101-T8XHPV', customer=customer, vendor=vendor, branch=None,
        items=SimpleNamespace(all=lambda: items),
        scheduled_date=date.today() + timedelta(days=1), start_time=dtime(9, 30), end_time=dtime(10, 0),
        patient_name='Test Patient', patient_age=34, patient_gender='male', patient_mobile='9876500002',
        customer_notes='Please call before I arrive.', status='awaiting_vendor',
        get_status_display=lambda: 'Awaiting care center acceptance',
        base_amount=Decimal('280.00'), gst_amount=Decimal('50.40'), total_amount=Decimal('330.40'),
        amount_paid=Decimal('330.40'), amount_refunded=Decimal('0'), cancellation_reason='Slot no longer available')
    data.update(overrides)
    return SimpleNamespace(**data)


def _scenarios():
    appointment = _demo_appointment()
    old_when = f'{appointment.scheduled_date - timedelta(days=2):%d %b %Y} at 11:00 AM'
    expires = timezone.now() + timedelta(hours=2)
    return {
        'booking_confirmed': compose.compose_booking_confirmed(appointment),
        'visit_completed': compose.compose_visit_marked(appointment, True),
        'visit_missed': compose.compose_visit_marked(appointment, False),
        'report_released': compose.compose_report_ready(appointment, True),
        'report_pending_approval': compose.compose_report_ready(appointment, False),
        'payment_link': compose.compose_payment_link(
            _demo_appointment(status='pending_payment', amount_paid=Decimal('0')), 'https://example.com/pay/demo-token/', expires),
        'rescheduled': compose.compose_rescheduled(appointment, old_when),
        'cancelled_with_refund': compose.compose_cancelled(appointment, True),
        'cancelled_no_refund': compose.compose_cancelled(_demo_appointment(amount_paid=Decimal('0')), False),
    }


class Command(BaseCommand):
    help = 'Send every email template to one address using temporary data (nothing is saved).'

    def add_arguments(self, parser):
        parser.add_argument('recipient', nargs='?', help='Inbox that receives all test emails')
        parser.add_argument('--only', nargs='+', metavar='NAME', help='Send only these emails (see --list)')
        parser.add_argument('--list', action='store_true', help='List the available emails and exit')
        parser.add_argument('--preview-dir', help='Write each email as an .html file here instead of sending')
        parser.add_argument('--delay', type=float, default=0.7, help='Seconds between sends (Resend allows 2 per second)')

    def handle(self, *args, **options):
        scenarios = _scenarios()
        if options['list']:
            for name, messages in scenarios.items():
                self.stdout.write(f'{name:26} {", ".join(m["role"] for m in messages)}')
            return

        names = options['only'] or list(scenarios)
        unknown = [n for n in names if n not in scenarios]
        if unknown:
            raise CommandError(f'Unknown email(s): {", ".join(unknown)}. Run with --list to see the names.')

        preview_dir = options['preview_dir']
        recipient = (options['recipient'] or getattr(settings, 'EMAIL_TEST_RECIPIENT', '')).strip()
        if not preview_dir:
            if not recipient:
                raise CommandError('Give a receiving address: send_test_emails you@example.com '
                                   '(or set EMAIL_TEST_RECIPIENT), or use --preview-dir to only write HTML files.')
            if not email_ready():
                raise CommandError('Email sending is off. Set EMAIL_NOTIFICATIONS_ENABLED=true and RESEND_API_KEY, '
                                   'or use --preview-dir to check the design without sending.')

        out_dir = Path(preview_dir) if preview_dir else None
        if out_dir:
            out_dir.mkdir(parents=True, exist_ok=True)

        sent = failed = 0
        for name in names:
            for message in scenarios[name]:
                label = f'{name} / {message["role"]}'
                html, text = render(message['content'])
                if out_dir:
                    path = out_dir / f'{name}_{message["role"]}.html'
                    path.write_text(html, encoding='utf-8')
                    self.stdout.write(f'wrote   {path}')
                    continue
                ok, info = send_now(recipient, f'[TEST] {message["subject"]}', html, text)
                if ok:
                    sent += 1
                    self.stdout.write(self.style.SUCCESS(f'sent    {label}  ({info})'))
                else:
                    failed += 1
                    self.stdout.write(self.style.ERROR(f'FAILED  {label}  {info}'))
                time.sleep(options['delay'])

        if not out_dir:
            self.stdout.write(f'\nDone: {sent} sent, {failed} failed, to {recipient}.')
