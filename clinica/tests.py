from datetime import datetime, time, timedelta

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from .models import AplicacionVacuna, Cita, Consulta, Mascota, Propietario, Vacuna, Veterinario


class BaseAPITest(TestCase):
    def setUp(self):
        cache.clear()
        self.hoy = timezone.localdate()
        self.user = User.objects.create_user("vet", password="clave-segura-123")
        self.client = APIClient()
        self.client.force_authenticate(self.user)
        self.vet = Veterinario.objects.create(nombres="Ana", apellidos="Prueba", colegiatura="CMVP-T1")
        self.prop = Propietario.objects.create(nombres="Rosa", apellidos="Demo", dni="40000001", celular="900000001")
        self.perro = Mascota.objects.create(propietario=self.prop, nombre="Max", especie="perro", sexo="M",
                                            fecha_nacimiento=self.hoy - timedelta(days=900), peso_kg=20)
        self.rabia = Vacuna.objects.create(nombre="Antirrábica canina", especie="perro", previene="Rabia",
                                           intervalo_refuerzo_dias=365)
        self.felina = Vacuna.objects.create(nombre="Triple felina", especie="gato", previene="FVRCP",
                                            intervalo_refuerzo_dias=365)


class SeguridadTests(BaseAPITest):
    def test_api_requiere_autenticacion(self):
        r = APIClient().get("/api/mascotas/")
        self.assertIn(r.status_code, (401, 403))

    def test_paginas_requieren_login(self):
        r = self.client_class().get("/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/login/", r.url)


class MascotaTests(BaseAPITest):
    def test_codigo_cartilla_autogenerado(self):
        self.assertRegex(self.perro.codigo_cartilla, r"^VC-\d{4}-\d{4}$")

    def test_no_acepta_nacimiento_futuro(self):
        r = self.client.post("/api/mascotas/", {
            "propietario": self.prop.id, "nombre": "Futuro", "especie": "gato", "sexo": "H",
            "fecha_nacimiento": str(self.hoy + timedelta(days=3)), "peso_kg": "2.0",
        }, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("fecha_nacimiento", r.data)

    def test_dni_invalido(self):
        r = self.client.post("/api/propietarios/", {"nombres": "X", "apellidos": "Y", "dni": "123",
                                                    "celular": "900000009"}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_busqueda_por_dni(self):
        r = self.client.get("/api/mascotas/?search=40000001")
        self.assertEqual(len(r.data), 1)


class ConsultaTests(BaseAPITest):
    def payload(self, **extra):
        datos = {
            "mascota": self.perro.id, "veterinario": self.vet.id, "fecha": "2026-12-06T10:30",
            "motivo": "Control", "diagnostico": "Sano", "peso_kg": "21.5", "temperatura_c": "38.6",
            "recetas": [{"medicamento": "Antiparasitario", "dosis": "1 tableta", "frecuencia": "Única",
                         "duracion": "1 día"}],
        }
        datos.update(extra)
        return datos

    def test_registrar_consulta_con_receta(self):
        r = self.client.post("/api/consultas/", self.payload(), format="json")
        self.assertEqual(r.status_code, 201, r.data)
        consulta = Consulta.objects.get()
        self.assertEqual(consulta.recetas.count(), 1)
        self.perro.refresh_from_db()
        self.assertEqual(str(self.perro.peso_kg), "21.50")  # actualiza el peso de la ficha

    def test_temperatura_fuera_de_rango(self):
        r = self.client.post("/api/consultas/", self.payload(temperatura_c="47"), format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(Consulta.objects.count(), 0)

    def test_historial_incluye_consultas_y_vacunas(self):
        self.client.post("/api/consultas/", self.payload(), format="json")
        AplicacionVacuna.objects.create(mascota=self.perro, vacuna=self.rabia, fecha_programada=self.hoy)
        r = self.client.get(f"/api/mascotas/{self.perro.id}/historial/")
        self.assertEqual(len(r.data["consultas"]), 1)
        self.assertEqual(len(r.data["consultas"][0]["recetas"]), 1)
        self.assertEqual(len(r.data["vacunas"]), 1)


class VacunaTests(BaseAPITest):
    def test_programar_vacuna_y_ver_en_alertas(self):
        r = self.client.post("/api/aplicaciones/", {
            "mascota": self.perro.id, "vacuna": self.rabia.id, "fecha_programada": str(self.hoy + timedelta(days=3)),
        }, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data["alerta"], "proxima")
        alertas = self.client.get("/api/alertas/").data
        self.assertEqual(alertas["resumen"]["proximas"], 1)
        cal = self.client.get(f"/api/calendario/?desde={self.hoy}&hasta={self.hoy + timedelta(days=10)}").data
        self.assertEqual(cal["eventos"][0]["tipo"], "vacuna")

    def test_vacuna_de_otra_especie_rechazada(self):
        r = self.client.post("/api/aplicaciones/", {
            "mascota": self.perro.id, "vacuna": self.felina.id, "fecha_programada": str(self.hoy),
        }, format="json")
        self.assertEqual(r.status_code, 400)

    def test_estados_de_alerta(self):
        a = AplicacionVacuna.objects.create(mascota=self.perro, vacuna=self.rabia,
                                            fecha_programada=self.hoy - timedelta(days=1))
        self.assertEqual(a.alerta, "vencida")
        a.fecha_programada = self.hoy + timedelta(days=30)
        self.assertEqual(a.alerta, "programada")

    def test_aplicar_genera_refuerzo(self):
        a = AplicacionVacuna.objects.create(mascota=self.perro, vacuna=self.rabia, fecha_programada=self.hoy)
        r = self.client.post(f"/api/aplicaciones/{a.id}/aplicar/", {"lote": "L-01"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["aplicada"]["estado"], "aplicada")
        self.assertEqual(r.data["siguiente_refuerzo"]["fecha_programada"], str(self.hoy + timedelta(days=365)))
        r2 = self.client.post(f"/api/aplicaciones/{a.id}/aplicar/", {}, format="json")
        self.assertEqual(r2.status_code, 400)  # no se aplica dos veces


class AgendaTests(BaseAPITest):
    def test_no_permite_cruce_de_citas(self):
        base = {"veterinario": self.vet.id, "mascota": self.perro.id, "duracion_min": 30, "motivo": "Control"}
        r1 = self.client.post("/api/citas/", {**base, "inicio": f"{self.hoy}T10:00"}, format="json")
        self.assertEqual(r1.status_code, 201, r1.data)
        r2 = self.client.post("/api/citas/", {**base, "inicio": f"{self.hoy}T10:15"}, format="json")
        self.assertEqual(r2.status_code, 400)
        r3 = self.client.post("/api/citas/", {**base, "inicio": f"{self.hoy}T10:30"}, format="json")
        self.assertEqual(r3.status_code, 201)

    def test_agenda_del_dia(self):
        inicio = timezone.make_aware(datetime.combine(self.hoy, time(15, 0)))
        Cita.objects.create(veterinario=self.vet, mascota=self.perro, motivo="Control", inicio=inicio)
        r = self.client.get(f"/api/veterinarios/{self.vet.id}/agenda/?fecha={self.hoy}")
        self.assertEqual(len(r.data), 1)


class CartillaTests(BaseAPITest):
    def test_cartilla_publica_con_dni_correcto(self):
        AplicacionVacuna.objects.create(mascota=self.perro, vacuna=self.rabia, fecha_programada=self.hoy)
        r = APIClient().get(f"/api/cartilla/{self.perro.codigo_cartilla}/?dni=40000001")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["nombre"], "Max")
        self.assertNotIn("celular", str(r.data))      # no expone datos de contacto
        self.assertNotIn("diagnostico", str(r.data))  # ni la historia clínica

    def test_cartilla_dni_incorrecto(self):
        r = APIClient().get(f"/api/cartilla/{self.perro.codigo_cartilla}/?dni=99999999")
        self.assertEqual(r.status_code, 404)


class FuncionesNuevasTests(BaseAPITest):
    """CSV de alertas, QR de la cartilla, receta imprimible, cancelación de dosis y filtro de citas."""

    def _dosis(self, dias):
        return AplicacionVacuna.objects.create(mascota=self.perro, vacuna=self.rabia,
                                               fecha_programada=self.hoy + timedelta(days=dias))

    def test_exportar_alertas_csv(self):
        self._dosis(-3)
        r = self.client.get("/api/alertas/exportar/")
        self.assertEqual(r.status_code, 200)
        self.assertIn("text/csv", r["Content-Type"])
        texto = r.content.decode("utf-8-sig")
        self.assertIn("Max;Antirrábica canina", texto.replace('"', ""))
        self.assertIn("900000001", texto)

    def test_qr_de_cartilla_es_publico_y_svg(self):
        self.client.logout()
        r = self.client.get(f"/cartilla/qr/{self.perro.codigo_cartilla}.svg")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "image/svg+xml")
        self.assertIn(b"<svg", r.content)

    def test_receta_imprimible_requiere_sesion(self):
        consulta = Consulta.objects.create(mascota=self.perro, veterinario=self.vet, fecha=timezone.now(),
                                           motivo="Control", diagnostico="Sano")
        anonimo = APIClient()
        self.assertEqual(anonimo.get(f"/consultas/{consulta.pk}/receta/").status_code, 302)
        self.client.force_login(self.user)
        r = self.client.get(f"/consultas/{consulta.pk}/receta/")
        self.assertContains(r, "Receta N.°")
        self.assertContains(r, "Max")

    def test_cancelar_dosis_programada(self):
        dosis = self._dosis(-1)
        r = self.client.post(f"/api/aplicaciones/{dosis.pk}/cancelar/", {"motivo": "Propietario se mudó"}, format="json")
        self.assertEqual(r.status_code, 200)
        dosis.refresh_from_db()
        self.assertEqual(dosis.estado, "cancelada")
        self.assertEqual(self.client.get("/api/resumen/").data["vacunas_vencidas"], 0)
        # una dosis ya cancelada no se vuelve a cancelar
        self.assertEqual(self.client.post(f"/api/aplicaciones/{dosis.pk}/cancelar/").status_code, 400)

    def test_filtro_de_citas_por_fecha(self):
        manana = timezone.make_aware(datetime.combine(self.hoy + timedelta(days=1), time(10)))
        Cita.objects.create(veterinario=self.vet, mascota=self.perro, inicio=manana, motivo="Control")
        self.assertEqual(len(self.client.get(f"/api/citas/?fecha={self.hoy:%Y-%m-%d}").data), 0)
        self.assertEqual(len(self.client.get(f"/api/citas/?fecha={self.hoy + timedelta(days=1):%Y-%m-%d}").data), 1)

    def test_paginas_cargan_con_sesion(self):
        self.client.force_login(self.user)
        for url in ["/", "/mascotas/", f"/mascotas/{self.perro.pk}/", "/calendario/", "/agenda/"]:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.assertEqual(APIClient().get("/cartilla/").status_code, 200)
