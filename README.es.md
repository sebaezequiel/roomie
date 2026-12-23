# Roomie

[English](README.md) | **Español**

Un compañero data engineer senior que te acompaña en las reuniones. Escucha la reunión (el audio, transcripto en tu PC) y te deja globos con **preguntas** para hacer, **datos** clave, **conclusiones** y **alertas**. Su foco son las decisiones (volúmenes, costos, dueños de los datos, riesgos, trade-offs), no el stack.

Lo que aprende queda en una carpeta por proyecto: notas de cada reunión, su criterio acumulado y la arquitectura (framework y stack) en un archivo de texto. En la próxima reunión del mismo proyecto lo vuelve a leer.

La PC y el celular muestran la misma reunión en vivo: no son sesiones distintas.

Y no hace falta una reunión para hablarle: en cualquier momento, desde la PC o el celular, [preguntale sobre un proyecto](#charlar-sin-reunión) y responde con lo que aprendió hasta ahora.

Roomie funciona en español o en inglés: se elige en la pantalla de bienvenida (ver [Idioma](#idioma)).

## Estructura

```
roomie/
├── backend/
│   ├── api.py          # API FastAPI + eventos en vivo (Server-Sent Events)
│   ├── sala.py         # la reunión compartida: cola de fragmentos, estado, bus de eventos
│   ├── cerebro.py      # la persona de Roomie, tipos de reunión, pedidos al modelo
│   ├── llm.py          # Experiential Labs (GPT-6 Luna) y un modo simulado
│   ├── transcripcion.py # voz a texto en la PC (faster-whisper)
│   ├── proyectos.py    # la memoria en disco (projects/)
│   ├── seguridad.py    # clave, sesiones y freno a intentos
│   ├── idiomas.py      # mensajes en español e inglés, y el idioma de la sala
│   └── config.py       # .env
├── web/                # la pantalla (HTML, CSS y JS, sin dependencias)
│   ├── app.js          # estado en vivo, globos, menús y pantalla de inicio
│   ├── textos.js       # todos los textos de la pantalla, en español e inglés
│   ├── captura.js      # audio de la reunión + micrófono -> fragmentos WAV
│   └── pcm-worklet.js  # mezcla y baja el audio a 16 kHz
├── deploy/
│   ├── windows/        # clave, publicación para el celular y arranque con Windows
│   ├── linux/          # iniciar Roomie, clave y publicación para el celular
│   └── macos/          # iniciar Roomie, clave y publicación para el celular
├── projects/           # la memoria de Roomie (se crea al usarla; no se versiona)
├── sketch/             # los bocetos originales
├── tests/
└── iniciar-roomie.bat  # iniciar Roomie en Windows
```

El repositorio viene vacío de datos: no trae proyectos, notas, claves ni `.env`. Todo eso se crea en tu equipo al usar Roomie y queda fuera de git.

## Instalación paso a paso

Los pasos 1 y 2 alcanzan para usar Roomie en tu computadora. El paso 3 es opcional: sirve para ver la misma reunión, en vivo, desde el celular.

### Requisitos

- **Python 3.12** (en Linux y macOS sirve 3.10 o superior, aunque se recomienda 3.12). En Windows, instalalo desde [python.org](https://www.python.org/downloads/) con el *Python Launcher* (`py`), que viene marcado por defecto.
- **Chrome o Edge de escritorio**, para capturar el audio de la reunión.
- **Una API key de Experiential Labs**, el modelo que analiza la reunión. Sin clave podés probar la interfaz en [modo simulado](#modo-simulado).
- **Git** (opcional): también podés bajar el repositorio como ZIP.
- Unos 2 GB libres: el entorno de Python más el modelo de voz, que se descarga la primera vez.

### 1. Descargar Roomie

Con Git:

```bash
git clone https://github.com/sebaezequiel/roomie.git
cd roomie
```

Sin Git: en la página del repositorio, **Code › Download ZIP**, y descomprimilo donde quieras (por ejemplo, en `Documentos\roomie`). Usá una carpeta que no esté sincronizada con OneDrive, iCloud o Dropbox: Roomie escribe ahí la memoria de tus reuniones.

Para actualizar más adelante: `git pull` dentro de la carpeta (tus proyectos, tu `.env` y tu clave no se tocan).

### 2. Iniciar Roomie en tu computadora

La primera vez el script crea el entorno virtual (`.venv`), instala las dependencias (unos minutos) y crea `roomie/.env` a partir de `.env.example`. Completá `EXPERIENTIAL_API_KEY` en ese archivo, guardalo y volvé a ejecutar el script: Roomie se abre en el navegador en `http://127.0.0.1:8020`.

**Windows**: doble clic en `iniciar-roomie.bat` (o desde una terminal en la carpeta del repositorio):

```powershell
.\iniciar-roomie.bat
```

La ventana negra es Roomie: dejala abierta mientras la uses. Si preferís que arranque sola, sin ventana, al iniciar sesión, ejecutá además:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\deploy\windows\3-arrancar-con-windows.ps1
```

Roomie queda corriendo en segundo plano y los mensajes van a `_registro\roomie.log`. Volvé a ejecutarlo después de actualizar el código o el `.env` (reinicia Roomie); con `-Quitar` deja de arrancar sola.

**Linux**:

```bash
bash deploy/linux/iniciar-roomie.sh
```

En Debian/Ubuntu, si falta el módulo de entornos virtuales: `sudo apt install python3-venv`.

**macOS**: doble clic en `deploy/macos/iniciar-roomie.command` (se abre en Terminal), o:

```bash
bash deploy/macos/iniciar-roomie.command
```

Si macOS bloquea el doble clic por ser un archivo descargado, usá el comando de arriba, o clic derecho › Abrir.

En Linux y macOS, `Ctrl+C` en la terminal cierra Roomie.

**Con esto Roomie ya funciona en tu computadora.** La primera reunión tarda un poco más en arrancar porque descarga el modelo de voz (ver abajo). Seguí con [Uso](#uso).

### 3. (Opcional) Versión móvil

El celular muestra la misma reunión que la computadora, en vivo: los mismos globos, y desde ahí podés preguntar (con o sin reunión en curso), pausar o cerrar la reunión. La captura del audio se sigue haciendo siempre desde la computadora, así que Roomie tiene que estar abierta ahí.

Roomie nunca se expone a internet ni a tu red local: escucha solo en `127.0.0.1` y se publica en tu red privada de [Tailscale](https://tailscale.com), con HTTPS y una clave propia. Solo los dispositivos de tu cuenta de Tailscale pueden llegar a la dirección.

**Prerrequisito: una cuenta de Tailscale** (el plan personal es gratuito).

1. Creá la cuenta en [login.tailscale.com](https://login.tailscale.com/start) (podés entrar con Google, Microsoft, GitHub o Apple).
2. Instalá Tailscale en la computadora donde corre Roomie e iniciá sesión con esa cuenta:
   - Windows: [tailscale.com/download/windows](https://tailscale.com/download/windows) o `winget install tailscale.tailscale`.
   - macOS: [tailscale.com/download/mac](https://tailscale.com/download/mac).
   - Linux: `curl -fsSL https://tailscale.com/install.sh | sh` y después `sudo tailscale up`.
3. Instalá la app de Tailscale en el celular (Play Store o App Store) e iniciá sesión con **la misma cuenta**. Los dos tienen que aparecer en [la consola de Tailscale](https://login.tailscale.com/admin/machines).
4. En la consola, en [DNS](https://login.tailscale.com/admin/dns), verificá que **MagicDNS** esté activado y activá **HTTPS Certificates**. Sin esto, la publicación falla.

**Publicar Roomie** (con Roomie abierta en la computadora). El primer script pide la clave para entrar desde el celular; el segundo publica Roomie e imprime su dirección, del estilo `https://tu-pc.tu-red.ts.net:10000`.

Windows (PowerShell, en la carpeta del repositorio):

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\deploy\windows\1-crear-clave.ps1
.\deploy\windows\2-publicar-celular.ps1
```

Si Tailscale responde *access denied*, abrí PowerShell como administrador.

Linux (`tailscale serve` puede pedir `sudo`; el script lo reintenta solo):

```bash
bash deploy/linux/1-crear-clave.sh
bash deploy/linux/2-publicar-celular.sh
```

macOS:

```bash
bash deploy/macos/1-crear-clave.sh
bash deploy/macos/2-publicar-celular.sh
```

**En el celular**, con Tailscale conectado, abrí esa dirección en el navegador e ingresá la clave. Desde el menú del navegador, *Agregar a pantalla principal* la deja como una app. La publicación se mantiene aunque reinicies la computadora; para quitarla: `tailscale serve --https=10000 off`. Para cambiar la clave, volvé a ejecutar el script de la clave (cierra todas las sesiones abiertas).

Roomie usa el puerto HTTPS **10000** de Tailscale para no pisar otros servicios que ya tengas publicados.

### Configuración (`.env`)

| Variable | Para qué | Por defecto |
|---|---|---|
| `EXPERIENTIAL_API_KEY` | Clave de Experiential Labs | (obligatoria) |
| `EXPERIENTIAL_MODEL` | Modelo principal | `gpt-6-luna:free` |
| `EXPERIENTIAL_MODEL_RESPALDO` | Se usa si el principal no está disponible (cupo, red, servidor). Vacío: sin respaldo | (vacío) |
| `ROOMIE_WHISPER_MODEL` | Modelo de voz local: `tiny`, `base`, `small`, `medium`… (más grande = más preciso y más lento) | `small` |
| `ROOMIE_IDIOMA` | Idioma de la voz. Vacío: el elegido en Roomie. Para fijar otro: `es`, `en`, `pt`… o `auto` | (vacío) |
| `ROOMIE_INTERVALO_VALOR` | Cada cuánto analiza: el número… | `60` |
| `ROOMIE_INTERVALO_UNIDAD` | …y la unidad: `s` (segundos) o `m` (minutos) | `s` |
| `ROOMIE_LLM` | `simulado` muestra globos de ejemplo sin llamar al modelo | `experiential` |
| `ROOMIE_PROYECTOS` | Carpeta de la memoria | `projects` |

El intervalo va de 15 s a 15 min. Por ejemplo, `2` + `m` analiza cada dos minutos. Cada análisis es una consulta al modelo (unas 60 por hora con 60 s); si no hubo voz, no se consulta. El plan gratuito de Experiential tiene un tope por minuto y por día: con el intervalo por defecto sobra, pero un intervalo muy corto puede agotarlo.

**El audio se transcribe en tu PC.** Los modelos de Experiential no escuchan audio, así que Roomie lo pasa a texto con faster-whisper y al modelo solo le manda el texto. La primera vez descarga el modelo de voz (`small`: unos 500 MB) y puede tardar unos minutos; después funciona sin internet. La transcripción no distingue quién habla.

**Roomie trabaja solo con audio.** No mira la pantalla ni lee imágenes o diagramas: así cada consulta es solo texto y gasta mucho menos cupo de la API. La pantalla se comparte únicamente porque es la forma en que el navegador entrega el audio del sistema; la imagen no se lee ni se envía. Si en la reunión se muestra algo, Roomie trabaja con lo que se dice de eso.

## Uso

0. **Bienvenida.** Al abrir Roomie aparece la bienvenida con dos botones: **Iniciar Roomie** (para una reunión) y **Solo hacerle una pregunta** (va directo a [la charla](#charlar-sin-reunión)). Debajo está **Idioma** (*Spanish* o *English*). Ver [Idioma](#idioma).
1. **Pantalla de inicio.** Al abrir Roomie en la PC te pide tres datos opcionales:
   - **Proyecto**: si ya existe, Roomie avisa que lo reconoce y usa su memoria; si no, crea la carpeta. Vacío: usa `general`.
   - **Etapa**:
     - *Nuevo*: el proyecto arranca y somos parte desde el inicio. Roomie ayuda a sentar las bases.
     - *En curso*: un proyecto que ya venimos trabajando con Roomie. Se apoya en su memoria, retoma las preguntas abiertas y detecta qué cambió. Solo se puede elegir si el proyecto ya existe, y en ese caso se sugiere solo.
     - *Nos sumamos*: el proyecto ya empezó sin nosotros y puede estar en cualquier fase, casi al inicio o cerca del final. Roomie primero ubica en qué punto está (qué está decidido, construido o entregado, qué falta, plazos) y después el porqué de lo decidido.
   - **Reunión**: primera reunión, assessment, arquitectura, seguimiento, costos y presupuesto, u «Otra» con texto libre.

   La etapa y el tipo cambian en qué se enfoca Roomie y quedan anotados al principio de las notas de la reunión.
2. **Entrar a la sala.** Recién ahí el navegador pide qué compartir. Elegí **Toda la pantalla** y marcá **Compartir audio del sistema**: la pantalla se comparte solo para obtener el audio (así escucha a los demás, también en Teams o Zoom de escritorio). Si la reunión es en una pestaña (Meet, Teams web), podés compartir esa pestaña con su audio. El micrófono captura tu voz.
3. **En la reunión.** Cada intervalo Roomie transcribe y analiza lo escuchado, y suma globos. La barra de abajo muestra cuánto falta para el próximo análisis. Podés escribirle preguntas («¿qué le pregunto sobre costos?»), pausar la escucha y retomarla.
4. **Cerrar reunión** (menú Reunión). Roomie escribe el resumen y las preguntas abiertas, reescribe el criterio del proyecto y la arquitectura (`architecture.txt`).

La pestaña de Roomie en la PC tiene que quedar abierta mientras dura la reunión (puede estar en segundo plano). Si dejás de compartir, la reunión sigue abierta y podés volver a compartir desde Reunión › Compartir audio.

## Charlar sin reunión

Roomie está disponible siempre, con o sin reunión. Escribile en la caja de abajo y responde desde la memoria del proyecto elegido: criterio, arquitectura, notas, resúmenes de las últimas reuniones (hasta 10), el final de la última transcripción y lo que vienen charlando. Si algo no está ahí, lo dice.

- El proyecto se elige arriba a la derecha (o en Archivo › Abrir proyecto). Roomie recuerda el último, también al reiniciar. Sin ningún proyecto, la charla va a `general`.
- La charla es la misma en la PC y en el celular, y queda en `projects/<proyecto>/chats/`.
- Con una reunión en curso, lo que preguntes va a las notas de la reunión, como siempre.
- La charla **lee** la memoria pero no la modifica: el criterio y la arquitectura se reescriben solo al cerrar una reunión. Para que Roomie recuerde un dato que le contaste, agregalo en Ver › Criterio.

## Idioma

En la bienvenida, **Idioma** cambia Roomie entero entre español (*Spanish*) e inglés (*English*):

- La interfaz: menús, ventanas, avisos y errores.
- Lo que escribe Roomie: los globos, las respuestas, el resumen, el criterio y la arquitectura (se le habla al modelo en ese idioma).
- Los archivos nuevos de `projects/`: los rótulos de las notas (`QUESTION`, `== Summary ==`…) y las plantillas de un proyecto nuevo. Roomie lee notas en cualquiera de los dos idiomas, así que un proyecto puede tener reuniones en ambos.
- La transcripción: la voz se transcribe en el idioma elegido, salvo que `ROOMIE_IDIOMA` fije otro en `.env`.

El idioma es uno solo para la PC y el celular, y queda guardado (`_seguridad/preferencias.json`) para la próxima vez. Si cambia en plena reunión, lo nuevo sale en el idioma nuevo; lo ya escrito queda como estaba.

Los scripts de `deploy/` y los mensajes de la consola siguen en español.

## La memoria (`projects/`)

```
projects/banco/
├── architecture/
│   ├── architecture.txt           # framework y stack; Roomie lo reescribe al cerrar cada reunión
│   ├── historial/                 # versiones anteriores de architecture.txt
│   └── (otras notas de texto que quieras sumar)
├── meeting_notes/
│   ├── meeting_10-12-2026.txt     # lo que dijo Roomie, con hora, y el resumen final
│   └── meeting_11-12-2026.txt     # (dos reuniones el mismo día: meeting_11-12-2026_2.txt)
├── judgement/
│   ├── judgement.txt              # el criterio acumulado del proyecto
│   └── historial/                 # versiones anteriores del criterio
├── transcripts/                   # lo que se escuchó en cada reunión
├── notes/                         # notas libres que quieras sumar
└── chats/                         # lo que charlaron fuera de las reuniones (chat_10-12-2026.txt)
```

Todo es texto plano y se puede editar a mano. En cada análisis Roomie lee el criterio, la arquitectura (`architecture.txt` y los demás `.txt`, `.md`, etc. de `architecture/`; las imágenes y los `.drawio` se ignoran), las notas y el resumen de las últimas reuniones.

- **El criterio** se puede editar también desde Ver › Criterio. Al cerrar cada reunión Roomie lo reescribe conservando lo que agregaste a mano, y guarda la versión anterior en `historial/`.
- **La arquitectura** (`architecture/architecture.txt`) define el framework y el stack del proyecto, en texto con tres secciones: *Framework*, *Stack* y *Flujo*. Al crear el proyecto queda una plantilla para completar a mano si ya los conocés. Se edita también desde Ver › Arquitectura. Al cerrar cada reunión Roomie lo reescribe con lo nuevo, conservando lo que agregaste a mano, y guarda la versión anterior en `architecture/historial/`. No hace falta un diagrama.

## Seguridad y privacidad

- En la PC no pide clave; desde otro dispositivo, sí. La clave se guarda derivada con scrypt; la sesión va en una cookie `HttpOnly`, `Secure` y `SameSite=Strict`. Cinco claves erradas seguidas bloquean los intentos.
- El servidor no acepta conexiones de la red local ni pedidos de otros sitios web, y la pantalla tiene una política de contenido estricta.
- `projects/`, `_seguridad/` y `.env` no se versionan.
- **El audio no sale de la PC, pero su transcripción se envía a Experiential Labs (nunca imágenes de la pantalla).** Antes de usar Roomie en reuniones con clientes, revisá que el acuerdo de confidencialidad lo permita y qué hace Experiential con los datos del plan gratuito.

## Modo simulado

Para ver la interfaz sin gastar cupo, poné `ROOMIE_LLM=simulado` en `.env`: Roomie muestra globos de ejemplo y arma un resumen y una arquitectura de prueba, en el idioma elegido.

## Pruebas

En la carpeta del repositorio, con el entorno ya creado:

```powershell
.venv\Scripts\python -m pytest      # Windows
```

```bash
.venv/bin/python -m pytest          # Linux y macOS
```

## Límites conocidos

- La captura funciona en Chrome o Edge de escritorio. Firefox no comparte el audio del sistema.
- Si compartís una ventana (y no la pantalla entera o una pestaña), Windows no entrega su audio: Roomie solo escucha tu micrófono, y te avisa.
- En macOS y Linux, el audio del sistema al compartir la pantalla entera depende de la versión del sistema y del navegador (en macOS, 14.2 o superior con un Chrome reciente). Lo más seguro es tener la reunión en una pestaña (Meet, Teams web, Zoom web) y compartir esa pestaña con su audio.
- El arranque automático al iniciar sesión solo está para Windows (`deploy/windows/3-arrancar-con-windows.ps1`). En Linux y macOS, Roomie corre mientras la terminal del script esté abierta.
- Una reunión a la vez. Si se reinicia Roomie en plena reunión, lo anotado queda en los archivos, pero hay que empezar una reunión nueva.
- Si el modelo falla al cerrar, la reunión queda cerrada sin consolidar: Reunión › Reintentar cierre.
