from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny

from utils import geocoding
from utils.decorators import check_authentication, handle_exceptions
from utils.responses import error_response, first_serializer_error, success_response

from . import services
from .serializers import LocationSerializer, ProfileSerializer


class CustomerHomeViewSet(viewsets.ViewSet):
    """Everything the customer home screen needs. Customers only."""

    permission_classes = [AllowAny]

    @action(detail=False, methods=['get'], url_path='overview')
    @handle_exceptions
    @check_authentication('customer')
    def overview(self, request):
        return success_response(services.build_overview(request))

    @action(detail=False, methods=['post'], url_path='set-location')
    @handle_exceptions
    @check_authentication('customer')
    def set_location(self, request):
        serializer = LocationSerializer(data=request.data)
        if not serializer.is_valid():
            return error_response(first_serializer_error(serializer), status.HTTP_400_BAD_REQUEST)
        data = serializer.validated_data
        location = services.save_session_location(request, data['lat'], data['lng'], data['label'], data['source'])
        return success_response({'location': location})

    @action(detail=False, methods=['get'], url_path='areas')
    @handle_exceptions
    @check_authentication('customer')
    def areas(self, request):
        return success_response({'areas': services.service_areas(), 'google_enabled': geocoding.enabled()})

    @action(detail=False, methods=['get'], url_path='search-places')
    @handle_exceptions
    @check_authentication('customer')
    def search_places(self, request):
        return success_response(services.search_places(request.query_params.get('q', '')))

    @action(detail=False, methods=['get', 'post'], url_path='profile')
    @handle_exceptions
    @check_authentication('customer')
    def profile(self, request):
        if request.method == 'POST':
            serializer = ProfileSerializer(data=request.data)
            if not serializer.is_valid():
                return error_response(first_serializer_error(serializer), status.HTTP_400_BAD_REQUEST)
            data = serializer.validated_data
            return success_response(services.update_profile(request.user, data['first_name'], data['last_name'], data['email']))
        return success_response(services.serialize_profile(request.user))

    @action(detail=False, methods=['get'], url_path='events')
    @handle_exceptions
    @check_authentication('customer')
    def events(self, request):
        return success_response(services.list_events(request.user, request.build_absolute_uri('/').rstrip('/')))

    @action(detail=False, methods=['post'], url_path='event-register')
    @handle_exceptions
    @check_authentication('customer')
    def event_register(self, request):
        origin = request.build_absolute_uri('/').rstrip('/')
        return success_response(
            services.register_for_event(request.user, request.data.get('event_id'), request.data.get('participants'), origin),
            message='Registration saved.')

    @action(detail=False, methods=['post'], url_path='event-cancel')
    @handle_exceptions
    @check_authentication('customer')
    def event_cancel(self, request):
        return success_response(services.cancel_event_registration(request.user, request.data.get('registration_id')),
                                message='Registration cancelled.')

    @action(detail=False, methods=['get'], url_path='search')
    @handle_exceptions
    @check_authentication('customer')
    def search(self, request):
        return success_response(services.search(request, request.query_params.get('q', '')))
