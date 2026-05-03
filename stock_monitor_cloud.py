"""
Telegram Shop Bot — Stock Monitor (Railway / Cloud Edition)
============================================================
All credentials come from environment variables — no hardcoded secrets.

Environment variables to set in Railway:
  API_ID          → your integer api_id
  API_HASH        → your api_hash string
  BOT_TOKEN       → token from @BotFather
  SESSION_STRING  → output from generate_session.py
  SHOP_BOT        → e.g. @slatkifast1bot (optional, has default)
"""

import asyncio
import logging
import os
from telethon import TelegramClient, events
from telethon.sessions import StringSession

# ── Load from environment variables ────────────────────────
API_ID         = int(os.environ["API_ID"])
API_HASH       = os.environ["API_HASH"]
BOT_TOKEN      = os.environ["BOT_TOKEN"]
SESSION_STRING = os.environ["SESSION_STRING"]
SHOP_BOT       = os.environ.get("SHOP_BOT", "@slatkifast1bot")

# ── Settings ────────────────────────────────────────────────
CATALOG_BUTTON_LABEL = "Cities"

OUT_OF_STOCK_PHRASES = [
    "ვიტრინა ამ მომენტისთვის ცარიელია",
    "ცარიელია",
    "out of stock",
    "no stock",
    "unavailable",
    "нет в наличии",
    "пусто",
    "empty",
]

CHECK_INTERVAL = 300  # seconds between auto-checks
# ────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)s  %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger(__name__)

monitoring_task = None
your_chat_id    = None


def is_out_of_stock(text: str) -> bool:
    text_lower = text.lower()
    return any(phrase.lower() in text_lower for phrase in OUT_OF_STOCK_PHRASES)


async def check_stock_once(user_client: TelegramClient) -> str | None:
    try:
        await user_client.send_message(SHOP_BOT, "/start")
        await asyncio.sleep(3)

        messages = await user_client.get_messages(SHOP_BOT, limit=5)
        start_reply = next((m for m in messages if not m.out and m.buttons), None)
        if not start_reply:
            return None

        btn = None
        for row in start_reply.buttons:
            for b in row:
                if CATALOG_BUTTON_LABEL.lower() in b.text.lower():
                    btn = b
                    break

        if not btn:
            available = [b.text for row in start_reply.buttons for b in row]
            log.warning(f"Button '{CATALOG_BUTTON_LABEL}' not found. Available: {available}")
            return None

        await btn.click()
        await asyncio.sleep(3)

        messages = await user_client.get_messages(SHOP_BOT, limit=3)
        latest = next((m for m in messages if not m.out), None)
        return latest.text if latest else None

    except Exception as e:
        log.error(f"Stock check error: {e}")
        return None


async def run_monitor(bot_client, user_client):
    global your_chat_id
    previously_stocked = False
    await bot_client.send_message(your_chat_id, "✅ Monitoring started! Checking every 5 minutes.")

    while True:
        text = await check_stock_once(user_client)

        if text is None:
            log.warning("Couldn't reach shop bot.")
        else:
            currently_stocked = not is_out_of_stock(text)
            if currently_stocked and not previously_stocked:
                await bot_client.send_message(
                    your_chat_id,
                    f"🟢 *RESTOCK ALERT!*\n\n"
                    f"Items are available in {SHOP_BOT}!\n\n"
                    f"Bot reply:\n`{text[:300]}`\n\n"
                    f"→ https://t.me/{SHOP_BOT.lstrip('@')}",
                    parse_mode="markdown"
                )
            elif currently_stocked:
                log.info("Still in stock.")
            else:
                log.info("Still out of stock.")
            previously_stocked = currently_stocked

        await asyncio.sleep(CHECK_INTERVAL)


async def main():
    global monitoring_task, your_chat_id

    user_client = TelegramClient(StringSession(SESSION_STRING), API_ID, API_HASH)
    await user_client.start()
    log.info("User account connected.")

    bot_client = TelegramClient("bot_session", API_ID, API_HASH)
    await bot_client.start(bot_token=BOT_TOKEN)
    log.info("Bot started.")
  
@bot_client.on(events.NewMessage(pattern="/debug"))
    async def cmd_debug(event):
        await user_client.send_message(SHOP_BOT, "/start")
        await asyncio.sleep(3)
        messages = await user_client.get_messages(SHOP_BOT, limit=5)
        start_reply = next((m for m in messages if not m.out and m.buttons), None)
        if not start_reply:
            await event.reply("❌ No buttons found after /start")
            return
        buttons = [b.text for row in start_reply.buttons for b in row]
        await event.reply("Buttons after /start:\n" + "\n".join(buttons))
    @bot_client.on(events.NewMessage(pattern="/start"))
    async def cmd_start(event):
        global your_chat_id
        your_chat_id = event.chat_id
        await event.reply(
            "👋 Stock Monitor ready!\n\n"
            "/check — check stock right now\n"
            "/monitor — auto-check every 5 min\n"
            "/stop — stop monitoring\n"
            "/status — see current state"
        )

    @bot_client.on(events.NewMessage(pattern="/check"))
    async def cmd_check(event):
        global your_chat_id
        your_chat_id = event.chat_id
        await event.reply("🔍 Checking stock now...")
        text = await check_stock_once(user_client)
        if text is None:
            await event.reply("⚠️ Couldn't reach the shop bot.")
        elif is_out_of_stock(text):
            await event.reply(f"🔴 Out of stock.\n\n`{text[:300]}`", parse_mode="markdown")
        else:
            await event.reply(
                f"🟢 *Items available!*\n\n`{text[:300]}`\n\n"
                f"→ https://t.me/{SHOP_BOT.lstrip('@')}",
                parse_mode="markdown"
            )

    @bot_client.on(events.NewMessage(pattern="/monitor"))
    async def cmd_monitor(event):
        global monitoring_task, your_chat_id
        your_chat_id = event.chat_id
        if monitoring_task and not monitoring_task.done():
            await event.reply("⚙️ Already monitoring! Use /stop to stop it.")
            return
        monitoring_task = asyncio.create_task(run_monitor(bot_client, user_client))

    @bot_client.on(events.NewMessage(pattern="/stop"))
    async def cmd_stop(event):
        global monitoring_task
        if monitoring_task and not monitoring_task.done():
            monitoring_task.cancel()
            monitoring_task = None
            await event.reply("⛔ Monitoring stopped.")
        else:
            await event.reply("Nothing is running right now.")

    @bot_client.on(events.NewMessage(pattern="/status"))
    async def cmd_status(event):
        if monitoring_task and not monitoring_task.done():
            await event.reply(f"✅ Monitoring *active* — every {CHECK_INTERVAL // 60} min.", parse_mode="markdown")
        else:
            await event.reply("💤 Monitoring is *off*. Use /monitor to start.", parse_mode="markdown")

    log.info("Listening for commands...")
    await bot_client.run_until_disconnected()


if __name__ == "__main__":
    asyncio.run(main())
