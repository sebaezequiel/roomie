#!/usr/bin/env bash
# Inicia Roomie en macOS: el equivalente de iniciar-roomie.bat.
#
# Se puede abrir con doble clic desde Finder (se abre en Terminal) o con:
#   bash deploy/macos/iniciar-roomie.command
#
# La primera vez crea el entorno virtual, instala las dependencias y crea roomie/.env
# para que completes EXPERIENTIAL_API_KEY. Las siguientes, abre Roomie en el navegador
# en http://127.0.0.1:8020. Ctrl+C (o cerrar la ventana de Terminal) la cierra.

set -euo pipefail

PUERTO=8020
RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$RAIZ"

fallar() { echo "  [ERROR] $1" >&2; exit 1; }

buscar_python() {
  for candidato in python3.12 python3.11 python3.10 python3; do
    if command -v "$candidato" >/dev/null 2>&1 &&
       "$candidato" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; then
      echo "$candidato"; return 0
    fi
  done
  return 1
}

if [ ! -x .venv/bin/python ]; then
  PYTHON="$(buscar_python)" || fallar "Hace falta Python 3.10 o superior (recomendado 3.12): https://www.python.org/downloads/macos/ o 'brew install python@3.12'"
  echo "  Creando el entorno virtual con $PYTHON (solo la primera vez)..."
  "$PYTHON" -m venv .venv || { rm -rf .venv; fallar "No se pudo crear el entorno virtual."; }
  .venv/bin/python -m pip install --upgrade pip >/dev/null
  .venv/bin/python -m pip install -r requirements.txt || { rm -rf .venv; fallar "No se pudieron instalar las dependencias."; }
fi

if [ ! -f .env ]; then
  cp .env.example .env
  echo ""
  echo "  Se creo roomie/.env: completa EXPERIENTIAL_API_KEY y volve a ejecutar este script."
  echo "  (Para probar la interfaz sin clave, poné ROOMIE_LLM=simulado.)"
  open -e .env || true
  exit 0
fi

DIRECCION="http://127.0.0.1:$PUERTO"
( sleep 4; open "$DIRECCION" ) &
echo "  Roomie en $DIRECCION  (Ctrl+C para cerrarla)"
exec .venv/bin/python -m uvicorn --factory backend.api:app_local \
  --host 127.0.0.1 --port "$PUERTO" --timeout-graceful-shutdown 3
