import os
import json
import time
import asyncio
from typing import Dict, List, Any

import requests
from dotenv import load_dotenv
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes


# Load environment variables from .env file if present
load_dotenv()

# Required tokens and identifiers
TELEGRAM_TOKEN: str = os.getenv("TELEGRAM_TOKEN", "")
WB_TOKEN: str = os.getenv("WB_TOKEN", "")
ADMIN_CHAT_ID: str = os.getenv("ADMIN_CHAT_ID", "")

# File names for persistent state and related products map
STATE_FILE = "state.json"
RELATED_FILE = "related_products.json"

# Base URL for the Wildberries feedback API
WB_API_BASE = "https://feedbacks-api.wildberries.ru/api/v1"


def load_related() -> Dict[str, List[str]]:
    """Load related products mapping from JSON file."""
    try:
        with open(RELATED_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return {str(k): list(v) for k, v in data.items()}
    except FileNotFoundError:
        return {}
    except json.JSONDecodeError:
        return {}


def load_state() -> Dict[str, Any]:
    """Load persistent bot state from file or initialize defaults."""
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    # Default state
    return {
        "answered_ids": [],
        "auto_mode": False,
        "last_check": 0.0,
    }


def save_state(state: Dict[str, Any]) -> None:
    """Persist state to file."""
    try:
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"Failed to save state: {e}")


def fetch_feedbacks() -> List[Dict[str, Any]]:
    """Retrieve recent feedbacks from Wildberries API.

    Returns a list of feedback dictionaries. Uses the WB_TOKEN for authentication.
    """
    headers = {"Authorization": WB_TOKEN}
    params = {
        # Only show un‐answered feedbacks; adjust as needed
        "isAnswered": "false",
        # Sorting by date descending
        "sort": "dateDesc",
        # Limit per request
        "limit": "20",
        # Start page
        "offset": "0",
    }
    try:
        url = f"{WB_API_BASE}/feedbacks"
        response = requests.get(url, headers=headers, params=params, timeout=30)
        response.raise_for_status()
        data = response.json()
        # Expecting list under "data" key or direct list
        if isinstance(data, dict) and "data" in data:
            return data.get("data", [])
        elif isinstance(data, list):
            return data
        else:
            return []
    except Exception as exc:
        print(f"Error fetching feedbacks: {exc}")
        return []


def send_reply_to_wb(feedback_id: int, text: str) -> bool:
    """Send a reply to a feedback via WB API.

    Returns True if the reply was accepted, False otherwise.
    """
    headers = {"Authorization": WB_TOKEN, "Content-Type": "application/json"}
    payload = {"id": feedback_id, "text": text}
    try:
        url = f"{WB_API_BASE}/feedbacks/answer"
        resp = requests.post(url, headers=headers, json=payload, timeout=30)
        resp.raise_for_status()
        return True
    except Exception as exc:
        print(f"Error sending reply: {exc}")
        return False


async def notify_admin(application: Application, message: str) -> None:
    """Send a text message to the admin chat."""
    if ADMIN_CHAT_ID:
        await application.bot.send_message(chat_id=int(ADMIN_CHAT_ID), text=message)


def generate_auto_reply(feedback: Dict[str, Any], related_map: Dict[str, List[str]]) -> str:
    """Generate a default reply message with optional up‐sell suggestions."""
    nm_id = str(feedback.get("nmId") or feedback.get("nm_id", ""))
    suggestions: List[str] = related_map.get(nm_id, [])
    parts = ["Спасибо за отзыв!"]
    # Append suggestions if available
    if suggestions:
        suggest_lines = []
        for art in suggestions:
            suggest_lines.append(f"арт. {art}")
        joined = ", ".join(suggest_lines)
        parts.append(f"Рекомендуем также: {joined}")
    return "\n".join(parts)


async def handle_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /start command."""
    text = (
        "Привет! Я бот для работы с отзывами Wildberries.\n\n"
        "Команды:\n"
        "/reply <id> <текст> – ответить на отзыв с идентификатором id.\n"
        "/auto_on – включить автоматические ответы.\n"
        "/auto_off – выключить автоматические ответы.\n"
        "Настройте список рекомендаций в файле related_products.json."
    )
    await update.message.reply_text(text)


async def handle_reply(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle manual reply command."""
    args = context.args
    if len(args) < 2:
        await update.message.reply_text("Формат команды: /reply <id> <текст ответа>")
        return
    try:
        feedback_id = int(args[0])
    except ValueError:
        await update.message.reply_text("Неверный id. Используйте числовой идентификатор отзыва.")
        return
    reply_text = " ".join(args[1:])
    success = send_reply_to_wb(feedback_id, reply_text)
    if success:
        await update.message.reply_text("Ответ отправлен!")
    else:
        await update.message.reply_text("Не удалось отправить ответ.")


async def handle_auto_on(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Enable automatic replies."""
    state = context.bot_data.get("state", {})
    state["auto_mode"] = True
    save_state(state)
    context.bot_data["state"] = state
    await update.message.reply_text("Автоматические ответы включены.")


async def handle_auto_off(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Disable automatic replies."""
    state = context.bot_data.get("state", {})
    state["auto_mode"] = False
    save_state(state)
    context.bot_data["state"] = state
    await update.message.reply_text("Автоматические ответы выключены.")


async def poll_feedbacks(application: Application) -> None:
    """Periodically fetch feedbacks and notify admin/auto reply."""
    state: Dict[str, Any] = application.bot_data.get("state", load_state())
    related_map = load_related()
    # Use a simple time delay between polls
    while True:
        # Fetch latest feedbacks
        feedbacks = fetch_feedbacks()
        new_feedbacks = []
        answered_ids: List[int] = state.get("answered_ids", [])
        for fb in feedbacks:
            fb_id = fb.get("id") or fb.get("_id")
            if fb_id is None:
                continue
            if fb_id not in answered_ids:
                new_feedbacks.append(fb)
        for fb in new_feedbacks:
            fb_id = fb.get("id") or fb.get("_id")
            # Build notification message
            nm_id = fb.get("nmId") or fb.get("nm_id")
            user = fb.get("userName") or fb.get("user") or "Покупатель"
            text = fb.get("text") or fb.get("comment") or ""
            notify_text = (
                f"Новый отзыв!\n"
                f"ID: {fb_id}\n"
                f"Товар: {nm_id}\n"
                f"От: {user}\n"
                f"Текст: {text}"
            )
            await notify_admin(application, notify_text)
            # Auto reply if enabled
            if state.get("auto_mode"):
                auto_text = generate_auto_reply(fb, related_map)
                success = send_reply_to_wb(int(fb_id), auto_text)
                if success:
                    await notify_admin(application, f"Отправлен автоответ на отзыв {fb_id}.")
                else:
                    await notify_admin(application, f"Не удалось отправить автоответ на отзыв {fb_id}.")
            # Add to answered list to avoid duplicate notifications
            answered_ids.append(int(fb_id))
        # Trim list to avoid unlimited growth
        if len(answered_ids) > 1000:
            answered_ids = answered_ids[-1000:]
        # Save state and update in bot_data
        state["answered_ids"] = answered_ids
        application.bot_data["state"] = state
        save_state(state)
        # Wait before next poll
        await asyncio.sleep(60)


async def main() -> None:
    """Start the Telegram bot and feedback polling."""
    if not TELEGRAM_TOKEN:
        raise RuntimeError("TELEGRAM_TOKEN is not set. Set it in the .env file.")
    if not WB_TOKEN:
        raise RuntimeError("WB_TOKEN is not set. Set it in the .env file.")
    app = Application.builder().token(TELEGRAM_TOKEN).build()
    # Load persistent state into bot_data
    app.bot_data["state"] = load_state()
    # Register command handlers
    app.add_handler(CommandHandler("start", handle_start))
    app.add_handler(CommandHandler("reply", handle_reply))
    app.add_handler(CommandHandler("auto_on", handle_auto_on))
    app.add_handler(CommandHandler("auto_off", handle_auto_off))
    # Start feedback polling in background
    app.create_task(poll_feedbacks(app))
    # Run until Ctrl+C
    await app.run_polling()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        pass