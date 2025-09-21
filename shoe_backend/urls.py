from django.urls import include, path
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    # ... your existing routes
    path("", include("contact.urls")),
     path("api/", include("contact.urls")),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
