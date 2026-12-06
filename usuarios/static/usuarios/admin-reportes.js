/* WooWGuau · Bandeja "Reportes recibidos" del administrador
 * Backend: usuarios/views_reportes.py (tabla reportes_gerente).
 */
(() => {
  "use strict";
  const WG = window.WG;
  if (!WG) { console.error("No se cargó static/usuarios/panel-comun.js"); return; }
  const { $, esc, fecha, api, aviso } = WG;

  const CLASE_CATEGORIA = { Personal: "badge--role", Inventario: "badge--info", Compras: "badge--info", Ventas: "badge--info", Sistema: "badge--warning", Otro: "badge--neutral" };
  const badgeCategoria = c => `<span class="badge ${CLASE_CATEGORIA[c] || "badge--neutral"}">${esc(c)}</span>`;
  const badgeEstatus = e => `<span class="badge ${e === "Atendido" ? "badge--success" : "badge--warning"}">${esc(e)}</span>`;

  let reportes = [];

  async function cargar() {
    const r = await api.get("/reportes/admin/");
    if (!r.ok) { aviso(WG.mensajeError(r.datos, "No se pudieron cargar los reportes."), "error"); }
    reportes = r.ok ? (r.datos.reportes || []) : [];
    render();
  }

  function filtrados() {
    const q = ($("buscar")?.value || "").trim().toLowerCase();
    const cat = $("filtro-categoria")?.value || "";
    const est = $("filtro-estatus")?.value || "";
    return reportes.filter(r =>
      (!cat || r.categoria === cat) && (!est || r.estatus === est) &&
      (!q || [r.gerente, r.asunto, r.descripcion].join(" ").toLowerCase().includes(q)));
  }

  function render() {
    const lista = filtrados();
    $("tabla-reportes").querySelector("tbody").innerHTML = lista.map(r => `
      <tr>
        <td data-label="ID">${String(r.id).padStart(3, "0")}</td>
        <td data-label="Fecha">${esc(fecha(r.fecha))}</td>
        <td data-label="Gerente">${esc(r.gerente)}</td>
        <td data-label="Categoría">${badgeCategoria(r.categoria)}</td>
        <td data-label="Asunto">${esc(r.asunto)}</td>
        <td data-label="Estatus">${badgeEstatus(r.estatus)}</td>
        <td data-label="Acciones" class="data-table__actions">
          <a href="#modal-ver" class="btn btn--small btn--ghost" data-ver="${r.id}">Ver</a>
          ${r.estatus === "Pendiente" ? `<a href="#modal-atender" class="btn btn--small btn--success" data-atender="${r.id}">Marcar atendido</a>` : ""}
        </td>
      </tr>`).join("") || `<tr><td colspan="7">No hay reportes para mostrar.</td></tr>`;

    const pendientes = reportes.filter(r => r.estatus === "Pendiente").length;
    $("resumen-pendientes").textContent = pendientes;
    $("resumen-atendidos").textContent = reportes.length - pendientes;
    $("resumen-total").textContent = reportes.length;
    $("pie-reportes").textContent = `Mostrando ${lista.length} de ${reportes.length} reportes`;
  }

  document.addEventListener("click", ev => {
    const ver = ev.target.closest("[data-ver]");
    if (ver) {
      const r = reportes.find(x => String(x.id) === ver.dataset.ver);
      if (!r) return;
      Object.entries({
        "ver-id": String(r.id).padStart(3, "0"), "ver-fecha": fecha(r.fecha), "ver-gerente": r.gerente,
        "ver-categoria": r.categoria, "ver-asunto": r.asunto, "ver-descripcion": r.descripcion, "ver-estatus": r.estatus,
        "ver-atendido-por": r.admin, "ver-respuesta": r.respuesta, "ver-fecha-atencion": fecha(r.fecha_atencion),
      }).forEach(([id, v]) => { if ($(id)) $(id).textContent = v || "—"; });
      return;
    }
    const atender = ev.target.closest("[data-atender]");
    if (atender) {
      const r = reportes.find(x => String(x.id) === atender.dataset.atender);
      $("form-atender").reset();
      $("atender-id").value = r ? r.id : "";
      $("atender-asunto").textContent = r ? `«${r.asunto}»` : "seleccionado";
    }
  });

  // Se envía por fetch con el token CSRF (enviar el formulario directo daba error 403)
  $("form-atender").addEventListener("submit", async ev => {
    ev.preventDefault();
    const id = $("atender-id").value;
    if (!id) { aviso("Selecciona un reporte de la tabla.", "error"); return; }
    const boton = $("form-atender").querySelector("[type=submit]");
    boton.disabled = true;
    try {
      const r = await api.post(`/reportes/${id}/atender/`, { respuesta_admin: $("atender-respuesta").value.trim() });
      if (!r.ok) { aviso(WG.mensajeError(r.datos, "No se pudo marcar como atendido."), "error"); return; }
      location.hash = "admin-panel";
      aviso("Reporte marcado como atendido.");
      await cargar();
    } finally {
      boton.disabled = false;
    }
  });

  ["buscar", "filtro-categoria", "filtro-estatus"].forEach(id => {
    $(id)?.addEventListener(id === "buscar" ? "input" : "change", render);
  });

  cargar();
})();
