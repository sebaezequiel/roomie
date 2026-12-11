<#
.SYNOPSIS
  Hace que Roomie arranque sola, sin ventana, al iniciar sesion en Windows.

  Crea un acceso directo en tu carpeta de Inicio y abre Roomie en el momento.
  Volver a ejecutarlo la reinicia (hace falta despues de actualizar el codigo o el .env).

.NOTAS
  - No hace falta ser administrador.
  - Arranca cuando inicias sesion, no con la PC en la pantalla de bloqueo inicial.
  - Los mensajes de la app quedan en roomie\_registro\roomie.log

.EJEMPLO
  .\3-arrancar-con-windows.ps1

.EJEMPLO
  .\3-arrancar-con-windows.ps1 -Quitar
#>

param(
    [switch]$Quitar
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Fallar { param([string]$m) Write-Host "  [ERROR] $m" -ForegroundColor Red; exit 1 }

$Puerto = 8020
$RoomieDir = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$PythonW = "$RoomieDir\.venv\Scripts\pythonw.exe"
$Acceso = Join-Path ([Environment]::GetFolderPath("Startup")) "Roomie.lnk"

# Solo las dos formas en que se abre Roomie (este script e iniciar-roomie.bat).
$EsRoomie = '\s-m\s+(backend\.fondo|uvicorn\s+--factory\s+backend\.api:app_local)(\s|$)'

function Cerrar-Roomie {
    $Conexiones = @(Get-NetTCPConnection -LocalPort $Puerto -State Listen -ErrorAction SilentlyContinue)
    foreach ($c in $Conexiones) {
        $p = Get-CimInstance Win32_Process -Filter "ProcessId=$($c.OwningProcess)"
        if (-not $p) { continue }
        if ($p.CommandLine -notmatch $EsRoomie) { Fallar "Otro programa usa el puerto $Puerto." }
        Stop-Process -Id $p.ProcessId -Force
    }
    for ($i = 0; $i -lt 20; $i++) {
        if (-not (Get-NetTCPConnection -LocalPort $Puerto -State Listen -ErrorAction SilentlyContinue)) { return }
        Start-Sleep -Milliseconds 500
    }
    Fallar "No pude cerrar la Roomie que estaba abierta."
}

if ($Quitar) {
    if (Test-Path $Acceso) { Remove-Item $Acceso }
    Cerrar-Roomie
    Write-Host "  [OK] Roomie ya no arranca con Windows y quedo cerrada." -ForegroundColor Green
    exit 0
}

if (-not (Test-Path $PythonW)) {
    Fallar "No encontre el entorno virtual. Abri una vez iniciar-roomie.bat y repeti."
}
if (-not (Test-Path "$RoomieDir\.env")) {
    Fallar "Falta roomie\.env con EXPERIENTIAL_API_KEY. Abri una vez iniciar-roomie.bat."
}

$Atajo = (New-Object -ComObject WScript.Shell).CreateShortcut($Acceso)
$Atajo.TargetPath = $PythonW
$Atajo.Arguments = "-m backend.fondo"
$Atajo.WorkingDirectory = $RoomieDir
$Atajo.Description = "Roomie en segundo plano"
$Atajo.Save()

Cerrar-Roomie
Start-Process -FilePath $PythonW -ArgumentList "-m", "backend.fondo" -WorkingDirectory $RoomieDir

$Abierta = $false
for ($i = 0; $i -lt 60 -and -not $Abierta; $i++) {
    Start-Sleep -Milliseconds 500
    $Abierta = [bool](Get-NetTCPConnection -LocalPort $Puerto -State Listen -ErrorAction SilentlyContinue)
}
if (-not $Abierta) { Fallar "Roomie no arranco. Revisa roomie\_registro\roomie.log" }

Write-Host ""
Write-Host "  [OK] Roomie esta abierta y arrancara sola al iniciar sesion." -ForegroundColor Green
Write-Host "       En esta PC: http://127.0.0.1:$Puerto"
Write-Host "  Para reiniciarla, ejecuta este script de nuevo. Para quitarla, agrega -Quitar."
Write-Host ""
