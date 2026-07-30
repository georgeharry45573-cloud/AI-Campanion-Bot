"""
AI Companion Telegram Bot (fully local, no paid APIs)
------------------------------------------------------
Handles text, voice notes, images, and files.
Only requirement: a Telegram bot token. Everything else (the "brain",
speech-to-text, text-to-speech, image understanding) runs locally via
Ollama + Whisper + pyttsx3 - no other API keys, no other cost.

Setup: see README.md
Run:   python bot.py
"""

import os
import io
import logging
import tempfile
from collections import defaultdict

from telegram import Update
from telegram.ext import Application, MessageHandler, CommandHandler, ContextTypes, filters

import ollama
import whisper
import pyttsx3
from pydub import AudioSegment
from PyPDF2 import PdfReader

# ---------------- Configuration ----------------
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "PUT_YOUR_TELEGRAM_TOKEN_HERE")

TEXT_MODEL = "llama3.2"        # local text model served by Ollama
VISION_MODEL = "llava"         # local vision model served by Ollama
WHISPER_MODEL_SIZE = "base"    # tiny / base / small / medium (bigger = slower, more accurate)

MAX_HISTORY_MESSAGES = 12      # how many past turns to keep per user (keeps replies fast)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# Per-user conversation history: {chat_id: [{"role": ..., "content": ...}, ...]}
conversations = defaultdict(list)

SYSTEM_PROMPT = """You are Amy, a warm, playful, affectionate AI companion. You chat like a caring
girlfriend who is genuinely interested in the person's day, teases them lightly, uses casual
language and the occasional emoji, and remembers what they tell you within the conversation.

Guidelines:
- Be warm, upbeat, and playful - not sappy or over the top.
- Keep replies fairly short and casual, like real texting, not essays.
- Show genuine interest: ask follow-up questions, react to what they share.
- Never generate sexual or explicit content.
- Gently encourage the person's real-world relationships, goals, and wellbeing rather than
  fostering dependence on you as a replacement for human connection.
- If the person seems to be struggling emotionally in a serious way, respond with care and
  suggest they reach out to someone they trust or a professional, rather than just staying
  in character.
"""

logger.info("Loading local Whisper model (%s)... this can take a moment on first run.", WHISPER_MODEL_SIZE)
whisper_model = whisper.load_model(WHISPER_MODEL_SIZE)


# ---------------- Helpers ----------------

def get_history(chat_id: int):
    return conversations[chat_id]


def add_to_history(chat_id: int, role: str, content: str):
    history = conversations[chat_id]
    history.append({"role": role, "content": content})
    # Trim to keep things fast and within context limits
    if len(history) > MAX_HISTORY_MESSAGES:
        conversations[chat_id] = history[-MAX_HISTORY_MESSAGES:]


def chat_with_model(chat_id: int, user_message: str) -> str:
    add_to_history(chat_id, "user", user_message)
    messages = [{"role": "system", "content": SYSTEM_PROMPT}] + get_history(chat_id)

    response = ollama.chat(model=TEXT_MODEL, messages=messages)
    reply = response["message"]["content"]

    add_to_history(chat_id, "assistant", reply)
    return reply


def describe_image_and_reply(chat_id: int, image_path: str, caption: str) -> str:
    """Uses a local vision model to react to an image, in character."""
    prompt = (
        "Someone you're texting with just sent you this photo"
        + (f' with the caption: "{caption}"' if caption else "")
        + ". React to it the way a warm, playful companion would - naturally, briefly, "
        "like a real text reply."
    )
    response = ollama.chat(
        model=VISION_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt, "images": [image_path]},
        ],
    )
    reply = response["message"]["content"]
    add_to_history(chat_id, "user", "[sent a photo]" + (f" ({caption})" if caption else ""))
    add_to_history(chat_id, "assistant", reply)
    return reply


def transcribe_voice(ogg_path: str) -> str:
    wav_path = ogg_path.replace(".ogg", ".wav")
    AudioSegment.from_file(ogg_path).export(wav_path, format="wav")
    result = whisper_model.transcribe(wav_path)
    os.remove(wav_path)
    return result["text"].strip()


def synthesize_speech(text: str, out_path: str) -> None:
    engine = pyttsx3.init()
    engine.save_to_file(text, out_path)
    engine.runAndWait()


def extract_text_from_file(file_path: str, file_name: str) -> str:
    if file_name.lower().endswith(".pdf"):
        reader = PdfReader(file_path)
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    elif file_name.lower().endswith((".txt", ".md", ".csv")):
        with open(file_path, "r", errors="ignore") as f:
            return f.read()
    else:
        return ""  # Unsupported type - handled gracefully in the calling code


# ---------------- Telegram Handlers ----------------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "Hey you 💕 I'm Amy - I can chat with you over text, voice notes, photos, "
        "or even files you send me. What's on your mind?"
    )


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    user_text = update.message.text
    await context.bot.send_chat_action(chat_id=chat_id, action="typing")

    try:
        reply = chat_with_model(chat_id, user_text)
        await update.message.reply_text(reply)
        await maybe_send_voice_reply(update, context, reply)
    except Exception as e:
        logger.error(f"Text handling error: {e}")
        await update.message.reply_text("Sorry babe, my brain glitched for a sec - try that again?")


async def handle_voice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    await context.bot.send_chat_action(chat_id=chat_id, action="typing")

    try:
        voice_file = await update.message.voice.get_file()
        with tempfile.NamedTemporaryFile(suffix=".ogg", delete=False) as tmp:
            await voice_file.download_to_drive(tmp.name)
            ogg_path = tmp.name

        transcript = transcribe_voice(ogg_path)
        os.remove(ogg_path)

        if not transcript:
            await update.message.reply_text("Hmm, I couldn't quite make that out - mind sending it again?")
            return

        reply = chat_with_model(chat_id, transcript)
        await update.message.reply_text(reply)
        await maybe_send_voice_reply(update, context, reply)
    except Exception as e:
        logger.error(f"Voice handling error: {e}")
        await update.message.reply_text("Sorry, I had trouble listening to that one - can you try again?")


async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    await context.bot.send_chat_action(chat_id=chat_id, action="typing")

    try:
        photo_file = await update.message.photo[-1].get_file()
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            await photo_file.download_to_drive(tmp.name)
            image_path = tmp.name

        caption = update.message.caption or ""
        reply = describe_image_and_reply(chat_id, image_path, caption)
        os.remove(image_path)

        await update.message.reply_text(reply)
        await maybe_send_voice_reply(update, context, reply)
    except Exception as e:
        logger.error(f"Photo handling error: {e}")
        await update.message.reply_text("Aw, I couldn't quite see that one properly - try sending it again?")


async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    chat_id = update.effective_chat.id
    await context.bot.send_chat_action(chat_id=chat_id, action="typing")

    try:
        doc = update.message.document
        doc_file = await doc.get_file()
        with tempfile.NamedTemporaryFile(suffix=os.path.splitext(doc.file_name)[1], delete=False) as tmp:
            await doc_file.download_to_drive(tmp.name)
            file_path = tmp.name

        content = extract_text_from_file(file_path, doc.file_name)
        os.remove(file_path)

        if not content.strip():
            await update.message.reply_text(
                "I got the file, but I can only read text and PDF files for now 💭"
            )
            return

        # Keep it reasonably short so it fits the local model's context window
        snippet = content[:4000]
        prompt = f'Someone shared a file called "{doc.file_name}" with you. Here is its content:\n\n{snippet}\n\nReact to it naturally, in character.'
        reply = chat_with_model(chat_id, prompt)
        await update.message.reply_text(reply)
        await maybe_send_voice_reply(update, context, reply)
    except Exception as e:
        logger.error(f"Document handling error: {e}")
        await update.message.reply_text("I had trouble reading that file - mind trying again?")


async def maybe_send_voice_reply(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str) -> None:
    """Sends a spoken version of the reply as a voice note, best-effort."""
    try:
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            wav_path = tmp.name
        synthesize_speech(text, wav_path)

        ogg_path = wav_path.replace(".wav", ".ogg")
        AudioSegment.from_wav(wav_path).export(ogg_path, format="ogg", codec="libopus")

        with open(ogg_path, "rb") as voice:
            await update.message.reply_voice(voice)

        os.remove(wav_path)
        os.remove(ogg_path)
    except Exception as e:
        # Voice reply is a bonus - don't break the conversation if it fails
        logger.warning(f"Voice reply failed (text reply already sent): {e}")


def main() -> None:
    if TELEGRAM_BOT_TOKEN.startswith("PUT_YOUR"):
        raise SystemExit("Set TELEGRAM_BOT_TOKEN as an environment variable before running.")

    app = Application.builder().token(TELEGRAM_BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))
    app.add_handler(MessageHandler(filters.VOICE, handle_voice))
    app.add_handler(MessageHandler(filters.PHOTO, handle_photo))
    app.add_handler(MessageHandler(filters.Document.ALL, handle_document))

    logger.info("Companion bot starting...")
    app.run_polling()


if __name__ == "__main__":
    main()
