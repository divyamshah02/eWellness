import re

from rest_framework import serializers

from utils.helpers import normalize_mobile

GSTIN_PATTERN = re.compile(r'^\d{2}[A-Z]{5}\d{4}[A-Z][A-Z\d]Z[A-Z\d]$')


class QuoteSerializer(serializers.Serializer):
    vendor_id = serializers.IntegerField()
    service_ids = serializers.ListField(child=serializers.IntegerField(), allow_empty=False, max_length=20)


class CreateBookingSerializer(QuoteSerializer):
    date = serializers.DateField()
    time = serializers.TimeField(input_formats=['%H:%M'])
    patient_name = serializers.CharField(max_length=150)
    patient_age = serializers.IntegerField(min_value=0, max_value=120, required=False, allow_null=True)
    patient_gender = serializers.ChoiceField(choices=['male', 'female', 'other'], required=False, allow_blank=True)
    patient_mobile = serializers.CharField(max_length=15, required=False, allow_blank=True)
    notes = serializers.CharField(max_length=500, required=False, allow_blank=True)
    gst_number = serializers.CharField(max_length=15, required=False, allow_blank=True)
    gst_address = serializers.CharField(max_length=300, required=False, allow_blank=True)

    def validate_gst_number(self, value):
        value = value.strip().upper()
        if value and not GSTIN_PATTERN.match(value):
            raise serializers.ValidationError('Enter a valid 15 character GST number.')
        return value

    def validate(self, attrs):
        number = attrs.get('gst_number', '')
        address = (attrs.get('gst_address') or '').strip()
        if number and not address:
            raise serializers.ValidationError({'gst_address': 'Enter the address registered with this GST number.'})
        if address and not number:
            raise serializers.ValidationError({'gst_number': 'Enter the GST number for this address.'})
        attrs['gst_address'] = address
        return attrs

    def validate_patient_name(self, value):
        value = value.strip()
        if len(value) < 2:
            raise serializers.ValidationError('Please enter the patient name.')
        return value

    def validate_patient_mobile(self, value):
        mobile = normalize_mobile(value)
        if value and len(mobile) != 10:
            raise serializers.ValidationError('Enter a valid 10 digit mobile number.')
        return mobile


class RescheduleSerializer(serializers.Serializer):
    appointment_id = serializers.IntegerField()
    date = serializers.DateField()
    time = serializers.TimeField(input_formats=['%H:%M'])
    reason = serializers.CharField(max_length=255, required=False, allow_blank=True)


class CancelBookingSerializer(serializers.Serializer):
    appointment_id = serializers.IntegerField(min_value=1)
    reason = serializers.CharField(max_length=255, required=False, allow_blank=True)


class RespondRescheduleSerializer(serializers.Serializer):
    appointment_id = serializers.IntegerField(min_value=1)
    accept = serializers.BooleanField()
