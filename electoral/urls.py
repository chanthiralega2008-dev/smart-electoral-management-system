from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from voting import live_booths

urlpatterns = [
    path("admin/booth-turnout/", live_booths.booth_turnout, name="booth_turnout"),
    path("admin/booth-turnout/data/", live_booths.booth_turnout_data, name="booth_turnout_data"),
    path("admin/", admin.site.urls),
    path("", include("voting.urls")),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
