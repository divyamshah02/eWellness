from django.contrib.auth import logout
from urllib.parse import quote

from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny

from utils.decorators import check_authentication, handle_exceptions
from utils.responses import error_response, first_serializer_error, success_response

from . import services
from .serializers import SendOtpSerializer, SetPasscodeSerializer, VerifyOtpSerializer, VerifyPasscodeSerializer


class AuthViewSet(viewsets.ViewSet):
    """Global login for every role (customer / vendor / staff). Mobile number + OTP."""

    permission_classes = [AllowAny]

    @action(detail=False, methods=['post'], url_path='send-otp')
    @handle_exceptions
    def send_otp(self, request):
        serializer = SendOtpSerializer(data=request.data)
        if not serializer.is_valid():
            return error_response(first_serializer_error(serializer), status.HTTP_400_BAD_REQUEST)

        payload = services.send_login_otp(request, serializer.validated_data['mobile'])
        return success_response(payload)

    @action(detail=False, methods=['post'], url_path='verify-otp')
    @handle_exceptions
    def verify_otp(self, request):
        serializer = VerifyOtpSerializer(data=request.data)
        if not serializer.is_valid():
            return error_response(first_serializer_error(serializer), status.HTTP_400_BAD_REQUEST)

        data = serializer.validated_data
        user, created = services.verify_login_otp(
            request, data['mobile'], data['otp'], data['name'], data['reset_passcode'], data['email'])

        user_data = services.serialize_session_user(user)
        user_data['redirect_url'] = services.safe_next_url(request, data['next'], user_data['home_url'])
        if user.role == 'customer' and not user.has_passcode:
            # Brand new customers (and anyone resetting a forgotten passcode) create a 4 digit passcode first.
            user_data['redirect_url'] = '/passcode/?next=' + quote(user_data['redirect_url'])
        return success_response({
            'user': user_data, 'is_new_user': created, 'redirect_url': user_data['redirect_url'],
            'passcode_setup': user.role == 'customer' and not user.has_passcode})

    @action(detail=False, methods=['post'], url_path='set-passcode')
    @handle_exceptions
    @check_authentication('customer')
    def set_passcode(self, request):
        serializer = SetPasscodeSerializer(data=request.data)
        if not serializer.is_valid():
            return error_response(first_serializer_error(serializer), status.HTTP_400_BAD_REQUEST)
        data = serializer.validated_data
        services.set_new_passcode(request, request.user, data['passcode'], data['confirm_passcode'])
        home = services.serialize_session_user(request.user)['home_url']
        return success_response({'redirect_url': services.safe_next_url(request, data['next'], home)})

    @action(detail=False, methods=['post'], url_path='verify-passcode')
    @handle_exceptions
    @check_authentication('customer')
    def verify_passcode(self, request):
        serializer = VerifyPasscodeSerializer(data=request.data)
        if not serializer.is_valid():
            return error_response(first_serializer_error(serializer), status.HTTP_400_BAD_REQUEST)
        data = serializer.validated_data
        services.verify_user_passcode(request, request.user, data['passcode'])
        home = services.serialize_session_user(request.user)['home_url']
        return success_response({'redirect_url': services.safe_next_url(request, data['next'], home)})

    @action(detail=False, methods=['get'], url_path='me')
    @handle_exceptions
    @check_authentication()
    def me(self, request):
        return success_response({'user': services.serialize_session_user(request.user)})

    @action(detail=False, methods=['post'], url_path='logout')
    @handle_exceptions
    def logout(self, request):
        logout(request)
        return success_response({'redirect_url': '/login/'})
