<#
  Abre el túnel SSH desde tu PC con Windows hasta el servidor MySQL privado de Azure,
  pasando por VM-CLIENTE-PYTHON. Mientras esta ventana esté abierta, Django se conecta a
  srv-woowguau-mysql.mysql.database.azure.com:3307 (que apunta a tu propia PC).

  Antes (una sola vez por sesión de trabajo) alguien con Azure CLI ejecuta:
      ./09_acceso_desarrollo.sh --abrir <TU_IP_PUBLICA> <tu_llave.pub>

  Uso (PowerShell, en la carpeta del proyecto):
      powershell -ExecutionPolicy Bypass -File Azure\tunel_bd_windows.ps1 -IpVm 20.x.x.x

  La primera vez:
    - Descarga los certificados raíz de Azure MySQL y arma Azure\certs\combined-ca.pem
    - Agrega al archivo hosts la línea  127.0.0.1  srv-woowguau-mysql.mysql.database.azure.com
      (necesita PowerShell "Ejecutar como administrador"; si no, te dice qué hacer)
#>
param(
    [Parameter(Mandatory = $true)][string]$IpVm,
    [string]$Usuario = "azureuser",
    [string]$Servidor = "srv-woowguau-mysql",
    [int]$PuertoLocal = 3307
)

$ErrorActionPreference = "Stop"
$Fqdn = "$Servidor.mysql.database.azure.com"
$DirCerts = Join-Path $PSScriptRoot "certs"
$Bundle = Join-Path $DirCerts "combined-ca.pem"

# ---------- 1. OpenSSH (viene con Windows 10/11) ----------
if (-not (Get-Command ssh.exe -ErrorAction SilentlyContinue)) {
    Write-Host "No se encontró ssh.exe. Instálalo en: Configuración > Aplicaciones > Características opcionales > Cliente OpenSSH" -ForegroundColor Red
    exit 1
}

# ---------- 2. Certificados raíz de Azure MySQL (bundle recomendado por Microsoft) ----------
if (-not (Test-Path $Bundle)) {
    Write-Host "Descargando certificados raíz de Azure MySQL..." -ForegroundColor Cyan
    New-Item -ItemType Directory -Force -Path $DirCerts | Out-Null
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

    $g1  = Join-Path $DirCerts "DigiCertGlobalRootCA.crt.pem"
    $g2  = Join-Path $DirCerts "DigiCertGlobalRootG2.crt.pem"
    $msD = Join-Path $DirCerts "MicrosoftRSARootCA2017.crt"
    $msP = Join-Path $DirCerts "MicrosoftRSARootCA2017.crt.pem"

    Invoke-WebRequest -UseBasicParsing -Uri "https://cacerts.digicert.com/DigiCertGlobalRootCA.crt.pem" -OutFile $g1
    Invoke-WebRequest -UseBasicParsing -Uri "https://cacerts.digicert.com/DigiCertGlobalRootG2.crt.pem" -OutFile $g2
    Invoke-WebRequest -UseBasicParsing -Uri "https://www.microsoft.com/pkiops/certs/Microsoft%20RSA%20Root%20Certificate%20Authority%202017.crt" -OutFile $msD
    # El de Microsoft viene en DER (binario): certutil lo convierte a PEM
    certutil.exe -f -encode $msD $msP | Out-Null

    $contenido = (Get-Content $g1 -Raw).Trim() + "`n" + (Get-Content $g2 -Raw).Trim() + "`n" + (Get-Content $msP -Raw).Trim() + "`n"
    [IO.File]::WriteAllText($Bundle, ($contenido -replace "`r", ""), [Text.Encoding]::ASCII)
    Write-Host "Certificados listos en $Bundle" -ForegroundColor Green
}

# ---------- 3. Archivo hosts: el nombre del servidor apunta a tu PC (al túnel) ----------
# Así el certificado TLS del servidor coincide con el nombre al que se conecta Django.
$Hosts = "$env:SystemRoot\System32\drivers\etc\hosts"
$Linea = "127.0.0.1`t$Fqdn"
$yaEsta = Select-String -Path $Hosts -Pattern ("^\s*127\.0\.0\.1\s+" + [regex]::Escape($Fqdn) + "\s*$") -Quiet
if (-not $yaEsta) {
    $esAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
        [Security.Principal.WindowsBuiltInRole]::Administrator)
    if ($esAdmin) {
        Add-Content -Path $Hosts -Value "`r`n# WooWGuau: túnel SSH a Azure MySQL`r`n$Linea" -Encoding ASCII
        Write-Host "Agregado al archivo hosts: $Linea" -ForegroundColor Green
    } else {
        Write-Host "Falta esta línea en $Hosts :" -ForegroundColor Yellow
        Write-Host "    $Linea"
        Write-Host "Vuelve a ejecutar este script UNA vez con PowerShell como administrador para agregarla." -ForegroundColor Yellow
        exit 1
    }
}

# ---------- 4. Túnel (se reconecta solo si se corta) ----------
Write-Host ""
Write-Host "Túnel: $Fqdn`:$PuertoLocal  ->  VM $IpVm  ->  $Fqdn`:3306" -ForegroundColor Green
Write-Host "Deja esta ventana abierta mientras usas Django. Ctrl+C para cerrar." -ForegroundColor Green
# La VM resuelve $Fqdn con la zona DNS privada; tu PC solo escucha en 127.0.0.1.
$intento = 0
while ($true) {
    $intento++
    Write-Host ""
    Write-Host ("[{0:HH:mm:ss}] Conectando (intento {1})..." -f (Get-Date), $intento) -ForegroundColor Cyan
    ssh.exe -N `
        -L "127.0.0.1:${PuertoLocal}:${Fqdn}:3306" `
        -o ExitOnForwardFailure=yes `
        -o ServerAliveInterval=30 `
        -o ServerAliveCountMax=3 `
        -o ConnectTimeout=15 `
        -o StrictHostKeyChecking=accept-new `
        "$Usuario@$IpVm"
    $codigo = $LASTEXITCODE
    Write-Host ("[{0:HH:mm:ss}] El túnel se cerró (código {1})." -f (Get-Date), $codigo) -ForegroundColor Yellow
    if ($codigo -eq 255) {
        Write-Host "  Si se repite: revisa que la VM esté encendida, que la regla del NSG tenga tu IP actual" -ForegroundColor Yellow
        Write-Host "  (https://api.ipify.org) y que la IP pública de la VM siga siendo $IpVm." -ForegroundColor Yellow
    }
    Write-Host "  Reintentando en 5 segundos... (Ctrl+C para salir)" -ForegroundColor Yellow
    Start-Sleep -Seconds 5
}
