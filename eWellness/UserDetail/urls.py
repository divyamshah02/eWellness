from django.urls import include, path
from rest_framework.routers import SimpleRouter

from .views import AuthViewSet, SaveDeviceIdApiViewSet

# Every JSON endpoint ends with "-api" (url prefix and basename).
router = SimpleRouter()
router.register(r'auth-api/save-device-id-api', SaveDeviceIdApiViewSet, basename='save-device-id-api')
router.register(r'auth-api', AuthViewSet, basename='auth-api')

urlpatterns = [
    path('', include(router.urls)),
]
