"""Loads demo data around Ahmedabad: service categories, vendors, tests, events and test logins.

Run:  python manage.py seed_demo
Safe to run again (it updates instead of duplicating). All names are fictional.
"""
from datetime import time, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from Appointment.models import VendorAvailability
from Catalog.models import TestCategory, VendorService
from Core.models import PlatformSetting, ServiceCategory
from Events.models import Event
from UserDetail.models import CustomerProfile, StaffProfile, User
from Vendor.models import Vendor

# What we pay the vendor, before GST, as a share of the test price. 500 -> 350.
VENDOR_SHARE = Decimal('0.70')
GST_PERCENT = Decimal('18')

# (code, name, description, icon, bookable, order, kind, events group). The order is the order of the home tiles.
# Coming soon tiles open a "coming to your area" page, events tiles open the events page.
SERVICE_CATEGORIES = [
    ('opd', 'Doctor Consultation (OPD)', 'OPD visits with general and specialist doctors', 'bi-heart-pulse', True, 1, 'catalog', ''),
    ('dc-test', 'Diagnostic Tests', 'Blood, radiology and full-body health check-ups', 'bi-droplet-half', True, 2, 'catalog', ''),
    ('ipd', 'Hospitalization', 'Find hospitals, beds and cashless facilities', 'bi-hospital', False, 3, 'catalog', ''),
    ('eye-checkup', 'Eye Check-up', 'Vision tests and retina screening', 'bi-eye', True, 4, 'catalog', ''),
    ('dental-checkup', 'Dental Check-up', 'Cleaning, scaling and oral health screening', 'bi-emoji-smile', True, 5, 'catalog', ''),
    ('ambulance', 'Ambulance', 'Emergency and patient transfer ambulances', 'bi-truck', False, 6, 'coming_soon', ''),
    ('webinar', 'Webinars', 'Live health talks with doctors and experts', 'bi-camera-video', False, 7, 'events', 'webinar'),
    ('wellness-program', 'Wellness Program', 'Yoga, health camps and wellness workshops', 'bi-flower1', False, 8, 'events', 'wellness'),
    ('pharmacy', 'Pharmacy', 'Medicines delivered to your door', 'bi-capsule', False, 9, 'coming_soon', ''),
]

# (name, code, test category, type, test price before GST (what the customer pays), mrp factor, fasting, sample, tat hours, home collection, gst%)
DC_TESTS = [
    ('Complete Blood Count (CBC)', 'CBC', 'Blood Tests', 'test', 300, 1.5, False, 'Blood', 6, True, 0),
    ('Lipid Profile', 'LIPID', 'Blood Tests', 'test', 450, 1.6, True, 'Blood', 8, True, 0),
    ('HbA1c (Diabetes)', 'HBA1C', 'Blood Tests', 'test', 400, 1.5, False, 'Blood', 8, True, 0),
    ('Thyroid Profile (T3, T4, TSH)', 'THYROID', 'Blood Tests', 'test', 500, 1.6, False, 'Blood', 12, True, 0),
    ('Vitamin D (25-OH)', 'VITD', 'Blood Tests', 'test', 1000, 1.7, False, 'Blood', 24, True, 0),
    ('Liver Function Test (LFT)', 'LFT', 'Blood Tests', 'test', 600, 1.5, True, 'Blood', 10, True, 0),
    ('Kidney Function Test (KFT)', 'KFT', 'Blood Tests', 'test', 600, 1.5, False, 'Blood', 10, True, 0),
    ('Chest X-Ray (PA view)', 'XRAY-CHEST', 'Radiology', 'test', 400, 1.4, False, '', 2, False, 0),
    ('USG Abdomen & Pelvis', 'USG-AP', 'Radiology', 'test', 1200, 1.5, True, '', 4, False, 0),
    ('ECG (12 lead)', 'ECG', 'Cardiac', 'test', 300, 1.6, False, '', 1, False, 0),
    ('2D Echo', 'ECHO', 'Cardiac', 'test', 2000, 1.5, False, '', 2, False, 0),
    ('Basic Health Check-up (35 tests)', 'PKG-BASIC', 'Health Packages', 'package', 1000, 2.0, True, 'Blood, Urine', 24, True, 18),
    ('Full Body Check-up (72 tests)', 'PKG-FULL', 'Health Packages', 'package', 2000, 2.2, True, 'Blood, Urine', 36, True, 18),
    ('Senior Citizen Health Package', 'PKG-SENIOR', 'Health Packages', 'package', 3000, 2.0, True, 'Blood, Urine', 36, True, 18),
]
OPD_SERVICES = [
    ('General Physician Consultation', 'OPD-GP', 'Consultations', 'consultation', 500, 1.5, False, '', None, False, 0),
    ('Cardiologist Consultation', 'OPD-CARD', 'Consultations', 'consultation', 1000, 1.4, False, '', None, False, 0),
    ('Pediatrician Consultation', 'OPD-PED', 'Consultations', 'consultation', 600, 1.4, False, '', None, False, 0),
    ('Orthopedic Consultation', 'OPD-ORTH', 'Consultations', 'consultation', 800, 1.4, False, '', None, False, 0),
    ('Dermatologist Consultation', 'OPD-DERM', 'Consultations', 'consultation', 700, 1.4, False, '', None, False, 0),
]
# Consultations that list doctors. (name, qualification, years of experience, languages, rate factor, about)
# The factor scales the consultation's base rate so doctors in one group are priced differently.
OPD_DOCTORS = {
    'OPD-CARD': [
        ('Dr. Meera Shah', 'MD, DM Cardiology', 18, 'English, Hindi, Gujarati', 1.0, 'Interventional cardiology, heart failure and preventive cardiac care.'),
        ('Dr. Rohan Kapadia', 'MD, DNB Cardiology', 11, 'English, Hindi', 0.8, 'Hypertension, rhythm disorders and cardiac rehabilitation.'),
    ],
    'OPD-PED': [
        ('Dr. Anita Desai', 'MD Pediatrics', 14, 'English, Hindi, Gujarati', 1.0, 'Newborn and child health, vaccinations and growth monitoring.'),
        ('Dr. Imran Qureshi', 'DCH, DNB Pediatrics', 9, 'English, Hindi, Urdu', 0.8, 'Childhood infections, allergies and asthma.'),
    ],
    'OPD-ORTH': [
        ('Dr. Vikram Patel', 'MS Orthopedics', 20, 'English, Hindi, Gujarati', 1.0, 'Joint replacement, sports injuries and arthroscopy.'),
        ('Dr. Nisha Trivedi', 'DNB Orthopedics', 8, 'English, Gujarati', 0.8, 'Fractures, spine and back pain management.'),
    ],
    'OPD-DERM': [
        ('Dr. Kavita Joshi', 'MD Dermatology', 13, 'English, Hindi, Gujarati', 1.0, 'Acne, pigmentation, hair loss and skin allergies.'),
        ('Dr. Arjun Mehta', 'MD, DVL', 7, 'English, Hindi', 0.8, 'Eczema, psoriasis and cosmetic dermatology.'),
    ],
}
DENTAL_SERVICES = [
    ('Dental Check-up & Consultation', 'DEN-CHK', 'Dental', 'checkup', 300, 1.6, False, '', None, False, 0),
    ('Teeth Cleaning & Scaling', 'DEN-SCALE', 'Dental', 'checkup', 800, 1.6, False, '', None, False, 0),
    ('Teeth Whitening', 'DEN-WHITE', 'Dental', 'checkup', 4000, 1.6, False, '', None, False, 18),
    ('Full Mouth Dental X-Ray (OPG)', 'DEN-OPG', 'Dental', 'test', 600, 1.5, False, '', 1, False, 0),
]
EYE_SERVICES = [
    ('Comprehensive Eye Check-up', 'EYE-COMP', 'Eye', 'checkup', 400, 1.6, False, '', None, False, 0),
    ('Computerised Vision Test', 'EYE-VIS', 'Eye', 'checkup', 300, 1.6, False, '', None, False, 0),
    ('Retina Screening (Fundus)', 'EYE-FUND', 'Eye', 'test', 1000, 1.5, False, '', 2, False, 0),
    ('Glaucoma Screening', 'EYE-GLAU', 'Eye', 'test', 700, 1.5, False, '', 2, False, 0),
]

# name, category, area, lat, lng, address line, pincode, price multiplier (rounded to the nearest 50), accreditation, extra flags
VENDORS = [
    ('Sterling Diagnostics', 'diagnostic_centre', 'Navrangpura', 23.0395, 72.5617, 'Swastik Cross Roads, C G Road', '380009', 1.00, 'NABL', {}),
    ('Pulse Path Labs', 'diagnostic_centre', 'Satellite', 23.0262, 72.5846, 'Jodhpur Cross Roads', '380015', 0.95, 'NABL', {}),
    ('Vedic Care Diagnostics', 'diagnostic_centre', 'Bodakdev', 23.0420, 72.5130, 'Sarkhej-Gandhinagar Highway', '380054', 1.10, 'NABL, CAP', {}),
    ('Nova Imaging & Lab', 'diagnostic_centre', 'Vastrapur', 23.0368, 72.5286, 'Near Vastrapur Lake', '380015', 1.05, 'NABL', {}),
    ('Riverfront Health Labs', 'diagnostic_centre', 'Paldi', 23.0107, 72.5608, 'Paldi Char Rasta', '380007', 0.90, '', {}),
    ('Shreeji Pathology Centre', 'diagnostic_centre', 'Maninagar', 22.9985, 72.6008, 'Maninagar Cross Road', '380008', 0.85, '', {}),
    ('Arogya Multispeciality Hospital', 'hospital', 'Thaltej', 23.0515, 72.5048, 'Thaltej-Shilaj Road', '380059', 1.15,
     'NABH, NABL', {'ipd': True, 'beds': 220, 'emergency': True, 'ambulance': True, 'cashless': True,
                    'specialities': ['Cardiology', 'Orthopedics', 'Neurology', 'Pediatrics']}),
    ('Lotus Super Speciality Hospital', 'hospital', 'SG Highway', 23.0735, 72.5189, 'Near Iscon Temple, SG Highway', '380054', 1.20,
     'NABH', {'ipd': True, 'beds': 350, 'emergency': True, 'ambulance': True, 'cashless': True,
              'specialities': ['Oncology', 'Cardiology', 'Gastroenterology', 'Nephrology']}),
    ('Sabarmati Care Hospital', 'hospital', 'Naranpura', 23.0562, 72.5598, 'Naranpura Char Rasta', '380013', 1.00,
     'NABH', {'ipd': True, 'beds': 120, 'emergency': True, 'ambulance': False, 'cashless': True,
              'specialities': ['General Medicine', 'Gynecology', 'Orthopedics']}),
    ('Healing Hands Clinic', 'clinic', 'Prahlad Nagar', 23.0131, 72.5113, 'Corporate Road, Prahlad Nagar', '380015', 1.00, '', {}),
    ('Family First Clinic', 'clinic', 'Navrangpura', 23.0350, 72.5560, 'Law Garden Road', '380006', 0.95, '', {}),
    ('Wellspring Medical Clinic', 'clinic', 'Gota', 23.0985, 72.5453, 'Gota Cross Road', '382481', 0.90, '', {}),
    ('Smile Studio Dental', 'dental_clinic', 'Bodakdev', 23.0440, 72.5190, 'Judges Bungalow Road', '380054', 1.00, '', {}),
    ('Pearl Dental Care', 'dental_clinic', 'Satellite', 23.0230, 72.5790, 'Shyamal Cross Roads', '380015', 0.95, '', {}),
    ('Clear Vision Eye Centre', 'eye_care_centre', 'Vastrapur', 23.0400, 72.5300, 'Vastrapur, Near Himalaya Mall', '380015', 1.00, '', {}),
    ('Netra Eye Hospital', 'eye_care_centre', 'Maninagar', 23.0010, 72.5990, 'Maninagar East', '380008', 0.90, '', {}),
    ('Bopal Wellness Clinic', 'clinic', 'Bopal', 23.0325, 72.4660, 'Bopal Ghuma Road', '380058', 1.00, '', {}),
]

EVENTS = [
    ('Morning Yoga for Stress Relief', 'yoga', 'offline', 3, 7, 'Kankaria Lakefront Garden', 'Kankaria, Maninagar', 22.9999, 72.6014, False, 0, 60,
     'A relaxed one-hour session covering breathing, light stretching and guided meditation.'),
    ('Heart Health Webinar with a Cardiologist', 'webinar', 'online', 5, 19, '', '', None, None, False, 0, 500,
     'Understand blood pressure, cholesterol and warning signs. Live Q&A at the end.'),
    ('Free Diabetes Screening Camp', 'health_camp', 'offline', 9, 9, 'Satellite Community Hall', 'Jodhpur Cross Roads, Satellite', 23.0262, 72.5846, False, 0, 200,
     'Free blood-sugar and BP screening with on-the-spot counselling.'),
    ('Mindful Eating Workshop', 'workshop', 'offline', 12, 11, 'Vastrapur Wellness Studio', 'Vastrapur', 23.0368, 72.5286, True, 199, 40,
     'Hands-on workshop on building a balanced plate, reading labels and portion control.'),
    ('Women\'s Health Awareness Webinar', 'webinar', 'online', 16, 18, '', '', None, None, False, 0, 300,
     'Hormonal health, nutrition and preventive screening explained in simple terms.'),
]


class Command(BaseCommand):
    help = 'Load demo vendors, tests, events and test logins (Ahmedabad).'

    @transaction.atomic
    def handle(self, *args, **options):
        PlatformSetting.get_solo()
        categories = self._service_categories()
        test_categories = {}
        vendor_count = service_count = 0

        for index, row in enumerate(VENDORS, start=1):
            vendor = self._vendor(index, row, categories)
            self._availability(vendor)
            vendor_count += 1
            service_count += self._services(vendor, categories, test_categories, row[7])

        event_count = self._events()
        self._users()

        self.stdout.write(self.style.SUCCESS(
            f'Seeded {vendor_count} vendors, {service_count} tests/services, {event_count} events.'))
        self.stdout.write('\nTest logins (OTP is shown / auto-filled on the login screen):')
        self.stdout.write('  Customer : 9999900001')
        self.stdout.write('  Staff    : 9999900000')
        self.stdout.write('  Vendor   : 9825000101 (Sterling Diagnostics), 9825000107 (Arogya Hospital)')
        self.stdout.write('\nTip: in the app, pick "Navrangpura" or "Satellite" as location to see vendors nearby.')

    def _service_categories(self):
        result = {}
        for code, name, description, icon, bookable, order, kind, events_group in SERVICE_CATEGORIES:
            category, _ = ServiceCategory.objects.update_or_create(
                code=code, defaults={'name': name, 'short_description': description, 'icon': icon,
                                     'is_bookable': bookable, 'display_order': order, 'active': True,
                                     'kind': kind, 'events_group': events_group})
            result[code] = category
        return result

    def _vendor(self, index, row, categories):
        name, category, area, lat, lng, address, pincode, _, accreditation, extra = row
        phone = f'98250001{index:02d}'
        user, _ = User.objects.get_or_create(
            contact_number=phone, defaults={'role': User.ROLE_VENDOR, 'first_name': name, 'is_mobile_verified': True})
        vendor, _ = Vendor.objects.update_or_create(
            name=name,
            defaults={
                'user': user, 'category': category, 'active': True, 'approval_status': Vendor.APPROVAL_APPROVED,
                'description': f'{name} is a trusted {dict(Vendor.CATEGORY_CHOICES)[category].lower()} in {area}, Ahmedabad.',
                'email': f'care{index}@example.com', 'contact_number': phone,
                'contact_person_name': 'Front Desk', 'contact_person_phone': phone,
                'address_line1': address, 'address_line2': area, 'landmark': area,
                'city': 'Ahmedabad', 'state': 'Gujarat', 'pincode': pincode,
                'latitude': Decimal(str(lat)), 'longitude': Decimal(str(lng)),
                'accreditations': accreditation, 'gst_registered': True,
                'is_ipd_hospital': extra.get('ipd', False), 'bed_count': extra.get('beds'),
                'emergency_available': extra.get('emergency', False),
                'ambulance_available': extra.get('ambulance', False),
                'cashless_available': extra.get('cashless', False),
                'specialities': extra.get('specialities', []), 'display_order': index,
                'source': Vendor.SOURCE_STAFF,
            })
        mapping = {
            'diagnostic_centre': ['dc-test'],
            'hospital': ['dc-test', 'opd', 'ipd'],
            'clinic': ['opd'],
            'dental_clinic': ['dental-checkup'],
            'eye_care_centre': ['eye-checkup'],
        }
        vendor.service_categories.set([categories[c] for c in mapping[category]])
        return vendor

    def _availability(self, vendor):
        """Mon-Sat 9am-6pm with a lunch break; hospitals also open Sunday mornings."""
        vendor.availability.all().delete()
        rows = [
            VendorAvailability(
                vendor=vendor, weekday=weekday, start_time=time(9, 0), end_time=time(18, 0),
                break_start=time(13, 0), break_end=time(14, 0), slot_duration_minutes=30, capacity_per_slot=3)
            for weekday in range(6)
        ]
        if vendor.category == 'hospital':
            rows.append(VendorAvailability(
                vendor=vendor, weekday=6, start_time=time(9, 0), end_time=time(13, 0),
                slot_duration_minutes=30, capacity_per_slot=2))
        VendorAvailability.objects.bulk_create(rows)

    @staticmethod
    def _round_to_50(value):
        return max(Decimal('50'), (value / 50).to_integral_value(rounding=ROUND_HALF_UP) * 50)

    def _test_category(self, cache, name):
        if name not in cache:
            slug = name.lower().replace(' ', '-').replace('&', 'and')
            cache[name], _ = TestCategory.objects.get_or_create(slug=slug, defaults={'name': name})
        return cache[name]

    def _services(self, vendor, categories, cache, multiplier):
        plan = {
            'diagnostic_centre': [('dc-test', DC_TESTS)],
            'hospital': [('dc-test', DC_TESTS[:8] + DC_TESTS[9:11] + DC_TESTS[11:13]), ('opd', OPD_SERVICES)],
            'clinic': [('opd', OPD_SERVICES[:3] + OPD_SERVICES[4:])],
            'dental_clinic': [('dental-checkup', DENTAL_SERVICES)],
            'eye_care_centre': [('eye-checkup', EYE_SERVICES)],
        }[vendor.category]
        created = 0
        for category_code, catalog in plan:
            for order, row in enumerate(catalog):
                name, code, group, kind, base, mrp_factor, fasting, sample, tat, home, gst = row
                customer_price = self._round_to_50(Decimal(base) * Decimal(str(multiplier)))
                vendor_price = (customer_price * VENDOR_SHARE).quantize(Decimal('1'), rounding=ROUND_HALF_UP)
                mrp = customer_price
                defaults = {
                    'service_category': categories[category_code], 'category': self._test_category(cache, group),
                    'service_type': kind, 'name': name, 'status': VendorService.STATUS_APPROVED, 'active': True,
                    'submitted_via': VendorService.SOURCE_STAFF, 'description': f'{name} at {vendor.name}.',
                    'fasting_required': fasting, 'sample_type': sample, 'report_tat_hours': tat,
                    'home_collection_available': home and vendor.category == 'diagnostic_centre',
                    'preparation_instructions': '8-12 hours fasting required. Water is allowed.' if fasting else '',
                    'mrp': mrp, 'vendor_price': vendor_price, 'markup_type': VendorService.MARKUP_NONE,
                    'markup_value': Decimal('0'), 'customer_price': customer_price,
                    'gst_percent': Decimal(gst) or GST_PERCENT, 'price_includes_gst': False,
                    'is_featured': kind == 'package' or code in ('CBC', 'EYE-COMP', 'DEN-CHK', 'OPD-GP'),
                    'display_order': order, 'is_group': code in OPD_DOCTORS, 'parent': None,
                }
                if defaults['is_group']:
                    defaults.update(mrp=Decimal('0'), vendor_price=Decimal('0'), customer_price=Decimal('0'), is_featured=False,
                                    description=f'Choose the doctor you want to see at {vendor.name}.')
                service, _ = VendorService.objects.update_or_create(vendor=vendor, code=code, defaults=defaults)
                created += 1
                if service.is_group:
                    created += self._doctors(vendor, service, code, base, multiplier)
        return created

    def _doctors(self, vendor, group, group_code, base, multiplier):
        """Each doctor is a service of their own under the consultation, with their own MRP and vendor rate."""
        count = 0
        for number, (name, qualification, years, languages, factor, about) in enumerate(OPD_DOCTORS[group_code], start=1):
            customer_price = self._round_to_50(Decimal(base) * Decimal(str(multiplier)) * Decimal(str(factor)))
            vendor_price = (customer_price * VENDOR_SHARE).quantize(Decimal('1'), rounding=ROUND_HALF_UP)
            VendorService.objects.update_or_create(
                vendor=vendor, code=f'{group_code}-D{number}',
                defaults={
                    'parent': group, 'is_group': False, 'service_category': group.service_category, 'category': group.category,
                    'service_type': 'consultation', 'name': name, 'doctor_name': name, 'doctor_qualification': qualification,
                    'doctor_experience_years': years, 'doctor_registration_no': f'GMC-{vendor.id:03d}{number:02d}{years:02d}',
                    'doctor_languages': languages, 'description': about, 'status': VendorService.STATUS_APPROVED,
                    'active': True, 'submitted_via': VendorService.SOURCE_STAFF, 'duration_minutes': 15,
                    'mrp': customer_price, 'vendor_price': vendor_price, 'markup_type': VendorService.MARKUP_NONE,
                    'markup_value': Decimal('0'), 'customer_price': customer_price, 'gst_percent': GST_PERCENT,
                    'price_includes_gst': False, 'display_order': number,
                })
            count += 1
        return count

    def _events(self):
        now = timezone.now()
        count = 0
        for (title, kind, mode, days, hour, venue, address, lat, lng, paid, price, capacity, description) in EVENTS:
            start = (now + timedelta(days=days)).replace(hour=hour % 24, minute=0, second=0, microsecond=0)
            Event.objects.update_or_create(
                title=title,
                defaults={
                    'event_type': kind, 'mode': mode, 'short_description': description[:300], 'description': description,
                    'start_datetime': start, 'end_datetime': start + timedelta(hours=2),
                    'registration_deadline': start - timedelta(hours=2),
                    'venue_name': venue, 'venue_address': address, 'city': 'Ahmedabad',
                    'latitude': lat, 'longitude': lng, 'capacity': capacity,
                    'is_paid': paid, 'price': Decimal(price), 'status': Event.STATUS_PUBLISHED, 'active': True,
                    'meeting_link': 'https://meet.example.com/ewellness' if mode == 'online' else '',
                })
            count += 1
        return count

    def _users(self):
        staff, _ = User.objects.get_or_create(
            contact_number='9999900000',
            defaults={'role': User.ROLE_STAFF, 'first_name': 'Admin', 'last_name': 'Staff', 'is_mobile_verified': True})
        StaffProfile.objects.get_or_create(user=staff)
        customer, _ = User.objects.get_or_create(
            contact_number='9999900001',
            defaults={'role': User.ROLE_CUSTOMER, 'first_name': 'Test', 'last_name': 'Customer', 'is_mobile_verified': True})
        CustomerProfile.objects.get_or_create(user=customer)
