from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny

from utils.decorators import check_authentication, handle_exceptions
from utils.exceptions import ServiceError
from utils.responses import success_response

from . import services


def _token(request):
    token = (request.data.get('token') or '').strip()
    if not token:
        raise ServiceError('Payment link is missing.')
    return token


class PaymentViewSet(viewsets.ViewSet):
    permission_classes = [AllowAny]

    @action(detail=False, methods=['post'], url_path='create-order')
    @handle_exceptions
    @check_authentication('customer')
    def create_order(self, request):
        return success_response(services.create_order(request.user, _token(request)))

    @action(detail=False, methods=['post'], url_path='verify')
    @handle_exceptions
    @check_authentication('customer')
    def verify(self, request):
        appointment = services.verify_payment(
            request.user, _token(request), request.data.get('razorpay_order_id', ''),
            request.data.get('razorpay_payment_id', ''), request.data.get('razorpay_signature', ''))
        return success_response({'appointment_id': appointment.id, 'redirect': f'/customer/appointment/{appointment.id}/?paid=1'})

    @action(detail=False, methods=['post'], url_path='webhook', authentication_classes=[], permission_classes=[AllowAny])
    @handle_exceptions
    def webhook(self, request):
        """Called by Razorpay, not by a logged in user. Trust comes from the HMAC signature header."""
        return success_response(services.handle_webhook(request.body, request.headers.get('X-Razorpay-Signature', '')))

    @action(detail=False, methods=['post'], url_path='test-pay')
    @handle_exceptions
    @check_authentication('customer')
    def test_pay(self, request):
        appointment = services.test_pay(request.user, _token(request))
        return success_response({'appointment_id': appointment.id, 'redirect': f'/customer/appointment/{appointment.id}/?paid=1'})
