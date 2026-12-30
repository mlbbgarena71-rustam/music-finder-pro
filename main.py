import os
import asyncio
import tempfile
import subprocess
import threading
import requests
import imageio_ffmpeg

from flask import Flask
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters
)

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
AUDD_TOKEN = os.getenv("AUDD_API_TOKEN")

web = Flask(__name__)

@web.route("/")
def home():
    return "MUSIC FINDER PRO is running!"

def keep_alive():
    from werkzeug.serving import make_server
    port = int(os.getenv("PORT", 10000))
    server = make_server("0.0.0.0", port, web)
    server.serve_forever()

def recognize_music(path):
    with open(path, "rb") as audio:
        response = requests.post(
            "https://api.audd.io/",
            data={
                "api_token": AUDD_TOKEN,
                "return": "spotify,apple_music"
            },
            files={"file": audio},
            timeout=60
        )

    return response.json()

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🎵 Салом! Ин MUSIC FINDER PRO аст.\n\n"
        "Видео ё аудиоро фирист, ман кӯшиш мекунам мусиқиро пайдо кунам."
    )

async def handle_media(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message

    media = message.video or message.audio or message.document

    if not media:
        return

    mime = getattr(media, "mime_type", "") or ""

    is_video = bool(message.video) or mime.startswith("video/")
    is_audio = bool(message.audio) or mime.startswith("audio/")

    if not (is_video or is_audio):
        await message.reply_text("Лутфан видео ё файли аудио фирист.")
        return

    if media.file_size and media.file_size > 20 * 1024 * 1024:
        await message.reply_text("Файл калон аст. Файли то 20 MB фирист.")
        return

    status = await message.reply_text("🔎 Мусиқиро меҷӯям...")

    try:
        with tempfile.TemporaryDirectory() as folder:
            original = os.path.join(folder, "input")
            audio_path = original

            telegram_file = await media.get_file()
            await telegram_file.download_to_drive(original)

            if is_video:
                audio_path = os.path.join(folder, "audio.mp3")
                ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()

                subprocess.run(
                    [
                        ffmpeg, "-y", "-i", original,
                        "-t", "90", "-vn",
                        "-ac", "1", "-ar", "44100",
                        "-b:a", "128k", audio_path
                    ],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=True,
                    timeout=120
                )

            result = await asyncio.to_thread(
                recognize_music, audio_path
            )

            if result.get("status") != "success":
                await status.edit_text("Хатогӣ дар ҷустуҷӯ. Баъдтар кӯшиш кун.")
                return

            song = result.get("result")

            if not song:
                await status.edit_text("😕 Мусиқиро пайдо карда натавонистам.")
                return

            title = song.get("title", "Номи номаълум")
            artist = song.get("artist", "Иҷрокунандаи номаълум")

            reply = f"🎵 Ном: {title}\n👤 Иҷрокунанда: {artist}"

            spotify = song.get("spotify", {}).get("external_urls", {}).get("spotify")
            apple = song.get("apple_music", {}).get("url")

            if spotify:
                reply += f"\n\n🎧 Spotify: {spotify}"
            elif apple:
                reply += f"\n\n🎧 Apple Music: {apple}"

            await status.edit_text(reply)

    except Exception:
        await status.edit_text(
            "⚠️ Мушкили техникӣ пайдо шуд. Бори дигар кӯшиш кун."
        )

async def main():
    if not BOT_TOKEN or not AUDD_TOKEN:
        raise RuntimeError("Bot tokens are missing")

    threading.Thread(target=keep_alive, daemon=True).start()

    bot = Application.builder().token(BOT_TOKEN).build()
    bot.add_handler(CommandHandler("start", start))
    bot.add_handler(
        MessageHandler(
            filters.VIDEO | filters.AUDIO | filters.Document.ALL,
            handle_media
        )
    )

    await bot.initialize()
    await bot.start()
    await bot.updater.start_polling()

    await asyncio.Event().wait()

if __name__ == "__main__":
    asyncio.run(main())
