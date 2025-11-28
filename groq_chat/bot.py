import os
import logging
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ConversationHandler,
)
from groq_chat.handlers import (
    start,
    help_command,
    message_handler,
    new_command_handler,
    model_command_handler,
    change_model_callback_handler,
    SYSTEM_PROMPT_SP,
    CANCEL_SP,
    start_system_prompt,
    get_system_prompt,
    cancelled_system_prompt,
    info_command_handler,
    error_handler,
    menu_callback_handler,
    admin_callback_handler
)
from groq_chat.filters import AuthFilter, MessageFilter
from dotenv import load_dotenv
from mongopersistence import MongoPersistence

# Load environment variables
load_dotenv()

# Logging configuration
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

# MongoDB persistence
persistence = None
mongo_url = os.getenv("MONGODB_URL")

if mongo_url:
    persistence = MongoPersistence(
        mongo_url=mongo_url,
        db_name="groq-chatbot",
        name_col_user_data="user_data",
        name_col_bot_data="bot_data",
        name_col_chat_data="chat_data",
        name_col_conversations_data="conversations_data",
        create_col_if_not_exist=True,
        ignore_general_data=["cache"],
        update_interval=10,
    )


def start_bot():
    logger.info("🚀 Starting Telegram bot…")

    token = os.getenv("BOT_TOKEN")
    if not token:
        logger.error("❌ BOT_TOKEN missing in .env")
        raise SystemExit("BOT_TOKEN missing")

    app_builder = Application.builder().token(token)

    if persistence:
        app_builder.persistence(persistence)

    app = app_builder.build()

    # --------------------------------------------------
    # INLINE BUTTON HANDLERS (FIXED INDENTATION)
    # --------------------------------------------------
    app.add_handler(CallbackQueryHandler(menu_callback_handler, pattern="^menu_|^admin_menu$"))
    app.add_handler(CallbackQueryHandler(admin_callback_handler, pattern="^admin_"))

    # --------------------------------------------------
    # COMMAND HANDLERS
    # --------------------------------------------------
    app.add_handler(CommandHandler("start", start, filters=AuthFilter))
    app.add_handler(CommandHandler("help", help_command, filters=AuthFilter))
    app.add_handler(CommandHandler("new", new_command_handler, filters=AuthFilter))
    app.add_handler(CommandHandler("model", model_command_handler, filters=AuthFilter))
    app.add_handler(CommandHandler("info", info_command_handler, filters=AuthFilter))

    # System prompt handler
    app.add_handler(
        ConversationHandler(
            entry_points=[CommandHandler("system_prompt", start_system_prompt, filters=AuthFilter)],
            states={
                SYSTEM_PROMPT_SP: [MessageHandler(MessageFilter, get_system_prompt)],
                CANCEL_SP: [CommandHandler("cancel", cancelled_system_prompt, filters=AuthFilter)],
            },
            fallbacks=[CommandHandler("cancel", cancelled_system_prompt, filters=AuthFilter)],
        )
    )

    # Chat & Model
    app.add_handler(MessageHandler(MessageFilter, message_handler))
    app.add_handler(CallbackQueryHandler(change_model_callback_handler, pattern="^change_model_"))

    # Error handler
    app.add_error_handler(error_handler)

    logger.info("✅ Bot is now running!")
    app.run_polling(allowed_updates=Update.ALL_TYPES)
