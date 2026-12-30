from rest_framework.routers import SimpleRouter

from apps.inventory.api import views as v

routeur = SimpleRouter(trailing_slash=True)
routeur.register("locations", v.EmplacementViewSet, basename="locations")
routeur.register("stocks", v.StockViewSet, basename="stocks")
routeur.register("stock-movements", v.MouvementViewSet, basename="stock-movements")
routeur.register("stock-alerts", v.AlerteViewSet, basename="stock-alerts")

urlpatterns = routeur.urls
