#!/usr/bin/env bash
# Crea (o restablece) un usuario de MySQL para un integrante del equipo, con
# permisos SOLO sobre la base de la intranet. Así nadie más necesita la
# contraseña del administrador.
#
# Lo ejecuta quien tiene la contraseña del administrador en su .env.
# La contraseña del nuevo usuario se genera al azar y se muestra UNA sola vez:
# entrégala por un canal seguro (en persona o dictada en llamada), nunca por chat.
#
# Uso: ./08_crear_usuario_bd.sh <usuario>                (crea el usuario)
#      ./08_crear_usuario_bd.sh <usuario> --restablecer  (le genera otra contraseña)
#      ./08_crear_usuario_bd.sh <usuario> --eliminar     (le quita el acceso)
# Ejemplo: ./08_crear_usuario_bd.sh ygonzalez
source "$(dirname "$0")/_comun.sh"

requerir AZ_RESOURCE_GROUP MYSQL_SERVER_NAME MYSQL_ADMIN_USER MYSQL_ADMIN_PASSWORD VM_NAME
verificar_sesion_azure

USUARIO="${1:-}"
ACCION="${2:-crear}"
BD="${MIGRACION_BD:-woowguau_db}"
SSL_MODE="${MYSQL_SSL_MODE:-VERIFY_IDENTITY}"

if [[ ! "$USUARIO" =~ ^[a-z][a-z0-9_.]{2,31}$ ]]; then
  echo "Uso: ./08_crear_usuario_bd.sh <usuario> [--restablecer|--eliminar]" >&2
  echo "El usuario debe empezar con letra y tener de 3 a 32 caracteres: minúsculas, números, _ o ." >&2
  exit 1
fi
if [[ "$USUARIO" == "$MYSQL_ADMIN_USER" ]]; then
  echo "ERROR: ese es el usuario administrador." >&2
  exit 1
fi
case "$ACCION" in
  crear|--restablecer|--eliminar) ;;
  *) echo "Opción desconocida: $ACCION" >&2; exit 1 ;;
esac

NUEVA=""
if [[ "$ACCION" != "--eliminar" ]]; then
  # 16 caracteres al azar + mayúscula, minúscula, número y símbolo
  NUEVA="$(openssl rand -base64 32 | tr -dc 'A-Za-z0-9' | head -c 16)Wg7#"
fi

ESTADO="$(az mysql flexible-server show -g "$AZ_RESOURCE_GROUP" -n "$MYSQL_SERVER_NAME" --query state -o tsv)"
if [[ "$ESTADO" == "Stopped" ]]; then
  log "El servidor está detenido; encendiéndolo (2-5 minutos)"
  az mysql flexible-server start -g "$AZ_RESOURCE_GROUP" -n "$MYSQL_SERVER_NAME" -o none
fi

log "Encendiendo la VM $VM_NAME"
az vm start -g "$AZ_RESOURCE_GROUP" -n "$VM_NAME" -o none

# En GRANT, el "_" es comodín: se escapa para que el permiso aplique solo a esta base
BD_GRANT="${BD//_/\\_}"

TMP="$(mktemp)"
trap 'rm -f "$TMP"' EXIT
{
  # run-command ejecuta con sh (dash); se relanza con bash
  echo '[ -z "$BASH_VERSION" ] && exec bash "$0" "$@"'
  echo 'set -euo pipefail'
  printf 'H=%q\n' "${MYSQL_SERVER_NAME}.mysql.database.azure.com"
  printf 'U=%q\n' "$MYSQL_ADMIN_USER"
  printf 'P=%q\n' "$MYSQL_ADMIN_PASSWORD"
  printf 'SSL_MODE=%q\n' "$SSL_MODE"
  printf 'MYSQL_HOST_OVERRIDE=%q\n' "${MIGRACION_HOST_OVERRIDE:-}"
  printf 'NUEVO=%q\n' "$USUARIO"
  printf 'NUEVA=%q\n' "$NUEVA"
  printf 'BD=%q\n' "$BD"
  printf 'BD_GRANT=%q\n' "$BD_GRANT"
  printf 'ACCION=%q\n' "$ACCION"
  cat <<'REMOTO'
[[ -n "$MYSQL_HOST_OVERRIDE" ]] && H="$MYSQL_HOST_OVERRIDE"
if ! command -v mysql >/dev/null 2>&1; then
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -qq >/dev/null && apt-get install -y -qq mysql-client-core-8.0 >/dev/null
fi
umask 077
TRABAJO="$(mktemp -d)"
trap 'rm -rf "$TRABAJO"' EXIT
P_ESC="$(printf '%s' "$P" | sed 's/\\/\\\\/g; s/"/\\"/g')"
{
  echo "[client]"; echo "host=$H"; echo "user=$U"; echo "password=\"$P_ESC\""
  echo "ssl-mode=$SSL_MODE"
  [[ "$SSL_MODE" == VERIFY_* ]] && echo "ssl-ca=/etc/ssl/certs/ca-certificates.crt"
} > "$TRABAJO/cliente.cnf"
M=(mysql --defaults-extra-file="$TRABAJO/cliente.cnf")

EXISTE="$("${M[@]}" -N -e "SELECT COUNT(*) FROM mysql.user WHERE user='$NUEVO'")"

case "$ACCION" in
  --eliminar)
    "${M[@]}" -e "DROP USER IF EXISTS '$NUEVO'@'%';"
    echo "Usuario $NUEVO eliminado."
    echo "USUARIO_OK"; exit 0 ;;
  crear)
    if [[ "$EXISTE" -gt 0 ]]; then
      echo "DETENIDO: el usuario $NUEVO ya existe. Usa --restablecer para darle otra contraseña."
      echo "USUARIO_DETENIDO"; exit 0
    fi
    "${M[@]}" -e "CREATE USER '$NUEVO'@'%' IDENTIFIED BY '$NUEVA' REQUIRE SSL;" ;;
  --restablecer)
    if [[ "$EXISTE" -eq 0 ]]; then
      echo "DETENIDO: el usuario $NUEVO no existe. Créalo primero sin opciones."
      echo "USUARIO_DETENIDO"; exit 0
    fi
    "${M[@]}" -e "ALTER USER '$NUEVO'@'%' IDENTIFIED BY '$NUEVA';" ;;
esac

"${M[@]}" -e "GRANT ALL PRIVILEGES ON \`$BD_GRANT\`.* TO '$NUEVO'@'%';"
echo "Permisos de $NUEVO:"
"${M[@]}" -N -e "SHOW GRANTS FOR '$NUEVO'@'%';"
echo "USUARIO_OK"
REMOTO
} > "$TMP"

log "Aplicando cambios en MySQL desde la VM"
SALIDA="$(az vm run-command invoke -g "$AZ_RESOURCE_GROUP" -n "$VM_NAME" \
  --command-id RunShellScript --scripts @"$TMP" --query "value[0].message" -o tsv)"
echo "$SALIDA" | grep -v -E '^(USUARIO_OK|USUARIO_DETENIDO)$' || true

log "Apagando la VM $VM_NAME"
az vm deallocate -g "$AZ_RESOURCE_GROUP" -n "$VM_NAME" -o none

if ! grep -q '^USUARIO_OK$' <<< "$SALIDA"; then
  log "No se hizo el cambio; revisa la salida anterior."
  exit 1
fi

if [[ -n "$NUEVA" ]]; then
  echo
  echo "=============================================================="
  echo " Usuario:     $USUARIO"
  echo " Contraseña:  $NUEVA"
  echo " Base:        $BD (solo esta base)"
  echo "=============================================================="
  echo " Se muestra UNA sola vez. Entrégala en persona o dictada en"
  echo " llamada; NO por chat, correo ni Notion."
  echo " En su .env:  MYSQL_ADMIN_USER=$USUARIO"
  echo "              MYSQL_ADMIN_PASSWORD=<la contraseña>"
  echo "=============================================================="
fi
