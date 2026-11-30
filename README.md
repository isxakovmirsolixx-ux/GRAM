# Video Downloader Telegram Bot (RU / EN / UZ)

## Установка и запуск

1. Установи зависимости:
```bash
pip install -r requirements.txt
```

2. Убедись, что в системе установлен `ffmpeg`.

3. Открой `config.py` и укажи:
- `BOT_TOKEN` — токен от `@BotFather`
- `ADMIN_ID` — твой Telegram ID

4. Запусти бота:
```bash
python bot.py
```

## Команды
- `/start` — запуск и выбор языка
- `/lang` — сменить язык (Русский / English / O'zbekcha)
- `/stats` — статистика (только для админа)
- `/maintenance` — режим техработ (только для админа)
