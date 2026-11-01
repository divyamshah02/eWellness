from rest_framework import serializers

from utils.helpers import normalize_mobile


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


class RespondRescheduleSerializer(serializers.Serializer):
    appointment_id = serializers.IntegerField(min_value=1)
    accept = serializers.BooleanField()
