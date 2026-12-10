from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register("veterinarios", views.VeterinarioViewSet)
router.register("propietarios", views.PropietarioViewSet)
router.register("mascotas", views.MascotaViewSet, basename="mascota")
router.register("vacunas", views.VacunaViewSet)
router.register("consultas", views.ConsultaViewSet, basename="consulta")
router.register("aplicaciones", views.AplicacionVacunaViewSet, basename="aplicacion")
router.register("desparasitaciones", views.DesparasitacionViewSet, basename="desparasitacion")
router.register("citas", views.CitaViewSet, basename="cita")

api_urls = [
    path("alertas/", views.alertas, name="api-alertas"),
    path("alertas/exportar/", views.alertas_csv, name="api-alertas-csv"),
    path("calendario/", views.calendario, name="api-calendario"),
    path("resumen/", views.resumen, name="api-resumen"),
    path("cartilla/<str:codigo>/", views.cartilla_publica, name="api-cartilla"),
    path("", include(router.urls)),
]

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("mascotas/", views.mascotas, name="mascotas"),
    path("mascotas/<int:pk>/", views.ficha, name="ficha"),
    path("calendario/", views.calendario_page, name="calendario"),
    path("agenda/", views.agenda_page, name="agenda"),
    path("cartilla/", views.cartilla_page, name="cartilla"),
    path("cartilla/qr/<str:codigo>.svg", views.cartilla_qr, name="cartilla-qr"),
    path("consultas/<int:pk>/receta/", views.receta_page, name="receta"),
]
