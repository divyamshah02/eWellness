import mimetypes
from datetime import date as date_cls

from django.http import FileResponse
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny

from utils.decorators import check_authentication, handle_exceptions
from utils.exceptions import ServiceError
from utils.responses import error_response, first_serializer_error, success_response

from . import services
from .serializers import (
    CancelBookingSerializer, CreateBookingSerializer, QuoteSerializer, RescheduleSerializer, RespondRescheduleSerializer)


def _int_param(request, name):
    try:
        return int(request.query_params.get(name, ''))
    except (TypeError, ValueError):
        raise ServiceError(f'Missing or invalid {name.replace("_", " ")}.')


class BookingViewSet(viewsets.ViewSet):
    """Customer booking journey: browse partners, pick tests, choose a slot, create the appointment."""

    permission_classes = [AllowAny]

    @action(detail=False, methods=['get'], url_path='vendors')
    @handle_exceptions
    @check_authentication('customer')
    def vendors(self, request):
        data = services.browse_vendors(
            request, request.query_params.get('q', ''), request.query_params.get('category', ''))
        return success_response(data)

    @action(detail=False, methods=['get'], url_path='vendor')
    @handle_exceptions
    @check_authentication('customer')
    def vendor(self, request):
        data = services.vendor_detail(
            request, _int_param(request, 'vendor_id'), request.query_params.get('q', '').strip(),
            request.query_params.get('type', ''))
        return success_response(data)

    @action(detail=False, methods=['post'], url_path='quote')
    @handle_exceptions
    @check_authentication('customer')
    def quote(self, request):
        serializer = QuoteSerializer(data=request.data)
        if not serializer.is_valid():
            return error_response(first_serializer_error(serializer), status.HTTP_400_BAD_REQUEST)
        data = serializer.validated_data
        vendor = services._live_vendor(data['vendor_id'])
        return success_response(services.serialize_quote(services.build_quote(vendor, data['service_ids'])))

    @action(detail=False, methods=['get'], url_path='schedule')
    @handle_exceptions
    @check_authentication('customer')
    def schedule(self, request):
        selected = request.query_params.get('date')
        try:
            chosen = date_cls.fromisoformat(selected) if selected else None
        except ValueError:
            raise ServiceError('Invalid date.')
        exclude = request.query_params.get('appointment_id')
        return success_response(services.build_schedule(
            _int_param(request, 'vendor_id'), chosen, int(exclude) if exclude and exclude.isdigit() else None))

    @action(detail=False, methods=['post'], url_path='create')
    @handle_exceptions
    @check_authentication('customer')
    def create_booking(self, request):
        serializer = CreateBookingSerializer(data=request.data)
        if not serializer.is_valid():
            return error_response(first_serializer_error(serializer), status.HTTP_400_BAD_REQUEST)
        appointment, link = services.create_booking(request.user, serializer.validated_data)
        return success_response({
            'appointment_id': appointment.id,
            'reference': appointment.reference_number,
            'pay_url': f'/pay/{link.token}/?open_tab=true',
        }, status.HTTP_201_CREATED)

    @action(detail=False, methods=['get'], url_path='appointments')
    @handle_exceptions
    @check_authentication('customer')
    def appointments(self, request):
        bucket = 'past' if request.query_params.get('bucket') == 'past' else 'upcoming'
        return success_response(services.list_customer_appointments(request.user, bucket))

    @action(detail=False, methods=['get'], url_path='appointment')
    @handle_exceptions
    @check_authentication('customer')
    def appointment(self, request):
        appointment = services.get_customer_appointment(request.user, _int_param(request, 'appointment_id'))
        return success_response(services.serialize_appointment_detail(appointment))

    @action(detail=False, methods=['get'], url_path='document')
    @handle_exceptions
    @check_authentication('customer')
    def document(self, request):
        download = request.query_params.get('download') == '1'
        document = services.get_customer_document(
            request.user, _int_param(request, 'appointment_id'), _int_param(request, 'document_id'),
            download=download, ip=request.META.get('REMOTE_ADDR'))
        content_type = document.content_type or mimetypes.guess_type(document.original_filename)[0] or 'application/octet-stream'
        return FileResponse(
            document.file.open('rb'), content_type=content_type, filename=document.original_filename,
            as_attachment=download)

    @action(detail=False, methods=['post'], url_path='respond-reschedule')
    @handle_exceptions
    @check_authentication('customer')
    def respond_reschedule(self, request):
        serializer = RespondRescheduleSerializer(data=request.data)
        if not serializer.is_valid():
            return error_response(first_serializer_error(serializer), status.HTTP_400_BAD_REQUEST)
        data = serializer.validated_data
        appointment = services.get_customer_appointment(request.user, data['appointment_id'])
        services.respond_reschedule(request.user, appointment, data['accept'])
        appointment.refresh_from_db()
        return success_response(services.serialize_appointment_detail(appointment))

    @action(detail=False, methods=['post'], url_path='cancel')
    @handle_exceptions
    @check_authentication('customer')
    def cancel(self, request):
        serializer = CancelBookingSerializer(data=request.data)
        if not serializer.is_valid():
            return error_response(first_serializer_error(serializer), status.HTTP_400_BAD_REQUEST)
        data = serializer.validated_data
        appointment = services.cancel_by_customer(request.user, data['appointment_id'], data.get('reason', ''))
        return success_response(services.serialize_appointment_detail(appointment))

    @action(detail=False, methods=['post'], url_path='reschedule')
    @handle_exceptions
    @check_authentication('customer')
    def reschedule(self, request):
        serializer = RescheduleSerializer(data=request.data)
        if not serializer.is_valid():
            return error_response(first_serializer_error(serializer), status.HTTP_400_BAD_REQUEST)
        data = serializer.validated_data
        appointment = services.get_customer_appointment(request.user, data['appointment_id'])
        services.reschedule(request.user, appointment, data['date'], data['time'], data.get('reason', ''))
        appointment.refresh_from_db()
        return success_response(services.serialize_appointment_detail(appointment))
