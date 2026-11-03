"""Load realistic appointment history relative to today.

    python manage.py seed_appointments                    last 7 days, 5 a day, plus 3 upcoming
    python manage.py seed_appointments --days 5 --per-day 3
    python manage.py seed_appointments --keep             add to what is already there instead of replacing it
    python manage.py seed_appointments --clean-only       remove the seeded appointments and stop

Every appointment goes through the same service functions the app uses (payment confirmation, partner accept,
visit marking, report upload and submit), then its timestamps are moved back so each one has a believable
timeline. No email is sent. Run `seed_demo` first so there are partners and tests to book.
"""
import random
from datetime import datetime, timedelta
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from Appointment.models import Appointment, AppointmentItem, AppointmentStatusHistory, VendorAvailability
from Appointment.services import _log_status, build_quote
from Catalog.models import VendorService
from Core.models import PlatformSetting
from Medical.models import MedicalDocument
from Payment.models import Payment, PaymentLink
from Payment.services import _confirm
from UserDetail.models import CustomerProfile, User
from utils.exceptions import ServiceError
from utils.helpers import money
from Vendor import services as vendor_services
from Vendor.models import Vendor

SEED_TAG = 'Demo data (seed_appointments)'

CUSTOMERS = [
    ('9999910001', 'Aarav', 'Patel', 'male', 34), ('9999910002', 'Diya', 'Shah', 'female', 29),
    ('9999910003', 'Rohan', 'Mehta', 'male', 41), ('9999910004', 'Isha', 'Desai', 'female', 52),
    ('9999910005', 'Kabir', 'Joshi', 'male', 27), ('9999910006', 'Meera', 'Trivedi', 'female', 38),
    ('9999910007', 'Nikhil', 'Parmar', 'male', 46), ('9999910008', 'Sneha', 'Vyas', 'female', 31),
]
OUTCOMES = ['completed_report', 'completed_pending', 'no_show', 'cancelled']
OUTCOME_WEIGHTS = [66, 14, 10, 10]
VISIT_NOTES = ['Sample collected, patient was fasting.', 'Consultation done, tests advised.', 'Check-up completed without issues.',
               'Patient arrived on time.', 'Vitals recorded and sample sent to the lab.']
CANCEL_REASONS = ['Change of plans', 'Booked by mistake', 'Not well, will rebook', 'Found a closer centre']
PAY_METHODS = ['upi', 'upi', 'card', 'netbanking']


def _aware(day, moment):
    return timezone.make_aware(datetime.combine(day, moment))


def _pdf(lines):
    """A small valid one page PDF so the report opens in any viewer."""
    def esc(text):
        return text.encode('latin-1', 'replace').decode('latin-1').replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
    body = f'BT /F1 18 Tf 56 780 Td ({esc(lines[0])}) Tj /F1 11 Tf ' + ''.join(f'0 -22 Td ({esc(l)}) Tj ' for l in lines[1:]) + 'ET'
    objects = [
        '<< /Type /Catalog /Pages 2 0 R >>', '<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
        '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>',
        f'<< /Length {len(body)} >>\nstream\n{body}\nendstream', '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>']
    out, offsets = b'%PDF-1.4\n', []
    for number, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out += f'{number} 0 obj\n{obj}\nendobj\n'.encode('latin-1')
    start = len(out)
    out += f'xref\n0 {len(objects) + 1}\n0000000000 65535 f \n'.encode()
    out += ''.join(f'{o:010d} 00000 n \n' for o in offsets).encode()
    out += f'trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n'.encode()
    return out


class Command(BaseCommand):
    help = 'Load appointment history for the last few days (booked, accepted, visited, report submitted).'

    def add_arguments(self, parser):
        parser.add_argument('--days', type=int, default=7, help='How many past days to fill (default 7).')
        parser.add_argument('--per-day', type=int, default=5, help='Appointments per past day (default 5).')
        parser.add_argument('--upcoming', type=int, default=3, help='Appointments in the next few days (default 3).')
        parser.add_argument('--seed', type=int, default=None, help='Fix the random choices to repeat a run exactly.')
        parser.add_argument('--keep', action='store_true', help='Keep earlier seeded appointments instead of replacing them.')
        parser.add_argument('--clean-only', action='store_true', help='Remove the seeded appointments and stop.')

    def handle(self, *args, **options):
        if options['clean_only']:
            self.stdout.write(self.style.SUCCESS(f'Removed {self._clean()} seeded appointments.'))
            return
        if not 1 <= options['days'] <= 60 or not 1 <= options['per_day'] <= 20:
            raise CommandError('Use --days between 1 and 60 and --per-day between 1 and 20.')

        rng = random.Random(options['seed'])
        vendors = self._vendors()
        if not vendors:
            raise CommandError('No approved partners with tests and a login were found. Run `python manage.py seed_demo` first.')
        customers = self._customers()
        if not options['keep']:
            removed = self._clean()
            if removed:
                self.stdout.write(f'Replaced {removed} earlier seeded appointments.')

        today = timezone.localdate()
        now = timezone.now()
        config = PlatformSetting.get_solo()
        plan = self._plan(rng, today, options)
        used, made, skipped = {}, [], 0

        with mock.patch('Notification.services.send_email', return_value=None):
            for index, (day, outcome) in enumerate(plan):
                picked = self._pick(rng, vendors, customers, day, index, used)
                if not picked:
                    skipped += 1
                    continue
                vendor, services, slot, customer = picked
                try:
                    with transaction.atomic():
                        made.append(self._book(rng, config, now, vendor, services, slot, customer, day, outcome, len(made) + 1))
                except ServiceError as exc:
                    skipped += 1
                    self.stderr.write(f'Skipped one appointment: {exc}')

        self._report(made, skipped, customers)

    # ------------------------------------------------------------------ choosing what to create

    def _vendors(self):
        result = []
        for vendor in Vendor.objects.filter(active=True, approval_status=Vendor.APPROVAL_APPROVED, user__isnull=False):
            groups = {}
            for service in VendorService.objects.filter(vendor=vendor, active=True, status=VendorService.STATUS_APPROVED):
                groups.setdefault(service.service_category_id, []).append(service)
            if groups:
                result.append((vendor, list(groups.values())))
        return result

    def _customers(self):
        users = []
        for mobile, first, last, gender, age in CUSTOMERS:
            user, _ = User.objects.get_or_create(
                contact_number=mobile,
                defaults={'role': User.ROLE_CUSTOMER, 'first_name': first, 'last_name': last, 'is_mobile_verified': True})
            user.email = f'{first}.{last}@example.com'.lower()
            user.save(update_fields=['email', 'updated_at'])
            CustomerProfile.objects.get_or_create(
                user=user, defaults={'gender': gender, 'city': 'Ahmedabad', 'state': 'Gujarat',
                                     'registration_source': CustomerProfile.SOURCE_SELF, 'profile_completed': True})
            users.append((user, gender, age))
        return users

    def _plan(self, rng, today, options):
        past = [(today - timedelta(days=back), None) for back in range(1, options['days'] + 1) for _ in range(options['per_day'])]
        outcomes = OUTCOMES + rng.choices(OUTCOMES, OUTCOME_WEIGHTS, k=max(len(past) - len(OUTCOMES), 0))
        rng.shuffle(outcomes)
        plan = [(day, outcomes[i]) for i, (day, _) in enumerate(past)]
        for i in range(options['upcoming']):
            plan.append((today + timedelta(days=1 + i % 3), 'upcoming_pending' if i % 3 == 0 else 'upcoming_confirmed'))
        return plan

    def _pick(self, rng, vendors, customers, day, index, used):
        for attempt in range(len(vendors)):
            vendor, groups = vendors[(index + attempt) % len(vendors)]
            rows = list(VendorAvailability.objects.filter(vendor=vendor, weekday=day.weekday(), active=True))
            if not rows:
                continue
            row = rng.choice(rows)
            slots, cursor = [], _aware(day, row.start_time)
            close = _aware(day, row.end_time) - timedelta(minutes=60)
            step = timedelta(minutes=row.slot_duration_minutes)
            while cursor <= close:
                inside_break = row.break_start and row.break_start <= cursor.time() < row.break_end
                if not inside_break and used.get((vendor.pk, day, cursor.time()), 0) < row.capacity_per_slot:
                    slots.append(cursor.time())
                cursor += step
            if not slots:
                continue
            slot = rng.choice(slots)
            used[(vendor.pk, day, slot)] = used.get((vendor.pk, day, slot), 0) + 1
            group = rng.choice(groups)
            services = rng.sample(group, 2) if len(group) > 1 and rng.random() < 0.25 else [rng.choice(group)]
            customer = customers[(index * 3 + day.toordinal()) % len(customers)]
            return vendor, services, slot, customer
        return None

    # ------------------------------------------------------------------ one appointment

    def _book(self, rng, config, now, vendor, services, slot, customer_row, day, outcome, number):
        customer, gender, age = customer_row
        upcoming = outcome.startswith('upcoming')
        if len(services) > 1 and not config.allow_multiple_services_per_appointment:
            services = services[:1]
        quote = build_quote(vendor, [s.pk for s in services])
        totals = quote['totals']
        starts = _aware(day, slot)

        if upcoming:
            booked = now - timedelta(hours=rng.randint(7, 40))
        else:
            booked = starts - timedelta(days=rng.randint(1, 3), hours=rng.randint(0, 5), minutes=rng.randint(0, 59))
        paid = booked + timedelta(minutes=rng.randint(2, 6))
        accepted = min(paid + timedelta(minutes=rng.randint(20, 240)), (now if upcoming else starts) - timedelta(minutes=30))
        accepted = max(accepted, paid + timedelta(minutes=5))
        visit = starts + timedelta(minutes=rng.randint(10, 45))
        report = min(visit + timedelta(hours=rng.randint(2, 30), minutes=rng.randint(0, 59)), now - timedelta(minutes=2))
        report = max(report, visit + timedelta(minutes=30))

        appointment = Appointment.objects.create(
            customer=customer, booked_by=customer, vendor=vendor, branch=quote['branch'], service_category=quote['category'],
            booking_source=Appointment.SOURCE_CUSTOMER, patient_name=customer.full_name, patient_age=age, patient_gender=gender,
            patient_mobile=customer.contact_number, scheduled_date=day, start_time=slot,
            end_time=(starts + timedelta(minutes=max(quote['duration'], 30))).time(),
            base_amount=money(totals['base']), gst_amount=money(totals['gst']), total_amount=money(totals['total']),
            vendor_payable_amount=money(totals['vendor']), markup_amount=money(totals['base'] - totals['vendor_taxable']),
            status=Appointment.STATUS_PENDING_PAYMENT, staff_remarks=SEED_TAG)
        AppointmentItem.objects.bulk_create([
            AppointmentItem(
                appointment=appointment, service=line['service'], service_name=line['name'], vendor_price=line['vendor_price'],
                base_amount=line['base'], gst_percent=line['gst_percent'], gst_amount=line['gst'], total_amount=line['total'],
                markup_amount=line['markup']) for line in quote['lines']])
        _log_status(appointment, '', appointment.status, customer, 'Booked from the customer app')

        link = PaymentLink.objects.create(
            customer=customer, appointment=appointment, amount=appointment.total_amount, created_by=customer,
            expires_at=booked + timedelta(minutes=30))
        payment = Payment.objects.create(
            customer=customer, appointment=appointment, payment_link=link, amount=appointment.total_amount,
            status=Payment.STATUS_PENDING, razorpay_order_id=f'order_seed{number:06d}', gateway_response={'seeded': True})
        _confirm(payment, link, payment_id=f'pay_seed{number:06d}', signature='seeded', method=rng.choice(PAY_METHODS))
        events = [booked, paid]
        stamps = {'booked': booked, 'paid': paid}
        user = vendor.user

        if outcome == 'upcoming_pending':
            pass
        elif outcome == 'cancelled':
            when = min(paid + timedelta(hours=rng.randint(1, 20)), starts - timedelta(hours=2))
            when = max(when, paid + timedelta(minutes=10))
            appointment.refresh_from_db()
            reason = rng.choice(CANCEL_REASONS)
            appointment.status, appointment.cancelled_at, appointment.cancelled_by = Appointment.STATUS_CANCELLED, when, customer
            appointment.cancellation_reason = reason
            appointment.payment_status, appointment.amount_refunded = Appointment.PAYMENT_REFUNDED, appointment.amount_paid
            appointment.report_status = Appointment.REPORT_NOT_APPLICABLE
            appointment.save()
            _log_status(appointment, Appointment.STATUS_AWAITING_VENDOR, appointment.status, customer, f'Cancelled by customer: {reason}')
            payment.status, payment.refunded_amount = Payment.STATUS_REFUNDED, payment.amount
            payment.save()
            events.append(when)
            stamps['cancelled'] = when
        else:
            appointment.refresh_from_db()
            vendor_services.accept_appointment(user, appointment)
            events.append(accepted)
            stamps['accepted'] = accepted
            if outcome != 'upcoming_confirmed':
                if outcome == 'no_show':
                    vendor_services.mark_visit(user, appointment, False, 'Patient did not arrive', '')
                else:
                    vendor_services.mark_visit(user, appointment, True, '', rng.choice(VISIT_NOTES))
                events.append(visit)
                stamps['visit'] = visit
                if outcome == 'completed_report':
                    self._submit_report(vendor_services, user, appointment, customer, quote)
                    events.append(report)
                    stamps['report'] = report

        self._retime(appointment, payment, link, events, stamps)
        appointment.refresh_from_db()
        return appointment

    def _submit_report(self, vendor_services, user, appointment, customer, quote):
        names = [line['name'] for line in quote['lines']]
        lines = [f'{appointment.vendor.name} - Test report', f'Patient: {customer.full_name}   Reference: {appointment.reference_number}',
                 f'Visit date: {appointment.scheduled_date:%d %b %Y}', '']
        lines += [f'{name}: within the expected range' for name in names]
        lines += ['', 'Sample report generated for demonstration by seed_appointments.']
        upload = SimpleUploadedFile(f'{appointment.reference_number}-report.pdf', _pdf(lines), content_type='application/pdf')
        vendor_services.upload_document(user, appointment, {
            'file': upload, 'document_type': MedicalDocument.TYPE_REPORT, 'title': f'{names[0]} report', 'remarks': 'Reviewed by the lab.'})
        vendor_services.submit_report(user, appointment)

    def _retime(self, appointment, payment, link, events, stamps):
        """The services stamp "now". Move every record back so the timeline reads like it really happened."""
        fields = {'created_at': stamps['booked'], 'paid_at': stamps['paid'], 'updated_at': events[-1]}
        if 'accepted' in stamps:
            fields.update(vendor_accepted_at=stamps['accepted'], confirmed_at=stamps['accepted'])
        if 'visit' in stamps:
            fields['visit_marked_at'] = stamps['visit']
        if 'report' in stamps:
            fields['report_submitted_at'] = stamps['report']
        if 'cancelled' in stamps:
            fields['cancelled_at'] = stamps['cancelled']
        Appointment.objects.filter(pk=appointment.pk).update(**fields)
        for row, moment in zip(AppointmentStatusHistory.objects.filter(appointment=appointment).order_by('id'), events):
            AppointmentStatusHistory.objects.filter(pk=row.pk).update(created_at=moment)
        Payment.objects.filter(pk=payment.pk).update(created_at=stamps['booked'] + timedelta(minutes=1), paid_at=stamps['paid'])
        PaymentLink.objects.filter(pk=link.pk).update(created_at=stamps['booked'], paid_at=stamps['paid'])
        if 'report' in stamps:
            report = stamps['report']
            MedicalDocument.objects.filter(appointment=appointment).update(created_at=report - timedelta(minutes=20))
            MedicalDocument.objects.filter(appointment=appointment, released_at__isnull=False).update(released_at=report)

    # ------------------------------------------------------------------ housekeeping

    def _clean(self):
        appointments = Appointment.objects.filter(staff_remarks=SEED_TAG)
        count = appointments.count()
        for document in MedicalDocument.objects.filter(appointment__in=appointments):
            document.file.delete(save=False)
        Payment.objects.filter(appointment__in=appointments).delete()
        appointments.delete()
        return count

    def _report(self, made, skipped, customers):
        counts = {}
        for appointment in made:
            key = appointment.get_status_display() + (f' ({appointment.get_report_status_display()})' if appointment.status == 'completed' else '')
            counts[key] = counts.get(key, 0) + 1
        self.stdout.write(self.style.SUCCESS(f'Created {len(made)} appointments across {len({a.vendor_id for a in made})} partners '
                                             f'and {len({a.customer_id for a in made})} customers.' + (f' Skipped {skipped}.' if skipped else '')))
        for label, total in sorted(counts.items()):
            self.stdout.write(f'  {total:>3}  {label}')
        self.stdout.write('\nLog in with OTP (shown on the login screen):')
        self.stdout.write('  Customers: ' + ', '.join(c[0].contact_number for c in customers[:4]) + ' ...')
        self.stdout.write('  Partners : the 98250001xx numbers from seed_demo (for example 9825000101)')
