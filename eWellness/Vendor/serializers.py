from decimal import Decimal

from rest_framework import serializers

from Catalog.models import VendorService


class AppointmentRefSerializer(serializers.Serializer):
    appointment_id = serializers.IntegerField(min_value=1)


class VisitSerializer(AppointmentRefSerializer):
    visited = serializers.BooleanField()
    reason = serializers.CharField(required=False, allow_blank=True, max_length=240, default='')
    remarks = serializers.CharField(required=False, allow_blank=True, max_length=2000, default='')

    def validate(self, attrs):
        if not attrs['visited'] and len(attrs.get('reason', '').strip()) < 3:
            raise serializers.ValidationError('Please tell us why the patient did not visit.')
        return attrs


class VendorRescheduleSerializer(AppointmentRefSerializer):
    date = serializers.DateField()
    time = serializers.TimeField(input_formats=['%H:%M', '%H:%M:%S'])
    reason = serializers.CharField(required=False, allow_blank=True, max_length=240, default='')


class RescheduleAnswerSerializer(AppointmentRefSerializer):
    accept = serializers.BooleanField()
    reason = serializers.CharField(required=False, allow_blank=True, max_length=240, default='')


class NotesSerializer(AppointmentRefSerializer):
    remarks = serializers.CharField(allow_blank=True, max_length=2000)


class DocumentUploadSerializer(AppointmentRefSerializer):
    file = serializers.FileField()
    document_type = serializers.ChoiceField(choices=['prescription', 'report', 'other'], default='report')
    title = serializers.CharField(required=False, allow_blank=True, max_length=200, default='')
    remarks = serializers.CharField(required=False, allow_blank=True, max_length=1000, default='')


class DocumentRefSerializer(AppointmentRefSerializer):
    document_id = serializers.IntegerField(min_value=1)


class ServiceSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=250, required=False, allow_blank=True, default='')
    service_category_id = serializers.IntegerField(min_value=1, required=False, allow_null=True, default=None)
    is_group = serializers.BooleanField(required=False, default=False)
    parent_id = serializers.IntegerField(min_value=1, required=False, allow_null=True, default=None)
    doctor_name = serializers.CharField(max_length=150, required=False, allow_blank=True, default='')
    doctor_qualification = serializers.CharField(max_length=200, required=False, allow_blank=True, default='')
    doctor_experience_years = serializers.IntegerField(required=False, allow_null=True, min_value=0, max_value=80, default=None)
    doctor_registration_no = serializers.CharField(max_length=60, required=False, allow_blank=True, default='')
    doctor_languages = serializers.CharField(max_length=200, required=False, allow_blank=True, default='')
    category_id = serializers.IntegerField(required=False, allow_null=True, default=None)
    service_type = serializers.ChoiceField(choices=[c[0] for c in VendorService.TYPE_CHOICES], default='test')
    code = serializers.CharField(required=False, allow_blank=True, max_length=60, default='')
    description = serializers.CharField(required=False, allow_blank=True, max_length=3000, default='')
    includes = serializers.ListField(
        child=serializers.CharField(max_length=160), required=False, default=list, max_length=80)
    preparation_instructions = serializers.CharField(required=False, allow_blank=True, max_length=1000, default='')
    sample_type = serializers.CharField(required=False, allow_blank=True, max_length=80, default='')
    fasting_required = serializers.BooleanField(required=False, default=False)
    home_collection_available = serializers.BooleanField(required=False, default=False)
    report_tat_hours = serializers.IntegerField(required=False, allow_null=True, min_value=0, max_value=2000, default=None)
    duration_minutes = serializers.IntegerField(required=False, min_value=5, max_value=480, default=30)
    mrp = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0, required=False, default=Decimal('0'))
    vendor_price = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0, required=False, default=Decimal('0'))
    gst_percent = serializers.DecimalField(max_digits=5, decimal_places=2, min_value=0, max_value=100, default=0)
    price_includes_gst = serializers.BooleanField(required=False, default=False)

    def validate(self, attrs):
        attrs['name'] = attrs['name'].strip()
        if attrs['is_group']:
            if attrs['parent_id']:
                raise serializers.ValidationError('A consultation group cannot sit inside another group.')
            if not attrs['name']:
                raise serializers.ValidationError('Enter a name for this consultation.')
            if not attrs['service_category_id']:
                raise serializers.ValidationError('Choose a service type.')
            attrs.update(mrp=Decimal('0'), vendor_price=Decimal('0'), service_type='consultation')
            return attrs

        if attrs['parent_id']:
            attrs['doctor_name'] = attrs['doctor_name'].strip()
            if not attrs['doctor_name']:
                raise serializers.ValidationError("Enter the doctor's name.")
            attrs['name'] = attrs['doctor_name']
            attrs['service_type'] = 'consultation'
        else:
            if not attrs['name']:
                raise serializers.ValidationError('Enter a name.')
            if not attrs['service_category_id']:
                raise serializers.ValidationError('Choose a service type.')

        if attrs['mrp'] < Decimal('0.01'):
            raise serializers.ValidationError('Enter the MRP, the price the customer pays before GST.')
        if attrs['vendor_price'] > attrs['mrp']:
            raise serializers.ValidationError('Your rate cannot be higher than the MRP.')
        return attrs


class ServiceUpdateSerializer(ServiceSerializer):
    service_id = serializers.IntegerField(min_value=1)


class ServiceRefSerializer(serializers.Serializer):
    service_id = serializers.IntegerField(min_value=1)


class ServiceActiveSerializer(ServiceRefSerializer):
    active = serializers.BooleanField()


class ProfileSerializer(serializers.Serializer):
    description = serializers.CharField(required=False, allow_blank=True, max_length=3000, default='')
    website = serializers.URLField(required=False, allow_blank=True, default='')
    email = serializers.EmailField(required=False, allow_blank=True, default='')
    contact_number = serializers.RegexField(r'^[0-9]{10}$', error_messages={'invalid': 'Enter a 10 digit mobile number.'})
    alternate_contact_number = serializers.RegexField(
        r'^[0-9]{10}$', required=False, allow_blank=True, default='',
        error_messages={'invalid': 'Enter a 10 digit mobile number.'})
    contact_person_name = serializers.CharField(required=False, allow_blank=True, max_length=150, default='')
    contact_person_designation = serializers.CharField(required=False, allow_blank=True, max_length=100, default='')
    contact_person_phone = serializers.RegexField(
        r'^[0-9]{10}$', required=False, allow_blank=True, default='',
        error_messages={'invalid': 'Enter a 10 digit mobile number.'})
    contact_person_email = serializers.EmailField(required=False, allow_blank=True, default='')
    address_line1 = serializers.CharField(max_length=255)
    address_line2 = serializers.CharField(required=False, allow_blank=True, max_length=255, default='')
    landmark = serializers.CharField(required=False, allow_blank=True, max_length=150, default='')
    city = serializers.CharField(max_length=100)
    state = serializers.CharField(required=False, allow_blank=True, max_length=100, default='')
    pincode = serializers.RegexField(r'^[0-9]{6}$', error_messages={'invalid': 'Enter a 6 digit pincode.'})
    facilities = serializers.ListField(child=serializers.CharField(max_length=80), required=False, default=list, max_length=40)
    bank_account_name = serializers.CharField(required=False, allow_blank=True, max_length=150, default='')
    bank_name = serializers.CharField(required=False, allow_blank=True, max_length=150, default='')
    bank_account_number = serializers.RegexField(
        r'^[0-9]{6,30}$', required=False, allow_blank=True, default='',
        error_messages={'invalid': 'Enter a valid account number (digits only).'})
    bank_ifsc = serializers.RegexField(
        r'^[A-Za-z]{4}0[A-Za-z0-9]{6}$', required=False, allow_blank=True, default='',
        error_messages={'invalid': 'Enter a valid IFSC code.'})
    upi_id = serializers.CharField(required=False, allow_blank=True, max_length=100, default='')


class AvailabilityDaySerializer(serializers.Serializer):
    weekday = serializers.IntegerField(min_value=0, max_value=6)
    enabled = serializers.BooleanField()
    start = serializers.TimeField(input_formats=['%H:%M', '%H:%M:%S'], required=False, allow_null=True, default=None)
    end = serializers.TimeField(input_formats=['%H:%M', '%H:%M:%S'], required=False, allow_null=True, default=None)
    break_start = serializers.TimeField(input_formats=['%H:%M', '%H:%M:%S'], required=False, allow_null=True, default=None)
    break_end = serializers.TimeField(input_formats=['%H:%M', '%H:%M:%S'], required=False, allow_null=True, default=None)
    slot_minutes = serializers.IntegerField(min_value=10, max_value=240, default=30)
    capacity = serializers.IntegerField(min_value=1, max_value=50, default=1)


class AvailabilitySerializer(serializers.Serializer):
    days = AvailabilityDaySerializer(many=True)


class BlockSerializer(serializers.Serializer):
    date = serializers.DateField()
    start_time = serializers.TimeField(input_formats=['%H:%M', '%H:%M:%S'], required=False, allow_null=True, default=None)
    end_time = serializers.TimeField(input_formats=['%H:%M', '%H:%M:%S'], required=False, allow_null=True, default=None)
    reason = serializers.CharField(required=False, allow_blank=True, max_length=200, default='')


class BlockRefSerializer(serializers.Serializer):
    block_id = serializers.IntegerField(min_value=1)
