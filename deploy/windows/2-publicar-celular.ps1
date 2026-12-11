<#
.SYNOPSIS
  Publica Roomie en tu red privada de Tailscale, con HTTPS, para verla desde el celular.

  Usa el puerto 10000 y no toca lo que ya este publicado en otros puertos de Tailscale.
  Queda publicado aunque reinicies la PC. Roomie tiene que estar abierta (iniciar-roomie.bat).

.NOTAS
  - Requiere Tailscale instalado, con sesion iniciada y HTTPS activado
    (ver la seccion "Version movil" del README).
  - Antes crea la clave con .\1-crear-clave.ps1.
  - Si Tailscale responde "access denied", abri PowerShell como administrador.
  - No usa Funnel: la direccion solo responde a tus dispositivos.

.EJEMPLO
  .\2-publicar-celular.ps1
#>

param(
    [int]$Puerto = 8020,
    [int]$PuertoHttps = 10000
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Fallar { param([string]$m) Write-Host "  [ERROR] $m" -ForegroundColor Red; exit 1 }

$RoomieDir = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
if (-not (Test-Path "$RoomieDir\_seguridad\clave.json")) {
    Fallar "Primero crea la clave con .\1-crear-clave.ps1"
}

$Tailscale = "$env:ProgramFiles\Tailscale\tailscale.exe"
if (-not (Test-Path $Tailscale)) {
    $Comando = Get-Command tailscale -ErrorAction SilentlyContinue
    if (-not $Comando) { Fallar "No encontre Tailscale. Instalalo y volve a ejecutar este script." }
    $Tailscale = $Comando.Source
}

$ErrorActionPreference = "Continue"
$Texto = & $Tailscale status --json | Out-String
if ($LASTEXITCODE -ne 0) { Fallar "Tailscale no responde. Abrilo e inicia sesion." }
$Estado = ConvertFrom-Json $Texto
if ($Estado.BackendState -ne "Running") { Fallar "Tailscale no esta conectado. Abrilo e inicia sesion." }

& $Tailscale serve --bg "--https=$PuertoHttps" "http://127.0.0.1:$Puerto"
if ($LASTEXITCODE -ne 0) {
    Fallar "Fallo 'tailscale serve'. Revisa que HTTPS este activado en https://login.tailscale.com/admin/dns"
}

$Nombre = $Estado.Self.DNSName.TrimEnd(".")
$Direccion = "https://${Nombre}:$PuertoHttps"
Write-Host ""
Write-Host "  [OK] Roomie publicada en tu red privada:" -ForegroundColor Green
Write-Host "       $Direccion"
Write-Host ""
Write-Host "  En el celular, con Tailscale conectado:"
Write-Host "    1. Abri Chrome en esa direccion e ingresa tu clave."
Write-Host "    2. Menu de Chrome, 'Agregar a pantalla principal'."
Write-Host ""
Write-Host "  Para dejar de publicarla: tailscale serve --https=$PuertoHttps off"
Write-Host ""
