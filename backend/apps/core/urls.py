from django.urls import path

from apps.core import views

app_name = "core"

urlpatterns = [
    path("health/live", views.SanteVivanteView.as_view(), name="sante-vivante"),
    path("health/ready", views.SantePreteView.as_view(), name="sante-prete"),
]
