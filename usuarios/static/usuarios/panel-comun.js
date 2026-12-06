/* WooWGuau · Utilidades compartidas de los paneles (gerente y administrador)
 * Peticiones al backend Django con CSRF, avisos, formato y modales.
 * Expone window.WG.
 */
(() => {
  "use strict";

  const $ = id => document.getElementById(id);

  const esc = v => String(v ?? "—").replace(/[&<>"']/g, c =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  /** "2026-12-04" o "2026-12-04 10:30" -> "04/12/2026" o "04/12/2026 10:30" */
  function fecha(v) {
    const m = /^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}):(\d{2}))?/.exec(String(v || ""));
    if (!m) return v ? String(v) : "—";
    return `${m[3]}/${m[2]}/${m[1]}${m[4] ? ` ${m[4]}:${m[5]}` : ""}`;
  }

  const dinero = v => Number(v || 0).toLocaleString("es-MX", { style: "currency", currency: "MXN" });

  const hoy = () => {
    const d = new Date(), p = n => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`;
  };

  function csrf() {
    const m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    if (m) return decodeURIComponent(m[1]);
    const campo = document.querySelector("input[name=csrfmiddlewaretoken]");
    return campo ? campo.value : "";
  }

  /** Une los errores del backend ({error} o {errores:{campo:msg}}) en un texto. */
  function mensajeError(datos, porDefecto = "No se pudo completar la operación.") {
    if (!datos) return porDefecto;
    if (datos.error) return datos.error;
    if (datos.errores) return Object.values(datos.errores).join(" ");
    return porDefecto;
  }

  async function pedir(url, opciones = {}) {
    try {
      const r = await fetch(url, {
        credentials: "same-origin",
        headers: { "X-CSRFToken": csrf(), "X-Requested-With": "XMLHttpRequest", Accept: "application/json" },
        ...opciones,
      });
      // Si la sesión expiró, Django redirige al login (HTML)
      if (r.redirected && !r.url.includes(url)) {
        location.href = r.url;
        return { ok: false, status: 401, datos: { error: "Tu sesión terminó. Vuelve a iniciar sesión." } };
      }
      const datos = await r.json().catch(() => ({ error: `Respuesta inesperada del servidor (${r.status}).` }));
      return { ok: r.ok, status: r.status, datos };
    } catch (e) {
      return { ok: false, status: 0, datos: { error: "No se pudo conectar con el servidor." } };
    }
  }

  const api = {
    get: url => pedir(url),
    /** datos: FormData, objeto plano o nada */
    post(url, datos) {
      let cuerpo = datos;
      if (!(datos instanceof FormData)) {
        cuerpo = new FormData();
        Object.entries(datos || {}).forEach(([k, v]) => {
          if (Array.isArray(v)) v.forEach(x => cuerpo.append(k, x));
          else cuerpo.append(k, v ?? "");
        });
      }
      return pedir(url, { method: "POST", body: cuerpo });
    },
  };

  function aviso(msg, tipo = "ok") {
    let n = $("aviso-panel");
    if (!n) {
      n = document.createElement("div");
      n.id = "aviso-panel";
      n.setAttribute("role", "status");
      document.body.append(n);
    }
    n.className = `aviso aviso--${tipo} aviso--visible`;
    n.textContent = msg;
    clearTimeout(n._t);
    n._t = setTimeout(() => n.classList.remove("aviso--visible"), tipo === "error" ? 6000 : 3500);
  }

  /** Abre un modal :target y cierra volviendo al panel. */
  const abrir = id => { location.hash = id; };
  const cerrar = () => { location.hash = document.querySelector("main[id]")?.id || ""; };

  /** Llena un <select> con [{value, label}] conservando la selección. */
  function opciones(select, items, placeholder) {
    if (!select) return;
    const actual = select.value;
    select.innerHTML = (placeholder != null ? `<option value="">${esc(placeholder)}</option>` : "") +
      items.map(i => `<option value="${esc(i.value)}">${esc(i.label)}</option>`).join("");
    if ([...select.options].some(o => o.value === actual)) select.value = actual;
  }

  /** Pinta filas en el <tbody> de una tabla. */
  function filas(idTabla, items, render, columnas) {
    const tabla = $(idTabla);
    if (!tabla) return;
    const n = columnas || tabla.querySelectorAll("thead th").length || 1;
    tabla.querySelector("tbody").innerHTML =
      items.map(render).join("") || `<tr><td colspan="${n}" class="data-table__empty">No hay registros para mostrar.</td></tr>`;
  }

  const boton = (texto, accion, id, estilo = "ghost") =>
    `<a href="#" class="btn btn--small btn--${estilo}" data-accion="${accion}" data-id="${esc(id)}">${texto}</a>`;

  function badge(texto) {
    const t = String(texto || "");
    const clase =
      /^(activo|asistio|asistió|recibida|revisado|resuelto|atendido|cerrada)$/i.test(t) ? "badge--success" :
      /^(pendiente|retardo|borrador|abierta|permiso|bajo)$/i.test(t) ? "badge--warning" :
      /^(enviada|en revision|en revisión)$/i.test(t) ? "badge--info" :
      /^(inactivo|falta|cancelada|agotado)$/i.test(t) ? "badge--danger" : "badge--neutral";
    return `<span class="badge ${clase}">${esc(t)}</span>`;
  }

  /**
   * Conecta un formulario: al enviarlo hace POST a url(form) y llama a alTerminar(datos).
   * El botón se desactiva mientras se envía; los errores se muestran en un aviso.
   */
  function conectarFormulario(id, url, alTerminar, preparar) {
    const form = $(id);
    if (!form) return;
    form.addEventListener("submit", async ev => {
      ev.preventDefault();
      if (!form.reportValidity()) return;
      const enviar = form.querySelector("[type=submit]");
      if (enviar) enviar.disabled = true;
      try {
        const datos = new FormData(form);
        datos.delete("csrfmiddlewaretoken");
        if (preparar) {
          const sigue = preparar(datos, form);
          if (sigue === false) return;
        }
        const r = await api.post(typeof url === "function" ? url(form) : url, datos);
        if (!r.ok) { aviso(mensajeError(r.datos), "error"); return; }
        await alTerminar(r.datos, form);
      } finally {
        if (enviar) enviar.disabled = false;
      }
    });
  }

  window.WG = { $, esc, fecha, dinero, hoy, api, aviso, abrir, cerrar, opciones, filas, boton, badge, mensajeError, conectarFormulario };
})();
