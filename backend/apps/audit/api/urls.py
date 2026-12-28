from rest_framework.routers import SimpleRouter

from apps.audit.api.views import JournalAuditViewSet

routeur = SimpleRouter(trailing_slash=True)
routeur.register("audit", JournalAuditViewSet, basename="audit")

urlpatterns = routeur.urls
