"""One-time helper for a private Telegram channel; requires a fresh bot."""
from getpass import getpass
from journal import telegram_call, ServiceError

token = getpass("Telegram bot token (input hidden): ").strip()
try:
    updates = telegram_call(token, "getUpdates", {
        "timeout": 0, "allowed_updates": ["channel_post"], "limit": 100,
    })
    channels = {}
    for update in updates or []:
        chat = update.get("channel_post", {}).get("chat", {})
        if chat.get("type") == "channel":
            channels[chat["id"]] = chat.get("title", "(untitled)")
    if not channels:
        print("No channel post found. Add the bot as administrator, post a fresh message, and try again.")
    for chat_id, title in channels.items():
        print(f"{title}: {chat_id}")
except ServiceError as exc:
    print(f"ERROR: {exc}")
