"""Modelos del sistema de Historia Clínica Veterinaria Digital (CASO-15)."""
from datetime import date, timedelta
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models
from django.utils import timezone

dni_validator = RegexValidator(r"^\d{8}$", "El DNI debe tener exactamente 8 dígitos.")
celular_validator = RegexValidator(r"^9\d{8}$", "El celular debe tener 9 dígitos y empezar con 9.")


class Especie(models.TextChoices):
    PERRO = "perro", "Perro"
    GATO = "gato", "Gato"
    OTRO = "otro", "Otro"


class Veterinario(models.Model):
    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    nombres = models.CharField(max_length=80)
    apellidos = models.CharField(max_length=80)
    colegiatura = models.CharField("N.° CMVP", max_length=15, unique=True)
    especialidad = models.CharField(max_length=80, default="Medicina general")
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["apellidos", "nombres"]

    def __str__(self):
        return f"MV {self.nombres} {self.apellidos}"


class Propietario(models.Model):
    nombres = models.CharField(max_length=80)
    apellidos = models.CharField(max_length=80)
    dni = models.CharField(max_length=8, unique=True, validators=[dni_validator])
    celular = models.CharField(max_length=9, validators=[celular_validator])
    email = models.EmailField(blank=True)
    direccion = models.CharField(max_length=150, blank=True)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["apellidos", "nombres"]

    def __str__(self):
        return f"{self.nombres} {self.apellidos}"


class Mascota(models.Model):
    class Sexo(models.TextChoices):
        MACHO = "M", "Macho"
        HEMBRA = "H", "Hembra"

    propietario = models.ForeignKey(Propietario, on_delete=models.PROTECT, related_name="mascotas")
    codigo_cartilla = models.CharField(max_length=12, unique=True, editable=False)
    nombre = models.CharField(max_length=60)
    especie = models.CharField(max_length=10, choices=Especie.choices)
    raza = models.CharField(max_length=60, default="Mestizo")
    sexo = models.CharField(max_length=1, choices=Sexo.choices)
    fecha_nacimiento = models.DateField()
    color = models.CharField(max_length=40, blank=True)
    peso_kg = models.DecimalField(max_digits=5, decimal_places=2, validators=[MinValueValidator(Decimal("0.1"))])
    esterilizado = models.BooleanField(default=False)
    microchip = models.CharField(max_length=20, blank=True)
    alergias = models.TextField(blank=True)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["nombre"]

    def __str__(self):
        return f"{self.nombre} ({self.get_especie_display()})"

    def clean(self):
        if self.fecha_nacimiento and self.fecha_nacimiento > timezone.localdate():
            raise ValidationError({"fecha_nacimiento": "La fecha de nacimiento no puede ser futura."})

    def save(self, *args, **kwargs):
        if not self.codigo_cartilla:
            ultimo = Mascota.objects.order_by("-id").first()
            siguiente = (ultimo.id + 1) if ultimo else 1
            self.codigo_cartilla = f"VC-{timezone.localdate().year}-{siguiente:04d}"
        super().save(*args, **kwargs)

    @property
    def edad(self):
        hoy = timezone.localdate()
        meses = (hoy.year - self.fecha_nacimiento.year) * 12 + hoy.month - self.fecha_nacimiento.month
        if hoy.day < self.fecha_nacimiento.day:
            meses -= 1
        meses = max(meses, 0)
        return f"{meses // 12} a {meses % 12} m" if meses >= 12 else f"{meses} meses"


class Vacuna(models.Model):
    """Catálogo de vacunas con el intervalo de refuerzo que define la clínica."""

    nombre = models.CharField(max_length=80, unique=True)
    especie = models.CharField(max_length=10, choices=Especie.choices)
    previene = models.CharField(max_length=200)
    intervalo_refuerzo_dias = models.PositiveIntegerField(
        help_text="Días hasta el siguiente refuerzo; 0 si no requiere refuerzo."
    )
    es_esencial = models.BooleanField("Vacuna esencial (core)", default=True)

    class Meta:
        ordering = ["especie", "nombre"]

    def __str__(self):
        return self.nombre


def estado_alerta(fecha):
    """Clasifica una fecha pendiente en vencida / próxima / programada."""
    hoy = timezone.localdate()
    if fecha < hoy:
        return "vencida"
    if fecha <= hoy + timedelta(days=settings.DIAS_ALERTA_PROXIMA):
        return "proxima"
    return "programada"


class Consulta(models.Model):
    mascota = models.ForeignKey(Mascota, on_delete=models.CASCADE, related_name="consultas")
    veterinario = models.ForeignKey(Veterinario, on_delete=models.PROTECT, related_name="consultas")
    fecha = models.DateTimeField()
    motivo = models.CharField(max_length=150)
    anamnesis = models.TextField(blank=True)
    peso_kg = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    temperatura_c = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True)
    diagnostico = models.TextField()
    tratamiento = models.TextField(blank=True)
    proximo_control = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["-fecha"]

    def __str__(self):
        return f"{self.mascota.nombre} · {timezone.localtime(self.fecha):%d/%m/%Y} · {self.motivo}"


class Receta(models.Model):
    consulta = models.ForeignKey(Consulta, on_delete=models.CASCADE, related_name="recetas")
    medicamento = models.CharField(max_length=100)
    dosis = models.CharField(max_length=60)
    frecuencia = models.CharField(max_length=60)
    duracion = models.CharField(max_length=60)
    indicaciones = models.CharField(max_length=200, blank=True)

    def __str__(self):
        return f"{self.medicamento} {self.dosis}"


class AplicacionVacuna(models.Model):
    """Una dosis de vacuna: programada (pendiente) o ya aplicada."""

    class Estado(models.TextChoices):
        PROGRAMADA = "programada", "Programada"
        APLICADA = "aplicada", "Aplicada"
        CANCELADA = "cancelada", "Cancelada"

    mascota = models.ForeignKey(Mascota, on_delete=models.CASCADE, related_name="vacunas")
    vacuna = models.ForeignKey(Vacuna, on_delete=models.PROTECT)
    veterinario = models.ForeignKey(Veterinario, on_delete=models.SET_NULL, null=True, blank=True)
    consulta = models.ForeignKey(Consulta, on_delete=models.SET_NULL, null=True, blank=True)
    fecha_programada = models.DateField()
    fecha_aplicada = models.DateField(null=True, blank=True)
    lote = models.CharField(max_length=30, blank=True)
    estado = models.CharField(max_length=12, choices=Estado.choices, default=Estado.PROGRAMADA)
    observaciones = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["fecha_programada"]
        verbose_name = "aplicación de vacuna"
        verbose_name_plural = "aplicaciones de vacunas"

    def __str__(self):
        return f"{self.vacuna} · {self.mascota.nombre} · {self.fecha_programada:%d/%m/%Y}"

    @property
    def alerta(self):
        if self.estado != self.Estado.PROGRAMADA:
            return self.estado
        return estado_alerta(self.fecha_programada)

    def aplicar(self, fecha=None, lote="", veterinario=None):
        """Marca la dosis como aplicada y programa el siguiente refuerzo, si corresponde."""
        if self.estado == self.Estado.APLICADA:
            raise ValidationError("Esta dosis ya fue aplicada.")
        self.estado = self.Estado.APLICADA
        self.fecha_aplicada = fecha or timezone.localdate()
        self.lote = lote or self.lote
        self.veterinario = veterinario or self.veterinario
        self.save()
        siguiente = None
        if self.vacuna.intervalo_refuerzo_dias:
            siguiente = AplicacionVacuna.objects.create(
                mascota=self.mascota,
                vacuna=self.vacuna,
                veterinario=self.veterinario,
                fecha_programada=self.fecha_aplicada + timedelta(days=self.vacuna.intervalo_refuerzo_dias),
                observaciones="Refuerzo generado automáticamente",
            )
        return siguiente


class Desparasitacion(models.Model):
    class Tipo(models.TextChoices):
        INTERNA = "interna", "Interna"
        EXTERNA = "externa", "Externa"

    mascota = models.ForeignKey(Mascota, on_delete=models.CASCADE, related_name="desparasitaciones")
    tipo = models.CharField(max_length=10, choices=Tipo.choices)
    producto = models.CharField(max_length=100)
    fecha = models.DateField()
    proxima_fecha = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["-fecha"]
        verbose_name_plural = "desparasitaciones"

    def __str__(self):
        return f"{self.producto} · {self.mascota.nombre}"

    def clean(self):
        if self.proxima_fecha and self.fecha and self.proxima_fecha <= self.fecha:
            raise ValidationError({"proxima_fecha": "Debe ser posterior a la fecha de aplicación."})


class Cita(models.Model):
    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        ATENDIDA = "atendida", "Atendida"
        CANCELADA = "cancelada", "Cancelada"

    veterinario = models.ForeignKey(Veterinario, on_delete=models.PROTECT, related_name="citas")
    mascota = models.ForeignKey(Mascota, on_delete=models.CASCADE, related_name="citas")
    inicio = models.DateTimeField()
    duracion_min = models.PositiveIntegerField(default=30, validators=[MinValueValidator(10)])
    motivo = models.CharField(max_length=150)
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.PENDIENTE)

    class Meta:
        ordering = ["inicio"]

    def __str__(self):
        return f"{timezone.localtime(self.inicio):%d/%m %H:%M} · {self.mascota.nombre} · {self.veterinario}"

    @property
    def fin(self):
        return self.inicio + timedelta(minutes=self.duracion_min)

    def clean(self):
        """Evita que un veterinario tenga dos citas pendientes que se crucen."""
        if not (self.inicio and self.veterinario_id):
            return
        cercanas = Cita.objects.filter(
            veterinario_id=self.veterinario_id,
            estado=self.Estado.PENDIENTE,
            inicio__lt=self.fin,
            inicio__gte=self.inicio - timedelta(hours=4),
        ).exclude(pk=self.pk)
        for otra in cercanas:
            if otra.fin > self.inicio:
                ini, fin = timezone.localtime(otra.inicio), timezone.localtime(otra.fin)
                raise ValidationError(
                    f"El veterinario ya tiene una cita de {ini:%H:%M} a {fin:%H:%M}."
                )
