from datetime import date as date_cls

from django.http import FileResponse
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import AllowAny

from utils.decorators import check_authentication, handle_exceptions
from utils.exceptions import ServiceError
from utils.responses import error_response, first_serializer_error, success_response

from . import serializers as sz
from . import services


def _validated(serializer_class, data):
    serializer = serializer_class(data=data)
    if not serializer.is_valid():
        raise ServiceError(first_serializer_error(serializer))
    return serializer.validated_data


def _int_param(request, name):
    try:
        return int(request.query_params.get(name, ''))
    except (TypeError, ValueError):
        raise ServiceError(f'Missing or invalid {name.replace("_", " ")}.')


class VendorBaseViewSet(viewsets.ViewSet):
    permission_classes = [AllowAny]
    parser_classes = [JSONParser, FormParser, MultiPartParser]


class VendorDashboardViewSet(VendorBaseViewSet):
    @action(detail=False, methods=['get'], url_path='overview')
    @handle_exceptions
    @check_authentication('vendor')
    def overview(self, request):
        return success_response(services.build_dashboard(services.get_vendor(request.user)))


class VendorAppointmentViewSet(VendorBaseViewSet):
    """Partner side of an appointment: list, detail, accept, mark visit, reschedule, notes, documents, report."""

    def _appointment(self, request, appointment_id):
        return services.get_vendor_appointment(services.get_vendor(request.user), appointment_id)

    def _detail(self, appointment):
        appointment = services.get_vendor_appointment(appointment.vendor, appointment.pk)
        return success_response(services.serialize_vendor_appointment(appointment))

    @action(detail=False, methods=['get'], url_path='list')
    @handle_exceptions
    @check_authentication('vendor')
    def list_appointments(self, request):
        return success_response(services.list_appointments(services.get_vendor(request.user), request.query_params))

    @action(detail=False, methods=['get'], url_path='detail', url_name='detail')
    @handle_exceptions
    @check_authentication('vendor')
    def get_detail(self, request):
        appointment = self._appointment(request, _int_param(request, 'appointment_id'))
        return success_response(services.serialize_vendor_appointment(appointment))

    @action(detail=False, methods=['post'], url_path='accept')
    @handle_exceptions
    @check_authentication('vendor')
    def accept(self, request):
        data = _validated(sz.AppointmentRefSerializer, request.data)
        appointment = self._appointment(request, data['appointment_id'])
        services.accept_appointment(request.user, appointment)
        return self._detail(appointment)

    @action(detail=False, methods=['post'], url_path='mark-visit')
    @handle_exceptions
    @check_authentication('vendor')
    def mark_visit(self, request):
        data = _validated(sz.VisitSerializer, request.data)
        appointment = self._appointment(request, data['appointment_id'])
        services.mark_visit(request.user, appointment, data['visited'], data['reason'], data['remarks'])
        return self._detail(appointment)

    @action(detail=False, methods=['post'], url_path='reschedule')
    @handle_exceptions
    @check_authentication('vendor')
    def reschedule(self, request):
        data = _validated(sz.VendorRescheduleSerializer, request.data)
        appointment = self._appointment(request, data['appointment_id'])
        services.propose_reschedule(request.user, appointment, data['date'], data['time'], data['reason'])
        return self._detail(appointment)

    @action(detail=False, methods=['post'], url_path='reschedule-answer')
    @handle_exceptions
    @check_authentication('vendor')
    def reschedule_answer(self, request):
        data = _validated(sz.RescheduleAnswerSerializer, request.data)
        appointment = self._appointment(request, data['appointment_id'])
        services.respond_customer_reschedule(request.user, appointment, data['accept'], data['reason'])
        return self._detail(appointment)

    @action(detail=False, methods=['get'], url_path='slots')
    @handle_exceptions
    @check_authentication('vendor')
    def slots(self, request):
        from Appointment import services as appt
        appointment = self._appointment(request, _int_param(request, 'appointment_id'))
        selected = request.query_params.get('date')
        try:
            chosen = date_cls.fromisoformat(selected) if selected else None
        except ValueError:
            raise ServiceError('Invalid date.')
        return success_response(appt.build_schedule(appointment.vendor_id, chosen, appointment.pk))

    @action(detail=False, methods=['post'], url_path='remarks')
    @handle_exceptions
    @check_authentication('vendor')
    def remarks(self, request):
        data = _validated(sz.NotesSerializer, request.data)
        appointment = self._appointment(request, data['appointment_id'])
        services.save_remarks(request.user, appointment, data['remarks'])
        return self._detail(appointment)

    @action(detail=False, methods=['post'], url_path='upload-document')
    @handle_exceptions
    @check_authentication('vendor')
    def upload_document(self, request):
        data = _validated(sz.DocumentUploadSerializer, request.data)
        appointment = self._appointment(request, data['appointment_id'])
        services.upload_document(request.user, appointment, data)
        return self._detail(appointment)

    @action(detail=False, methods=['post'], url_path='delete-document')
    @handle_exceptions
    @check_authentication('vendor')
    def delete_document(self, request):
        data = _validated(sz.DocumentRefSerializer, request.data)
        appointment = self._appointment(request, data['appointment_id'])
        services.delete_document(appointment.vendor, appointment, data['document_id'])
        return self._detail(appointment)

    @action(detail=False, methods=['post'], url_path='submit-report')
    @handle_exceptions
    @check_authentication('vendor')
    def submit_report(self, request):
        data = _validated(sz.AppointmentRefSerializer, request.data)
        appointment = self._appointment(request, data['appointment_id'])
        services.submit_report(request.user, appointment)
        return self._detail(appointment)

    @action(detail=False, methods=['get'], url_path='document')
    @handle_exceptions
    @check_authentication('vendor')
    def document(self, request):
        document = services.get_document(
            services.get_vendor(request.user), _int_param(request, 'appointment_id'), _int_param(request, 'document_id'))
        return FileResponse(
            document.file.open('rb'), content_type=document.content_type or 'application/octet-stream',
            filename=document.original_filename, as_attachment=request.query_params.get('download') == '1')


class VendorServiceViewSet(VendorBaseViewSet):
    """Tests / packages offered by the partner, with full create, read, update and delete."""

    @action(detail=False, methods=['get'], url_path='list')
    @handle_exceptions
    @check_authentication('vendor')
    def list_services(self, request):
        return success_response(services.list_services(services.get_vendor(request.user), request.query_params))

    @action(detail=False, methods=['get'], url_path='options')
    @handle_exceptions
    @check_authentication('vendor')
    def options(self, request):
        return success_response(services.service_options(services.get_vendor(request.user)))

    @action(detail=False, methods=['post'], url_path='create')
    @handle_exceptions
    @check_authentication('vendor')
    def create_service(self, request):
        vendor = services.get_vendor(request.user)
        service = services.create_service(request.user, vendor, _validated(sz.ServiceSerializer, request.data))
        return success_response({'service': services._service_row(service), 'live': service.is_live},
                                status_code=status.HTTP_201_CREATED)

    @action(detail=False, methods=['post'], url_path='update')
    @handle_exceptions
    @check_authentication('vendor')
    def update_service(self, request):
        vendor = services.get_vendor(request.user)
        data = _validated(sz.ServiceUpdateSerializer, request.data)
        service = services.get_service(vendor, data['service_id'])
        service, held = services.update_service(request.user, vendor, service, data)
        return success_response({'service': services._service_row(service), 'held_for_review': held})

    @action(detail=False, methods=['post'], url_path='set-active')
    @handle_exceptions
    @check_authentication('vendor')
    def set_active(self, request):
        vendor = services.get_vendor(request.user)
        data = _validated(sz.ServiceActiveSerializer, request.data)
        service = services.set_service_active(request.user, services.get_service(vendor, data['service_id']), data['active'])
        return success_response({'service': services._service_row(service)})

    @action(detail=False, methods=['post'], url_path='discard-changes')
    @handle_exceptions
    @check_authentication('vendor')
    def discard_changes(self, request):
        vendor = services.get_vendor(request.user)
        data = _validated(sz.ServiceRefSerializer, request.data)
        service = services.discard_pending_changes(request.user, services.get_service(vendor, data['service_id']))
        return success_response({'service': services._service_row(service)})

    @action(detail=False, methods=['post'], url_path='delete')
    @handle_exceptions
    @check_authentication('vendor')
    def delete_service(self, request):
        vendor = services.get_vendor(request.user)
        data = _validated(sz.ServiceRefSerializer, request.data)
        outcome = services.delete_service(request.user, services.get_service(vendor, data['service_id']))
        return success_response({'outcome': outcome})


class VendorProfileViewSet(VendorBaseViewSet):
    @action(detail=False, methods=['get'], url_path='me')
    @handle_exceptions
    @check_authentication('vendor')
    def me(self, request):
        return success_response(services.serialize_profile(services.get_vendor(request.user)))

    @action(detail=False, methods=['post'], url_path='update')
    @handle_exceptions
    @check_authentication('vendor')
    def save_profile(self, request):
        data = _validated(sz.ProfileSerializer, request.data)
        return success_response(services.update_profile(request.user, services.get_vendor(request.user), data))

    @action(detail=False, methods=['get'], url_path='availability')
    @handle_exceptions
    @check_authentication('vendor')
    def availability(self, request):
        return success_response(services.serialize_availability(services.get_vendor(request.user)))

    @action(detail=False, methods=['post'], url_path='save-availability')
    @handle_exceptions
    @check_authentication('vendor')
    def save_availability(self, request):
        data = _validated(sz.AvailabilitySerializer, request.data)
        return success_response(services.save_availability(request.user, services.get_vendor(request.user), data['days']))

    @action(detail=False, methods=['post'], url_path='add-block')
    @handle_exceptions
    @check_authentication('vendor')
    def add_block(self, request):
        data = _validated(sz.BlockSerializer, request.data)
        return success_response(services.add_block(request.user, services.get_vendor(request.user), data))

    @action(detail=False, methods=['post'], url_path='remove-block')
    @handle_exceptions
    @check_authentication('vendor')
    def remove_block(self, request):
        data = _validated(sz.BlockRefSerializer, request.data)
        return success_response(services.remove_block(services.get_vendor(request.user), data['block_id']))


class VendorFinanceViewSet(VendorBaseViewSet):
    @action(detail=False, methods=['get'], url_path='summary')
    @handle_exceptions
    @check_authentication('vendor')
    def summary(self, request):
        return success_response(services.finance_summary(services.get_vendor(request.user)))

    @action(detail=False, methods=['get'], url_path='payouts')
    @handle_exceptions
    @check_authentication('vendor')
    def payouts(self, request):
        return success_response(services.list_payouts(services.get_vendor(request.user), request.query_params))

    @action(detail=False, methods=['get'], url_path='payout')
    @handle_exceptions
    @check_authentication('vendor')
    def payout(self, request):
        return success_response(services.payout_detail(services.get_vendor(request.user), _int_param(request, 'payout_id')))

    @action(detail=False, methods=['get'], url_path='earnings')
    @handle_exceptions
    @check_authentication('vendor')
    def earnings(self, request):
        return success_response(services.list_earnings(services.get_vendor(request.user), request.query_params))
