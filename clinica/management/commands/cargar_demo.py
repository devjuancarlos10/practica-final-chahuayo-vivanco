"""Carga datos de demostración. Todos los nombres de personas y mascotas son FICTICIOS."""
from datetime import datetime, time, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from clinica.models import (
    AplicacionVacuna, Cita, Consulta, Desparasitacion, Mascota, Propietario, Receta, Vacuna,
    Veterinario,
)

VACUNAS = [
    # nombre, especie, previene, intervalo (días), esencial
    ("Puppy DP (parvovirus + moquillo)", "perro", "Parvovirus canino y moquillo", 21, True),
    ("Séxtuple canina (DHPPi-L)", "perro",
     "Moquillo, hepatitis, parvovirus, parainfluenza y leptospirosis", 365, True),
    ("Antirrábica canina", "perro", "Rabia", 365, True),
    ("Tos de las perreras (Bordetella)", "perro", "Traqueobronquitis infecciosa canina", 365, False),
    ("Triple felina (FVRCP)", "gato", "Rinotraqueítis, calicivirus y panleucopenia felina", 365, True),
    ("Leucemia felina (FeLV)", "gato", "Virus de la leucemia felina", 365, False),
    ("Antirrábica felina", "gato", "Rabia", 365, True),
]


def dt(dias, hora=10, minuto=0):
    dia = timezone.localdate() + timedelta(days=dias)
    return timezone.make_aware(datetime.combine(dia, time(hora, minuto)))


class Command(BaseCommand):
    help = "Crea usuario admin, veterinarios, catálogo de vacunas y pacientes de prueba (ficticios)."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Borra los datos clínicos antes de cargar.")

    @transaction.atomic
    def handle(self, *args, **opts):
        if opts["reset"]:
            for m in (Cita, Desparasitacion, AplicacionVacuna, Receta, Consulta, Mascota, Propietario,
                      Vacuna, Veterinario):
                m.objects.all().delete()

        if not User.objects.filter(username="admin").exists():
            User.objects.create_superuser("admin", "", "Vet2026!")

        v1, _ = Veterinario.objects.get_or_create(
            colegiatura="CMVP-00001",
            defaults={"nombres": "Lucía", "apellidos": "Ramos (ficticio)", "especialidad": "Medicina general"},
        )
        v2, _ = Veterinario.objects.get_or_create(
            colegiatura="CMVP-00002",
            defaults={"nombres": "Andrés", "apellidos": "Quispe (ficticio)", "especialidad": "Cirugía"},
        )

        vac = {}
        for nombre, especie, previene, intervalo, esencial in VACUNAS:
            vac[nombre], _ = Vacuna.objects.get_or_create(
                nombre=nombre,
                defaults={"especie": especie, "previene": previene, "intervalo_refuerzo_dias": intervalo,
                          "es_esencial": esencial},
            )

        if Mascota.objects.exists():
            self.stdout.write(self.style.WARNING("Ya hay mascotas; use --reset para recargar."))
            return

        hoy = timezone.localdate()
        p1 = Propietario.objects.create(nombres="Rosa", apellidos="Huamán Torres", dni="40000001",
                                        celular="900000001", email="rosa.demo@example.com",
                                        direccion="El Tambo, Huancayo")
        p2 = Propietario.objects.create(nombres="Carlos", apellidos="Mendoza Soto", dni="40000002",
                                        celular="900000002", direccion="Chilca, Huancayo")
        p3 = Propietario.objects.create(nombres="Elena", apellidos="Paucar Lazo", dni="40000003",
                                        celular="900000003", direccion="Huancayo (Cercado)")

        max_ = Mascota.objects.create(propietario=p1, nombre="Max", especie="perro", raza="Labrador",
                                      sexo="M", fecha_nacimiento=hoy - timedelta(days=3 * 365),
                                      color="Dorado", peso_kg=Decimal("28.4"), esterilizado=True)
        luna = Mascota.objects.create(propietario=p1, nombre="Luna", especie="gato", raza="Mestizo",
                                      sexo="H", fecha_nacimiento=hoy - timedelta(days=2 * 365),
                                      color="Atigrado", peso_kg=Decimal("3.9"))
        rocky = Mascota.objects.create(propietario=p2, nombre="Rocky", especie="perro", raza="Schnauzer",
                                       sexo="M", fecha_nacimiento=hoy - timedelta(days=100),
                                       color="Sal y pimienta", peso_kg=Decimal("4.2"))
        kira = Mascota.objects.create(propietario=p3, nombre="Kira", especie="perro", raza="Mestizo",
                                      sexo="H", fecha_nacimiento=hoy - timedelta(days=5 * 365),
                                      color="Negro", peso_kg=Decimal("15.0"), alergias="Penicilina")

        c1 = Consulta.objects.create(mascota=max_, veterinario=v1, fecha=dt(-360), motivo="Control anual",
                                     diagnostico="Paciente sano.", peso_kg=Decimal("27.9"),
                                     temperatura_c=Decimal("38.5"))
        c2 = Consulta.objects.create(mascota=max_, veterinario=v1, fecha=dt(-20, 16),
                                     motivo="Otitis externa oído derecho", temperatura_c=Decimal("38.9"),
                                     peso_kg=Decimal("28.4"), anamnesis="Se rasca la oreja hace 4 días.",
                                     diagnostico="Otitis externa bacteriana leve.",
                                     tratamiento="Limpieza ótica y gotas.", proximo_control=hoy + timedelta(days=5))
        Receta.objects.create(consulta=c2, medicamento="Otológico (gotas)", dosis="5 gotas",
                              frecuencia="Cada 12 h", duracion="7 días", indicaciones="Limpiar antes de aplicar")
        Consulta.objects.create(mascota=kira, veterinario=v2, fecha=dt(-45, 11), motivo="Cojera leve",
                                diagnostico="Esguince carpo izquierdo.", tratamiento="Reposo 10 días.",
                                temperatura_c=Decimal("38.6"))
        c4 = Consulta.objects.create(mascota=rocky, veterinario=v1, fecha=dt(-21, 9, 30),
                                     motivo="Primera vacuna de cachorro", diagnostico="Cachorro sano.",
                                     peso_kg=Decimal("4.2"), temperatura_c=Decimal("38.7"))

        A = AplicacionVacuna
        # Max: séxtuple aplicada hace 360 días -> refuerzo próximo; antirrábica vencida
        A.objects.create(mascota=max_, vacuna=vac["Séxtuple canina (DHPPi-L)"], veterinario=v1, consulta=c1,
                         fecha_programada=hoy - timedelta(days=360), fecha_aplicada=hoy - timedelta(days=360),
                         estado="aplicada", lote="L-2425")
        A.objects.create(mascota=max_, vacuna=vac["Séxtuple canina (DHPPi-L)"], veterinario=v1,
                         fecha_programada=hoy + timedelta(days=5))
        A.objects.create(mascota=max_, vacuna=vac["Antirrábica canina"], fecha_programada=hoy - timedelta(days=12))
        # Luna: triple felina programada en 20 días
        A.objects.create(mascota=luna, vacuna=vac["Triple felina (FVRCP)"], fecha_programada=hoy + timedelta(days=20))
        # Rocky: puppy aplicada hace 21 días -> segunda dosis hoy
        A.objects.create(mascota=rocky, vacuna=vac["Puppy DP (parvovirus + moquillo)"], veterinario=v1, consulta=c4,
                         fecha_programada=hoy - timedelta(days=21), fecha_aplicada=hoy - timedelta(days=21),
                         estado="aplicada", lote="P-0912")
        A.objects.create(mascota=rocky, vacuna=vac["Puppy DP (parvovirus + moquillo)"], veterinario=v1,
                         fecha_programada=hoy)
        # Kira: antirrábica vencida hace 3 días, séxtuple en 40 días
        A.objects.create(mascota=kira, vacuna=vac["Antirrábica canina"], fecha_programada=hoy - timedelta(days=3))
        A.objects.create(mascota=kira, vacuna=vac["Séxtuple canina (DHPPi-L)"], fecha_programada=hoy + timedelta(days=40))

        Desparasitacion.objects.create(mascota=max_, tipo="interna", producto="Antiparasitario oral",
                                       fecha=hoy - timedelta(days=85), proxima_fecha=hoy + timedelta(days=5))
        Desparasitacion.objects.create(mascota=luna, tipo="externa", producto="Pipeta felina",
                                       fecha=hoy - timedelta(days=25), proxima_fecha=hoy + timedelta(days=5))

        Cita.objects.create(veterinario=v1, mascota=max_, inicio=dt(0, 10), motivo="Control de otitis")
        Cita.objects.create(veterinario=v1, mascota=rocky, inicio=dt(0, 11), motivo="2.ª dosis Puppy DP")
        Cita.objects.create(veterinario=v2, mascota=kira, inicio=dt(1, 15), duracion_min=45, motivo="Antirrábica")

        self.stdout.write(self.style.SUCCESS(
            "Datos de demostración cargados. Usuario: admin / Vet2026!  ·  Cartilla de prueba: "
            f"{max_.codigo_cartilla} con DNI 40000001"
        ))
