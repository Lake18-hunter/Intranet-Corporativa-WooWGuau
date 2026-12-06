/* =====================================================
   WooWGuau · Panel de Empleado · Inventario y salidas
   - Consulta de stock (se actualiza al abrir la página, al registrar
     una salida o con el botón "Actualizar")
   - Registro de salidas: venta, merma y uso interno
   - El stock NO se suma ni resta a mano: sube con las órdenes
     recibidas y baja con las salidas. Los ajustes son del gerente.

   MODO DE PRUEBA: mientras no exista el backend,
   USAR_DATOS_DE_PRUEBA = true y todo funciona en memoria
   (simula ventas de otros empleados y órdenes recibidas).
   Al integrar con Django, cambia a false.
   ===================================================== */

const USAR_DATOS_DE_PRUEBA = false;

/* ---------- Rutas del backend ----------
   productos y catalogos ya existen; salidas es la PROPUESTA para backend. */
const RUTAS = {
    productos: "/inventario/productos/",
    catalogos: "/inventario/catalogos/",
    salidas: (idProducto) =>
        `/inventario/productos/${encodeURIComponent(idProducto)}/salida/`,
};

/* ---------- Datos de prueba ----------
   Mismo formato que devuelve /inventario/productos/, más stock_minimo
   y fecha_caducidad (columnas que ya existen en la BD). */
let productosPrueba = [
  { id_producto: 1, codigo_sku: "WG-PER-001", nombre_producto: "Croquetas Nupec Adulto 8kg",
    descripcion_producto: "Alimento seco para perro adulto raza mediana y grande", precio_publico: "980.00",
    stock_actual: 18, stock_minimo: 5, fecha_caducidad: "2027-06-15",
    especie: "Perro", categoria: "Alimento Seco", marca: "Nupec" },
  { id_producto: 2, codigo_sku: "WG-GAT-002", nombre_producto: "Sobre Whiskas Salmón 85g",
    descripcion_producto: "Alimento húmedo sabor salmón para gato adulto", precio_publico: "18.00",
    stock_actual: 45, stock_minimo: 15, fecha_caducidad: "2026-12-10",
    especie: "Gato", categoria: "Alimento Humedo", marca: "Whiskas" },
  { id_producto: 3, codigo_sku: "WG-PER-003", nombre_producto: "Juguete Kong Classic Mediano",
    descripcion_producto: "Juguete dispensador de premios de caucho resistente", precio_publico: "340.00",
    stock_actual: 4, stock_minimo: 6, fecha_caducidad: null,
    especie: "Perro", categoria: "Accesorios", marca: "Kong" },
  { id_producto: 4, codigo_sku: "WG-GAT-004", nombre_producto: "Royal Canin Indoor Cat 3kg",
    descripcion_producto: "Alimento seco para gato de interior", precio_publico: "790.00",
    stock_actual: 9, stock_minimo: 4, fecha_caducidad: "2027-03-20",
    especie: "Gato", categoria: "Alimento Seco", marca: "Royal Canin" },
  { id_producto: 5, codigo_sku: "ALM-PER-001", nombre_producto: "Nupec Adulto Raza Mediana 15kg",
    descripcion_producto: "Alimento seco balanceado", precio_publico: "1250.00",
    stock_actual: 20, stock_minimo: 5, fecha_caducidad: "2027-06-15",
    especie: "Perro", categoria: "Alimento Seco", marca: "Nupec" },
  { id_producto: 6, codigo_sku: "ALM-GAT-001", nombre_producto: "Royal Canin Cat Kitten 1.5kg",
    descripcion_producto: "Alimento para gatitos", precio_publico: "480.00",
    stock_actual: 2, stock_minimo: 5, fecha_caducidad: "2027-02-20",
    especie: "Gato", categoria: "Alimento Seco", marca: "Royal Canin" },
  { id_producto: 7, codigo_sku: "ACC-MUL-001", nombre_producto: "Plato Doble Antideslizante",
    descripcion_producto: "Accesorio de acero inoxidable", precio_publico: "120.00",
    stock_actual: 0, stock_minimo: 4, fecha_caducidad: null,
    especie: "Multiespecie", categoria: "Accesorios", marca: "Kong" },
  { id_producto: 8, codigo_sku: "HIG-GAT-001", nombre_producto: "Arena para Gato Scoopable 5kg",
    descripcion_producto: "Arena aglutinante", precio_publico: "250.00",
    stock_actual: 15, stock_minimo: 6, fecha_caducidad: null,
    especie: "Gato", categoria: "Higiene y Limpieza", marca: "Kong" },
];

const catalogosPrueba = {
  especies:   ["Gato", "Multiespecie", "Perro"].map((n, i) => ({ id: i + 1, nombre: n })),
  categorias: ["Accesorios", "Alimento Humedo", "Alimento Seco", "Higiene y Limpieza"].map((n, i) => ({ id: i + 1, nombre: n })),
  marcas:     ["Kong", "Nupec", "Royal Canin", "Whiskas"].map((n, i) => ({ id: i + 1, nombre: n })),
};

// Simula lo que pasa en la tienda entre una consulta y otra:
// otros empleados venden y a veces llega una orden de compra.
function simularMovimientosDeTienda() {
  const azar = Math.random();
  if (azar < 0.55) {
    const conStock = productosPrueba.filter((p) => p.stock_actual > 0);
    if (!conStock.length) return;
    const p = conStock[Math.floor(Math.random() * conStock.length)];
    p.stock_actual -= Math.min(p.stock_actual, 1 + Math.floor(Math.random() * 2));
  } else if (azar < 0.75) {
    const porSurtir = productosPrueba.filter((p) => p.stock_actual <= p.stock_minimo);
    if (!porSurtir.length) return;
    const p = porSurtir[Math.floor(Math.random() * porSurtir.length)];
    p.stock_actual += 10 + Math.floor(Math.random() * 11);   // orden recibida
  }
}

/* =====================================================
   UTILIDADES
   ===================================================== */

const $ = (id) => document.getElementById(id);

const moneda = new Intl.NumberFormat("es-MX", { style: "currency", currency: "MXN" });
const formatearPrecio = (valor) => moneda.format(Number(valor) || 0);

// "Alimento Humedo" -> "Alimento Húmedo" (la BD guarda sin acento)
const ETIQUETAS = { "Alimento Humedo": "Alimento Húmedo" };
const etiqueta = (texto) => ETIQUETAS[texto] || texto || "N/D";

// "2027-06-15" -> "15/06/2027"
function formatearFecha(iso) {
  if (!iso) return "Sin caducidad";
  const [a, m, d] = iso.split("-");
  return `${d}/${m}/${a}`;
}

function diasPara(iso) {
  if (!iso) return null;
  const hoy = new Date(); hoy.setHours(0, 0, 0, 0);
  return Math.round((new Date(iso + "T00:00:00") - hoy) / 86400000);
}

const stockMinimo = (p) => Number.isInteger(p.stock_minimo) ? p.stock_minimo : 5;

// Estado según el stock mínimo de cada producto
function estadoDe(p) {
  if (p.stock_actual <= 0) return "agotado";
  if (p.stock_actual <= stockMinimo(p)) return "bajo";
  return "disponible";
}

const ESTADOS = {
  disponible: { texto: "Disponible", clase: "badge--success" },
  bajo:       { texto: "Stock bajo", clase: "badge--warning" },
  agotado:    { texto: "Agotado",    clase: "badge--danger" },
};

function crearBadge(texto, clase) {
  const span = document.createElement("span");
  span.className = `badge ${clase}`;
  span.textContent = texto;
  return span;
}

// Token CSRF de Django: primero la cookie "csrftoken"; si no está, el campo
// oculto {% csrf_token %} del formulario. (Antes se llamaba a una función
// inexistente y por eso ninguna salida llegaba al servidor.)
function obtenerCSRFToken() {
  const cookie = obtenerCookie("csrftoken");
  if (cookie) return cookie;
  const campo = document.querySelector("input[name=csrfmiddlewaretoken]");
  return campo ? campo.value : "";
}

function obtenerCookie(nombre) {
  const m = document.cookie.match(new RegExp("(^|;\\s*)" + nombre + "=([^;]*)"));
  return m ? decodeURIComponent(m[2]) : null;
}

function mostrarAviso(mensaje, tipo = "ok") {
  let aviso = $("aviso-panel");
  if (!aviso) {
    aviso = document.createElement("div");
    aviso.id = "aviso-panel";
    aviso.setAttribute("role", "status");
    document.body.appendChild(aviso);
  }
  aviso.className = `aviso aviso--${tipo} aviso--visible`;
  aviso.textContent = mensaje;
  clearTimeout(aviso._temporizador);
  aviso._temporizador = setTimeout(() => aviso.classList.remove("aviso--visible"), 4000);
}

const modalAbierto = () => window.location.hash.startsWith("#modal-") ? window.location.hash.slice(1) : null;
function cerrarModal() { window.location.hash = "emp-panel"; }

/* =====================================================
   COMUNICACIÓN CON EL SERVIDOR (o datos de prueba)
   Devuelven { ok, status, datos }; si falla:
   datos.errores = { campo: "mensaje" } o datos.error = "mensaje"
   ===================================================== */

const copia = (lista) => lista.map((p) => ({ ...p }));

const api = {
  async productos() {
    if (USAR_DATOS_DE_PRUEBA) {
      simularMovimientosDeTienda();
      return { ok: true, status: 200, datos: { productos: copia(productosPrueba) } };
    }
    try {
      const resp = await fetch(RUTAS.productos, { credentials: "same-origin", cache: "no-store" });
      return { ok: resp.ok, status: resp.status, datos: await resp.json() };
    } catch (err) {
      return { ok: false, status: 0, datos: { error: "Sin conexión con el servidor." } };
    }
  },

  async catalogos() {
    if (USAR_DATOS_DE_PRUEBA) return { ok: true, datos: catalogosPrueba };
    try {
      const resp = await fetch(RUTAS.catalogos, { credentials: "same-origin" });
      return { ok: resp.ok, datos: await resp.json() };
    } catch (err) {
      return { ok: false, datos: {} };
    }
  },

 async registrarSalida(formData) {
    if (USAR_DATOS_DE_PRUEBA) {
      const p = productosPrueba.find((x) => x.id_producto === Number(formData.get("id_producto")));
      const cantidad = Number(formData.get("cantidad"));
      if (!p) return { ok: false, status: 404, datos: { error: "Producto no encontrado." } };
      // Igual que el servidor: si otro empleado vendió antes, se rechaza
      if (p.stock_actual < cantidad) {
        return { ok: false, status: 409, datos: { error: `Stock insuficiente. Disponible: ${p.stock_actual}.` } };
      }
      p.stock_actual -= cantidad;
      return { ok: true, status: 201, datos: { producto: { ...p } } };
    }
    try {
      const idProducto = formData.get("id_producto");
      const resp = await fetch(RUTAS.salidas(idProducto), {
        method: "POST",
        headers: {
          "X-CSRFToken": obtenerCSRFToken(),
        },
        body: formData,
        credentials: "same-origin",
      });
      const datos = await resp.json().catch(() => ({}));
      return { ok: resp.ok, status: resp.status, datos };
    } catch (err) {
      return { ok: false, status: 0, datos: { error: "No se pudo conectar con el servidor. Intenta de nuevo." } };
    }
  },
};

/* =====================================================
   ESTADO DE LA PÁGINA
   ===================================================== */

let productos = [];               // última lista recibida
let stockAnterior = new Map();    // id -> stock, para resaltar cambios
let filtroStock = "todos";

const productoPorId = (id) => productos.find((p) => p.id_producto === Number(id));

/* =====================================================
   CARGA DEL INVENTARIO (sin actualización automática)
   ===================================================== */

async function cargarProductos({ resaltarId = null } = {}) {
  const { ok, datos } = await api.productos();
  if (!ok) {
    mostrarAviso(datos.error || "No se pudo consultar el inventario.", "error");
    return false;
  }

  // El servidor responde { productos: [...] }; se acepta también una lista directa
  const lista = Array.isArray(datos) ? datos : (datos.productos || []);
  productos = lista.map((p) => ({ ...p, stock_actual: Number(p.stock_actual) }));

  pintarTabla(resaltarId);
  sincronizarModales();
  stockAnterior = new Map(productos.map((p) => [p.id_producto, p.stock_actual]));
  return true;
}

/* =====================================================
   FILTROS
   ===================================================== */

function pasaFiltrosDeBarra(p) {
  const texto = $("search-input").value.trim().toLowerCase();
  const especie = $("select-especie").value;
  const categoria = $("select-categoria").value;
  const marca = $("select-marca").value;

  if (especie && p.especie !== especie) return false;
  if (categoria && p.categoria !== categoria) return false;
  if (marca && p.marca !== marca) return false;
  if (texto) {
    const buscable = [p.codigo_sku, p.nombre_producto, p.marca, p.descripcion_producto].join(" ").toLowerCase();
    if (!buscable.includes(texto)) return false;
  }
  return true;
}

function hayFiltrosActivos() {
  return Boolean($("search-input").value.trim() || $("select-especie").value ||
                 $("select-categoria").value || $("select-marca").value || filtroStock !== "todos");
}

function actualizarContadoresDeStock(lista) {
  const conteo = { todos: lista.length, disponible: 0, bajo: 0, agotado: 0 };
  lista.forEach((p) => conteo[estadoDe(p)]++);
  document.querySelectorAll("[data-count]").forEach((el) => {
    el.textContent = conteo[el.dataset.count];
  });
}

function elegirFiltroStock(valor) {
  filtroStock = valor;
  document.querySelectorAll("[data-stock-filter]").forEach((boton) => {
    const activo = boton.dataset.stockFilter === valor;
    boton.classList.toggle("is-active", activo);
    boton.setAttribute("aria-pressed", activo ? "true" : "false");
  });
  pintarTabla();
}

function limpiarFiltros() {
  $("filter-form").reset();
  elegirFiltroStock("todos");
}

/* =====================================================
   TABLA (solo lectura)
   ===================================================== */

function crearCelda(etiquetaCelda, contenido, clase) {
  const td = document.createElement("td");
  td.dataset.label = etiquetaCelda;
  if (clase) td.className = clase;
  if (contenido instanceof Node) td.appendChild(contenido);
  else td.textContent = contenido;
  return td;
}

function crearBoton(texto, href, accion, clase) {
  const a = document.createElement("a");
  a.href = href;
  a.className = `btn btn--small ${clase}`;
  a.dataset.action = accion;
  a.textContent = texto;
  return a;
}

function crearFila(p) {
  const tr = document.createElement("tr");
  tr.dataset.id = p.id_producto;

  const sku = document.createElement("strong");
  sku.textContent = p.codigo_sku;

  const stock = document.createElement("span");
  stock.className = "stock-valor";

  const acciones = crearCelda("Acciones", "", "data-table__actions");
  acciones.append(
    crearBoton("Ver", "#modal-ver", "ver", "btn--ghost"),
    crearBoton("Registrar salida", "#modal-salida", "salida", "btn--secondary")
  );

  tr.append(
    crearCelda("SKU", sku),
    crearCelda("Producto", p.nombre_producto),
    crearCelda("Especie", etiqueta(p.especie)),
    crearCelda("Categoría", etiqueta(p.categoria)),
    crearCelda("Marca", etiqueta(p.marca)),
    crearCelda("Precio", formatearPrecio(p.precio_publico), "num"),
    crearCelda("Stock", stock, "num"),
    crearCelda("Estado", ""),
    acciones
  );
  actualizarFila(tr, p);
  return tr;
}

// Actualiza solo lo que cambia (stock, estado y botón) sin redibujar la fila
function actualizarFila(tr, p) {
  const estado = estadoDe(p);
  tr.dataset.estado = estado;

  const stock = tr.querySelector(".stock-valor");
  stock.textContent = p.stock_actual;

  const celdaEstado = tr.querySelector('td[data-label="Estado"]');
  celdaEstado.replaceChildren(crearBadge(ESTADOS[estado].texto, ESTADOS[estado].clase));

  // Producto agotado: no se puede registrar salida
  const botonSalida = tr.querySelector('[data-action="salida"]');
  const agotado = estado === "agotado";
  botonSalida.classList.toggle("btn--deshabilitado", agotado);
  botonSalida.setAttribute("aria-disabled", agotado ? "true" : "false");
  botonSalida.tabIndex = agotado ? -1 : 0;
  botonSalida.title = agotado ? "Sin stock disponible" : "";

  // Resaltar el número si cambió desde la consulta anterior
  const antes = stockAnterior.get(p.id_producto);
  if (antes !== undefined && antes !== p.stock_actual) {
    stock.classList.remove("stock-valor--sube", "stock-valor--baja");
    void stock.offsetWidth;   // reinicia la animación
    stock.classList.add(p.stock_actual > antes ? "stock-valor--sube" : "stock-valor--baja");
    stock.title = `Antes: ${antes}`;
  }
}

function pintarTabla(resaltarId = null) {
  const tbody = $("inventory-tbody");
  const filtrados = productos.filter(pasaFiltrosDeBarra);
  actualizarContadoresDeStock(filtrados);

  const visibles = filtrados
    .filter((p) => filtroStock === "todos" || estadoDe(p) === filtroStock)
    .sort((a, b) => etiqueta(a.categoria).localeCompare(etiqueta(b.categoria), "es")
                 || a.nombre_producto.localeCompare(b.nombre_producto, "es"));

  // Si las filas son las mismas y en el mismo orden, solo se actualizan
  // (así no se pierde el foco ni el scroll al refrescar cada pocos segundos)
  const idsActuales = [...tbody.children].map((tr) => tr.dataset.id).join(",");
  const idsNuevos = visibles.map((p) => String(p.id_producto)).join(",");

  if (idsActuales === idsNuevos) {
    visibles.forEach((p, i) => actualizarFila(tbody.children[i], p));
  } else {
    tbody.replaceChildren(...visibles.map(crearFila));
  }

  if (resaltarId) {
    const fila = tbody.querySelector(`tr[data-id="${resaltarId}"]`);
    if (fila) {
      fila.classList.remove("fila--nueva");
      void fila.offsetWidth;
      fila.classList.add("fila--nueva");
    }
  }

  $("tabla-vacia").hidden = visibles.length > 0;
  $("tabla-vacia").textContent = productos.length === 0
    ? "No hay productos registrados."
    : "No hay productos que coincidan con los filtros.";
  $("result-count").textContent =
    `Mostrando ${visibles.length} de ${productos.length} producto${productos.length === 1 ? "" : "s"}`;
  $("btn-limpiar-filtros").hidden = !hayFiltrosActivos();
}

/* =====================================================
   CATÁLOGOS (filtros)
   ===================================================== */

function poblarSelect(id, items, textoTodos) {
  const select = $(id);
  if (!select || !Array.isArray(items) || !items.length) return;
  const actual = select.value;
  const opciones = [new Option(textoTodos, "")];
  items.forEach((item) => {
    const nombre = typeof item === "string" ? item : item.nombre;
    opciones.push(new Option(etiqueta(nombre), nombre));
  });
  select.replaceChildren(...opciones);
  select.value = actual;
}

async function cargarCatalogos() {
  const { ok, datos } = await api.catalogos();
  if (!ok) return;   // se quedan las opciones escritas en el HTML
  poblarSelect("select-especie", datos.especies, "Todas las especies");
  poblarSelect("select-categoria", datos.categorias, "Todas las categorías");
  poblarSelect("select-marca", datos.marcas, "Todas las marcas");
}

/* =====================================================
   MODAL: VER DETALLE
   ===================================================== */

function prepararModalVer(p) {
  const estado = estadoDe(p);
  $("modal-ver").dataset.id = p.id_producto;
  $("ver-sku").textContent = p.codigo_sku;
  $("ver-nombre").textContent = p.nombre_producto;
  $("ver-stock").textContent = p.stock_actual;
  $("ver-estado").replaceChildren(crearBadge(ESTADOS[estado].texto, ESTADOS[estado].clase));
  $("ver-desc").textContent = p.descripcion_producto || "Sin descripción";
  $("ver-precio").textContent = formatearPrecio(p.precio_publico);
  $("ver-minimo").textContent = `${stockMinimo(p)} piezas`;
  $("ver-especie").textContent = etiqueta(p.especie);
  $("ver-categoria").textContent = etiqueta(p.categoria);
  $("ver-marca").textContent = etiqueta(p.marca);

  const dias = diasPara(p.fecha_caducidad);
  let caducidad = formatearFecha(p.fecha_caducidad);
  if (dias !== null && dias < 0) caducidad += " · caducado";
  else if (dias !== null && dias <= 30) caducidad += ` · caduca en ${dias} día${dias === 1 ? "" : "s"}`;
  $("ver-caducidad").textContent = caducidad;
  $("ver-caducidad").classList.toggle("texto-alerta", dias !== null && dias <= 30);

  const boton = $("ver-btn-salida");
  const agotado = estado === "agotado";
  boton.classList.toggle("btn--deshabilitado", agotado);
  boton.setAttribute("aria-disabled", agotado ? "true" : "false");
  boton.textContent = agotado ? "Sin stock" : "Registrar salida";
}

/* =====================================================
   MODAL: REGISTRAR SALIDA
   ===================================================== */

function llenarSelectSalida() {
  const select = $("salida-producto");
  const actual = select.value;
  const ordenados = [...productos].sort((a, b) => a.nombre_producto.localeCompare(b.nombre_producto, "es"));

  const opciones = [new Option("Seleccionar…", "")];
  ordenados.forEach((p) => {
    const agotado = p.stock_actual <= 0;
    const texto = `${p.codigo_sku} · ${p.nombre_producto}${agotado ? " (agotado)" : ""}`;
    const opcion = new Option(texto, p.id_producto);
    opcion.disabled = agotado && String(p.id_producto) !== actual;
    opciones.push(opcion);
  });
  select.replaceChildren(...opciones);
  select.value = actual;
}

// Stock disponible, total de la venta y stock que quedará
function actualizarResumenSalida() {
  const p = productoPorId($("salida-producto").value);
  const cantidad = Number($("salida-cantidad").value) || 0;
  const tipo = $("salida-tipo").value;
  const disponible = $("salida-disponible");
  const resumen = $("salida-resumen");

  // Merma: la causa es obligatoria
  const esMerma = tipo === "Merma";
  $("salida-nota-etiqueta").textContent = esMerma ? "(obligatorio para merma)" : "(opcional)";
  $("salida-nota").placeholder = esMerma ? "Ej. Empaque roto, producto caducado" : "Ej. Venta en mostrador";

  if (!p) {
    disponible.textContent = "Elige un producto para ver su stock.";
    disponible.className = "salida-disponible";
    resumen.hidden = true;
    return;
  }

  const estado = estadoDe(p);
  disponible.textContent = `Stock disponible: ${p.stock_actual} pieza${p.stock_actual === 1 ? "" : "s"}` +
    (estado === "bajo" ? " · stock bajo" : estado === "agotado" ? " · agotado" : "");
  disponible.className = `salida-disponible salida-disponible--${estado}`;
  $("salida-cantidad").max = Math.max(p.stock_actual, 1);

  resumen.hidden = false;
  $("salida-resumen-total").hidden = tipo !== "Venta";
  $("salida-total").textContent = formatearPrecio(Number(p.precio_publico) * cantidad);

  const restante = p.stock_actual - cantidad;
  $("salida-restante").textContent = restante < 0 ? "No alcanza el stock" : `${restante} pieza${restante === 1 ? "" : "s"}`;
  $("salida-restante").classList.toggle("texto-alerta", restante < 0 || (restante >= 0 && restante <= stockMinimo(p)));
}

function limpiarErrores(form) {
  form.querySelectorAll("[data-error-for]").forEach((el) => (el.textContent = ""));
  form.querySelectorAll("[aria-invalid]").forEach((el) => el.removeAttribute("aria-invalid"));
}

function mostrarErrores(form, errores) {
  let primerCampo = null;
  Object.entries(errores).forEach(([nombre, mensaje]) => {
    const destino = form.querySelector(`[data-error-for="${nombre}"]`)
                 || form.querySelector('[data-error-for="general"]');
    if (destino) destino.textContent = mensaje;
    const campo = form.querySelector(`[name="${nombre}"]`);
    if (campo) {
      campo.setAttribute("aria-invalid", "true");
      if (!primerCampo) primerCampo = campo;
    }
  });
  if (primerCampo) primerCampo.focus();
}

function validarSalida() {
  const errores = {};
  const p = productoPorId($("salida-producto").value);
  const textoCantidad = $("salida-cantidad").value.trim();
  const cantidad = Number(textoCantidad);
  const tipo = $("salida-tipo").value;
  const nota = $("salida-nota").value.trim();

  if (!p) errores.id_producto = "Elige el producto.";
  else if (p.stock_actual <= 0) errores.id_producto = "Este producto está agotado.";

  if (!["Venta", "Merma", "Uso Interno"].includes(tipo)) errores.tipo_movimiento = "Elige el tipo de salida.";

  if (!textoCantidad || !Number.isInteger(cantidad) || cantidad < 1) {
    errores.cantidad = "Escribe una cantidad entera mayor a 0.";
  } else if (p && cantidad > p.stock_actual) {
    errores.cantidad = `Solo hay ${p.stock_actual} pieza${p.stock_actual === 1 ? "" : "s"} disponibles.`;
  }

  if (tipo === "Merma" && nota.length < 5) {
    errores.observaciones = "Describe la causa de la merma (mínimo 5 caracteres).";
  } else if (nota.length > 255) {
    errores.observaciones = "Máximo 255 caracteres.";
  }
  return errores;
}

function prepararModalSalida(idProducto = "") {
  const form = $("form-salida");
  form.reset();
  limpiarErrores(form);
  llenarSelectSalida();
  $("salida-producto").value = idProducto ? String(idProducto) : "";
  actualizarResumenSalida();
}

async function alEnviarSalida(evento) {
  evento.preventDefault();
  const form = $("form-salida");
  limpiarErrores(form);

  const errores = validarSalida();
  if (Object.keys(errores).length) return mostrarErrores(form, errores);

  const boton = $("btn-registrar");
  boton.disabled = true;
  boton.textContent = "Registrando…";

  const fd = new FormData(form);
  const { ok, status, datos } = await api.registrarSalida(fd);

  boton.disabled = false;
  boton.textContent = "Registrar salida";

  if (!ok) {
    // 409 = otro empleado vendió antes; se recarga el stock para mostrar el real
    if (status === 409) {
      await cargarProductos();
      llenarSelectSalida();
      actualizarResumenSalida();
    }
    return mostrarErrores(form, datos.errores || { general: datos.error || "No se pudo registrar la salida." });
  }

  const p = productoPorId(fd.get("id_producto"));
  const tipo = fd.get("tipo_movimiento");
  const cantidad = Number(fd.get("cantidad"));
  const quedan = datos.producto ? datos.producto.stock_actual : null;

  cerrarModal();
  form.reset();
  await cargarProductos({ resaltarId: p ? p.id_producto : null });

  mostrarAviso(
    `${tipo === "Uso Interno" ? "Uso interno registrado" : `${tipo} registrada`}: ${cantidad} × ${p ? p.nombre_producto : "producto"}` +
    (quedan !== null ? `. Quedan ${quedan}.` : ".")
  );
}

// Si el stock cambia mientras un modal está abierto, se actualiza lo que muestra
function sincronizarModales() {
  const abierto = modalAbierto();
  if (abierto === "modal-salida") {
    llenarSelectSalida();
    actualizarResumenSalida();
  }
  if (abierto === "modal-ver") {
    const p = productoPorId($("modal-ver").dataset.id);
    if (p) prepararModalVer(p);
  }
}

/* =====================================================
   EVENTOS
   ===================================================== */

document.addEventListener("DOMContentLoaded", async () => {

  // Si la página se recarga con un modal abierto, se cierra
  if (modalAbierto()) cerrarModal();

  // Filtros: al momento
  $("search-input").addEventListener("input", () => pintarTabla());
  ["select-especie", "select-categoria", "select-marca"].forEach((id) => {
    $(id).addEventListener("change", () => pintarTabla());
  });
  $("btn-limpiar-filtros").addEventListener("click", limpiarFiltros);
  document.querySelectorAll("[data-stock-filter]").forEach((boton) => {
    boton.addEventListener("click", () => elegirFiltroStock(boton.dataset.stockFilter));
  });

  // Botones que abren modales (tabla, encabezado y detalle)
  document.addEventListener("click", (evento) => {
    const boton = evento.target.closest("[data-action]");
    if (!boton) return;

    if (boton.getAttribute("aria-disabled") === "true") {
      evento.preventDefault();
      return;
    }

    const accion = boton.dataset.action;
    const fila = boton.closest("tr");
    const id = fila ? fila.dataset.id : (boton.id === "ver-btn-salida" ? $("modal-ver").dataset.id : "");
    const p = id ? productoPorId(id) : null;

    if (accion === "ver" && p) prepararModalVer(p);
    if (accion === "salida") prepararModalSalida(p ? p.id_producto : "");
    if (accion === "salida-nueva") prepararModalSalida();
    // El enlace (href="#modal-...") abre el modal por sí solo
  });

  // Formulario de salida
  const form = $("form-salida");
  form.addEventListener("submit", alEnviarSalida);
  ["salida-producto", "salida-tipo"].forEach((id) => $(id).addEventListener("change", actualizarResumenSalida));
  $("salida-cantidad").addEventListener("input", (evento) => {
    evento.target.value = evento.target.value.replace(/\D/g, "").slice(0, 4);
    actualizarResumenSalida();
  });
  form.addEventListener("input", (evento) => {
    const campo = evento.target;
    if (!campo.name) return;
    campo.removeAttribute("aria-invalid");
    const error = form.querySelector(`[data-error-for="${campo.name}"]`);
    if (error) error.textContent = "";
  });
  form.addEventListener("change", (evento) => {
    if (evento.target.name === "id_producto" || evento.target.name === "tipo_movimiento") {
      evento.target.removeAttribute("aria-invalid");
      const error = form.querySelector(`[data-error-for="${evento.target.name}"]`);
      if (error) error.textContent = "";
    }
  });

  // Tecla Esc cierra el modal abierto
  document.addEventListener("keydown", (evento) => {
    if (evento.key === "Escape" && modalAbierto()) cerrarModal();
  });

  // Botón "Actualizar": vuelve a consultar el stock cuando el empleado lo pide
  $("btn-actualizar").addEventListener("click", async () => {
    const boton = $("btn-actualizar");
    boton.disabled = true;
    boton.textContent = "Actualizando…";
    const ok = await cargarProductos();
    boton.disabled = false;
    boton.textContent = "Actualizar";
    if (ok) mostrarAviso("Inventario actualizado.");
  });

  await cargarCatalogos();
  await cargarProductos();
});
