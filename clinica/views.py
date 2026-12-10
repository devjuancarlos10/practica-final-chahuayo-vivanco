import csv
import io
from datetime import datetime, time, timedelta

import segno

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from rest_framework import filters, status, viewsets
from rest_framework.decorators import action, api_view, permission_classes, throttle_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle

from .models import (
    AplicacionVacuna, Cita, Consulta, Desparasitacion, Mascota, Propietario, Vacuna, Veterinario,
    estado_alerta,
)
from .serializers import (
    AplicacionVacunaSerializer, AplicarVacunaSerializer, CartillaPublicaSerializer, CitaSerializer,
    ConsultaSerializer, DesparasitacionSerializer, HistorialSerializer, MascotaSerializer,
    PropietarioSerializer, VacunaSerializer, VeterinarioSerializer,
)


def _fecha(valor, por_defecto):
    try:
        return datetime.strptime(valor, "%Y-%m-%d").date() if valor else por_defecto
    except ValueError:
        return por_defecto


# ---------------------------------------------------------------- API REST


class CartillaThrottle(AnonRateThrottle):
    """Limita la consulta pública de cartillas (20 por minuto por IP)."""

    scope = "cartilla"


class VeterinarioViewSet(viewsets.ModelViewSet):
    queryset = Veterinario.objects.all()
    serializer_class = VeterinarioSerializer

    @action(detail=True, methods=["get"])
    def agenda(self, request, pk=None):
        """GET /api/veterinarios/{id}/agenda/?fecha=AAAA-MM-DD → citas del día."""
        dia = _fecha(request.query_params.get("fecha"), timezone.localdate())
        inicio = timezone.make_aware(datetime.combine(dia, time.min))
        citas = self.get_object().citas.filter(inicio__gte=inicio, inicio__lt=inicio + timedelta(days=1))
        return Response(CitaSerializer(citas.select_related("mascota", "veterinario"), many=True).data)


class PropietarioViewSet(viewsets.ModelViewSet):
    queryset = Propietario.objects.all()
    serializer_class = PropietarioSerializer
    filter_backends = [filters.SearchFilter]
    search_fields = ["nombres", "apellidos", "dni"]


class MascotaViewSet(viewsets.ModelViewSet):
    serializer_class = MascotaSerializer
    filter_backends = [filters.SearchFilter]
    search_fields = ["nombre", "codigo_cartilla", "propietario__dni", "propietario__apellidos"]

    def get_queryset(self):
        return Mascota.objects.select_related("propietario").prefetch_related("vacunas")

    @action(detail=True, methods=["get"])
    def historial(self, request, pk=None):
        """GET /api/mascotas/{id}/historial/ → ficha integral de la mascota."""
        mascota = get_object_or_404(
            Mascota.objects.select_related("propietario").prefetch_related(
                "consultas__recetas", "consultas__veterinario", "vacunas__vacuna",
                "vacunas__veterinario", "desparasitaciones",
            ),
            pk=pk,
        )
        return Response(HistorialSerializer(mascota).data)


class VacunaViewSet(viewsets.ModelViewSet):
    queryset = Vacuna.objects.all()
    serializer_class = VacunaSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        especie = self.request.query_params.get("especie")
        return qs.filter(especie=especie) if especie else qs


class ConsultaViewSet(viewsets.ModelViewSet):
    serializer_class = ConsultaSerializer

    def get_queryset(self):
        qs = Consulta.objects.select_related("mascota", "veterinario").prefetch_related("recetas")
        mascota = self.request.query_params.get("mascota")
        return qs.filter(mascota_id=mascota) if mascota else qs


class AplicacionVacunaViewSet(viewsets.ModelViewSet):
    serializer_class = AplicacionVacunaSerializer

    def get_queryset(self):
        qs = AplicacionVacuna.objects.select_related("mascota", "vacuna", "veterinario")
        mascota = self.request.query_params.get("mascota")
        return qs.filter(mascota_id=mascota) if mascota else qs

    @action(detail=True, methods=["post"])
    def aplicar(self, request, pk=None):
        """POST /api/aplicaciones/{id}/aplicar/ → marca la dosis y programa el refuerzo."""
        datos = AplicarVacunaSerializer(data=request.data)
        datos.is_valid(raise_exception=True)
        aplicacion = self.get_object()
        try:
            siguiente = aplicacion.aplicar(
                fecha=datos.validated_data.get("fecha_aplicada"),
                lote=datos.validated_data.get("lote", ""),
                veterinario=datos.validated_data.get("veterinario"),
            )
        except DjangoValidationError as e:
            return Response({"detail": e.messages[0]}, status=status.HTTP_400_BAD_REQUEST)
        return Response({
            "aplicada": AplicacionVacunaSerializer(aplicacion).data,
            "siguiente_refuerzo": AplicacionVacunaSerializer(siguiente).data if siguiente else None,
        })

    @action(detail=True, methods=["post"])
    def cancelar(self, request, pk=None):
        """POST /api/aplicaciones/{id}/cancelar/ → anula una dosis programada (queda en el historial)."""
        aplicacion = self.get_object()
        if aplicacion.estado != AplicacionVacuna.Estado.PROGRAMADA:
            return Response({"detail": "Solo se pueden cancelar dosis programadas."}, status=status.HTTP_400_BAD_REQUEST)
        aplicacion.estado = AplicacionVacuna.Estado.CANCELADA
        motivo = str(request.data.get("motivo", "")).strip()[:200]
        if motivo:
            aplicacion.observaciones = motivo
        aplicacion.save(update_fields=["estado", "observaciones"])
        return Response(AplicacionVacunaSerializer(aplicacion).data)


class DesparasitacionViewSet(viewsets.ModelViewSet):
    serializer_class = DesparasitacionSerializer

    def get_queryset(self):
        qs = Desparasitacion.objects.select_related("mascota")
        mascota = self.request.query_params.get("mascota")
        return qs.filter(mascota_id=mascota) if mascota else qs


class CitaViewSet(viewsets.ModelViewSet):
    serializer_class = CitaSerializer

    def get_queryset(self):
        qs = Cita.objects.select_related("mascota", "veterinario")
        fecha = self.request.query_params.get("fecha")
        if fecha:
            dia = _fecha(fecha, timezone.localdate())
            inicio = timezone.make_aware(datetime.combine(dia, time.min))
            qs = qs.filter(inicio__gte=inicio, inicio__lt=inicio + timedelta(days=1))
        return qs


def _dias(request, por_defecto=30):
    try:
        return max(1, min(int(request.query_params.get("dias", por_defecto)), 365))
    except ValueError:
        return por_defecto


def _datos_alertas(dias):
    """Refuerzos programados hasta dentro de `dias` días, ordenados por urgencia."""
    hoy = timezone.localdate()
    pendientes = (
        AplicacionVacuna.objects.filter(
            estado=AplicacionVacuna.Estado.PROGRAMADA, fecha_programada__lte=hoy + timedelta(days=dias)
        )
        .select_related("mascota__propietario", "vacuna", "veterinario")
        .order_by("fecha_programada")
    )
    resultado = []
    for a in pendientes:
        fila = AplicacionVacunaSerializer(a).data
        fila["propietario"] = str(a.mascota.propietario)
        fila["celular"] = a.mascota.propietario.celular
        fila["especie"] = a.mascota.especie
        fila["dias_restantes"] = (a.fecha_programada - hoy).days
        resultado.append(fila)
    resumen = {e: sum(1 for r in resultado if r["alerta"] == e) for e in ("vencida", "proxima", "programada")}
    return {
        "resumen": {"vencidas": resumen["vencida"], "proximas": resumen["proxima"], "programadas": resumen["programada"]},
        "dias_alerta_proxima": settings.DIAS_ALERTA_PROXIMA,
        "alertas": resultado,
    }


@api_view(["GET"])
def alertas(request):
    """GET /api/alertas/?dias=30 → refuerzos vencidos y por vencer, ordenados por urgencia."""
    return Response(_datos_alertas(_dias(request)))


@api_view(["GET"])
def calendario(request):
    """GET /api/calendario/?desde=&hasta= → eventos (vacunas, desparasitaciones y citas)."""
    hoy = timezone.localdate()
    desde = _fecha(request.query_params.get("desde"), hoy.replace(day=1))
    hasta = _fecha(request.query_params.get("hasta"), desde + timedelta(days=41))
    eventos = []
    for a in AplicacionVacuna.objects.filter(
        fecha_programada__range=(desde, hasta)
    ).exclude(estado=AplicacionVacuna.Estado.CANCELADA).select_related("mascota", "vacuna"):
        eventos.append({
            "tipo": "vacuna", "id": a.id, "fecha": a.fecha_programada, "estado": a.alerta,
            "titulo": f"{a.vacuna.nombre} · {a.mascota.nombre}", "mascota": a.mascota_id,
        })
    for d in Desparasitacion.objects.filter(proxima_fecha__range=(desde, hasta)).select_related("mascota"):
        eventos.append({
            "tipo": "desparasitacion", "id": d.id, "fecha": d.proxima_fecha,
            "estado": estado_alerta(d.proxima_fecha),
            "titulo": f"Desparasitación {d.get_tipo_display().lower()} · {d.mascota.nombre}",
            "mascota": d.mascota_id,
        })
    ini = timezone.make_aware(datetime.combine(desde, time.min))
    fin = timezone.make_aware(datetime.combine(hasta, time.max))
    for c in Cita.objects.filter(inicio__range=(ini, fin)).select_related("mascota", "veterinario"):
        local = timezone.localtime(c.inicio)
        eventos.append({
            "tipo": "cita", "id": c.id, "fecha": local.date(), "estado": c.estado,
            "titulo": f"{local:%H:%M} Cita · {c.mascota.nombre} ({c.veterinario.apellidos})",
            "mascota": c.mascota_id,
        })
    eventos.sort(key=lambda e: e["fecha"])
    return Response({"desde": desde, "hasta": hasta, "eventos": eventos})


@api_view(["GET"])
def resumen(request):
    """GET /api/resumen/ → indicadores del tablero."""
    hoy = timezone.localdate()
    inicio = timezone.make_aware(datetime.combine(hoy, time.min))
    programadas = AplicacionVacuna.objects.filter(estado=AplicacionVacuna.Estado.PROGRAMADA)
    return Response({
        "mascotas": Mascota.objects.count(),
        "propietarios": Propietario.objects.count(),
        "vacunas_vencidas": programadas.filter(fecha_programada__lt=hoy).count(),
        "vacunas_proximas": programadas.filter(
            fecha_programada__gte=hoy, fecha_programada__lte=hoy + timedelta(days=settings.DIAS_ALERTA_PROXIMA)
        ).count(),
        "citas_hoy": Cita.objects.filter(inicio__gte=inicio, inicio__lt=inicio + timedelta(days=1)).count(),
        "consultas_mes": Consulta.objects.filter(fecha__date__gte=hoy.replace(day=1)).count(),
        "aplicadas_mes": AplicacionVacuna.objects.filter(
            estado=AplicacionVacuna.Estado.APLICADA, fecha_aplicada__gte=hoy.replace(day=1)
        ).count(),
        # Cobertura: mascotas sin ninguna dosis vencida
        "mascotas_al_dia": Mascota.objects.exclude(
            vacunas__estado=AplicacionVacuna.Estado.PROGRAMADA, vacunas__fecha_programada__lt=hoy
        ).count(),
    })


@api_view(["GET"])
def alertas_csv(request):
    """GET /api/alertas/exportar/?dias=30 → mismas alertas en CSV (Excel) para llamar a los dueños."""
    datos = _datos_alertas(_dias(request))
    respuesta = HttpResponse(content_type="text/csv; charset=utf-8")
    respuesta["Content-Disposition"] = f'attachment; filename="alertas_{timezone.localdate():%Y%m%d}.csv"'
    respuesta.write("\ufeff")  # BOM para que Excel reconozca las tildes
    w = csv.writer(respuesta, delimiter=";")
    w.writerow(["Fecha", "Estado", "Mascota", "Vacuna", "Propietario", "Celular", "Días"])
    for a in datos["alertas"]:
        w.writerow([a["fecha_programada"], a["alerta"], a["mascota_nombre"], a["vacuna_nombre"],
                    a["propietario"], a["celular"], a["dias_restantes"]])
    return respuesta


@api_view(["GET"])
@permission_classes([AllowAny])
@throttle_classes([CartillaThrottle])
def cartilla_publica(request, codigo):
    """GET /api/cartilla/{codigo}/?dni=XXXXXXXX → cartilla digital para el propietario.

    Pide el código de la cartilla y el DNI del propietario: ambos deben coincidir.
    """
    dni = request.query_params.get("dni", "")
    mascota = (
        Mascota.objects.select_related("propietario")
        .filter(codigo_cartilla__iexact=codigo.strip(), propietario__dni=dni.strip())
        .first()
    )
    if not mascota:
        return Response(
            {"detail": "No se encontró una cartilla con ese código y DNI."}, status=status.HTTP_404_NOT_FOUND
        )
    return Response(CartillaPublicaSerializer(mascota).data)



# ---------------------------------------------------------------- Páginas (frontend)


@login_required
def dashboard(request):
    return render(request, "clinica/dashboard.html", {"activo": "dashboard"})


@login_required
def mascotas(request):
    return render(request, "clinica/mascotas.html", {"activo": "mascotas"})


@login_required
def ficha(request, pk):
    mascota = get_object_or_404(Mascota, pk=pk)
    return render(request, "clinica/ficha.html", {"activo": "mascotas", "mascota": mascota})


@login_required
def calendario_page(request):
    return render(request, "clinica/calendario.html", {"activo": "calendario"})


@login_required
def agenda_page(request):
    return render(request, "clinica/agenda.html", {"activo": "agenda"})


def cartilla_page(request):
    return render(request, "clinica/cartilla.html")


def cartilla_qr(request, codigo):
    """Código QR (SVG) que abre la cartilla digital de la mascota. Solo contiene la URL y el código."""
    url = request.build_absolute_uri(f"/cartilla/?codigo={codigo}")
    buffer = io.BytesIO()
    segno.make(url, error="m").save(buffer, kind="svg", scale=6, border=2, dark="#115e59")
    return HttpResponse(buffer.getvalue(), content_type="image/svg+xml")


@login_required
def receta_page(request, pk):
    consulta = get_object_or_404(
        Consulta.objects.select_related("mascota__propietario", "veterinario").prefetch_related("recetas"), pk=pk
    )
    return render(request, "clinica/receta.html", {"c": consulta})
