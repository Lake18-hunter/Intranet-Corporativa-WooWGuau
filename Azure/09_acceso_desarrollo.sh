#!/usr/bin/env bash
# Acceso TEMPORAL de desarrollo: permite que la PC (Windows) de un integrante llegue
# al servidor MySQL privado por un túnel SSH a través de la VM cliente.
#
#   PC Windows --SSH(22)--> VM-CLIENTE-PYTHON (snet-app) --TLS(3306)--> srv-woowguau-mysql
#
# --abrir   1. Enciende el servidor MySQL y la VM
#           2. Le da a la VM una IP pública (Standard, estática)
#           3. Agrega a nsg-snet-app la regla 300: SSH (22) SOLO desde TU IP pública
#           4. Registra tu llave SSH pública en la VM (usuario $VM_ADMIN_USER)
# --cerrar  Quita la regla, desasocia y BORRA la IP pública (vuelve al diseño sin
#           puertos abiertos). Ejecútalo al terminar de trabajar: la IP pública cuesta
#           aprox. 3-4 USD/mes mientras exista.
# --estado  Muestra la IP pública, la regla y si la VM está encendida.
#
# Uso: ./09_acceso_desarrollo.sh --abrir [TU_IP_PUBLICA] [ruta/llave.pub]
#      ./09_acceso_desarrollo.sh --cerrar
#      ./09_acceso_desarrollo.sh --estado
#
# Si lo ejecutas en Azure Cloud Shell, PASA TU IP explícitamente (la detección
# automática daría la IP de Cloud Shell, no la de tu PC). Consulta tu IP en
# https://api.ipify.org desde el navegador de tu PC.
source "$(dirname "$0")/_comun.sh"

requerir AZ_RESOURCE_GROUP AZ_LOCATION NSG_APP VM_NAME VM_ADMIN_USER MYSQL_SERVER_NAME
verificar_sesion_azure

ACCION="${1:---estado}"
PIP_NAME="pip-${VM_NAME}"
REGLA="Permitir-SSH-Desarrollo"
PRIORIDAD=300

nic_de_vm() {
  local nic_id
  nic_id="$(az vm show -g "$AZ_RESOURCE_GROUP" -n "$VM_NAME" \
    --query "networkProfile.networkInterfaces[0].id" -o tsv)"
  NIC_NAME="$(az network nic show --ids "$nic_id" --query name -o tsv)"
  IPCONF="$(az network nic show --ids "$nic_id" --query "ipConfigurations[0].name" -o tsv)"
}

estado() {
  log "Estado del acceso de desarrollo"
  echo "VM:           $(az vm get-instance-view -g "$AZ_RESOURCE_GROUP" -n "$VM_NAME" \
    --query "instanceView.statuses[?starts_with(code,'PowerState')].displayStatus | [0]" -o tsv)"
  echo "Servidor BD:  $(az mysql flexible-server show -g "$AZ_RESOURCE_GROUP" -n "$MYSQL_SERVER_NAME" \
    --query state -o tsv)"
  echo "IP pública:   $(az network public-ip show -g "$AZ_RESOURCE_GROUP" -n "$PIP_NAME" \
    --query ipAddress -o tsv 2>/dev/null || echo '(no existe)')"
  echo "Regla SSH:    $(az network nsg rule show -g "$AZ_RESOURCE_GROUP" --nsg-name "$NSG_APP" -n "$REGLA" \
    --query "sourceAddressPrefix" -o tsv 2>/dev/null || echo '(no existe)')"
}

abrir() {
  local mi_ip="${1:-}" llave="${2:-}"

  if [[ -z "$mi_ip" ]]; then
    mi_ip="$(curl -fsS https://api.ipify.org || true)"
    [[ -z "$mi_ip" ]] && { echo "No pude detectar tu IP; pásala como argumento." >&2; exit 1; }
    log "IP pública detectada: $mi_ip (si estás en Cloud Shell, NO es la de tu PC)"
  fi
  if [[ ! "$mi_ip" =~ ^[0-9]{1,3}(\.[0-9]{1,3}){3}$ ]]; then
    echo "IP inválida: $mi_ip" >&2; exit 1
  fi

  if [[ -z "$llave" ]]; then
    for c in "$HOME/.ssh/id_ed25519.pub" "$HOME/.ssh/id_rsa.pub"; do
      [[ -f "$c" ]] && { llave="$c"; break; }
    done
  fi
  if [[ -z "$llave" || ! -f "$llave" ]]; then
    echo "No encontré tu llave SSH pública. En PowerShell de tu PC ejecuta:" >&2
    echo "  ssh-keygen -t ed25519" >&2
    echo "y pasa la ruta del .pub como segundo argumento (o súbelo a Cloud Shell)." >&2
    exit 1
  fi

  log "Encendiendo servidor MySQL y VM (si estaban apagados)"
  az mysql flexible-server start -g "$AZ_RESOURCE_GROUP" -n "$MYSQL_SERVER_NAME" -o none 2>/dev/null || true
  az vm start -g "$AZ_RESOURCE_GROUP" -n "$VM_NAME" -o none

  log "IP pública $PIP_NAME"
  if ! az network public-ip show -g "$AZ_RESOURCE_GROUP" -n "$PIP_NAME" -o none 2>/dev/null; then
    az network public-ip create -g "$AZ_RESOURCE_GROUP" -n "$PIP_NAME" -l "$AZ_LOCATION" \
      --sku Standard --allocation-method Static --tags proyecto=intranet-woowguau uso=desarrollo -o none
  fi
  nic_de_vm
  az network nic ip-config update -g "$AZ_RESOURCE_GROUP" --nic-name "$NIC_NAME" -n "$IPCONF" \
    --public-ip-address "$PIP_NAME" -o none

  log "Regla $PRIORIDAD en $NSG_APP: SSH solo desde $mi_ip"
  local accion=create
  az network nsg rule show -g "$AZ_RESOURCE_GROUP" --nsg-name "$NSG_APP" -n "$REGLA" -o none 2>/dev/null && accion=update
  az network nsg rule "$accion" -g "$AZ_RESOURCE_GROUP" --nsg-name "$NSG_APP" -n "$REGLA" \
    --priority "$PRIORIDAD" --direction Inbound --access Allow --protocol Tcp \
    --source-address-prefixes "$mi_ip/32" --source-port-ranges '*' \
    --destination-address-prefixes '*' --destination-port-ranges 22 -o none

  log "Registrando la llave $llave para $VM_ADMIN_USER"
  az vm user update -g "$AZ_RESOURCE_GROUP" -n "$VM_NAME" -u "$VM_ADMIN_USER" \
    --ssh-key-value "$(cat "$llave")" -o none

  local ip_vm
  ip_vm="$(az network public-ip show -g "$AZ_RESOURCE_GROUP" -n "$PIP_NAME" --query ipAddress -o tsv)"
  log "Listo. IP pública de la VM: $ip_vm"
  echo "En tu PC (PowerShell, en la carpeta del proyecto):"
  echo "  powershell -ExecutionPolicy Bypass -File Azure\\tunel_bd_windows.ps1 -IpVm $ip_vm"
  echo "Al terminar: ./09_acceso_desarrollo.sh --cerrar"
}

cerrar() {
  log "Quitando la regla $REGLA de $NSG_APP"
  az network nsg rule delete -g "$AZ_RESOURCE_GROUP" --nsg-name "$NSG_APP" -n "$REGLA" -o none 2>/dev/null || true

  if az network public-ip show -g "$AZ_RESOURCE_GROUP" -n "$PIP_NAME" -o none 2>/dev/null; then
    log "Desasociando y borrando $PIP_NAME"
    nic_de_vm
    az network nic ip-config update -g "$AZ_RESOURCE_GROUP" --nic-name "$NIC_NAME" -n "$IPCONF" \
      --remove publicIpAddress -o none
    az network public-ip delete -g "$AZ_RESOURCE_GROUP" -n "$PIP_NAME" -o none
  fi
  log "Acceso cerrado. Para ahorrar, apaga la VM: az vm deallocate -g $AZ_RESOURCE_GROUP -n $VM_NAME"
}

case "$ACCION" in
  --abrir)  abrir "${2:-}" "${3:-}" ;;
  --cerrar) cerrar ;;
  --estado) estado ;;
  *) echo "Uso: $0 --abrir [IP] [llave.pub] | --cerrar | --estado" >&2; exit 1 ;;
esac
