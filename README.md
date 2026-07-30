# AI Companion Telegram Bot (Fully Local, Free)

Chats like a warm, playful companion. Understands text, voice notes, photos,
and files (txt/pdf). Replies with text AND a voice note.

**No API keys needed except your Telegram bot token.** The "brain," voice
understanding, and voice replies all run on your own computer for free.

## 1. Get a Telegram Bot Token (skip if you already have one)

1. Open Telegram, search for **@BotFather**
2. Send `/newbot`, pick a name and username
3. Save the token BotFather gives you

## 2. Install Ollama (runs the local AI model)

Download and install from **https://ollama.com** for your OS.

Then pull the two models this bot uses:

```bash
ollama pull llama3.2
ollama pull llava
```

- `llama3.2` handles regular conversation (~2GB download)
- `llava` handles understanding photos (~4.5GB download)

Leave Ollama running in the background (it usually starts automatically after install).

## 3. Install system dependencies

You need **ffmpeg** (for voice notes) and, on Linux, **espeak** (for text-to-speech):

**Mac:**
```bash
brew install ffmpeg
```

**Windows:**
Download ffmpeg from https://ffmpeg.org/download.html and add it to your PATH.
(pyttsx3 uses Windows' built-in voices, no extra install needed.)

**Linux:**
```bash
sudo apt install ffmpeg espeak
```

## 4. Install Python dependencies

```bash
pip install -r requirements.txt
```

The first run will also download a local Whisper speech-recognition model
automatically (~150MB for the default "base" size) — this happens once.

## 5. Set your Telegram token

Mac/Linux:
```bash
export TELEGRAM_BOT_TOKEN="your_telegram_token_here"
```

Windows (PowerShell):
```powershell
$env:TELEGRAM_BOT_TOKEN="your_telegram_token_here"
```

## 6. Run it

```bash
python bot.py
```

First startup takes a little longer (loading the Whisper model). After that,
open Telegram, find your bot, and start chatting — send it text, a voice
note, a photo, or a txt/pdf file.

## Notes on quality & performance

- **Speed**: local models are slower than cloud AI, especially on a laptop
  without a dedicated GPU. Expect a few seconds per reply, longer for
  images or voice.
- **Quality**: `llama3.2` and `llava` are solid free models, but replies
  won't be as sharp, in-character, or naturally worded as a paid model like
  Claude or GPT-4. If that ever feels limiting, this bot can be swapped to
  use the Anthropic API later fairly easily — the conversation logic is all
  in `chat_with_model()` in `bot.py`.
- **Voice replies**: `pyttsx3` uses your OS's built-in voices, which sound
  noticeably robotic compared to paid options like ElevenLabs. It's free
  and fully offline, though.
- **Memory**: this bot only remembers the current conversation while it's
  running (last ~12 messages per person) — it won't recall past sessions
  after a restart.
- **Uptime**: like the earlier bot, this only responds while `bot.py` is
  actively running on your machine. For 24/7 availability you'd eventually
  want to run it on a server that stays on.
