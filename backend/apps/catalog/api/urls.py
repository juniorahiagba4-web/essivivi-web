from rest_framework.routers import SimpleRouter

from apps.catalog.api.views import EmballageViewSet, ProduitViewSet

routeur = SimpleRouter(trailing_slash=True)
routeur.register("products", ProduitViewSet, basename="products")
routeur.register("packagings", EmballageViewSet, basename="packagings")

urlpatterns = routeur.urls
