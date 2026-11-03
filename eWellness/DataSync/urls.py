from django.urls import path, re_path

from . import api_views as v

# Mounted at /api/v1/. Paths end with a slash; a POST to a path without one is not redirected.
urlpatterns = [
    path('ping/', v.PingView.as_view(), name='extapi-ping'),
    path('reference/', v.ReferenceView.as_view(), name='extapi-reference'),
    path('vendors/', v.VendorsView.as_view(), name='extapi-vendors'),
    path('vendors/<str:external_id>/', v.VendorDetailView.as_view(), name='extapi-vendor'),
    path('services/', v.ServicesView.as_view(), name='extapi-services'),
    path('batches/', v.BatchesView.as_view(), name='extapi-batches'),
    path('batches/<str:reference>/', v.BatchDetailView.as_view(), name='extapi-batch'),
    re_path(r'^.*$', v.not_found, name='extapi-not-found'),
]
