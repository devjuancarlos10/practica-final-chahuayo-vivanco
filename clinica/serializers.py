import copy

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import serializers

from .models import (
    AplicacionVacuna, Cita, Consulta, Desparasitacion, Mascota, Propietario, Receta, Vacuna,
    Veterinario,
)


class ValidarModeloMixin:
    """Ejecuta Model.clean() para que las reglas del modelo también apliquen en la API."""

    def validate(self, attrs):
        attrs = super().validate(attrs)
        datos = {k: v for k, v in attrs.items() if not isinstance(v, list)}
        if self.instance is not None:
            instancia = copy.copy(self.instance)
            for campo, valor in datos.items():
                setattr(instancia, campo, valor)
        else:
            instancia = self.Meta.model(**datos)
        try:
            instancia.clean()
        except DjangoValidationError as e:
            raise serializers.ValidationError(e.message_dict if hasattr(e, "error_dict") else e.messages)
        return attrs


class VeterinarioSerializer(serializers.ModelSerializer):
    nombre_completo = serializers.CharField(source="__str__", read_only=True)

    class Meta:
        model = Veterinario
        fields = ["id", "nombres", "apellidos", "nombre_completo", "colegiatura", "especialidad", "activo"]


class PropietarioSerializer(serializers.ModelSerializer):
    class Meta:
        model = Propietario
        fields = ["id", "nombres", "apellidos", "dni", "celular", "email", "direccion"]


class MascotaSerializer(ValidarModeloMixin, serializers.ModelSerializer):
    propietario_nombre = serializers.CharField(source="propietario.__str__", read_only=True)
    especie_display = serializers.CharField(source="get_especie_display", read_only=True)
    edad = serializers.CharField(read_only=True)
    alertas_pendientes = serializers.SerializerMethodField()

    class Meta:
        model = Mascota
        fields = [
            "id", "codigo_cartilla", "nombre", "especie", "especie_display", "raza", "sexo",
            "fecha_nacimiento", "edad", "color", "peso_kg", "esterilizado", "microchip", "alergias",
            "propietario", "propietario_nombre", "alertas_pendientes",
        ]
        read_only_fields = ["codigo_cartilla"]

    def get_alertas_pendientes(self, obj):
        pendientes = [v for v in obj.vacunas.all() if v.alerta in ("vencida", "proxima")]
        return len(pendientes)


class VacunaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Vacuna
        fields = ["id", "nombre", "especie", "previene", "intervalo_refuerzo_dias", "es_esencial"]


class RecetaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Receta
        fields = ["id", "medicamento", "dosis", "frecuencia", "duracion", "indicaciones"]


class ConsultaSerializer(serializers.ModelSerializer):
    """Consulta con recetas anidadas: se crean en la misma petición y en una transacción."""

    recetas = RecetaSerializer(many=True, required=False)
    veterinario_nombre = serializers.CharField(source="veterinario.__str__", read_only=True)
    mascota_nombre = serializers.CharField(source="mascota.nombre", read_only=True)

    class Meta:
        model = Consulta
        fields = [
            "id", "mascota", "mascota_nombre", "veterinario", "veterinario_nombre", "fecha", "motivo",
            "anamnesis", "peso_kg", "temperatura_c", "diagnostico", "tratamiento", "proximo_control",
            "recetas",
        ]

    def validate_temperatura_c(self, valor):
        if valor is not None and not (35 <= valor <= 43):
            raise serializers.ValidationError("Temperatura fuera de rango clínico (35–43 °C).")
        return valor

    @transaction.atomic
    def create(self, validated_data):
        recetas = validated_data.pop("recetas", [])
        consulta = Consulta.objects.create(**validated_data)
        Receta.objects.bulk_create(Receta(consulta=consulta, **r) for r in recetas)
        if consulta.peso_kg:
            Mascota.objects.filter(pk=consulta.mascota_id).update(peso_kg=consulta.peso_kg)
        return consulta

    @transaction.atomic
    def update(self, instance, validated_data):
        recetas = validated_data.pop("recetas", None)
        instance = super().update(instance, validated_data)
        if recetas is not None:
            instance.recetas.all().delete()
            Receta.objects.bulk_create(Receta(consulta=instance, **r) for r in recetas)
        return instance


class AplicacionVacunaSerializer(serializers.ModelSerializer):
    vacuna_nombre = serializers.CharField(source="vacuna.nombre", read_only=True)
    mascota_nombre = serializers.CharField(source="mascota.nombre", read_only=True)
    veterinario_nombre = serializers.SerializerMethodField()
    alerta = serializers.CharField(read_only=True)

    class Meta:
        model = AplicacionVacuna
        fields = [
            "id", "mascota", "mascota_nombre", "vacuna", "vacuna_nombre", "veterinario",
            "veterinario_nombre", "consulta", "fecha_programada", "fecha_aplicada", "lote", "estado",
            "alerta", "observaciones",
        ]
        read_only_fields = ["estado", "fecha_aplicada"]

    def get_veterinario_nombre(self, obj):
        return str(obj.veterinario) if obj.veterinario else None

    def validate(self, attrs):
        mascota = attrs.get("mascota") or getattr(self.instance, "mascota", None)
        vacuna = attrs.get("vacuna") or getattr(self.instance, "vacuna", None)
        if mascota and vacuna and vacuna.especie != mascota.especie:
            raise serializers.ValidationError(
                {"vacuna": f"La vacuna «{vacuna}» no corresponde a la especie de {mascota.nombre}."}
            )
        return attrs


class AplicarVacunaSerializer(serializers.Serializer):
    fecha_aplicada = serializers.DateField(required=False)
    lote = serializers.CharField(max_length=30, required=False, allow_blank=True)
    veterinario = serializers.PrimaryKeyRelatedField(queryset=Veterinario.objects.all(), required=False)


class DesparasitacionSerializer(ValidarModeloMixin, serializers.ModelSerializer):
    mascota_nombre = serializers.CharField(source="mascota.nombre", read_only=True)

    class Meta:
        model = Desparasitacion
        fields = ["id", "mascota", "mascota_nombre", "tipo", "producto", "fecha", "proxima_fecha"]


class CitaSerializer(ValidarModeloMixin, serializers.ModelSerializer):
    mascota_nombre = serializers.CharField(source="mascota.nombre", read_only=True)
    veterinario_nombre = serializers.CharField(source="veterinario.__str__", read_only=True)
    fin = serializers.DateTimeField(read_only=True)

    class Meta:
        model = Cita
        fields = [
            "id", "veterinario", "veterinario_nombre", "mascota", "mascota_nombre", "inicio", "fin",
            "duracion_min", "motivo", "estado",
        ]


class HistorialSerializer(MascotaSerializer):
    """Ficha integral: datos, propietario, consultas con recetas, vacunas y desparasitaciones."""

    propietario_detalle = PropietarioSerializer(source="propietario", read_only=True)
    consultas = ConsultaSerializer(many=True, read_only=True)
    vacunas = AplicacionVacunaSerializer(many=True, read_only=True)
    desparasitaciones = DesparasitacionSerializer(many=True, read_only=True)

    class Meta(MascotaSerializer.Meta):
        fields = MascotaSerializer.Meta.fields + [
            "propietario_detalle", "consultas", "vacunas", "desparasitaciones",
        ]


class CartillaPublicaSerializer(serializers.ModelSerializer):
    """Vista mínima para el propietario: sin diagnósticos ni datos de contacto."""

    especie_display = serializers.CharField(source="get_especie_display", read_only=True)
    edad = serializers.CharField(read_only=True)
    propietario = serializers.SerializerMethodField()
    vacunas = serializers.SerializerMethodField()
    desparasitaciones = DesparasitacionSerializer(many=True, read_only=True)

    class Meta:
        model = Mascota
        fields = [
            "codigo_cartilla", "nombre", "especie_display", "raza", "sexo", "fecha_nacimiento", "edad",
            "propietario", "vacunas", "desparasitaciones",
        ]

    def get_propietario(self, obj):
        return f"{obj.propietario.nombres} {obj.propietario.apellidos[:1]}."

    def get_vacunas(self, obj):
        return [
            {
                "vacuna": v.vacuna.nombre,
                "previene": v.vacuna.previene,
                "fecha_programada": v.fecha_programada,
                "fecha_aplicada": v.fecha_aplicada,
                "lote": v.lote,
                "alerta": v.alerta,
            }
            for v in obj.vacunas.exclude(estado=AplicacionVacuna.Estado.CANCELADA).select_related("vacuna")
        ]
