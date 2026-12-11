#!/usr/bin/env bash
# Publica Roomie en tu red privada de Tailscale, con HTTPS, para verla desde el celular.
#
# Usa el puerto 10000 y no toca lo que ya este publicado en otros puertos. Queda publicado
# aunque reinicies la PC. Roomie tiene que estar abierta (deploy/linux/iniciar-roomie.sh).
# No usa Funnel: la direccion solo responde a los dispositivos de tu cuenta de Tailscale.
#
# Requiere Tailscale instalado, con sesion iniciada y HTTPS activado (ver el README).
#
# Uso:  bash deploy/linux/2-publicar-celular.sh
# Para dejar de publicarla:  tailscale serve --https=10000 off

set -euo pipefail

PUERTO=8020
PUERTO_HTTPS=10000
RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$RAIZ"

fallar() { echo "  [ERROR] $1" >&2; exit 1; }

[ -x .venv/bin/python ] || fallar "No encontre el entorno virtual. Ejecuta una vez deploy/linux/iniciar-roomie.sh."
[ -f _seguridad/clave.json ] || fallar "Primero crea la clave con: bash deploy/linux/1-crear-clave.sh"
command -v tailscale >/dev/null 2>&1 || fallar "No encontre Tailscale. Instalalo con: curl -fsSL https://tailscale.com/install.sh | sh"

ESTADO="$(tailscale status --json 2>/dev/null)" || fallar "Tailscale no responde. Ejecuta 'sudo tailscale up' e inicia sesion."
LEER='import json, sys; e = json.load(sys.stdin); print(e.get("BackendState", ""), (e.get("Self") or {}).get("DNSName", "").rstrip("."))'
read -r CONECTADO NOMBRE < <(printf '%s' "$ESTADO" | .venv/bin/python -c "$LEER")
[ "$CONECTADO" = "Running" ] || fallar "Tailscale no esta conectado. Ejecuta 'sudo tailscale up' e inicia sesion."

SERVE=(tailscale serve --bg "--https=$PUERTO_HTTPS" "http://127.0.0.1:$PUERTO")
if ! "${SERVE[@]}" 2>/dev/null; then
  echo "  Tailscale pide permisos de administrador; reintentando con sudo..."
  sudo "${SERVE[@]}" || fallar "Fallo 'tailscale serve'. Revisa que HTTPS este activado en https://login.tailscale.com/admin/dns"
fi

echo ""
echo "  [OK] Roomie publicada en tu red privada:"
echo "       https://$NOMBRE:$PUERTO_HTTPS"
echo ""
echo "  En el celular, con Tailscale conectado:"
echo "    1. Abri Chrome en esa direccion e ingresa tu clave."
echo "    2. Menu de Chrome, 'Agregar a pantalla principal'."
echo ""
echo "  Para dejar de publicarla: tailscale serve --https=$PUERTO_HTTPS off"
echo ""
