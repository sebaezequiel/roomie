<#
.SYNOPSIS
  Crea o cambia la clave para entrar a Roomie desde el celular.

  La clave se pide dos veces y no se muestra al escribir. No se guarda en claro:
  en disco queda solo un derivado (scrypt) en roomie\_seguridad.
  Cambiar la clave cierra todas las sesiones abiertas (celular incluido).

.NOTAS
  - No hace falta ser administrador ni reiniciar Roomie: la clave rige al instante.
  - En la PC (http://127.0.0.1:8020) Roomie no pide clave.

.EJEMPLO
  .\1-crear-clave.ps1
#>

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$RoomieDir = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$PythonExe = "$RoomieDir\.venv\Scripts\python.exe"
if (-not (Test-Path $PythonExe)) {
    Write-Host "  [ERROR] No encontre el entorno virtual. Abri una vez iniciar-roomie.bat y repeti." -ForegroundColor Red
    exit 1
}

Push-Location $RoomieDir
try {
    & $PythonExe -m backend.seguridad
    $Resultado = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $Resultado
