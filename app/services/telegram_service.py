import os
from dotenv import load_dotenv
from google import genai
from google.genai import types
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes, MessageHandler, filters

from app.database import add_task, init_db, list_pending_tasks, mark_done
from app.persona import JARVIS_SYSTEM_PROMPT

load_dotenv()

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
ALLOWED_USER_ID = os.getenv("TELEGRAM_USER_ID")

if not TELEGRAM_BOT_TOKEN or "your_" in TELEGRAM_BOT_TOKEN:
    raise RuntimeError("TELEGRAM_BOT_TOKEN is missing or still a placeholder in .env")

if not GEMINI_API_KEY or "your_" in GEMINI_API_KEY:
    raise RuntimeError("GEMINI_API_KEY is missing or still a placeholder in .env")

client = genai.Client(api_key=GEMINI_API_KEY)


def is_authorized(update: Update) -> bool:
    return not ALLOWED_USER_ID or str(update.effective_user.id) == str(ALLOWED_USER_ID)


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_authorized(update):
        await update.message.reply_text("Unauthorized user.")
        return
    await update.message.reply_text(
        "Jarvis online.\n"
        "Commands:\n"
        "/add <task> — save a task\n"
        "/tasks — view pending tasks\n"
        "/done <id> — mark a task done\n"
        "Or just message me normally."
    )


async def cmd_add(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_authorized(update):
        return
    task_text = " ".join(context.args).strip()
    if not task_text:
        await update.message.reply_text("Usage: /add Revise Operating Systems at 8 PM")
        return
    task_id = add_task(task_text)
    await update.message.reply_text(f"Saved task #{task_id}: {task_text}")


async def cmd_tasks(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_authorized(update):
        return
    tasks = list_pending_tasks()
    if not tasks:
        await update.message.reply_text("No pending tasks.")
        return
    lines = "\n".join(f"{t['id']}. {t['title']}" for t in tasks)
    await update.message.reply_text(f"Pending tasks:\n{lines}")


async def cmd_done(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_authorized(update):
        return
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Usage: /done 1")
        return
    ok = mark_done(int(context.args[0]))
    await update.message.reply_text("Marked done." if ok else "Task ID not found.")


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_authorized(update):
        await update.message.reply_text("Unauthorized user.")
        return

    tasks = list_pending_tasks()
    task_context = (
        "\n".join(f"- #{t['id']}: {t['title']}" for t in tasks)
        or "No pending tasks."
    )
    prompt = f"User's current pending tasks:\n{task_context}\n\nUser message: {update.message.text}"

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=JARVIS_SYSTEM_PROMPT,
            temperature=0.4,
        ),
    )
    await update.message.reply_text(response.text)


def main() -> None:
    init_db()
    app = ApplicationBuilder().token(TELEGRAM_BOT_TOKEN).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("add", cmd_add))
    app.add_handler(CommandHandler("tasks", cmd_tasks))
    app.add_handler(CommandHandler("done", cmd_done))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    print("Jarvis Telegram bot is running with task memory...")
    app.run_polling()


if __name__ == "__main__":
    main()
