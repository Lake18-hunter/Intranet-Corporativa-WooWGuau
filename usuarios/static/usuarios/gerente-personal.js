/* WooWGuau · Panel del gerente · Personal
 * Expedientes, horarios, asistencias e incidencias laborales.
 * Backend: personal/urls.py (todas las rutas responden JSON).
 */
(() => {
  "use strict";
  const WG = window.WG;
  if (!WG) { console.error("No se cargó static/usuarios/panel-comun.js"); return; }
  const { $, esc, fecha, api, aviso, abrir, cerrar, opciones, filas, boton, badge, conectarFormulario } = WG;

  const R = {
    empleados: "/personal/empleados/",
    horarios: "/personal/horarios/",
    asistencias: "/personal/asistencias/",
    incidencias: "/personal/incidencias/",
  };
  const DIA = { Miercoles: "Miércoles", Sabado: "Sábado" };
  // Turnos de la tienda (deben coincidir con TURNOS en personal/views.py)
  const TURNOS = { Matutino: ["08:00", "15:00"], Vespertino: ["15:00", "22:00"] };
  const CLASE_TURNO = { Matutino: "badge--info", Vespertino: "badge--role", Completo: "badge--warning" };
  const badgeTurno = t => `<span class="badge ${CLASE_TURNO[t] || "badge--neutral"}">${esc(t || "—")}</span>`;
  const ESTATUS_ASI = { Asistio: "Asistió" };
  const TIPO_INC = { Desaprobacion: "Desaprobación" };
  const ESTATUS_INC = { "En Revision": "En revisión" };

  const datos = { empleados: [], horarios: [], asistencias: [], incidencias: [] };
  const buscar = (lista, id) => datos[lista].find(x => String(x.id) === String(id));

  async function cargar(clave) {
    const r = await api.get(R[clave]);
    if (!r.ok) { aviso(WG.mensajeError(r.datos, `No se pudieron cargar ${clave}.`), "error"); return; }
    datos[clave] = r.datos[clave] || [];
  }

  // ---------------- Render ----------------

  function renderEmpleados() {
    const q = ($("buscar-empleado")?.value || "").trim().toLowerCase();
    const acceso = $("filtro-acceso")?.value || "";
    const lista = datos.empleados.filter(e =>
      (!q || [e.numero_empleado, e.nombre, e.correo, e.puesto].join(" ").toLowerCase().includes(q)) &&
      (!acceso || (acceso === "sin" ? e.acceso === "Sin cuenta" : e.acceso !== "Sin cuenta")));
    filas("tabla-empleados", lista, e => `<tr>
      <td data-label="Número">${esc(e.numero_empleado)}</td>
      <td data-label="Nombre">${esc(e.nombre)}</td>
      <td data-label="Correo">${esc(e.correo || "—")}</td>
      <td data-label="Puesto">${esc(e.puesto)}</td>
      <td data-label="Ingreso">${fecha(e.fecha_ingreso)}</td>
      <td data-label="Acceso">${badge(e.acceso)}</td>
      <td data-label="Estado">${badge(e.estatus)}</td>
      <td data-label="Acciones" class="data-table__actions">${boton("Ver", "ver-emp", e.id)}
        ${e.estatus === "Activo" ? boton("Inactivar", "estatus-emp", e.id, "danger") : boton("Activar", "estatus-emp", e.id, "success")}</td>
    </tr>`);

    // Selects de empleados (solo activos) en los formularios
    const activos = datos.empleados.filter(e => e.estatus === "Activo")
      .map(e => ({ value: e.id, label: `${e.nombre} · ${e.puesto}` }));
    document.querySelectorAll("select.js-empleados").forEach(s => opciones(s, activos, "Seleccionar…"));
    opciones($("filtro-empleado-asistencia"),
      datos.empleados.map(e => ({ value: e.id, label: e.nombre })), "Todos los empleados");
  }

  function renderHorarios() {
    const turno = $("filtro-turno")?.value || "";
    const dia = $("filtro-dia")?.value || "";
    const lista = datos.horarios.filter(h => (!turno || h.turno === turno) && (!dia || h.dia === dia));
    filas("tabla-horarios", lista, h => `<tr>
      <td data-label="Empleado">${esc(h.empleado)}</td>
      <td data-label="Día">${esc(DIA[h.dia] || h.dia)}</td>
      <td data-label="Turno">${badgeTurno(h.turno)}</td>
      <td data-label="Entrada">${esc(h.entrada)}</td>
      <td data-label="Salida">${esc(h.salida)}</td>
      <td data-label="Acciones" class="data-table__actions">${boton("Editar", "editar-hor", h.id, "secondary")} ${boton("Eliminar", "eliminar-hor", h.id, "danger")}</td>
    </tr>`);
  }

  function renderAsistencias() {
    const f = $("filtro-fecha-asistencia")?.value || "";
    const emp = $("filtro-empleado-asistencia")?.value || "";
    const est = $("filtro-estatus-asistencia")?.value || "";
    const lista = datos.asistencias.filter(a =>
      (!f || a.fecha === f) && (!emp || String(a.id_empleado) === emp) && (!est || a.estatus === est));
    filas("tabla-asistencia", lista, a => `<tr>
      <td data-label="Fecha">${fecha(a.fecha)}</td>
      <td data-label="Empleado">${esc(a.empleado)}</td>
      <td data-label="Entrada">${esc(a.entrada || "—")}</td>
      <td data-label="Salida">${esc(a.salida || "—")}</td>
      <td data-label="Estatus">${badge(ESTATUS_ASI[a.estatus] || a.estatus)}</td>
      <td data-label="Observaciones">${esc(a.observaciones || "—")}</td>
      <td data-label="Acciones" class="data-table__actions">${boton("Editar", "editar-asi", a.id, "secondary")} ${boton("Eliminar", "eliminar-asi", a.id, "danger")}</td>
    </tr>`);
  }

  function renderIncidencias() {
    filas("tabla-incidencias", datos.incidencias, i => `<tr>
      <td data-label="Fecha">${fecha(i.fecha)}</td>
      <td data-label="Empleado">${esc(i.empleado)}</td>
      <td data-label="Tipo">${esc(TIPO_INC[i.tipo] || i.tipo)}</td>
      <td data-label="Descripción">${esc(i.descripcion)}</td>
      <td data-label="Estatus">${badge(ESTATUS_INC[i.estatus] || i.estatus)}</td>
      <td data-label="Registró">${esc(i.registrada_por)}</td>
      <td data-label="Acciones" class="data-table__actions">${boton("Editar", "editar-inc", i.id, "secondary")} ${boton("Eliminar", "eliminar-inc", i.id, "danger")}</td>
    </tr>`);
  }

  function pie() {
    const n = datos.empleados.filter(e => e.estatus === "Activo").length;
    if ($("pie-personal")) $("pie-personal").textContent =
      `${datos.empleados.length} expedientes (${n} activos) · ${datos.horarios.length} horarios · ${datos.asistencias.length} asistencias · ${datos.incidencias.length} incidencias`;
  }

  const recargar = {
    async empleados() { await cargar("empleados"); renderEmpleados(); renderAsistencias(); pie(); },
    async horarios() { await cargar("horarios"); renderHorarios(); pie(); },
    async asistencias() { await cargar("asistencias"); renderAsistencias(); pie(); },
    async incidencias() { await cargar("incidencias"); renderIncidencias(); pie(); },
  };

  // ---------------- Acciones de las tablas ----------------

  const ponerValores = valores => Object.entries(valores).forEach(([id, v]) => { if ($(id)) $(id).value = v ?? ""; });
  const ponerTexto = valores => Object.entries(valores).forEach(([id, v]) => { if ($(id)) $(id).textContent = v ?? "—"; });

  document.addEventListener("click", ev => {
    const a = ev.target.closest("[data-accion]");
    if (!a) return;
    ev.preventDefault();
    const id = a.dataset.id;

    switch (a.dataset.accion) {
      case "ver-emp": {
        const e = buscar("empleados", id);
        ponerTexto({
          "ver-emp-numero": e.numero_empleado, "ver-emp-nombre": e.nombre, "ver-emp-correo": e.correo || "—",
          "ver-emp-puesto": e.puesto, "ver-emp-telefono": e.telefono || "—", "ver-emp-ingreso": fecha(e.fecha_ingreso),
          "ver-emp-acceso": e.acceso, "ver-emp-estado": e.estatus,
        });
        abrir("modal-emp-ver");
        break;
      }
      case "estatus-emp": {
        const e = buscar("empleados", id);
        const nuevo = e.estatus === "Activo" ? "Inactivo" : "Activo";
        ponerValores({ "emp-estatus-id": e.id, "emp-estatus-valor": nuevo });
        ponerTexto({ "emp-estatus-nombre": e.nombre, "emp-estatus-nuevo": nuevo.toLowerCase() });
        abrir("modal-emp-estatus");
        break;
      }
      case "editar-hor": {
        const h = buscar("horarios", id);
        ponerValores({ "editar-hor-id": h.id, "editar-hor-empleado": h.empleado, "editar-hor-dia": DIA[h.dia] || h.dia,
          "editar-hor-entrada": h.entrada, "editar-hor-salida": h.salida });
        sincronizarTurno($("editar-hor-turno"));
        abrir("modal-hor-editar");
        break;
      }
      case "eliminar-hor": {
        const h = buscar("horarios", id);
        ponerValores({ "eliminar-hor-id": h.id });
        ponerTexto({ "eliminar-hor-nombre": `${h.empleado} (${DIA[h.dia] || h.dia})` });
        abrir("modal-hor-eliminar");
        break;
      }
      case "editar-asi": {
        const x = buscar("asistencias", id);
        ponerValores({ "editar-asi-id": x.id, "editar-asi-empleado": x.empleado, "editar-asi-fecha": x.fecha,
          "editar-asi-estatus": x.estatus, "editar-asi-entrada": x.entrada, "editar-asi-salida": x.salida,
          "editar-asi-obs": x.observaciones });
        $("editar-asi-estatus").dispatchEvent(new Event("change"));
        abrir("modal-asi-editar");
        break;
      }
      case "eliminar-asi": {
        const x = buscar("asistencias", id);
        ponerValores({ "eliminar-asi-id": x.id });
        ponerTexto({ "eliminar-asi-nombre": `${x.empleado} del ${fecha(x.fecha)}` });
        abrir("modal-asi-eliminar");
        break;
      }
      case "editar-inc": {
        const i = buscar("incidencias", id);
        ponerValores({ "editar-inc-id": i.id, "editar-inc-empleado": i.empleado, "editar-inc-fecha": i.fecha,
          "editar-inc-tipo": i.tipo, "editar-inc-estatus": i.estatus, "editar-inc-descripcion": i.descripcion });
        abrir("modal-inc-editar");
        break;
      }
      case "eliminar-inc": {
        const i = buscar("incidencias", id);
        ponerValores({ "eliminar-inc-id": i.id });
        ponerTexto({ "eliminar-inc-nombre": i.empleado });
        abrir("modal-inc-eliminar");
        break;
      }
    }
  });

  // ---------------- Formularios ----------------

  const listo = (msg, ...claves) => async () => {
    cerrar();
    aviso(msg);
    await Promise.all(claves.map(c => recargar[c]()));
  };

  conectarFormulario("form-emp-crear", `${R.empleados}crear/`, async (r, form) => {
    form.reset(); cerrar();
    aviso(`Expediente ${r.empleado.numero_empleado} creado para ${r.empleado.nombre}.`);
    await recargar.empleados();
  });
  conectarFormulario("form-emp-estatus", () => `${R.empleados}${$("emp-estatus-id").value}/estatus/`,
    listo("Estado del empleado actualizado.", "empleados", "horarios"));

  conectarFormulario("form-hor-crear", `${R.horarios}crear/`, async (r, form) => {
    form.reset(); aplicarTurno($("hor-turno")); cerrar();
    aviso(`Horario guardado (${r.horarios.length} ${r.horarios.length === 1 ? "día" : "días"}).`);
    await recargar.horarios();
  }, datos => {
    if (!datos.getAll("dias_semana").length) { aviso("Selecciona al menos un día.", "error"); return false; }
  });
  conectarFormulario("form-hor-editar", () => `${R.horarios}${$("editar-hor-id").value}/editar/`,
    listo("Horario actualizado.", "horarios"));
  conectarFormulario("form-hor-eliminar", () => `${R.horarios}${$("eliminar-hor-id").value}/eliminar/`,
    listo("Horario eliminado.", "horarios"));

  conectarFormulario("form-asi-crear", `${R.asistencias}crear/`, async (_, form) => {
    form.reset(); $("asi-fecha").value = WG.hoy(); $("asi-estatus").dispatchEvent(new Event("change")); cerrar();
    aviso("Asistencia registrada.");
    await recargar.asistencias();
  });
  conectarFormulario("form-asi-editar", () => `${R.asistencias}${$("editar-asi-id").value}/editar/`,
    listo("Asistencia actualizada.", "asistencias"));
  conectarFormulario("form-asi-eliminar", () => `${R.asistencias}${$("eliminar-asi-id").value}/eliminar/`,
    listo("Registro de asistencia eliminado.", "asistencias"));

  conectarFormulario("form-inc-crear", `${R.incidencias}crear/`, async (_, form) => {
    form.reset(); $("inc-fecha").value = WG.hoy(); cerrar();
    aviso("Incidencia registrada.");
    await recargar.incidencias();
  });
  conectarFormulario("form-inc-editar", () => `${R.incidencias}${$("editar-inc-id").value}/editar/`,
    listo("Incidencia actualizada.", "incidencias"));
  conectarFormulario("form-inc-eliminar", () => `${R.incidencias}${$("eliminar-inc-id").value}/eliminar/`,
    listo("Incidencia eliminada.", "incidencias"));

  // Turnos: el selector llena las horas; si las horas no coinciden, queda "Personalizado"
  function aplicarTurno(sel) {
    const horas = TURNOS[sel.value];
    if (!horas) return;
    $(sel.dataset.entrada).value = horas[0];
    $(sel.dataset.salida).value = horas[1];
  }
  function sincronizarTurno(sel) {
    const e = $(sel.dataset.entrada).value, s = $(sel.dataset.salida).value;
    const t = Object.keys(TURNOS).find(k => TURNOS[k][0] === e && TURNOS[k][1] === s);
    sel.value = t || "Personalizado";
  }
  document.querySelectorAll("select.js-turno").forEach(sel => {
    sel.addEventListener("change", () => aplicarTurno(sel));
    [sel.dataset.entrada, sel.dataset.salida].forEach(id => $(id).addEventListener("input", () => sincronizarTurno(sel)));
  });
  aplicarTurno($("hor-turno"));

  // Falta / Permiso: sin horas
  ["asi", "editar-asi"].forEach(p => {
    $(`${p}-estatus`)?.addEventListener("change", e => {
      const sinHoras = ["Falta", "Permiso"].includes(e.target.value);
      [`${p}-entrada`, `${p}-salida`].forEach(id => { $(id).disabled = sinHoras; if (sinHoras) $(id).value = ""; });
    });
  });

  // Filtros
  $("filtro-turno")?.addEventListener("change", renderHorarios);
  $("filtro-dia")?.addEventListener("change", renderHorarios);
  $("buscar-empleado")?.addEventListener("input", renderEmpleados);
  $("filtro-acceso")?.addEventListener("change", renderEmpleados);
  ["filtro-fecha-asistencia", "filtro-empleado-asistencia", "filtro-estatus-asistencia"]
    .forEach(id => $(id)?.addEventListener(id.includes("fecha") ? "input" : "change", renderAsistencias));

  // Valores por defecto
  const hoy = WG.hoy();
  document.querySelectorAll("input.js-max-hoy, #emp-ingreso").forEach(i => { i.max = hoy; });
  ["asi-fecha", "inc-fecha", "emp-ingreso"].forEach(id => { if ($(id)) $(id).value = hoy; });

  // Carga inicial
  (async () => {
    await Promise.all(Object.keys(R).map(cargar));
    renderEmpleados(); renderHorarios(); renderAsistencias(); renderIncidencias(); pie();
  })();
})();
