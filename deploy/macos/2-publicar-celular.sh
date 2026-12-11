#!/usr/bin/env bash
# Publica Roomie en tu red privada de Tailscale, con HTTPS, para verla desde el celular.
#
# Usa el puerto 10000 y no toca lo que ya este publicado en otros puertos. Queda publicado
# aunque reinicies la Mac. Roomie tiene que estar abierta (deploy/macos/iniciar-roomie.command).
# No usa Funnel: la direccion solo responde a los dispositivos de tu cuenta de Tailscale.
#
# Requiere la app de Tailscale instalada, con sesion iniciada y HTTPS activado (ver el README).
#
# Uso:  bash deploy/macos/2-publicar-celular.sh
# Para dejar de publicarla:  tailscale serve --https=10000 off

set -euo pipefail

PUERTO=8020
PUERTO_HTTPS=10000
RAIZ="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$RAIZ"

fallar() { echo "  [ERROR] $1" >&2; exit 1; }

[ -x .venv/bin/python ] || fallar "No encontre el entorno virtual. Abri una vez deploy/macos/iniciar-roomie.command."
[ -f _seguridad/clave.json ] || fallar "Primero crea la clave con: bash deploy/macos/1-crear-clave.sh"

# La app de Tailscale trae su CLI adentro; si instalaste el CLI aparte, se usa ese.
if command -v tailscale >/dev/null 2>&1; then
  TAILSCALE="tailscale"
elif [ -x /Applications/Tailscale.app/Contents/MacOS/Tailscale ]; then
  TAILSCALE="/Applications/Tailscale.app/Contents/MacOS/Tailscale"
else
  fallar "No encontre Tailscale. Instalalo desde https://tailscale.com/download/mac y volve a ejecutar este script."
fi

ESTADO="$("$TAILSCALE" status --json 2>/dev/null)" || fallar "Tailscale no responde. Abri la app e inicia sesion."
LEER='import json, sys; e = json.load(sys.stdin); print(e.get("BackendState", ""), (e.get("Self") or {}).get("DNSName", "").rstrip("."))'
read -r CONECTADO NOMBRE < <(printf '%s' "$ESTADO" | .venv/bin/python -c "$LEER")
[ "$CONECTADO" = "Running" ] || fallar "Tailscale no esta conectado. Abri la app e inicia sesion."

"$TAILSCALE" serve --bg "--https=$PUERTO_HTTPS" "http://127.0.0.1:$PUERTO" ||
  fallar "Fallo 'tailscale serve'. Revisa que HTTPS este activado en https://login.tailscale.com/admin/dns"

echo ""
echo "  [OK] Roomie publicada en tu red privada:"
echo "       https://$NOMBRE:$PUERTO_HTTPS"
echo ""
echo "  En el celular, con Tailscale conectado:"
echo "    1. Abri Chrome (o Safari) en esa direccion e ingresa tu clave."
echo "    2. Compartir o menu del navegador, 'Agregar a pantalla de inicio'."
echo ""
echo "  Para dejar de publicarla: \"$TAILSCALE\" serve --https=$PUERTO_HTTPS off"
echo ""
