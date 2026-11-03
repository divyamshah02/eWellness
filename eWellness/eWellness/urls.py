from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path('admin/', admin.site.urls),

    # JSON apis ("-api" suffix on every prefix and basename)
    path('', include('UserDetail.urls')),
    path('', include('Customer.urls')),
    path('', include('Appointment.urls')),
    path('', include('Vendor.urls')),
    path('', include('Payment.urls')),
    path('', include('Console.urls')),

    # Public push API for vendors and third parties (key authenticated, documented at /developers/api/)
    path('api/v1/', include('DataSync.urls')),

    # Pages
    path('', include('FrontEnd.urls')),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

handler403 = 'FrontEnd.views.handler403'
handler404 = 'FrontEnd.views.handler404'
