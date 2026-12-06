/* WooWGuau · Panel del gerente · Compras e inventario
 * Órdenes de compra, proveedores, inventario y precios, corte de caja e incidentes.
 * Backend: compras/urls.py, inventario/urls.py e incidentes/urls.py (JSON).
 */
(() => {
  "use strict";
  const WG = window.WG;
  if (!WG) { console.error("No se cargó static/usuarios/panel-comun.js"); return; }
  const { $, esc, fecha, dinero, api, aviso, abrir, cerrar, opciones, filas, boton, badge, conectarFormulario } = WG;

  const R = {
    ordenes: "/compras/ordenes/",
    proveedores: "/compras/proveedores/",
    productos: "/inventario/productos/",
    catalogos: "/inventario/catalogos/",
    corteDiario: "/inventario/cortes/diario/",
    cortes: "/inventario/cortes/",
    incidentes: "/incidentes/",
  };

  const datos = { ordenes: [], proveedores: [], productos: [], cortes: [], incidentes: [], corte: null };
  const porId = (lista, campo, id) => datos[lista].find(x => String(x[campo]) === String(id));
  const nivel = p => p.stock_actual <= 0 ? "Agotado" : p.stock_actual <= p.stock_minimo ? "Bajo" : "Disponible";

  async function cargar(clave, url, campo = clave) {
    const r = await api.get(url);
    if (!r.ok) { aviso(WG.mensajeError(r.datos, `No se pudo cargar ${clave}.`), "error"); return false; }
    datos[clave] = r.datos[campo] || [];
    return true;
  }

  // ======================= ÓRDENES =======================

  function renderOrdenes() {
    const q = ($("buscar-orden")?.value || "").trim().toLowerCase();
    const est = $("filtro-estatus-orden")?.value || "";
    const lista = datos.ordenes.filter(o =>
      (!est || o.estatus_orden === est) &&
      (!q || `${o.folio_orden} ${o.proveedor.nombre_proveedor}`.toLowerCase().includes(q)));
    filas("tabla-ordenes", lista, o => {
      const acciones = [boton("Ver", "ver-orden", o.id_orden)];
      if (o.estatus_orden === "Borrador") {
        acciones.push(boton("Editar", "editar-orden", o.id_orden, "secondary"),
                      boton("Enviar", "enviar-orden", o.id_orden, "primary"),
                      boton("Cancelar", "cancelar-orden", o.id_orden, "danger"));
      } else if (o.estatus_orden === "Enviada") {
        acciones.push(boton("Recibir", "recibir-orden", o.id_orden, "success"),
                      boton("Cancelar", "cancelar-orden", o.id_orden, "danger"));
      }
      return `<tr>
        <td data-label="Folio">${esc(o.folio_orden)}</td>
        <td data-label="Proveedor">${esc(o.proveedor.nombre_proveedor)}</td>
        <td data-label="Creada por">${esc(o.creada_por)}</td>
        <td data-label="Fecha">${fecha(o.fecha_alta)}</td>
        <td data-label="Estatus">${badge(o.estatus_orden)}</td>
        <td data-label="Total" class="num">${dinero(o.total_orden)}</td>
        <td data-label="Acciones" class="data-table__actions">${acciones.join(" ")}</td>
      </tr>`;
    });
    $("resumen-ordenes").textContent = datos.ordenes.filter(o => ["Borrador", "Enviada"].includes(o.estatus_orden)).length;
  }

  // ---- Renglones del formulario de orden ----
  const contenedor = () => $("orden-renglones");

  function opcionesProductos(seleccionado) {
    return '<option value="">Seleccionar…</option>' + datos.productos.map(p =>
      `<option value="${p.id_producto}" data-costo="${esc(p.costo_unitario)}"${String(p.id_producto) === String(seleccionado) ? " selected" : ""}>${esc(p.codigo_sku)} · ${esc(p.nombre_producto)}</option>`).join("");
  }

  function agregarRenglon(valores = {}) {
    const fila = document.createElement("div");
    fila.className = "line-items__row";
    fila.innerHTML = `
      <select class="js-producto" aria-label="Producto" required>${opcionesProductos(valores.id_producto)}</select>
      <input type="number" class="js-cantidad" min="1" max="10000" step="1" aria-label="Cantidad" required value="${esc(valores.cantidad ?? "")}">
      <input type="number" class="js-costo" min="0.01" step="0.01" aria-label="Costo unitario" required value="${esc(valores.costo ?? "")}">
      <output class="js-subtotal">$0.00</output>
      <button type="button" class="line-items__remove" aria-label="Quitar producto">×</button>`;
    contenedor().append(fila);
    recalcular();
  }

  function recalcular() {
    let total = 0;
    contenedor().querySelectorAll(".line-items__row").forEach(f => {
      const sub = (Number(f.querySelector(".js-cantidad").value) || 0) * (Number(f.querySelector(".js-costo").value) || 0);
      f.querySelector(".js-subtotal").textContent = dinero(sub);
      total += sub;
    });
    $("orden-total").textContent = dinero(total);
  }

  contenedor()?.addEventListener("input", recalcular);
  contenedor()?.addEventListener("change", ev => {
    if (!ev.target.classList.contains("js-producto")) return;
    const costo = ev.target.selectedOptions[0]?.dataset.costo;
    const campo = ev.target.closest(".line-items__row").querySelector(".js-costo");
    if (costo && Number(costo) > 0 && !campo.value) campo.value = Number(costo).toFixed(2);
    recalcular();
  });
  contenedor()?.addEventListener("click", ev => {
    if (!ev.target.classList.contains("line-items__remove")) return;
    if (contenedor().children.length > 1) ev.target.closest(".line-items__row").remove();
    else aviso("La orden debe tener al menos un producto.", "error");
    recalcular();
  });
  $("btn-agregar-linea")?.addEventListener("click", () => agregarRenglon());

  function proveedoresActivos(incluir) {
    const activos = datos.proveedores.filter(p => p.estatus_proveedor === 1 || String(p.id_proveedor) === String(incluir));
    opciones($("orden-proveedor"), activos.map(p => ({ value: p.id_proveedor, label: p.nombre_proveedor })), "Seleccionar…");
  }

  function abrirOrden(orden) {
    $("form-orden").reset();
    contenedor().innerHTML = "";
    $("orden-id").value = orden ? orden.id_orden : "";
    $("titulo-orden-crear").textContent = orden ? `Editar orden ${orden.folio_orden}` : "Nueva orden de compra";
    $("orden-guardar").textContent = orden ? "Guardar cambios" : "Guardar como borrador";
    proveedoresActivos(orden?.proveedor.id_proveedor);
    if (orden) {
      $("orden-proveedor").value = orden.proveedor.id_proveedor;
      $("orden-observaciones").value = orden.observaciones || "";
      orden.renglones.forEach(r => agregarRenglon({ id_producto: r.id_producto, cantidad: r.cantidad_solicitada, costo: r.costo_unitario }));
    } else {
      agregarRenglon();
    }
    recalcular();
    abrir("modal-orden-crear");
  }

  $("btn-nueva-orden")?.addEventListener("click", ev => { ev.preventDefault(); abrirOrden(null); });

  conectarFormulario("form-orden",
    () => $("orden-id").value ? `${R.ordenes}${$("orden-id").value}/editar/` : `${R.ordenes}crear/`,
    async r => {
      cerrar();
      aviso($("orden-id").value ? `Orden ${r.orden.folio_orden} actualizada.` : `Orden ${r.orden.folio_orden} creada como borrador.`);
      await recargarOrdenes();
    },
    datosForm => {
      const renglones = [...contenedor().querySelectorAll(".line-items__row")].map(f => ({
        id_producto: Number(f.querySelector(".js-producto").value),
        cantidad: Number(f.querySelector(".js-cantidad").value),
        costo_unitario: f.querySelector(".js-costo").value,
      }));
      const ids = renglones.map(r => r.id_producto);
      if (new Set(ids).size !== ids.length) { aviso("Hay productos repetidos en la orden; únelos en un solo renglón.", "error"); return false; }
      datosForm.set("renglones", JSON.stringify(renglones));
    });

  async function detalleOrden(id) {
    const r = await api.get(`${R.ordenes}${id}/`);
    if (!r.ok) { aviso(WG.mensajeError(r.datos), "error"); return null; }
    return r.datos.orden;
  }

  const ACCION_ORDEN = {
    "enviar-orden": { estatus: "Enviada", boton: "Sí, enviar", clase: "btn--primary",
      texto: f => `La orden <strong>${esc(f)}</strong> pasará a <strong>Enviada</strong> y ya no podrá editarse.` },
    "recibir-orden": { estatus: "", boton: "Sí, recibir", clase: "btn--success-solid",
      texto: f => `Al marcar <strong>${esc(f)}</strong> como <strong>Recibida</strong> se sumará el stock, se actualizará el costo de cada producto y se registrará el movimiento. No se puede deshacer.` },
    "cancelar-orden": { estatus: "Cancelada", boton: "Sí, cancelar", clase: "btn--danger-solid",
      texto: f => `¿Seguro que deseas cancelar <strong>${esc(f)}</strong>? No se puede deshacer.` },
  };

  conectarFormulario("form-orden-estatus", () => {
    const id = $("orden-estatus-id").value;
    return $("orden-estatus-accion").value === "recibir-orden" ? `${R.ordenes}${id}/recibir/` : `${R.ordenes}${id}/estatus/`;
  }, async r => {
    cerrar();
    aviso(`Orden ${r.orden.folio_orden}: ${r.orden.estatus_orden.toLowerCase()}.`);
    await recargarOrdenes();
    if (r.orden.estatus_orden === "Recibida") await recargarProductos();
  });

  // ======================= PROVEEDORES =======================

  function renderProveedores() {
    const q = ($("buscar-proveedor")?.value || "").trim().toLowerCase();
    const est = $("filtro-estado-proveedor")?.value ?? "";
    const lista = datos.proveedores.filter(p =>
      (est === "" || String(p.estatus_proveedor) === est) &&
      (!q || [p.nombre_proveedor, p.rfc, p.nombre_contacto, p.correo].join(" ").toLowerCase().includes(q)));
    filas("tabla-proveedores", lista, p => `<tr>
      <td data-label="Proveedor">${esc(p.nombre_proveedor)}</td>
      <td data-label="RFC">${esc(p.rfc)}</td>
      <td data-label="Contacto">${esc(p.nombre_contacto || "—")}</td>
      <td data-label="Teléfono">${esc(p.telefono || "—")}</td>
      <td data-label="Correo">${esc(p.correo || "—")}</td>
      <td data-label="Estado">${badge(p.estatus_proveedor === 1 ? "Activo" : "Inactivo")}</td>
      <td data-label="Acciones" class="data-table__actions">${boton("Editar", "editar-prov", p.id_proveedor, "secondary")}
        ${p.estatus_proveedor === 1 ? boton("Desactivar", "estado-prov", p.id_proveedor, "danger") : boton("Activar", "estado-prov", p.id_proveedor, "success")}</td>
    </tr>`);
  }

  function abrirProveedor(p) {
    $("form-prov").reset();
    $("prov-id").value = p ? p.id_proveedor : "";
    $("titulo-prov").textContent = p ? "Editar proveedor" : "Nuevo proveedor";
    if (p) {
      Object.entries({ "prov-nombre": p.nombre_proveedor, "prov-rfc": p.rfc, "prov-contacto": p.nombre_contacto,
        "prov-telefono": p.telefono, "prov-correo": p.correo, "prov-estado": String(p.estatus_proveedor), "prov-direccion": p.direccion })
        .forEach(([id, v]) => { $(id).value = v ?? ""; });
    }
    abrir("modal-prov");
  }

  document.querySelector('a[href="#modal-prov-crear"]')?.addEventListener("click", ev => { ev.preventDefault(); abrirProveedor(null); });

  conectarFormulario("form-prov",
    () => $("prov-id").value ? `${R.proveedores}${$("prov-id").value}/editar/` : `${R.proveedores}crear/`,
    async r => {
      cerrar();
      aviso($("prov-id").value ? "Proveedor actualizado." : `Proveedor ${r.proveedor.nombre_proveedor} agregado.`);
      await recargarProveedores();
    });

  async function cambiarEstadoProveedor(p) {
    const nuevo = p.estatus_proveedor === 1 ? 0 : 1;
    const verbo = nuevo ? "activar" : "desactivar";
    if (!confirm(`¿Seguro que deseas ${verbo} a ${p.nombre_proveedor}?${nuevo ? "" : " No se podrán crear órdenes nuevas con él."}`)) return;
    // La edición valida todos los campos obligatorios: se reenvían los actuales
    const r = await api.post(`${R.proveedores}${p.id_proveedor}/editar/`, {
      nombre_proveedor: p.nombre_proveedor, rfc: p.rfc, nombre_contacto: p.nombre_contacto, telefono: p.telefono,
      correo: p.correo, direccion: p.direccion, estatus_proveedor: nuevo,
    });
    if (!r.ok) { aviso(WG.mensajeError(r.datos), "error"); return; }
    aviso(`Proveedor ${nuevo ? "activado" : "desactivado"}.`);
    await recargarProveedores();
  }

  // ======================= INVENTARIO =======================

  function renderInventario() {
    const q = ($("buscar-producto")?.value || "").trim().toLowerCase();
    const niv = $("filtro-stock")?.value || "";
    const lista = datos.productos.filter(p =>
      (!niv || nivel(p) === niv) && (!q || `${p.codigo_sku} ${p.nombre_producto}`.toLowerCase().includes(q)));
    filas("tabla-inventario", lista, p => `<tr>
      <td data-label="SKU">${esc(p.codigo_sku)}</td>
      <td data-label="Producto">${esc(p.nombre_producto)}</td>
      <td data-label="Costo" class="num">${dinero(p.costo_unitario)}</td>
      <td data-label="Precio" class="num">${dinero(p.precio_publico)}</td>
      <td data-label="Stock" class="num">${p.stock_actual}</td>
      <td data-label="Mínimo" class="num">${p.stock_minimo}</td>
      <td data-label="Nivel">${badge(nivel(p))}</td>
      <td data-label="Acciones" class="data-table__actions">${boton("Precios", "precios-prod", p.id_producto, "secondary")} ${boton("Ajustar stock", "ajuste-prod", p.id_producto)}</td>
    </tr>`);
    $("resumen-stock-bajo").textContent = datos.productos.filter(p => nivel(p) !== "Disponible").length;
  }

  conectarFormulario("form-prod-precios", () => `${R.productos}${$("precios-id").value}/precios/`, async r => {
    cerrar(); aviso(`Precios de ${r.producto.nombre_producto} actualizados.`); await recargarProductos();
  });
  conectarFormulario("form-prod-ajuste", () => `${R.productos}${$("ajuste-id").value}/ajuste/`, async r => {
    cerrar(); aviso(`Stock de ${r.producto.nombre_producto} ajustado a ${r.producto.stock_actual}.`);
    await recargarProductos();
    await verCorte($("corte-fecha").value);   // el ajuste a la baja cuenta como merma del día
  });

  // ---- Alta de productos (desde Inventario o desde la orden de compra) ----
  let origenProducto = "inventario";   // "orden": al terminar se vuelve a la orden

  async function cargarCatalogos() {
    const r = await api.get(R.catalogos);
    if (!r.ok) { aviso(WG.mensajeError(r.datos, "No se pudieron cargar los catálogos."), "error"); return; }
    const a = lista => lista.map(x => ({ value: x.id, label: x.nombre }));
    opciones($("prod-especie"), a(r.datos.especies), "Seleccionar…");
    opciones($("prod-categoria"), a(r.datos.categorias), "Seleccionar…");
    opciones($("prod-marca"), [...a(r.datos.marcas), { value: "__nueva", label: "+ Marca nueva…" }], "Seleccionar…");
  }

  function abrirProducto(origen) {
    origenProducto = origen;
    $("form-prod-crear").reset();
    $("grupo-nueva-marca").hidden = true;
    $("prod-nueva-marca").required = false;
    $("prod-caducidad").min = WG.hoy();
    $("titulo-prod-crear").textContent = origen === "orden" ? "Producto nuevo del proveedor" : "Nuevo producto";
    abrir("modal-prod-crear");
  }

  $("prod-marca")?.addEventListener("change", e => {
    const nueva = e.target.value === "__nueva";
    $("grupo-nueva-marca").hidden = !nueva;
    $("prod-nueva-marca").required = nueva;
    if (nueva) $("prod-nueva-marca").focus();
  });

  // Cancelar/cerrar: si se abrió desde la orden, se regresa a la orden sin perder lo capturado
  document.querySelectorAll("[data-cerrar-producto]").forEach(a => a.addEventListener("click", ev => {
    ev.preventDefault();
    abrir(origenProducto === "orden" ? "modal-orden-crear" : "mgr-panel");
  }));

  $("btn-producto-nuevo-orden")?.addEventListener("click", () => abrirProducto("orden"));

  /** Vuelve a llenar los selects de productos de la orden sin perder lo elegido. */
  function refrescarSelectsOrden() {
    contenedor().querySelectorAll(".js-producto").forEach(sel => {
      const actual = sel.value;
      sel.innerHTML = opcionesProductos(actual);
    });
  }

  conectarFormulario("form-prod-crear", `${R.productos}crear/`, async r => {
    aviso(`Producto ${r.producto.codigo_sku} · ${r.producto.nombre_producto} dado de alta.`);
    await recargarProductos();
    await cargarCatalogos();          // por si se creó una marca nueva
    if (origenProducto === "orden") {
      refrescarSelectsOrden();
      // Usa el primer renglón vacío o agrega uno nuevo con el producto creado
      const vacio = [...contenedor().querySelectorAll(".line-items__row")].find(f => !f.querySelector(".js-producto").value);
      if (vacio) {
        vacio.querySelector(".js-producto").value = r.producto.id_producto;
        vacio.querySelector(".js-costo").value = Number(r.producto.costo_unitario).toFixed(2);
      } else {
        agregarRenglon({ id_producto: r.producto.id_producto, costo: Number(r.producto.costo_unitario).toFixed(2) });
      }
      recalcular();
      abrir("modal-orden-crear");
    } else {
      cerrar();
    }
  }, datosForm => {
    if (datosForm.get("id_marca") === "__nueva") datosForm.delete("id_marca");
    else datosForm.delete("nueva_marca");
  });

  // ======================= CORTE DE CAJA =======================

  async function verCorte(fechaCorte) {
    const r = await api.get(`${R.corteDiario}?fecha=${encodeURIComponent(fechaCorte)}`);
    if (!r.ok) { aviso(WG.mensajeError(r.datos), "error"); return; }
    datos.corte = r.datos;
    const c = r.datos.corte;
    $("corte-total").textContent = dinero(c.total_ventas);
    $("corte-piezas").textContent = `${c.total_piezas_vendidas} piezas`;
    $("corte-mermas").textContent = c.total_piezas_merma;
    $("corte-interno").textContent = c.total_piezas_uso_interno;
    $("corte-estatus").innerHTML = badge(c.estatus_corte);
    $("corte-fecha-texto").textContent = `Fecha: ${fecha(c.fecha_corte)}`;
    filas("tabla-corte", r.datos.productos, p => `<tr>
      <td data-label="SKU">${esc(p.codigo_sku)}</td>
      <td data-label="Producto">${esc(p.nombre_producto)}</td>
      <td data-label="Vendidas" class="num">${p.piezas_vendidas}</td>
      <td data-label="Mermas" class="num">${p.piezas_merma}</td>
      <td data-label="Uso interno" class="num">${p.piezas_uso_interno}</td>
      <td data-label="Importe" class="num">${dinero(p.total_ventas)}</td>
    </tr>`);
    const btn = $("btn-revisar-corte");
    btn.dataset.id = c.id_corte;
    btn.hidden = c.estatus_corte !== "Pendiente";
    if (fechaCorte === WG.hoy()) $("resumen-ventas").textContent = dinero(c.total_ventas);
    await recargarCortes();
  }

  function renderCortes() {
    filas("tabla-cortes-previos", datos.cortes, c => `<tr>
      <td data-label="Fecha">${fecha(c.fecha_corte)}</td>
      <td data-label="Total" class="num">${dinero(c.total_ventas)}</td>
      <td data-label="Estatus">${badge(c.estatus_corte)}</td>
      <td data-label="Revisado por">${esc(c.revisado_por || "—")}</td>
      <td data-label="Acciones" class="data-table__actions">${boton("Ver", "ver-corte", c.fecha_corte)}
        ${c.estatus_corte === "Pendiente" ? boton("Revisar", "revisar-corte", c.id_corte, "success") : ""}</td>
    </tr>`);
  }

  $("form-corte")?.addEventListener("submit", ev => { ev.preventDefault(); verCorte($("corte-fecha").value); });

  conectarFormulario("form-corte-revisar", () => `${R.cortes}${$("revisar-corte-id").value}/revisar/`, async () => {
    cerrar(); aviso("Corte marcado como revisado.");
    await verCorte($("corte-fecha").value);
  });

  // ======================= INCIDENTES =======================

  const TIPO = { "Situacion en Tienda": "Situación en tienda" };

  function renderIncidentes() {
    const q = ($("buscar-incidente")?.value || "").trim().toLowerCase();
    const tipo = $("filtro-tipo-incidente")?.value || "";
    const est = $("filtro-estatus-incidente")?.value || "";
    const lista = datos.incidentes.filter(i =>
      (!tipo || i.tipo === tipo) && (!est || i.estatus === est) &&
      (!q || [i.empleado, i.producto, i.descripcion].join(" ").toLowerCase().includes(q)));
    filas("tabla-incidentes", lista, i => `<tr>
      <td data-label="ID">${String(i.id).padStart(3, "0")}</td>
      <td data-label="Fecha">${fecha(i.fecha)}</td>
      <td data-label="Empleado">${esc(i.empleado)}</td>
      <td data-label="Tipo">${esc(TIPO[i.tipo] || i.tipo)}</td>
      <td data-label="Producto">${esc(i.producto || "—")}</td>
      <td data-label="Estatus">${badge(i.estatus)}</td>
      <td data-label="Acciones" class="data-table__actions">${boton("Ver", "ver-incidente", i.id)}
        ${i.estatus !== "Resuelto" ? boton(i.estatus === "Pendiente" ? "Atender" : "Resolver", "revisar-incidente", i.id, "success") : ""}</td>
    </tr>`);
  }

  conectarFormulario("form-inc-revisar", () => `${R.incidentes}${$("revisar-inc-id").value}/revisar/`, async r => {
    cerrar(); aviso(`Incidente marcado como ${r.incidente.estatus.toLowerCase()}.`); await recargarIncidentes();
  });

  // ======================= ACCIONES DE TABLAS =======================

  document.addEventListener("click", async ev => {
    const a = ev.target.closest("[data-accion]");
    if (!a) return;
    ev.preventDefault();
    const id = a.dataset.id;
    const accion = a.dataset.accion;

    if (accion === "ver-orden" || accion === "editar-orden") {
      const o = await detalleOrden(id);
      if (!o) return;
      if (accion === "editar-orden") { abrirOrden(o); return; }
      Object.entries({ "ver-orden-folio": o.folio_orden, "ver-orden-proveedor": o.proveedor.nombre_proveedor,
        "ver-orden-creador": o.creada_por, "ver-orden-fecha": fecha(o.fecha_alta),
        "ver-orden-recepcion": o.fecha_recepcion ? fecha(o.fecha_recepcion.slice(0, 16).replace("T", " ")) : "—",
        "ver-orden-estatus": o.estatus_orden, "ver-orden-observaciones": o.observaciones || "—",
        "ver-orden-total": dinero(o.total_orden) }).forEach(([k, v]) => { $(k).textContent = v; });
      $("ver-orden-detalle").querySelector("tbody").innerHTML = o.renglones.map(r =>
        `<tr><td>${esc(r.codigo_sku)} · ${esc(r.nombre_producto)}</td><td class="num">${r.cantidad_solicitada}</td><td class="num">${dinero(r.costo_unitario)}</td><td class="num">${dinero(r.subtotal)}</td></tr>`).join("");
      abrir("modal-orden-ver");
    } else if (ACCION_ORDEN[accion]) {
      const o = porId("ordenes", "id_orden", id);
      const cfg = ACCION_ORDEN[accion];
      $("orden-estatus-id").value = id;
      $("orden-estatus-accion").value = accion;
      $("orden-estatus-valor").value = cfg.estatus;
      $("orden-estatus-texto").innerHTML = cfg.texto(o.folio_orden);
      $("orden-estatus-boton").textContent = cfg.boton;
      $("orden-estatus-boton").className = `btn ${cfg.clase}`;
      abrir("modal-orden-estatus");
    } else if (accion === "editar-prov") {
      abrirProveedor(porId("proveedores", "id_proveedor", id));
    } else if (accion === "estado-prov") {
      await cambiarEstadoProveedor(porId("proveedores", "id_proveedor", id));
    } else if (accion === "nuevo-producto") {
      abrirProducto("inventario");
    } else if (accion === "precios-prod") {
      const p = porId("productos", "id_producto", id);
      $("form-prod-precios").reset();
      Object.entries({ "precios-id": p.id_producto, "precios-costo": p.costo_unitario, "precios-precio": p.precio_publico,
        "precios-minimo": p.stock_minimo }).forEach(([k, v]) => { $(k).value = v; });
      $("precios-nombre").textContent = `${p.codigo_sku} · ${p.nombre_producto}`;
      abrir("modal-prod-precios");
    } else if (accion === "ajuste-prod") {
      const p = porId("productos", "id_producto", id);
      $("form-prod-ajuste").reset();
      $("ajuste-id").value = p.id_producto;
      $("ajuste-nuevo").value = p.stock_actual;
      $("ajuste-nombre").textContent = `${p.codigo_sku} · ${p.nombre_producto}`;
      $("ajuste-actual").textContent = p.stock_actual;
      abrir("modal-prod-ajuste");
    } else if (accion === "ver-corte") {
      $("corte-fecha").value = id;
      await verCorte(id);
      $("seccion-corte").scrollIntoView({ behavior: "smooth" });
    } else if (accion === "revisar-corte") {
      if (!id) return;
      const c = porId("cortes", "id_corte", id) || datos.corte?.corte;
      $("form-corte-revisar").reset();
      $("revisar-corte-id").value = id;
      $("revisar-corte-fecha").textContent = fecha(c.fecha_corte);
      $("revisar-corte-total").textContent = dinero(c.total_ventas);
      abrir("modal-corte-revisar");
    } else if (accion === "ver-incidente") {
      const i = porId("incidentes", "id", id);
      Object.entries({ "ver-inc-id": String(i.id).padStart(3, "0"), "ver-inc-fecha": fecha(i.fecha), "ver-inc-empleado": i.empleado,
        "ver-inc-tipo": TIPO[i.tipo] || i.tipo, "ver-inc-producto": i.producto || "—", "ver-inc-descripcion": i.descripcion,
        "ver-inc-estatus": i.estatus, "ver-inc-revisor": i.revisado_por || "—", "ver-inc-comentario": i.comentario || "—" })
        .forEach(([k, v]) => { $(k).textContent = v; });
      abrir("modal-inc-ver");
    } else if (accion === "revisar-incidente") {
      const i = porId("incidentes", "id", id);
      $("form-inc-revisar").reset();
      $("revisar-inc-id").value = i.id;
      $("revisar-inc-estatus").value = i.estatus === "Pendiente" ? "Revisado" : "Resuelto";
      $("revisar-inc-texto").textContent = `#${String(i.id).padStart(3, "0")} · ${i.empleado} · ${TIPO[i.tipo] || i.tipo}`;
      abrir("modal-inc-revisar");
    }
  });

  // ======================= RECARGAS Y FILTROS =======================

  async function recargarOrdenes() { await cargar("ordenes", R.ordenes); renderOrdenes(); pie(); }
  async function recargarProveedores() { await cargar("proveedores", `${R.proveedores}?inactivos=1`); renderProveedores(); pie(); }
  async function recargarProductos() { await cargar("productos", R.productos); renderInventario(); pie(); }
  async function recargarCortes() { await cargar("cortes", R.cortes); renderCortes(); }
  async function recargarIncidentes() { await cargar("incidentes", R.incidentes); renderIncidentes(); pie(); }

  function pie() {
    if ($("pie-compras")) $("pie-compras").textContent =
      `${datos.ordenes.length} órdenes · ${datos.proveedores.length} proveedores · ${datos.productos.length} productos · ${datos.incidentes.length} incidentes`;
  }

  $("buscar-orden")?.addEventListener("input", renderOrdenes);
  $("filtro-estatus-orden")?.addEventListener("change", renderOrdenes);
  $("buscar-proveedor")?.addEventListener("input", renderProveedores);
  $("filtro-estado-proveedor")?.addEventListener("change", renderProveedores);
  $("buscar-producto")?.addEventListener("input", renderInventario);
  $("filtro-stock")?.addEventListener("change", renderInventario);
  $("buscar-incidente")?.addEventListener("input", renderIncidentes);
  ["filtro-tipo-incidente", "filtro-estatus-incidente"].forEach(id => $(id)?.addEventListener("change", renderIncidentes));

  // Carga inicial
  (async () => {
    const hoy = WG.hoy();
    $("corte-fecha").value = hoy;
    $("corte-fecha").max = hoy;
    await Promise.all([recargarOrdenes(), recargarProveedores(), recargarProductos(), recargarIncidentes(), cargarCatalogos()]);
    await verCorte(hoy);
  })();
})();
