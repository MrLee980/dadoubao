from django.conf import settings
from django.urls import path
from django.views.static import serve

from . import accounts as a
from . import categories, cloud, mobile, preview
from . import records as f

dist = settings.BASE / "web/dist"
urlpatterns = [
    path("api/categories", categories.listing),
    path("api/categories/manage", categories.manage),
    path("api/cloud", cloud.listing),
    path("api/cloud/save", cloud.save),
    path("api/cloud/<int:pk>/sync", cloud.sync),
    path("api/cloud/<int:pk>/versions", cloud.versions),
    path("api/cloud/<int:pk>/delete", cloud.delete),
    path("api/cloud/<int:pk>/export", cloud.export),
    path("api/cloud/<int:pk>/extract", cloud.extract),
    path("", serve, {"path": "index.html", "document_root": dist}),
    path("assets/<str:path>", serve, {"document_root": dist / "assets"}),
    path("api/session", a.session),
    path("api/register", a.register),
    path("api/login", a.login),
    path("api/logout", a.logout),
    path("api/security", a.security),
    path("api/directory", a.directory),
    path("api/manage", a.manage),
    path("api/logs", f.logs),
    path("api/records", f.listing),
    path("api/records/<int:pk>", f.change),
    path("api/records/<int:pk>/download", f.download),
    path("api/records/<int:pk>/preview/<int:page>", preview.preview),
    path("api/upload", f.begin),
    path("api/upload/<uuid:key>/<int:index>", f.chunk),
    path("api/upload/<uuid:key>/finish", f.finish),
    path("api/mobile/latest", mobile.latest),
    path("api/mobile/package/<str:filename>", mobile.package),
]
