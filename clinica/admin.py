from django.contrib import admin

from .models import (
    AplicacionVacuna, Cita, Consulta, Desparasitacion, Mascota, Propietario, Receta, Vacuna,
    Veterinario,
)

admin.site.site_header = "Historia Clínica Veterinaria Digital"
admin.site.site_title = "VetCard Huancayo"


@admin.register(Veterinario)
class VeterinarioAdmin(admin.ModelAdmin):
    list_display = ["__str__", "colegiatura", "especialidad", "activo"]
    list_filter = ["activo"]


class MascotaInline(admin.TabularInline):
    model = Mascota
    extra = 0
    fields = ["nombre", "especie", "raza", "fecha_nacimiento"]
    show_change_link = True


@admin.register(Propietario)
class PropietarioAdmin(admin.ModelAdmin):
    list_display = ["__str__", "dni", "celular", "email"]
    search_fields = ["nombres", "apellidos", "dni"]
    inlines = [MascotaInline]


@admin.register(Mascota)
class MascotaAdmin(admin.ModelAdmin):
    list_display = ["codigo_cartilla", "nombre", "especie", "raza", "propietario", "edad"]
    list_filter = ["especie", "sexo", "esterilizado"]
    search_fields = ["nombre", "codigo_cartilla", "propietario__dni"]
    readonly_fields = ["codigo_cartilla"]


@admin.register(Vacuna)
class VacunaAdmin(admin.ModelAdmin):
    list_display = ["nombre", "especie", "intervalo_refuerzo_dias", "es_esencial"]
    list_filter = ["especie", "es_esencial"]


class RecetaInline(admin.TabularInline):
    model = Receta
    extra = 1


@admin.register(Consulta)
class ConsultaAdmin(admin.ModelAdmin):
    list_display = ["fecha", "mascota", "veterinario", "motivo"]
    list_filter = ["veterinario"]
    date_hierarchy = "fecha"
    inlines = [RecetaInline]


@admin.register(AplicacionVacuna)
class AplicacionVacunaAdmin(admin.ModelAdmin):
    list_display = ["fecha_programada", "mascota", "vacuna", "estado", "alerta", "fecha_aplicada"]
    list_filter = ["estado", "vacuna"]
    actions = ["marcar_aplicadas"]

    @admin.display(description="Alerta")
    def alerta(self, obj):
        return obj.alerta

    @admin.action(description="Marcar como aplicadas hoy (y programar refuerzo)")
    def marcar_aplicadas(self, request, queryset):
        n = 0
        for a in queryset.filter(estado=AplicacionVacuna.Estado.PROGRAMADA):
            a.aplicar()
            n += 1
        self.message_user(request, f"{n} dosis marcadas como aplicadas.")


@admin.register(Desparasitacion)
class DesparasitacionAdmin(admin.ModelAdmin):
    list_display = ["fecha", "mascota", "tipo", "producto", "proxima_fecha"]


@admin.register(Cita)
class CitaAdmin(admin.ModelAdmin):
    list_display = ["inicio", "mascota", "veterinario", "motivo", "estado"]
    list_filter = ["estado", "veterinario"]
