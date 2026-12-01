/* WooWGuau · API compartida de paneles de gerente
 * Cambia USAR_DATOS_DE_PRUEBA a false cuando estén disponibles las rutas.
 * Las rutas de gerente indicadas abajo son contratos propuestos: aún no existen
 * en el backend incluido en este proyecto.
 */
(() => {
  "use strict";
  const USAR_DATOS_DE_PRUEBA = true;
  const RUTAS = {
    personal: "/gerente/personal/",
    horarios: "/gerente/horarios/",
    asistencias: "/gerente/asistencias/",
    incidenciasPersonal: "/gerente/incidencias/",
    ordenes: "/gerente/ordenes/",
    proveedores: "/gerente/proveedores/",
    inventario: "/gerente/inventario/",
    cortes: "/gerente/cortes/",
    reportes: "/reportes/gerente/"
  };

  const datos = {
    empleados: [
      {id:1,nombre:"Laura Méndez",correo:"laura.mendez@empresa.com",puesto:"Gerente de tienda",telefono:"5524681357",ingreso:"2023-06-10",acceso:"Activo",estado:"Activo"},
      {id:2,nombre:"Carlos Ramírez",correo:"carlos.ramirez@empresa.com",puesto:"Cajero",telefono:"5512345678",ingreso:"2024-08-15",acceso:"Activo",estado:"Activo"},
      {id:3,nombre:"Ana López",correo:"ana.lopez@empresa.com",puesto:"Cajera",telefono:"5587654321",ingreso:"2025-01-15",acceso:"Activo",estado:"Activo"},
      {id:4,nombre:"Jorge Pineda",correo:"jorge.pineda@empresa.com",puesto:"Auxiliar de almacén",telefono:"",ingreso:"2022-04-02",acceso:"Sin cuenta",estado:"Inactivo"}
    ],
    horarios: [
      {id:1,empleado:"Carlos Ramírez",dias:"Lun–Vie",entrada:"09:00",salida:"17:00",vigente:"2026-01-01"},
      {id:2,empleado:"Ana López",dias:"Lun–Sáb",entrada:"10:00",salida:"18:00",vigente:"2026-01-01"}
    ],
    asistencias: [
      {id:1,fecha:"2026-11-29",empleado:"Carlos Ramírez",entrada:"08:57",salida:"17:03",estatus:"A tiempo",obs:""},
      {id:2,fecha:"2026-11-29",empleado:"Ana López",entrada:"10:12",salida:"18:00",estatus:"Retardo",obs:"Tráfico"}
    ],
    incidenciasPersonal: [
      {id:1,fecha:"2026-11-28",empleado:"Carlos Ramírez",tipo:"Retardo",descripcion:"Llegada 15 minutos tarde"}
    ],
    ordenes: [
      {id:3,folio:"OC-0003",proveedor:"Pet Supplies MX",creador:"Laura Méndez",fecha:"2026-11-16",estatus:"Borrador",total:7450,detalle:"Croquetas premium · 50 pzas"},
      {id:2,folio:"OC-0002",proveedor:"Distribuidora Canina del Norte",creador:"Laura Méndez",fecha:"2026-11-12",estatus:"Enviada",total:12600,detalle:"Alimento y accesorios"},
      {id:1,folio:"OC-0001",proveedor:"Pet Supplies MX",creador:"Laura Méndez",fecha:"2026-11-05",estatus:"Recibida",total:3200,detalle:"Accesorios varios"}
    ],
    proveedores: [
      {id:1,nombre:"Pet Supplies MX",contacto:"Ricardo Salas",telefono:"55 1234 5678",correo:"ventas@petsuppliesmx.com",estado:"Activo",direccion:"CDMX"},
      {id:2,nombre:"Distribuidora Canina del Norte",contacto:"Marcela Ibarra",telefono:"81 8765 4321",correo:"pedidos@caninadelnorte.com",estado:"Activo",direccion:"Monterrey"},
      {id:3,nombre:"Accesorios Mascotas Mexicanas",contacto:"Jorge Pineda",telefono:"33 5555 0101",correo:"contacto@accmascotas.mx",estado:"Inactivo",direccion:"Guadalajara"}
    ],
    inventario: [
      {id:1,sku:"ALI-001",nombre:"Croquetas adulto 20 kg",costo:850,precio:1199,stock:8,minimo:10},
      {id:2,sku:"ALI-002",nombre:"Alimento cachorro 10 kg",costo:520,precio:749,stock:24,minimo:8},
      {id:3,sku:"ACC-001",nombre:"Correa ajustable",costo:95,precio:179,stock:5,minimo:6},
      {id:4,sku:"HIG-001",nombre:"Shampoo hipoalergénico",costo:78,precio:149,stock:32,minimo:10}
    ],
    cortes: [
      {id:1,fecha:"2026-11-29",total:2448,estatus:"Pendiente",revisor:"—"},
      {id:2,fecha:"2026-11-28",total:3180,estatus:"Revisado",revisor:"Administrador"}
    ],
    incidentes: [
      {id:1,fecha:"2026-11-29",empleado:"Ana López",tipo:"Producto dañado",producto:"Croquetas adulto 20 kg",gravedad:"Media",estatus:"Pendiente",descripcion:"Empaque roto"},
      {id:2,fecha:"2026-11-28",empleado:"Carlos Ramírez",tipo:"Faltante",producto:"Correa ajustable",gravedad:"Alta",estatus:"En revisión",descripcion:"Diferencia de inventario"}
    ],
    reportes: [
      {id:3,fecha:"2026-11-16 10:42",tipo:"Cambio de contraseña",empleado:"—",asunto:"Solicito restablecer mi contraseña",descripcion:"Solicito apoyo para restablecer mi acceso.",estatus:"Pendiente",nota:"—"},
      {id:2,fecha:"2026-11-15 16:05",tipo:"Datos de un empleado",empleado:"Carlos Ramírez",asunto:"Correo mal escrito de Carlos Ramírez",descripcion:"El correo del expediente requiere corrección.",estatus:"Pendiente",nota:"—"},
      {id:1,fecha:"2026-11-13 09:15",tipo:"Datos propios",empleado:"Laura Méndez",asunto:"Actualizar mi teléfono de contacto",descripcion:"Solicito actualizar mi teléfono.",estatus:"Atendido",nota:"Dato actualizado"}
    ]
  };
  const csrf = () => (document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/)||[])[1] || "";
  async function request(url, method="GET", body=null) {
    try {
      const r=await fetch(url,{method,body,credentials:"same-origin",headers:{"X-CSRFToken":decodeURIComponent(csrf())}});
      const json=await r.json().catch(()=>({}));
      return {ok:r.ok,datos:json};
    } catch(e) { return {ok:false,datos:{error:"No se pudo conectar con el servidor."}}; }
  }
  const clone = x => JSON.parse(JSON.stringify(x));
  const nextId = list => Math.max(0,...list.map(x=>Number(x.id)||0))+1;
  const api = {
    USAR_DATOS_DE_PRUEBA, RUTAS, datos,
    async listar(clave) {
      if(USAR_DATOS_DE_PRUEBA) return {ok:true,datos:{[clave]:clone(datos[clave]||[])}};
      return request(RUTAS[clave]);
    },
    async guardar(clave, item, id=null) {
      if(USAR_DATOS_DE_PRUEBA) {
        const lista=datos[clave]||(datos[clave]=[]);
        if(id!=null) { const actual=lista.find(x=>x.id===Number(id)); if(!actual)return {ok:false,datos:{error:"Registro no encontrado."}}; Object.assign(actual,item); return {ok:true,datos:{item:clone(actual)}}; }
        item.id=nextId(lista); lista.unshift(item); return {ok:true,datos:{item:clone(item)}};
      }
      const fd=new FormData(); Object.entries(item).forEach(([k,v])=>fd.append(k,v??""));
      return request(id?`${RUTAS[clave]}${id}/`:`${RUTAS[clave]}crear/`,"POST",fd);
    },
    async eliminar(clave,id) {
      if(USAR_DATOS_DE_PRUEBA) { const l=datos[clave]||[]; const i=l.findIndex(x=>x.id===Number(id)); if(i<0)return {ok:false,datos:{error:"Registro no encontrado."}}; l.splice(i,1); return {ok:true,datos:{}}; }
      return request(`${RUTAS[clave]}${id}/eliminar/`,"POST",new FormData());
    },
    async cambiarEstatus(clave,id,estatus) {
      const x=(datos[clave]||[]).find(v=>v.id===Number(id)); if(USAR_DATOS_DE_PRUEBA && x){x.estatus=estatus;return {ok:true,datos:{item:clone(x)}};}
      const fd=new FormData();fd.append("estatus",estatus);return request(`${RUTAS[clave]}${id}/estatus/`,"POST",fd);
    },
    async enviarReporte(item) { return this.guardar("reportes",item); }
  };
  window.WooWGuauAPI=api;
})();