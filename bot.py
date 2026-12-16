import os
import logging
from threading import Thread
import requests
from flask import Flask
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

ADMIN_ID = int(os.environ.get("ADMIN_ID", "8707763476"))

app = Flask(__name__)

@app.route("/")
def health_check():
    return "Bot is alive and running!", 200

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port)

def is_image_nsfw(image_url):
    api_user = os.environ.get("SIGHTENGINE_USER")
    api_secret = os.environ.get("SIGHTENGINE_SECRET")

    if not api_user or not api_secret:
        logger.error("Sightengine API keys missing!")
        return False

    params = {
        "url": image_url,
        "models": "nudity-2.1",
        "api_user": api_user,
        "api_secret": api_secret,
    }

    try:
        response = requests.get(
            "https://api.sightengine.com/1.0/check.json",
            params=params,
            timeout=15,
        )
        data = response.json()

        if data.get("status") != "success":
            logger.error("API Error: %s", data)
            return False

        nudity = data.get("nudity", {})
        sexual_activity = nudity.get("sexual_activity", 0)
        sexual_display = nudity.get("sexual_display", 0)
        erotica = nudity.get("erotica", 0)

        return max(sexual_activity, sexual_display, erotica) > 0.60

    except Exception as e:
        logger.error("Request failed: %s", e)
        return False

async def start(update, context):
    await update.message.reply_text(
        "Bot चालू है! मुझे ग्रुप में Admin बनाएँ और Delete Messages की परमिशन दें।"
    )

async def handle_photo(update, context):
    message = update.message
    if not message or not message.photo:
        return

    # Admin की फ़ोटो को इग्नोर करें
    if message.from_user and message.from_user.id == ADMIN_ID:
        return

    try:
        photo_file = await message.photo[-1].get_file()
        image_url = photo_file.file_path

        if is_image_nsfw(image_url):
            await message.delete()
            user_name = message.from_user.mention_html()
            await context.bot.send_message(
                chat_id=message.chat_id,
                text=f"⚠️ {user_name}, ग्रुप में अश्लील फ़ोटो भेजना मना है!",
                parse_mode="HTML",
            )
    except Exception as e:
        logger.error("Photo handling error: %s", e)

def main():
    bot_token = os.environ.get("BOT_TOKEN")
    if not bot_token:
        raise RuntimeError("BOT_TOKEN missing in Environment Variables!")

    Thread(target=run_flask, daemon=True).start()

    application = Application.builder().token(bot_token).build()
    application.add_handler(CommandHandler("start", start))
    application.add_handler(MessageHandler(filters.PHOTO, handle_photo))

    logger.info("Starting Telegram Bot...")
    application.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
