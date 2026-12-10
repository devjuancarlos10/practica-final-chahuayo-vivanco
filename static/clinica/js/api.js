// Cliente mínimo para la API REST (sesión de Django + token CSRF)
function getCookie(nombre) {
  const m = document.cookie.match('(^|;)\\s*' + nombre + '\\s*=\\s*([^;]+)');
  return m ? decodeURIComponent(m.pop()) : '';
}

async function api(url, opciones = {}) {
  const cfg = { method: 'GET', headers: { 'Accept': 'application/json' }, credentials: 'same-origin', ...opciones };
  if (cfg.body && typeof cfg.body !== 'string') {
    cfg.body = JSON.stringify(cfg.body);
    cfg.headers['Content-Type'] = 'application/json';
  }
  if (cfg.method !== 'GET') cfg.headers['X-CSRFToken'] = getCookie('csrftoken');
  const r = await fetch(url, cfg);
  const datos = r.status === 204 ? null : await r.json().catch(() => null);
  if (!r.ok) throw { status: r.status, datos };
  return datos;
}

function errorTexto(e) {
  if (!e || !e.datos) return 'Error de conexión con el servidor.';
  if (typeof e.datos === 'string') return e.datos;
  return Object.entries(e.datos).map(([k, v]) => (k === 'detail' || k === 'non_field_errors' ? '' : k + ': ') + [].concat(v).join(' ')).join(' · ');
}

const MESES = ['enero','febrero','marzo','abril','mayo','junio','julio','agosto','setiembre','octubre','noviembre','diciembre'];
function fFecha(iso) {
  if (!iso) return '—';
  const [a, m, d] = iso.slice(0, 10).split('-');
  return `${d}/${m}/${a}`;
}
function fFechaHora(iso) {
  if (!iso) return '—';
  return fFecha(iso) + ' ' + iso.slice(11, 16);
}
function hoyISO() {
  const d = new Date();
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}
function esc(t) {
  return String(t ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}
const ETQ_ALERTA = { vencida: 'Vencida', proxima: 'Próxima', programada: 'Programada', aplicada: 'Aplicada', cancelada: 'Cancelada', pendiente: 'Pendiente', atendida: 'Atendida' };
function badge(estado) {
  return `<span class="badge b-${estado}">${ETQ_ALERTA[estado] || estado}</span>`;
}
