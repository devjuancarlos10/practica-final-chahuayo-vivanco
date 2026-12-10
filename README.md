# VetCard Huancayo — Historia Clínica Veterinaria Digital (CASO-15)

Sistema web con API Django REST para fichas de mascotas, consultas, recetas, calendario de vacunas,
alertas de refuerzos pendientes, agenda de veterinarios y cartilla digital para el propietario.

## Puesta en marcha (Windows / PowerShell)

```powershell
python -m venv venv
venv\Scripts\activate          # Linux/macOS: source venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py cargar_demo   # datos ficticios; --reset para recargar
python manage.py runserver
```

- Sistema: http://127.0.0.1:8000/  (usuario `admin`, clave `Vet2026!`)
- Cartilla pública: http://127.0.0.1:8000/cartilla/  (código `VC-2026-0001`, DNI `40000001`)
- API navegable: http://127.0.0.1:8000/api/
- Admin: http://127.0.0.1:8000/admin/
- Pruebas: `python manage.py test clinica`

## Endpoints principales

| Método | Ruta | Descripción |
|---|---|---|
| GET/POST | /api/mascotas/ | Lista (con ?search=) y registro de mascotas |
| GET | /api/mascotas/{id}/historial/ | Ficha integral: consultas, recetas, vacunas, desparasitaciones |
| POST | /api/consultas/ | Registra consulta con recetas anidadas |
| POST | /api/aplicaciones/ | Programa una vacuna |
| POST | /api/aplicaciones/{id}/aplicar/ | Marca la dosis aplicada y genera el refuerzo |
| GET | /api/alertas/?dias=30 | Refuerzos vencidos y próximos |
| GET | /api/calendario/?desde=&hasta= | Eventos para el calendario |
| GET | /api/veterinarios/{id}/agenda/?fecha= | Agenda diaria del veterinario |
| GET | /api/cartilla/{codigo}/?dni= | Cartilla digital pública (sin login) |
| POST | /api/aplicaciones/{id}/cancelar/ | Cancela una dosis programada |
| GET | /api/alertas/exportar/?dias=30 | Alertas en CSV (Excel) |
| GET | /cartilla/qr/{codigo}.svg | Código QR de la cartilla (público) |
| GET | /consultas/{id}/receta/ | Receta imprimible |

## Interfaz

- Sin `alert()`, `prompt()` ni `confirm()` del navegador: formularios modales, notificaciones y
  confirmaciones propias (`static/clinica/js/ui.js`).
- Recordatorio por WhatsApp, exportación de alertas, QR por mascota, receta imprimible, gráfico de peso,
  buscador global (tecla `/`), citas atendidas/canceladas y calendario con detalle del día.
- Si ya tenía el proyecto instalado, ejecute `pip install -r requirements.txt` para instalar `segno` (QR).

Todos los nombres de personas y mascotas de los datos de demostración son ficticios.
