#!/usr/bin/env bash
# Migración de la base de datos de la intranet a Azure Database for MySQL.
#
# Toma los scripts de la carpeta BD/ del repositorio (DDL + semilla DML) y los
# ejecuta en el servidor privado a través de la VM cliente (única con acceso):
#   1. Enciende el servidor y la VM si están detenidos
#   2. Crea un respaldo manual del servidor antes de tocar nada
#   3. Envía los .sql a la VM con "az vm run-command" (sin SSH ni puertos abiertos)
#   4. Ejecuta DDL y DML con el cliente mysql por TLS
#   5. Valida: número de tablas, intercalación y registros por tabla
#   6. Apaga la VM
#
# Uso: ./07_migrar_bd.sh                 (falla si la base ya existe con tablas)
#      ./07_migrar_bd.sh --forzar        (la vuelve a crear: BORRA sus datos)
#      ./07_migrar_bd.sh --mantener-vm   (no apaga la VM al terminar)
source "$(dirname "$0")/_comun.sh"

requerir AZ_RESOURCE_GROUP MYSQL_SERVER_NAME MYSQL_ADMIN_USER MYSQL_ADMIN_PASSWORD VM_NAME
verificar_sesion_azure

FORZAR=0
MANTENER_VM=0
for arg in "$@"; do
  case "$arg" in
    --forzar) FORZAR=1 ;;
    --mantener-vm) MANTENER_VM=1 ;;
    *) echo "Opción desconocida: $arg" >&2; exit 1 ;;
  esac
done

DDL="${MIGRACION_DDL:-$DIR_SCRIPTS/../BD/script_ddl (completo Actualizado).sql}"
DML="${MIGRACION_DML:-$DIR_SCRIPTS/../BD/script_dml_semilla(Actualizado).sql}"
SSL_MODE="${MYSQL_SSL_MODE:-VERIFY_IDENTITY}"

for f in "$DDL" "$DML"; do
  if [[ ! -f "$f" ]]; then
    echo "ERROR: no se encontró el archivo: $f" >&2
    echo "Revisa el nombre en BD/ o define MIGRACION_DDL / MIGRACION_DML en .env" >&2
    exit 1
  fi
done

BD_DESTINO="$(grep -oiP 'CREATE\s+DATABASE\s+(IF\s+NOT\s+EXISTS\s+)?`?\K[A-Za-z0-9_]+' "$DDL" | head -n1)"
TABLAS_ESPERADAS="$(grep -ciE '^[[:space:]]*CREATE[[:space:]]+TABLE' "$DDL")"
if [[ -z "$BD_DESTINO" ]]; then
  echo "ERROR: el DDL no contiene un CREATE DATABASE; no se puede saber la base destino." >&2
  exit 1
fi

log "Origen:  $(basename "$DDL") + $(basename "$DML")"
echo "Destino: base $BD_DESTINO en $MYSQL_SERVER_NAME ($TABLAS_ESPERADAS tablas esperadas)"

# 1) Servidor encendido
ESTADO="$(az mysql flexible-server show -g "$AZ_RESOURCE_GROUP" -n "$MYSQL_SERVER_NAME" --query state -o tsv)"
if [[ "$ESTADO" == "Stopped" ]]; then
  log "El servidor está detenido; encendiéndolo (2-5 minutos)"
  az mysql flexible-server start -g "$AZ_RESOURCE_GROUP" -n "$MYSQL_SERVER_NAME" -o none
fi

# 2) Respaldo previo
RESPALDO="premigracion-$(date +%Y%m%d-%H%M%S)"
log "Respaldo previo del servidor: $RESPALDO"
az mysql flexible-server backup create -g "$AZ_RESOURCE_GROUP" -n "$MYSQL_SERVER_NAME" \
  --backup-name "$RESPALDO" -o none

# 3) VM encendida
log "Encendiendo la VM $VM_NAME"
az vm start -g "$AZ_RESOURCE_GROUP" -n "$VM_NAME" -o none

# 4) Script que se ejecuta dentro de la VM
TMP="$(mktemp)"
trap 'rm -f "$TMP"' EXIT
{
  # run-command ejecuta con sh (dash); se relanza con bash
  echo '[ -z "$BASH_VERSION" ] && exec bash "$0" "$@"'
  echo 'set -euo pipefail'
  printf 'H=%q\n' "${MYSQL_SERVER_NAME}.mysql.database.azure.com"
  printf 'U=%q\n' "$MYSQL_ADMIN_USER"
  printf 'P=%q\n' "$MYSQL_ADMIN_PASSWORD"
  printf 'BD=%q\n' "$BD_DESTINO"
  printf 'ESPERADAS=%q\n' "$TABLAS_ESPERADAS"
  printf 'FORZAR=%q\n' "$FORZAR"
  printf 'SSL_MODE=%q\n' "$SSL_MODE"
  printf 'MYSQL_HOST_OVERRIDE=%q\n' "${MIGRACION_HOST_OVERRIDE:-}"
  cat <<'REMOTO'
[[ -n "$MYSQL_HOST_OVERRIDE" ]] && H="$MYSQL_HOST_OVERRIDE"
if ! command -v mysql >/dev/null 2>&1; then
  echo "Instalando cliente mysql..."
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -qq >/dev/null && apt-get install -y -qq mysql-client-core-8.0 >/dev/null
fi

umask 077
TRABAJO="$(mktemp -d)"
trap 'rm -rf "$TRABAJO"' EXIT
P_ESC="$(printf '%s' "$P" | sed 's/\\/\\\\/g; s/"/\\"/g')"
{
  echo "[client]"
  echo "host=$H"
  echo "user=$U"
  echo "password=\"$P_ESC\""
  echo "ssl-mode=$SSL_MODE"
  [[ "$SSL_MODE" == VERIFY_* ]] && echo "ssl-ca=/etc/ssl/certs/ca-certificates.crt"
  echo "default-character-set=utf8mb4"
} > "$TRABAJO/cliente.cnf"
M=(mysql --defaults-extra-file="$TRABAJO/cliente.cnf")

TABLAS_PREVIAS="$("${M[@]}" -N -e "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='$BD'")"
if [[ "$TABLAS_PREVIAS" -gt 0 && "$FORZAR" != "1" ]]; then
  echo "DETENIDO: la base $BD ya existe con $TABLAS_PREVIAS tablas."
  echo "Ejecutar el DDL la borraría. Si de verdad quieres recrearla, usa --forzar."
  echo "MIGRACION_DETENIDA"
  exit 0
fi
REMOTO
  echo "cat > \"\$TRABAJO/ddl.sql\" <<'FIN_SQL_DDL_7f3a'"
  cat "$DDL"
  echo
  echo "FIN_SQL_DDL_7f3a"
  echo "cat > \"\$TRABAJO/dml.sql\" <<'FIN_SQL_DML_7f3a'"
  cat "$DML"
  echo
  echo "FIN_SQL_DML_7f3a"
  cat <<'REMOTO'
echo "Ejecutando DDL..."
"${M[@]}" < "$TRABAJO/ddl.sql"
echo "Ejecutando DML (semilla)..."
"${M[@]}" < "$TRABAJO/dml.sql"

echo
echo "== Validación =="
TABLAS="$("${M[@]}" -N -e "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='$BD'")"
COTEJO="$("${M[@]}" -N -e "SELECT DEFAULT_COLLATION_NAME FROM information_schema.schemata WHERE schema_name='$BD'")"
VERSION="$("${M[@]}" -N -e "SELECT VERSION()")"
CIFRADO="$("${M[@]}" -N -e "SHOW STATUS LIKE 'Ssl_cipher'" | cut -f2)"
echo "Servidor: MySQL $VERSION | TLS: ${CIFRADO:-SIN TLS}"
echo "Base: $BD | Intercalación: $COTEJO | Tablas: $TABLAS de $ESPERADAS"
echo
printf '%-26s %s\n' "TABLA" "REGISTROS"
TOTAL=0
VACIAS=0
for t in $("${M[@]}" -N -e "SELECT table_name FROM information_schema.tables WHERE table_schema='$BD' ORDER BY table_name"); do
  n="$("${M[@]}" -N -e "SELECT COUNT(*) FROM \`$BD\`.\`$t\`")"
  printf '%-26s %s\n' "$t" "$n"
  TOTAL=$((TOTAL + n))
  [[ "$n" -eq 0 ]] && VACIAS=$((VACIAS + 1))
done
echo "TOTAL de registros: $TOTAL"
[[ "$VACIAS" -gt 0 ]] && echo "Aviso: $VACIAS tabla(s) sin registros."

if [[ "$TABLAS" -eq "$ESPERADAS" && "$TOTAL" -gt 0 ]]; then
  echo "MIGRACION_OK"
else
  echo "MIGRACION_CON_DIFERENCIAS"
fi
REMOTO
} > "$TMP"

log "Ejecutando la migración dentro de la VNet (1-3 minutos)"
SALIDA="$(az vm run-command invoke -g "$AZ_RESOURCE_GROUP" -n "$VM_NAME" \
  --command-id RunShellScript --scripts @"$TMP" --query "value[0].message" -o tsv)"
echo "$SALIDA" | grep -v -E '^(MIGRACION_OK|MIGRACION_CON_DIFERENCIAS|MIGRACION_DETENIDA)$' \
  | grep -v -E 'Using a password on the command line' || true

# 5) Apagar la VM
if [[ "$MANTENER_VM" == "0" ]]; then
  log "Apagando la VM $VM_NAME"
  az vm deallocate -g "$AZ_RESOURCE_GROUP" -n "$VM_NAME" -o none
fi

if grep -q '^MIGRACION_OK$' <<< "$SALIDA"; then
  log "Migración completada. Respaldo previo disponible: $RESPALDO"
elif grep -q '^MIGRACION_DETENIDA$' <<< "$SALIDA"; then
  log "No se hizo ningún cambio."
  exit 2
else
  log "La migración NO se completó correctamente; revisa la salida anterior."
  echo "Para volver al estado previo, restaura el respaldo $RESPALDO (ver 05_respaldos.sh)."
  exit 1
fi
