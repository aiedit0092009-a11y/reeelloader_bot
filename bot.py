import asyncio
import logging
import os
import re
import tempfile
from pathlib import Path

import imageio_ffmpeg
import yt_dlp
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
# httpx INFO loglari tokenni ko'rsatib qo'yadi
logging.getLogger("httpx").setLevel(logging.WARNING)

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
LINK = re.compile(r"https?://(?:www\.)?instagram\.com/(?:[\w.]+/)?(?:reel|reels|p)/[\w-]+")
MAX_BYTES = 50 * 1024 * 1024  # Telegram botlari uchun yuklash chegarasi
slots = asyncio.Semaphore(2)  # 256 MB xotira uchun bir vaqtda 2 ta


def download(url: str, folder: str) -> Path:
    options = {
        # eng yuqori sifatli video va ovozni alohida olib birlashtiradi
        "format": "bv*+ba/b",
        "format_sort": ["res", "vcodec:h264", "br", "acodec:m4a"],
        "merge_output_format": "mp4",
        "ffmpeg_location": imageio_ffmpeg.get_ffmpeg_exe(),
        "outtmpl": f"{folder}/%(id)s.%(ext)s",
        "noplaylist": True,
        "playlist_items": "1",
        "quiet": True,
        "socket_timeout": 30,
    }
    with yt_dlp.YoutubeDL(options) as ydl:
        ydl.download([url])
    files = list(Path(folder).glob("*.mp4"))
    if not files:
        raise RuntimeError("video topilmadi")
    return files[0]


async def start(update: Update, context):
    await update.message.reply_text("Salom! Instagram Reels havolasini yuboring, videosini tashlab beraman.")


async def handle(update: Update, context):
    match = LINK.search(update.message.text)
    if not match:
        await update.message.reply_text("Instagram Reels havolasini yuboring.")
        return
    status = await update.message.reply_text("Yuklanmoqda...")
    try:
        async with slots:
            with tempfile.TemporaryDirectory() as folder:
                path = await asyncio.to_thread(download, match.group(0), folder)
                if path.stat().st_size > MAX_BYTES:
                    await status.edit_text("Video 50 MB dan katta, yubora olmayman.")
                    return
                with path.open("rb") as video:
                    await update.message.reply_video(video, supports_streaming=True, write_timeout=120)
        await status.delete()
    except Exception:
        logging.exception("Yuklab bo'lmadi: %s", match.group(0))
        await status.edit_text("Yuklab bo'lmadi. Video yopiq profilda bo'lishi yoki Instagram vaqtincha cheklagan bo'lishi mumkin.")


def main():
    app = Application.builder().token(TOKEN).concurrent_updates(True).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle))
    app.run_polling()


if __name__ == "__main__":
    main()
