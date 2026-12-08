from rest_framework import serializers

from utils.helpers import normalize_mobile


class MobileField(serializers.CharField):
    """Accepts '+91 98765 43210' style input and returns the normalised number."""

    def to_internal_value(self, data):
        mobile = normalize_mobile(super().to_internal_value(data))
        if len(mobile) != 10 or mobile[0] not in '6789':
            raise serializers.ValidationError("Enter a valid 10 digit mobile number.")
        return mobile


class SendOtpSerializer(serializers.Serializer):
    mobile = MobileField(max_length=20)


class AdminLoginSerializer(serializers.Serializer):
    mobile = MobileField(max_length=20)
    password = serializers.CharField(
        max_length=128, trim_whitespace=False, error_messages={'blank': 'Enter your password.', 'required': 'Enter your password.'})
    next = serializers.CharField(max_length=300, required=False, allow_blank=True, default='')


class VerifyOtpSerializer(serializers.Serializer):
    mobile = MobileField(max_length=20)
    otp = serializers.RegexField(r'^\d{6}$', error_messages={'invalid': 'Enter the 6 digit OTP.'})
    name = serializers.CharField(max_length=150, required=False, allow_blank=True, default='')
    email = serializers.EmailField(
        max_length=254, required=False, allow_blank=True, default='',
        error_messages={'invalid': 'Enter a valid email address.'})
    next = serializers.CharField(max_length=300, required=False, allow_blank=True, default='')
    reset_passcode = serializers.BooleanField(required=False, default=False)


class SetPasscodeSerializer(serializers.Serializer):
    passcode = serializers.RegexField(r'^\d{4}$', error_messages={'invalid': 'Passcode must be exactly 4 digits.'})
    confirm_passcode = serializers.RegexField(r'^\d{4}$', error_messages={'invalid': 'Passcode must be exactly 4 digits.'})
    next = serializers.CharField(max_length=300, required=False, allow_blank=True, default='')


class VerifyPasscodeSerializer(serializers.Serializer):
    passcode = serializers.RegexField(r'^\d{4}$', error_messages={'invalid': 'Passcode must be exactly 4 digits.'})
    next = serializers.CharField(max_length=300, required=False, allow_blank=True, default='')
