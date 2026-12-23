# Roomie

**English** | [Español](README.es.md)

A senior data engineer teammate who joins you in meetings. Roomie listens to the meeting (the audio is transcribed on your PC) and leaves you bubbles with **questions** to ask, key **facts**, **conclusions** and **alerts**. Its focus is on decisions (volumes, costs, data owners, risks, trade-offs), not the stack.

What it learns is kept in one folder per project: notes from each meeting, its accumulated judgement, and the architecture (framework and stack) in a text file. In the next meeting of the same project, it reads all of it again.

The PC and the phone show the same meeting live: they are not separate sessions.

And you don't need a meeting to talk to it: at any time, from the PC or the phone, [ask it about a project](#chat-without-a-meeting) and it answers with what it has learned so far.

Roomie works in English or Spanish: you choose on the welcome screen (see [Language](#language)).

## Structure

```
roomie/
├── backend/
│   ├── api.py          # FastAPI API + live events (Server-Sent Events)
│   ├── sala.py         # the shared meeting room: fragment queue, state, event bus
│   ├── cerebro.py      # Roomie's persona, meeting types, requests to the model
│   ├── llm.py          # Experiential Labs (GPT-6 Luna) and a simulated mode
│   ├── transcripcion.py # speech to text on the PC (faster-whisper)
│   ├── proyectos.py    # the memory on disk (projects/)
│   ├── seguridad.py    # password, sessions and attempt throttling
│   ├── idiomas.py      # messages in Spanish and English, and the room's language
│   └── config.py       # .env
├── web/                # the screen (HTML, CSS and JS, no dependencies)
│   ├── app.js          # live state, bubbles, menus and start screen
│   ├── textos.js       # every on-screen text, in Spanish and English
│   ├── captura.js      # meeting audio + microphone -> WAV fragments
│   └── pcm-worklet.js  # mixes and downsamples the audio to 16 kHz
├── deploy/
│   ├── windows/        # password, phone publishing and start with Windows
│   ├── linux/          # start Roomie, password and phone publishing
│   └── macos/          # start Roomie, password and phone publishing
├── projects/           # Roomie's memory (created when you use it; not versioned)
├── sketch/             # the original sketches
├── tests/
└── iniciar-roomie.bat  # start Roomie on Windows
```

The code is written in Spanish (names of files, functions and folders). The repository ships with no data: no projects, notes, passwords or `.env`. All of that is created on your machine as you use Roomie and stays out of git.

## Step-by-step installation

Steps 1 and 2 are enough to use Roomie on your computer. Step 3 is optional: it lets you follow the same meeting, live, from your phone.

### Requirements

- **Python 3.12** (on Linux and macOS 3.10 or later works, although 3.12 is recommended). On Windows, install it from [python.org](https://www.python.org/downloads/) with the *Python Launcher* (`py`), which is checked by default.
- **Desktop Chrome or Edge**, to capture the meeting's audio.
- **An Experiential Labs API key**, the model that analyzes the meeting. Without a key you can try the interface in [simulated mode](#simulated-mode).
- **Git** (optional): you can also download the repository as a ZIP.
- About 2 GB free: the Python environment plus the speech model, which is downloaded the first time.

### 1. Download Roomie

With Git:

```bash
git clone https://github.com/sebaezequiel/roomie.git
cd roomie
```

Without Git: on the repository page, **Code › Download ZIP**, and unzip it wherever you like (for example, in `Documents\roomie`). Use a folder that isn't synced with OneDrive, iCloud or Dropbox: Roomie writes the memory of your meetings there.

To update later: `git pull` inside the folder (your projects, your `.env` and your password are left untouched).

### 2. Start Roomie on your computer

The first time, the script creates the virtual environment (`.venv`), installs the dependencies (a few minutes) and creates `roomie/.env` from `.env.example`. Fill in `EXPERIENTIAL_API_KEY` in that file, save it and run the script again: Roomie opens in the browser at `http://127.0.0.1:8020`.

**Windows**: double-click `iniciar-roomie.bat` (or, from a terminal in the repository folder):

```powershell
.\iniciar-roomie.bat
```

The black window is Roomie: leave it open while you use it. If you'd rather have it start on its own, without a window, when you sign in, also run:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\deploy\windows\3-arrancar-con-windows.ps1
```

Roomie keeps running in the background and its messages go to `_registro\roomie.log`. Run it again after updating the code or the `.env` (it restarts Roomie); with `-Quitar` it stops starting on its own.

**Linux**:

```bash
bash deploy/linux/iniciar-roomie.sh
```

On Debian/Ubuntu, if the virtual environment module is missing: `sudo apt install python3-venv`.

**macOS**: double-click `deploy/macos/iniciar-roomie.command` (it opens in Terminal), or:

```bash
bash deploy/macos/iniciar-roomie.command
```

If macOS blocks the double-click because the file was downloaded, use the command above, or right-click › Open.

On Linux and macOS, `Ctrl+C` in the terminal closes Roomie.

**With this, Roomie already works on your computer.** The first meeting takes a little longer to start because it downloads the speech model (see below). Continue with [Usage](#usage).

### 3. (Optional) Mobile version

The phone shows the same meeting as the computer, live: the same bubbles, and from there you can ask questions (with or without a meeting in progress), pause or close the meeting. Audio capture always happens on the computer, so Roomie has to be open there.

Roomie is never exposed to the internet or to your local network: it only listens on `127.0.0.1` and is published on your private [Tailscale](https://tailscale.com) network, with HTTPS and its own password. Only the devices on your Tailscale account can reach the address.

**Prerequisite: a Tailscale account** (the personal plan is free).

1. Create the account at [login.tailscale.com](https://login.tailscale.com/start) (you can sign in with Google, Microsoft, GitHub or Apple).
2. Install Tailscale on the computer where Roomie runs and sign in with that account:
   - Windows: [tailscale.com/download/windows](https://tailscale.com/download/windows) or `winget install tailscale.tailscale`.
   - macOS: [tailscale.com/download/mac](https://tailscale.com/download/mac).
   - Linux: `curl -fsSL https://tailscale.com/install.sh | sh` and then `sudo tailscale up`.
3. Install the Tailscale app on your phone (Play Store or App Store) and sign in with **the same account**. Both must appear in [the Tailscale console](https://login.tailscale.com/admin/machines).
4. In the console, under [DNS](https://login.tailscale.com/admin/dns), check that **MagicDNS** is on and turn on **HTTPS Certificates**. Without this, publishing fails.

**Publish Roomie** (with Roomie open on the computer). The first script asks for the password to sign in from the phone; the second publishes Roomie and prints its address, something like `https://your-pc.your-network.ts.net:10000`. The scripts' messages are in Spanish.

Windows (PowerShell, in the repository folder):

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\deploy\windows\1-crear-clave.ps1
.\deploy\windows\2-publicar-celular.ps1
```

If Tailscale answers *access denied*, open PowerShell as administrator.

Linux (`tailscale serve` may need `sudo`; the script retries on its own):

```bash
bash deploy/linux/1-crear-clave.sh
bash deploy/linux/2-publicar-celular.sh
```

macOS:

```bash
bash deploy/macos/1-crear-clave.sh
bash deploy/macos/2-publicar-celular.sh
```

**On the phone**, with Tailscale connected, open that address in the browser and enter the password. From the browser menu, *Add to home screen* keeps it as an app. Publishing survives restarting the computer; to remove it: `tailscale serve --https=10000 off`. To change the password, run the password script again (it closes every open session).

Roomie uses Tailscale's HTTPS port **10000** so as not to clash with other services you may already have published.

### Configuration (`.env`)

| Variable | What for | Default |
|---|---|---|
| `EXPERIENTIAL_API_KEY` | Experiential Labs key | (required) |
| `EXPERIENTIAL_MODEL` | Main model | `gpt-6-luna:free` |
| `EXPERIENTIAL_MODEL_RESPALDO` | Used if the main model is unavailable (quota, network, server). Empty: no fallback | (empty) |
| `ROOMIE_WHISPER_MODEL` | Local speech model: `tiny`, `base`, `small`, `medium`… (bigger = more accurate and slower) | `small` |
| `ROOMIE_IDIOMA` | Speech language. Empty: the one chosen in Roomie. To pin another: `es`, `en`, `pt`… or `auto` | (empty) |
| `ROOMIE_INTERVALO_VALOR` | How often it analyzes: the number… | `60` |
| `ROOMIE_INTERVALO_UNIDAD` | …and the unit: `s` (seconds) or `m` (minutes) | `s` |
| `ROOMIE_LLM` | `simulado` shows sample bubbles without calling the model | `experiential` |
| `ROOMIE_PROYECTOS` | Memory folder | `projects` |

The interval ranges from 15 s to 15 min. For example, `2` + `m` analyzes every two minutes. Each analysis is one request to the model (about 60 per hour at 60 s); if there was no speech, no request is made. Experiential's free plan has a per-minute and per-day cap: the default interval leaves plenty of room, but a very short interval can exhaust it.

**The audio is transcribed on your PC.** Experiential's models don't listen to audio, so Roomie turns it into text with faster-whisper and only sends the text to the model. The first time it downloads the speech model (`small`: about 500 MB) and it may take a few minutes; after that it works offline. The transcription doesn't tell who is speaking.

**Roomie works with audio only.** It doesn't look at the screen or read images or diagrams: that way every request is text only and uses much less API quota. The screen is shared only because that's how the browser delivers system audio; the image is never read or sent. If something is shown in the meeting, Roomie works with what is said about it.

## Usage

0. **Welcome.** When you open Roomie, the welcome screen shows two buttons: **Start Roomie** (for a meeting) and **Just ask a question** (goes straight to [the chat](#chat-without-a-meeting)). Below them is **Language** (*Spanish* or *English*). See [Language](#language).
1. **Start screen.** On the PC, Roomie asks for three optional details:
   - **Project**: if it already exists, Roomie says it recognizes it and uses its memory; if not, it creates the folder. Empty: uses `general`.
   - **Stage**:
     - *New*: the project is starting and we are part of it from the beginning. Roomie helps lay the foundations.
     - *Ongoing*: a project we have already been working on with Roomie. It leans on its memory, picks up the open questions and detects what changed. It can only be chosen if the project already exists, and in that case it is suggested automatically.
     - *Joining*: the project started without us and could be at any phase, almost at the start or close to the end. Roomie first figures out where it stands (what is decided, built or delivered, what's missing, deadlines) and then the reasons behind what was decided.
   - **Meeting**: first meeting, assessment, architecture, follow-up, costs and budget, or "Other" with free text.

   The stage and the type change what Roomie focuses on, and are written at the top of the meeting notes.
2. **Enter the room.** Only then does the browser ask what to share. Choose **Entire screen** and check **Share system audio**: the screen is shared only to get the audio (that's how it hears the others, also in desktop Teams or Zoom). If the meeting is in a tab (Meet, Teams web), you can share that tab with its audio. The microphone captures your voice.
3. **During the meeting.** Every interval Roomie transcribes and analyzes what it heard, and adds bubbles. The bar at the bottom shows how long until the next analysis. You can type questions to it ("what should I ask about costs?"), pause listening and resume it.
4. **Close meeting** (Meeting menu). Roomie writes the summary and the open questions, and rewrites the project's judgement and the architecture (`architecture.txt`).

Roomie's tab on the PC has to stay open for the whole meeting (it can be in the background). If you stop sharing, the meeting stays open and you can share again from Meeting › Share audio.

## Chat without a meeting

Roomie is always available, with or without a meeting. Type in the box at the bottom and it answers from the memory of the selected project: judgement, architecture, notes, summaries of the latest meetings (up to 10), the end of the last transcript and your conversation so far. If something isn't there, it says so.

- Pick the project at the top right (or File › Open project). Roomie remembers the last one, also after a restart. With no projects at all, the chat goes to `general`.
- The chat is the same on the PC and the phone, and is kept in `projects/<project>/chats/`.
- While a meeting is in progress, your questions go to the meeting notes, as before.
- The chat **reads** the memory but doesn't change it: judgement and architecture are only rewritten when a meeting closes. To make Roomie remember something you told it, add it in View › Judgement.

## Language

On the welcome screen, **Language** switches all of Roomie between English and Spanish:

- The interface: menus, windows, notices and errors.
- What Roomie writes: bubbles, answers, summary, judgement and architecture (the model is spoken to in that language).
- New files in `projects/`: the labels in the meeting notes (`QUESTION`, `== Summary ==`…) and the templates of a new project. Roomie reads notes in either language, so a project can have meetings in both.
- The transcription: speech is transcribed in the chosen language, unless `ROOMIE_IDIOMA` pins another one in `.env`.

There is a single language for the PC and the phone, and it is saved (`_seguridad/preferencias.json`) for next time. If it changes mid-meeting, new content comes out in the new language; what was already written stays as it was.

The `deploy/` scripts and the console messages remain in Spanish.

## The memory (`projects/`)

```
projects/bank/
├── architecture/
│   ├── architecture.txt           # framework and stack; Roomie rewrites it when each meeting closes
│   ├── historial/                 # previous versions of architecture.txt
│   └── (other text notes you want to add)
├── meeting_notes/
│   ├── meeting_10-12-2026.txt     # what Roomie said, with times, and the final summary
│   └── meeting_11-12-2026.txt     # (two meetings on the same day: meeting_11-12-2026_2.txt)
├── judgement/
│   ├── judgement.txt              # the project's accumulated judgement
│   └── historial/                 # previous versions of the judgement
├── transcripts/                   # what was heard in each meeting
├── notes/                         # free notes you want to add
└── chats/                         # what you chatted about outside meetings (chat_10-12-2026.txt)
```

Everything is plain text and can be edited by hand. In each analysis Roomie reads the judgement, the architecture (`architecture.txt` and the other `.txt`, `.md`, etc. in `architecture/`; images and `.drawio` files are ignored), the notes and the summary of the latest meetings.

- **The judgement** can also be edited from View › Judgement. When each meeting closes, Roomie rewrites it keeping what you added, and saves the previous version in `historial/`.
- **The architecture** (`architecture/architecture.txt`) defines the project's framework and stack, as text with three sections: *Framework*, *Stack* and *Flow*. When the project is created there is a template to fill in by hand if you already know them. It can also be edited from View › Architecture. When each meeting closes, Roomie rewrites it with what's new, keeping what you added by hand, and saves the previous version in `architecture/historial/`. No diagram is needed.

## Security and privacy

- On the PC it doesn't ask for a password; from any other device, it does. The password is stored derived with scrypt; the session goes in an `HttpOnly`, `Secure`, `SameSite=Strict` cookie. Five wrong passwords in a row block further attempts.
- The server doesn't accept connections from the local network or requests from other websites, and the page has a strict content security policy.
- `projects/`, `_seguridad/` and `.env` are not versioned.
- **The audio never leaves the PC, but its transcript is sent to Experiential Labs (never images of the screen).** Before using Roomie in client meetings, check that your confidentiality agreement allows it and what Experiential does with free-plan data.

## Simulated mode

To see the interface without spending quota, set `ROOMIE_LLM=simulado` in `.env`: Roomie shows sample bubbles and produces a test summary and architecture, in the chosen language.

## Tests

In the repository folder, with the environment already created:

```powershell
.venv\Scripts\python -m pytest      # Windows
```

```bash
.venv/bin/python -m pytest          # Linux and macOS
```

## Known limitations

- Capture works in desktop Chrome or Edge. Firefox doesn't share system audio.
- If you share a window (rather than the entire screen or a tab), Windows doesn't deliver its audio: Roomie only hears your microphone, and lets you know.
- On macOS and Linux, system audio when sharing the entire screen depends on the system and browser version (on macOS, 14.2 or later with a recent Chrome). The safest option is to have the meeting in a tab (Meet, Teams web, Zoom web) and share that tab with its audio.
- Automatic start at sign-in is only available on Windows (`deploy/windows/3-arrancar-con-windows.ps1`). On Linux and macOS, Roomie runs while the script's terminal is open.
- One meeting at a time. If Roomie restarts mid-meeting, what was noted stays in the files, but you have to start a new meeting.
- If the model fails when closing, the meeting is closed without being consolidated: Meeting › Retry closing.
