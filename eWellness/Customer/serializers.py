from rest_framework import serializers


class ProfileSerializer(serializers.Serializer):
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150, required=False, allow_blank=True, default='')
    email = serializers.EmailField(
        max_length=254, error_messages={'required': 'Enter your email address.', 'blank': 'Enter your email address.',
                                        'invalid': 'Enter a valid email address.'})


class LocationSerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lng = serializers.FloatField(min_value=-180, max_value=180)
    label = serializers.CharField(required=False, allow_blank=True, max_length=120, default='')
    source = serializers.ChoiceField(choices=['gps', 'area', 'search', 'default'], required=False, default='gps')
