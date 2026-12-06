/* WooWGuau · Panel del gerente · Reporte al administrador
 * Backend: usuarios/views_reportes.py (tabla reportes_gerente).
 */
(() => {
  "use strict";
  const WG = window.WG;
  if (!WG) { console.error("No se cargó static/usuarios/panel-comun.js"); return; }
  const { $, esc, fecha, api, aviso, abrir, filas, boton, badge, conectarFormulario } = WG;

  let reportes = [];

  async function cargar() {
    const r = await api.get("/reportes/gerente/");
    if (!r.ok) { aviso(WG.mensajeError(r.datos, "No se pudieron cargar tus reportes."), "error"); return; }
    reportes = r.datos.reportes || [];
    filas("tabla-mis-reportes", reportes, x => `<tr>
      <td data-label="ID">${String(x.id).padStart(3, "0")}</td>
      <td data-label="Fecha">${fecha(x.fecha)}</td>
      <td data-label="Categoría">${badge(x.categoria)}</td>
      <td data-label="Asunto">${esc(x.asunto)}</td>
      <td data-label="Estatus">${badge(x.estatus)}</td>
      <td data-label="Acciones" class="data-table__actions">${boton("Ver", "ver-reporte", x.id)}</td>
    </tr>`);
    const pendientes = reportes.filter(x => x.estatus === "Pendiente").length;
    if ($("pie-reportes")) $("pie-reportes").textContent = `${reportes.length} reportes enviados · ${pendientes} pendientes`;
  }

  document.addEventListener("click", ev => {
    const a = ev.target.closest("[data-accion=ver-reporte]");
    if (!a) return;
    ev.preventDefault();
    const x = reportes.find(r => String(r.id) === a.dataset.id);
    Object.entries({ "ver-id": String(x.id).padStart(3, "0"), "ver-fecha": fecha(x.fecha), "ver-categoria": x.categoria,
      "ver-asunto": x.asunto, "ver-descripcion": x.descripcion, "ver-estatus": x.estatus,
      "ver-respuesta": x.respuesta, "ver-fecha-atencion": fecha(x.fecha_atencion) })
      .forEach(([id, v]) => { if ($(id)) $(id).textContent = v || "—"; });
    abrir("modal-ver");
  });

  conectarFormulario("form-reporte", "/reportes/gerente/crear/", async (_, form) => {
    form.reset();
    aviso("Reporte enviado al administrador.");
    await cargar();
  });

  cargar();
})();
