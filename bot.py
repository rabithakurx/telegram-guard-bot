import os
import re
import asyncio
import logging
import requests
from flask import Flask
from threading import Thread
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    filters,
    ContextTypes,
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.environ.get("BOT_TOKEN")
ADMIN_ID = int(os.environ.get("ADMIN_ID", "0"))
SIGHTENGINE_USER = os.environ.get("SIGHTENGINE_USER")
SIGHTENGINE_SECRET = os.environ.get("SIGHTENGINE_SECRET")

CONFIG = {
    "threshold": 0.70,
    "enabled": True,
    "deleted_count": 0,
}

flask_app = Flask(__name__)

@flask_app.route("/")
def home():
    return "NSFW Guard Bot is Live & Running!"

def run_flask():
    port = int(os.environ.get("PORT", 10000))
    flask_app.run(host="0.0.0.0", port=port)

async def auto_delete_messages(context: ContextTypes.DEFAULT_TYPE, chat_id: int, message_ids: list, delay: int = 10):
    await asyncio.sleep(delay)
    for msg_id in message_ids:
        try:
            await context.bot.delete_message(chat_id=chat_id, message_id=msg_id)
        except Exception:
            pass

def schedule_cleanup(update: Update, context: ContextTypes.DEFAULT_TYPE, bot_msg_id: int, delay: int = 10):
    if update.effective_chat.type in ["group", "supergroup"]:
        msg_ids = [update.message.message_id, bot_msg_id]
        asyncio.create_task(auto_delete_messages(context, update.effective_chat.id, msg_ids, delay))

async def is_user_admin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    user_id = update.effective_user.id
    if user_id == ADMIN_ID:
        return True
    if update.effective_chat.type in ["group", "supergroup"]:
        member = await context.bot.get_chat_member(update.effective_chat.id, user_id)
        return member.status in ["administrator", "creator"]
    return False

async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    bot_username = context.bot.username
    keyboard = [
        [InlineKeyboardButton("➕ Add Me To Your Group", url=f"https://t.me/{bot_username}?startgroup=true")],
        [
            InlineKeyboardButton("📊 Status", callback_data="btn_status"),
            InlineKeyboardButton("📖 Commands", callback_data="btn_help"),
        ],
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    text = (
        "🛡️ **NSFW Guard Bot Active**\n\n"
        f"• **Guard:** {'ON ✅' if CONFIG['enabled'] else 'OFF ❌'}\n"
        f"• **Threshold:** `{CONFIG['threshold']:.2f}`\n"
        "• **Auto-Delete:** `10 sec`\n\n"
        "**Quick Commands:**\n"
        "`/nsfw 0.70` — Threshold set karein\n"
        "`/nsfw on` / `off` — Guard chalu/band karein"
    )
    sent = await update.message.reply_text(text, parse_mode="Markdown", reply_markup=reply_markup)
    schedule_cleanup(update, context, sent.message_id, delay=10)

async def status_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "📊 **Bot Status**\n\n"
        f"• **Guard:** {'ON ✅' if CONFIG['enabled'] else 'OFF ❌'}\n"
        f"• **Threshold:** `{CONFIG['threshold']:.2f}`\n"
        f"• **Blocked Media:** `{CONFIG['deleted_count']}`"
    )
    sent = await update.message.reply_text(text, parse_mode="Markdown")
    schedule_cleanup(update, context, sent.message_id, delay=10)

async def process_nsfw_arg(update: Update, context: ContextTypes.DEFAULT_TYPE, arg: str):
    if not await is_user_admin(update, context):
        sent = await update.message.reply_text("❌ Sirf Admins hi ye change kar sakte hain.")
        schedule_cleanup(update, context, sent.message_id, delay=10)
        return

    arg = arg.strip().lower()

    if not arg:
        text = (
            f"🛡️ **NSFW Guard:** {'ON ✅' if CONFIG['enabled'] else 'OFF ❌'}\n"
            f"🎯 **Threshold:** `{CONFIG['threshold']:.2f}`\n\n"
            "Change karne ke liye likhein: `/nsfw 0.70` ya `/nsfw off`"
        )
        sent = await update.message.reply_text(text, parse_mode="Markdown")
        schedule_cleanup(update, context, sent.message_id, delay=10)
        return

    if arg in ["on", "off"]:
        CONFIG["enabled"] = (arg == "on")
        sent = await update.message.reply_text(
            f"🛡️ NSFW Guard ab **{'ON ✅' if CONFIG['enabled'] else 'OFF ❌'}** hai.",
            parse_mode="Markdown",
        )
        schedule_cleanup(update, context, sent.message_id, delay=10)
        return

    try:
        val = float(arg)
        if 0.10 <= val <= 0.99:
            CONFIG["threshold"] = val
            sent = await update.message.reply_text(f"✅ NSFW Threshold set: `{val:.2f}`", parse_mode="Markdown")
        else:
            sent = await update.message.reply_text("⚠️ Value `0.10` se `0.99` ke beech rakhein.", parse_mode="Markdown")
    except ValueError:
        sent = await update.message.reply_text("⚠️ Sahi format: `/nsfw 0.70` ya `/nsfw off`", parse_mode="Markdown")

    schedule_cleanup(update, context, sent.message_id, delay=10)

async def nsfw_slash_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    arg = " ".join(context.args) if context.args else ""
    await process_nsfw_arg(update, context, arg)

async def nsfw_text_trigger(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return
    text = update.message.text.strip()
    match = re.match(r"^nsfw(?:\s+(.+))?$", text, re.IGNORECASE)
    if match:
        arg = match.group(1) or ""
        await process_nsfw_arg(update, context, arg)

async def button_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if query.data == "btn_status":
        text = (
            "📊 **Bot Status**\n\n"
            f"• **Guard:** {'ON ✅' if CONFIG['enabled'] else 'OFF ❌'}\n"
            f"• **Threshold:** `{CONFIG['threshold']:.2f}`\n"
            f"• **Blocked Media:** `{CONFIG['deleted_count']}`"
        )
        await query.edit_message_text(text, parse_mode="Markdown")
    elif query.data == "btn_help":
        text = (
            "📖 **Short Commands**\n\n"
            "• `/nsfw 0.70` (ya `nsfw 0.70`) — Strictness set karein\n"
            "• `/nsfw on` / `off` — Guard chalu/band karein\n"
            "• `/status` — Blocked media count dekhein"
        )
        await query.edit_message_text(text, parse_mode="Markdown")

def check_nsfw_sightengine(image_url: str) -> float:
    params = {
        "url": image_url,
        "models": "nudity-2.1",
        "api_user": SIGHTENGINE_USER,
        "api_secret": SIGHTENGINE_SECRET,
    }
    response = requests.get("https://api.sightengine.com/1.0/check.json", params=params, timeout=15)
    data = response.json()
    if data.get("status") == "success":
        nudity = data.get("nudity", {})
        scores = [
            nudity.get("sexual_activity", 0),
            nudity.get("sexual_display", 0),
            nudity.get("erotica", 0),
            nudity.get("very_suggestive", 0),
        ]
        return max(scores)
    return 0.0

async def handle_media(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not CONFIG["enabled"] or not update.message:
        return

    if update.effective_user and update.effective_user.id == ADMIN_ID:
        return

    file_id = None
    if update.message.photo:
        file_id = update.message.photo[-1].file_id
    elif update.message.sticker and not update.message.sticker.is_animated and not update.message.sticker.is_video:
        file_id = update.message.sticker.file_id

    if not file_id:
        return

    try:
        tg_file = await context.bot.get_file(file_id)
        score = await asyncio.to_thread(check_nsfw_sightengine, tg_file.file_path)

        if score >= CONFIG["threshold"]:
            await update.message.delete()
            CONFIG["deleted_count"] += 1
            user_mention = update.effective_user.mention_markdown()
            warn = await context.bot.send_message(
                chat_id=update.effective_chat.id,
                text=f"🚫 {user_mention}, explicit media is group mein allowed nahi hai.",
                parse_mode="Markdown",
            )
            asyncio.create_task(auto_delete_messages(context, update.effective_chat.id, [warn.message_id], delay=10))
    except Exception as e:
        logger.error(f"Media check error: {e}")

def main():
    Thread(target=run_flask, daemon=True).start()

    app = Application.builder().token(BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("status", status_cmd))
    app.add_handler(CommandHandler("nsfw", nsfw_slash_cmd))
    app.add_handler(CallbackQueryHandler(button_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, nsfw_text_trigger))
    app.add_handler(MessageHandler(filters.PHOTO | filters.Sticker.ALL, handle_media))

    logger.info("Starting Telegram Bot...")
    app.run_polling(drop_pending_updates=True)

if __name__ == "__main__":
    main()
