import os
import logging
import traceback
import asyncio

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ContextTypes,
    ConversationHandler,
)
from telegram.constants import ChatAction, ParseMode

from groq_chat.html_format import format_message
from groq_chat.groq_chat import generate_response


# States
SYSTEM_PROMPT_SP = 1
CANCEL_SP = 2

# Admins
ADMIN_IDS = [int(os.getenv("ADMIN_ID", 0))]


# ---------------------------------------------------------
# RESET CHAT
# ---------------------------------------------------------
def new_chat(context: ContextTypes.DEFAULT_TYPE):
    system_prompt = context.user_data.get("system_prompt")
    context.user_data["messages"] = (
        [{"role": "system", "content": system_prompt}] if system_prompt else []
    )


# ---------------------------------------------------------
# START MENU
# ---------------------------------------------------------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    keyboard = [
        [
            InlineKeyboardButton("🆕 New Chat", callback_data="menu_new"),
            InlineKeyboardButton("🤖 Model", callback_data="menu_model"),
        ],
        [
            InlineKeyboardButton("🛠 Admin", callback_data="admin_menu"),
        ],
        [
            InlineKeyboardButton("ℹ Info", callback_data="menu_info"),
            InlineKeyboardButton("⚙ Settings", callback_data="menu_settings"),
        ],
    ]

    await update.message.reply_html(
        f"Hi {user.mention_html()} 👋\nI'm your Groq AI chatbot.\nChoose an option:",
        reply_markup=InlineKeyboardMarkup(keyboard),
    )


# ---------------------------------------------------------
# MENU CALLBACK HANDLER
# ---------------------------------------------------------
async def menu_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()

    data = q.data

    # ---------------- NEW CHAT ----------------
    if data == "menu_new":
        new_chat(context)
        return await q.edit_message_text(
            "<b>New chat session started!</b>", parse_mode=ParseMode.HTML
        )

    # ---------------- MODEL MENU ----------------
    elif data == "menu_model":
        return await model_command_handler(update, context)

    # ---------------- INFO MENU ----------------
    elif data == "menu_info":
        return await info_command_handler(update, context)

    # ---------------- SETTINGS ----------------
    elif data == "menu_settings":
        return await q.edit_message_text(
            "<b>⚙ Settings Panel</b>\nComing soon...",
            parse_mode=ParseMode.HTML,
        )

    # ---------------- ADMIN MENU FIXED ----------------
    elif data == "admin_menu":
        if q.from_user.id not in ADMIN_IDS:
            return await q.answer("❌ Not an admin!", show_alert=True)

        keyboard = [
            [InlineKeyboardButton("👥 User Count", callback_data="admin_count")],
            [InlineKeyboardButton("📢 Broadcast", callback_data="admin_broadcast")],
        ]

        return await q.edit_message_text(
            "<b>🛠 Admin Panel</b>",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode=ParseMode.HTML,
        )

    # ---------------- ADMIN SUB BUTTONS ----------------
    elif data == "admin_count":
        return await q.edit_message_text("👥 Total users: Coming soon...")

    elif data == "admin_broadcast":
        return await q.edit_message_text("📢 Broadcast feature coming soon...")



# ---------------------------------------------------------
# HELP COMMAND
# ---------------------------------------------------------
async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_html(
        """
<b>Available Commands</b>

🆕 /new — Start new chat  
🤖 /model — Change AI model  
📝 /system_prompt — Set system prompt  
ℹ /info — Show chat info  
🛠 /admin — Admin panel  
❓ /help — Show this help  
"""
    )


# ---------------------------------------------------------
# NEW CHAT COMMAND
# ---------------------------------------------------------
async def new_command_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    new_chat(context)
    await update.message.reply_html("<b>New chat started!</b>")


# ---------------------------------------------------------
# MODEL SELECTOR
# ---------------------------------------------------------
async def model_command_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    models = [
        "llama-3.1-8b-instant",
        "llama-3.1-70b-versatile",
        "gemma2-9b-it",
        "llama3-8b-8192",
        "llama3-70b-8192",
        "mixtral-8x7b-32768",
        "gemma-7b-it",
    ]

    keyboard = [
        [InlineKeyboardButton(f"🤖 {m}", callback_data=f"change_model_{m}")]
        for m in models
    ]

    text = "<b>Select a model:</b>"

    if update.callback_query:
        return await update.callback_query.edit_message_text(
            text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode=ParseMode.HTML
        )

    return await update.message.reply_html(
        text, reply_markup=InlineKeyboardMarkup(keyboard)
    )


# ---------------------------------------------------------
# CHANGE MODEL CALLBACK
# ---------------------------------------------------------
async def change_model_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()

    model = q.data.replace("change_model_", "")
    context.user_data["model"] = model

    await q.edit_message_text(
        f"<b>Model updated:</b> <code>{model}</code>\nUse /new to refresh.",
        parse_mode=ParseMode.HTML,
    )


# ---------------------------------------------------------
# SYSTEM PROMPT
# ---------------------------------------------------------
async def start_system_prompt(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Send system prompt.\nSend 'clear' to remove.")
    return SYSTEM_PROMPT_SP


async def get_system_prompt(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()

    if text.lower() == "clear":
        context.user_data.pop("system_prompt", None)
        await update.message.reply_text("System prompt removed.")
    else:
        context.user_data["system_prompt"] = text
        await update.message.reply_text("System prompt saved.")

    new_chat(context)
    return ConversationHandler.END


async def cancelled_system_prompt(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Cancelled.")
    return ConversationHandler.END


# ---------------------------------------------------------
# MAIN MESSAGE HANDLER (STREAMING)
# ---------------------------------------------------------
async def message_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.message.text
    if not msg:
        return

    if "model" not in context.user_data:
        context.user_data["model"] = "llama-3.1-8b-instant"

    if "messages" not in context.user_data:
        context.user_data["messages"] = []

    init_msg = await update.message.reply_html("<i>Thinking…</i>")
    asyncio.ensure_future(update.message.chat.send_action(ChatAction.TYPING))

    full_output = ""

    for chunk in generate_response(msg, context):
        if chunk:
            full_output += chunk
            formatted = format_message(full_output)
            await init_msg.edit_text(
                formatted,
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True,
            )

    context.user_data["messages"].append(
        {"role": "assistant", "content": full_output}
    )


# ---------------------------------------------------------
# ADMIN CALLBACK HANDLER
# ---------------------------------------------------------
async def admin_callback_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()

    if q.from_user.id not in ADMIN_IDS:
        return await q.answer("❌ Not an admin!", show_alert=True)

    if q.data == "admin_count":
        return await q.edit_message_text("👥 Total users: Coming soon...")

    elif q.data == "admin_broadcast":
        return await q.edit_message_text("📢 Broadcast feature coming soon...")


# ---------------------------------------------------------
# INFO COMMAND
# ---------------------------------------------------------
async def info_command_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):

    model = context.user_data.get("model", "llama-3.1-8b-instant")

    txt = f"""
<b>Chat Info</b>

<b>Model:</b> <code>{model}</code>
"""

    if update.callback_query:
        return await update.callback_query.edit_message_text(
            txt, parse_mode=ParseMode.HTML
        )

    return await update.message.reply_html(txt)


# ---------------------------------------------------------
# ERROR HANDLER
# ---------------------------------------------------------
async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE):
    logging.error("Error occurred:", exc_info=context.error)

    try:
        if update and getattr(update, "message", None):
            await update.message.reply_text("⚠️ Something went wrong.")
    except:
        pass

    tb = "".join(
        traceback.format_exception(
            type(context.error), context.error, context.error.__traceback__
        )
    )
    logging.error("FULL TRACE:\n" + tb)
