// Componentes de interfaz: íconos, notificaciones (toasts), modales y confirmaciones.
// Reemplazan a alert(), prompt() y confirm() del navegador.

function ico(nombre, clase = '') {
  return `<svg class="ico ${clase}" viewBox="0 0 24 24"><use href="#i-${nombre}"/></svg>`;
}

const ESPECIE_EMOJI = { perro: '🐶', gato: '🐱', otro: '🐾' };
function avatar(especie, clase = '') {
  return `<span class="mascota-av ${especie || 'otro'} ${clase}">${ESPECIE_EMOJI[especie] || '🐾'}</span>`;
}

// ---------- Toasts ----------
const TOAST_TIPO = {
  ok: { ic: 'check', cls: 't-green', tit: 'Listo' },
  error: { ic: 'alert', cls: 't-red', tit: 'No se pudo completar' },
  info: { ic: 'info', cls: 't-blue', tit: 'Información' },
  warn: { ic: 'bell', cls: 't-amber', tit: 'Atención' },
};
function toast(mensaje, tipo = 'ok', titulo = null, ms = 5000) {
  let cont = document.querySelector('.toasts');
  if (!cont) { cont = document.createElement('div'); cont.className = 'toasts'; cont.setAttribute('aria-live', 'polite'); document.body.appendChild(cont); }
  const t = TOAST_TIPO[tipo] || TOAST_TIPO.info;
  const el = document.createElement('div');
  el.className = 'toast';
  el.innerHTML = `<span class="ic ${t.cls}">${ico(t.ic, 'sm')}</span><div style="flex:1"><b class="tt">${esc(titulo || t.tit)}</b><span>${mensaje}</span></div>
    <button class="btn-icono" aria-label="Cerrar" style="color:#94a3b8">${ico('x', 'sm')}</button>`;
  const cerrar = () => { el.classList.add('sale'); setTimeout(() => el.remove(), 200); };
  el.querySelector('button').onclick = cerrar;
  cont.appendChild(el);
  setTimeout(cerrar, ms);
}

// ---------- Modales ----------
function abrirModal(id) {
  const m = document.getElementById(id);
  m.classList.add('abierto');
  m.querySelectorAll('.err').forEach(e => e.remove());
  m.querySelectorAll('.invalido').forEach(e => e.classList.remove('invalido'));
  const primero = m.querySelector('input:not([type=hidden]), select, textarea');
  if (primero) setTimeout(() => primero.focus(), 60);
}
function cerrarModal(id) { document.getElementById(id).classList.remove('abierto'); }
document.addEventListener('click', e => {
  if (e.target.classList?.contains('modal-fondo')) e.target.classList.remove('abierto');
  const b = e.target.closest?.('[data-cerrar]');
  if (b) b.closest('.modal-fondo').classList.remove('abierto');
});
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') document.querySelectorAll('.modal-fondo.abierto').forEach(m => m.classList.remove('abierto'));
});

// Muestra los errores de validación de la API debajo de cada campo (mapa campo → id del input)
function mostrarErrores(e, mapa, contenedor) {
  const datos = e && e.datos;
  let general = [];
  if (datos && typeof datos === 'object') {
    for (const [campo, msgs] of Object.entries(datos)) {
      const el = mapa[campo] && document.getElementById(mapa[campo]);
      const texto = [].concat(msgs).join(' ');
      if (el) {
        el.classList.add('invalido');
        const d = document.createElement('div'); d.className = 'err'; d.textContent = texto;
        el.insertAdjacentElement('afterend', d);
      } else general.push(texto);
    }
  } else general.push('Error de conexión con el servidor.');
  if (general.length) toast(esc(general.join(' · ')), 'error');
}
function limpiarErrores(modalId) {
  const m = document.getElementById(modalId);
  m.querySelectorAll('.err').forEach(e => e.remove());
  m.querySelectorAll('.invalido').forEach(e => e.classList.remove('invalido'));
}

// Confirmación con estilo propio. Devuelve una promesa con true/false.
function confirmar({ titulo, mensaje, aceptar = 'Confirmar', peligro = false, icono = 'alert' }) {
  return new Promise(resolve => {
    const fondo = document.createElement('div');
    fondo.className = 'modal-fondo';
    fondo.innerHTML = `<div class="modal chico" role="dialog" aria-modal="true">
      <div class="modal-cab"><span class="ic ${peligro ? 't-red' : 't-brand'}">${ico(icono)}</span><div style="flex:1"><h2>${esc(titulo)}</h2></div></div>
      <div class="modal-cuerpo">${mensaje}</div>
      <div class="modal-pie"><button class="btn sec" data-r="0">Cancelar</button><button class="btn ${peligro ? 'peligro' : ''}" data-r="1">${esc(aceptar)}</button></div></div>`;
    document.body.appendChild(fondo);
    requestAnimationFrame(() => fondo.classList.add('abierto'));
    const fin = v => { fondo.classList.remove('abierto'); setTimeout(() => fondo.remove(), 200); resolve(v); };
    fondo.addEventListener('click', e => { if (e.target === fondo) fin(false); const b = e.target.closest('[data-r]'); if (b) fin(b.dataset.r === '1'); });
    setTimeout(() => fondo.querySelector('[data-r="1"]').focus(), 60);
  });
}

// Bloquea un botón mientras se procesa una petición
async function conCarga(boton, fn) {
  const txt = boton.innerHTML; boton.disabled = true; boton.innerHTML = 'Guardando…';
  try { return await fn(); } finally { boton.disabled = false; boton.innerHTML = txt; }
}

// Enlace de WhatsApp con mensaje de recordatorio prellenado
function enlaceWhatsApp(celular, propietario, mascota, vacuna, fecha) {
  const msg = `Hola ${propietario.split(' ')[0]}, le saludamos de la clínica veterinaria. Le recordamos que ${mascota} tiene pendiente la vacuna ${vacuna} (fecha: ${fFecha(fecha)}). ¿Desea agendar una cita? 🐾`;
  return `https://wa.me/51${celular}?text=${encodeURIComponent(msg)}`;
}

// Buscador global de la barra superior
function iniciarBuscador() {
  const input = document.getElementById('buscador-global');
  if (!input) return;
  const caja = document.getElementById('buscador-res');
  let t, items = [], sel = -1;
  const pintar = () => {
    caja.innerHTML = items.length ? items.map((m, i) => `<a href="/mascotas/${m.id}/" class="${i === sel ? 'sel' : ''}">${avatar(m.especie)}<div><b>${esc(m.nombre)}</b><div class="sutil">${esc(m.codigo_cartilla)} · ${esc(m.propietario_nombre)}</div></div></a>`).join('')
      : '<div class="vacio">Sin resultados</div>';
    caja.classList.remove('oculto');
  };
  input.addEventListener('input', () => {
    clearTimeout(t);
    const q = input.value.trim();
    if (!q) { caja.classList.add('oculto'); return; }
    t = setTimeout(async () => { items = (await api('/api/mascotas/?search=' + encodeURIComponent(q))).slice(0, 6); sel = -1; pintar(); }, 200);
  });
  input.addEventListener('keydown', e => {
    if (caja.classList.contains('oculto')) return;
    if (e.key === 'ArrowDown') { sel = Math.min(sel + 1, items.length - 1); pintar(); e.preventDefault(); }
    if (e.key === 'ArrowUp') { sel = Math.max(sel - 1, 0); pintar(); e.preventDefault(); }
    if (e.key === 'Enter' && items[Math.max(sel, 0)]) location.href = `/mascotas/${items[Math.max(sel, 0)].id}/`;
  });
  document.addEventListener('click', e => { if (!e.target.closest('.buscador')) caja.classList.add('oculto'); });
  document.addEventListener('keydown', e => { if (e.key === '/' && document.activeElement.tagName !== 'INPUT' && document.activeElement.tagName !== 'TEXTAREA') { e.preventDefault(); input.focus(); } });
}
document.addEventListener('DOMContentLoaded', iniciarBuscador);
