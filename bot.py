import asyncio
import json
import logging
import os
import re
import subprocess, sys
for pkg in ("aiogram", "yt-dlp", "imageio-ffmpeg"):
    try:
        __import__(pkg.replace("-", "_"))
    except ImportError:
        subprocess.check_call([sys.executable, "-m", "pip", "install", pkg])

from urllib.parse import urlparse

from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import Command
from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton, FSInputFile

from config import BOT_TOKEN, ADMIN_ID
from downloader import download_media, FileTooLargeError
from locales import t

logging.basicConfig(level=logging.INFO)

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

LANG_FILE = "user_langs.json"


def load_user_langs() -> dict[int, str]:
    if os.path.exists(LANG_FILE):
        try:
            with open(LANG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                return {int(k): v for k, v in data.items()}
        except Exception:
            return {}
    return {}


def save_user_langs(langs: dict[int, str]) -> None:
    with open(LANG_FILE, "w", encoding="utf-8") as f:
        json.dump({str(k): v for k, v in langs.items()}, f, ensure_ascii=False, indent=2)


user_langs: dict[int, str] = load_user_langs()
users_set: set[int] = set(user_langs.keys())
downloads_count = 0
maintenance_mode = False
pending_links: dict[str, str] = {}

SUPPORTED_DOMAINS = (
    "youtube.com",
    "youtu.be",
    "instagram.com",
)


def get_lang(user: types.User | None) -> str:
    if not user:
        return "ru"
    if user.id in user_langs:
        return user_langs[user.id]
    code = (user.language_code or "").lower()
    if code.startswith("uz"):
        return "uz"
    if code.startswith("en"):
        return "en"
    return "ru"


def lang_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🇷🇺 Русский", callback_data="setlang:ru"),
                InlineKeyboardButton(text="🇬🇧 English", callback_data="setlang:en"),
                InlineKeyboardButton(text="🇺🇿 O'zbekcha", callback_data="setlang:uz"),
            ]
        ]
    )


def is_supported_url(text: str) -> str | None:
    match = re.search(r"https?://\S+", text)
    if not match:
        return None
    url = match.group(0)
    domain = urlparse(url).netloc.lower().replace("www.", "")
    if any(domain == d or domain.endswith("." + d) for d in SUPPORTED_DOMAINS):
        return url
    return None


@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    uid = message.from_user.id
    users_set.add(uid)
    if uid not in user_langs:
        await message.answer(t("ru", "choose_lang"), reply_markup=lang_keyboard(), parse_mode="Markdown")
    else:
        lang = get_lang(message.from_user)
        await message.answer(t(lang, "start"), parse_mode="Markdown")


@dp.message(Command("lang"))
async def cmd_lang(message: types.Message):
    users_set.add(message.from_user.id)
    await message.answer(t("ru", "choose_lang"), reply_markup=lang_keyboard(), parse_mode="Markdown")


@dp.callback_query(F.data.startswith("setlang:"))
async def handle_set_lang(callback: types.CallbackQuery):
    lang = callback.data.split(":", 1)[1]
    if lang not in ("ru", "en", "uz"):
        lang = "ru"
    user_langs[callback.from_user.id] = lang
    users_set.add(callback.from_user.id)
    save_user_langs(user_langs)
    await callback.message.edit_text(t(lang, "lang_saved"), parse_mode="Markdown")
    await callback.answer()


@dp.message(Command("stats"))
async def cmd_stats(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    await message.answer(
        f"📊 **Статистика бота:**\n"
        f"• Пользователей: `{len(users_set)}`\n"
        f"• Успешных скачиваний: `{downloads_count}`\n"
        f"• Режим техработ: `{'ВКЛ' if maintenance_mode else 'ВЫКЛ'}`",
        parse_mode="Markdown",
    )


@dp.message(Command("maintenance"))
async def cmd_maintenance(message: types.Message):
    global maintenance_mode
    if message.from_user.id != ADMIN_ID:
        return
    maintenance_mode = not maintenance_mode
    status = "включён 🔧" if maintenance_mode else "выключен ✅"
    await message.answer(f"Режим техработ {status}")


@dp.message(F.text)
async def handle_link(message: types.Message):
    users_set.add(message.from_user.id)
    lang = get_lang(message.from_user)

    if maintenance_mode and message.from_user.id != ADMIN_ID:
        await message.answer(t(lang, "maintenance"))
        return

    url = is_supported_url(message.text)
    if not url:
        await message.answer(t(lang, "bad_url"), parse_mode="Markdown")
        return

    link_key = f"{message.from_user.id}_{message.message_id}"
    pending_links[link_key] = url

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=t(lang, "btn_video"), callback_data=f"dl:video:{link_key}"),
                InlineKeyboardButton(text=t(lang, "btn_audio"), callback_data=f"dl:audio:{link_key}"),
            ],
            [InlineKeyboardButton(text=t(lang, "btn_cancel"), callback_data=f"cancel:{link_key}")],
        ]
    )

    await message.answer(t(lang, "choose_format"), reply_markup=keyboard)


@dp.callback_query(F.data.startswith("cancel:"))
async def handle_cancel(callback: types.CallbackQuery):
    lang = get_lang(callback.from_user)
    link_key = callback.data.split(":", 1)[1]
    pending_links.pop(link_key, None)
    await callback.message.edit_text(t(lang, "cancelled"))
    await callback.answer()


@dp.callback_query(F.data.startswith("dl:"))
async def handle_download(callback: types.CallbackQuery):
    global downloads_count
    lang = get_lang(callback.from_user)

    _, mode, link_key = callback.data.split(":", 2)
    url = pending_links.pop(link_key, None)

    if not url:
        await callback.answer(t(lang, "link_expired"), show_alert=True)
        return

    await callback.message.edit_text(t(lang, "downloading"))
    await callback.answer()

    file_path = None
    try:
        file_path = await download_media(url, mode=mode)
        media_file = FSInputFile(file_path)

        if mode == "audio":
            await callback.message.answer_audio(media_file)
        else:
            await callback.message.answer_video(media_file, supports_streaming=True)

        downloads_count += 1
        await callback.message.delete()

    except FileTooLargeError as e:
        await callback.message.edit_text(t(lang, "file_too_big", size_mb=e.size_mb))
    except Exception:
        logging.exception("Ошибка скачивания")
        await callback.message.edit_text(t(lang, "download_error"))
    finally:
        if file_path and os.path.exists(file_path):
            os.remove(file_path)


async def main():
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
