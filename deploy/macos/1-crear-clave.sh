#!/usr/bin/env bash
# Crea o cambia la clave para entrar a Roomie desde el celular.
#
# La clave se pide dos veces y no se muestra al escribir. No se guarda en claro: en disco
# queda solo un derivado (scrypt) en roomie/_seguridad. Cambiarla cierra todas las sesiones.
# No hace falta reiniciar Roomie. En la PC (http://127.0.0.1:8020) Roomie no pide clave.
#
# Uso:  bash deploy/macos/1-crear-clave.sh

set -euo pipefail
RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$RAIZ"

if [ ! -x .venv/bin/python ]; then
  echo "  [ERROR] No encontre el entorno virtual. Abri una vez deploy/macos/iniciar-roomie.command y repeti." >&2
  exit 1
fi
exec .venv/bin/python -m backend.seguridad
