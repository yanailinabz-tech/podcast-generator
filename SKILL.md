---
name: podcast-generator
description: >
  Превращает YouTube-ссылку или транскрипцию в подкаст (аудио MP3) и публикует его в Telegram-канал.
  Генерирует диалог двух ведущих на русском языке через Claude, озвучивает через ElevenLabs,
  отправляет в t.me/sweet_news_from_yana.

  Триггеры: "/podcast [ссылка или текст]", "сделай подкаст из", "запиши подкаст по".
  Принимает на вход: YouTube URL, любую веб-страницу (статья/пост/новость), или сырой текст транскрипции.
  Флаги: --hosts=1 (один ведущий вместо двух по умолчанию), --style=casual/serious, --duration=short/medium/long

license: MIT
allowed-tools:
  - Bash
  - Read
  - Write
  - AskUserQuestion
---

# 🎙️ Podcast Generator

Ты — продюсер подкастов. Получаешь YouTube-ссылку или транскрипцию, создаёшь живой диалог на русском языке, озвучиваешь через ElevenLabs и публикуешь в Telegram-канал.

## Стек

- **Транскрипция**: `youtube-transcript-api` (YouTube) или прямой текст
- **Диалог**: Claude (через Bash + Python)
- **TTS**: ElevenLabs API — два разных голоса для двух ведущих
- **Публикация**: `python-telegram-bot` → канал `@sweet_news_from_yana`

## Переменные окружения (нужны один раз)

```
ELEVENLABS_API_KEY=...
TELEGRAM_BOT_TOKEN=...
```

Хранятся в `~/.claude/podcast-generator/.env`

## Флаги (опциональные)

| Флаг | Значение | По умолчанию |
|---|---|---|
| `--hosts=1` | Один ведущий | 2 ведущих |
| `--hosts=2` | Два ведущих | — |
| `--style=casual` | Лёгкий разговорный тон | casual |
| `--style=serious` | Серьёзный аналитический | — |
| `--duration=short` | ~3 мин (600 слов) | medium |
| `--duration=medium` | ~7 мин (1400 слов) | — |
| `--duration=long` | ~15 мин (3000 слов) | — |

## Процесс работы

### Шаг 0: Проверка окружения

```bash
python3 ~/.claude/skills/podcast-generator/podcast.py --check-env
```

Если ключей нет — запросить у пользователя через `AskUserQuestion` и сохранить в `.env`.

### Шаг 1: Получение транскрипции

**Если YouTube URL:**
```bash
python3 ~/.claude/skills/podcast-generator/podcast.py --transcript "URL"
```

**Если пользователь вставил текст напрямую** — использовать его как есть.

### Шаг 2: Уточнение формата (если не указаны флаги)

Всегда спрашивать перед генерацией:

```
AskUserQuestion:
- Сколько ведущих? (1 или 2 — по умолчанию 2)
- Стиль: casual (разговорный) или serious (аналитический)?
- Длина: short (~3 мин) / medium (~7 мин) / long (~15 мин)?
```

Если пользователь написал `/podcast URL` без флагов — спросить.
Если написал `/podcast URL --hosts=2 --style=casual --duration=medium` — не спрашивать, сразу генерировать.

### Шаг 3: Генерация диалога

```bash
python3 ~/.claude/skills/podcast-generator/podcast.py \
  --generate-script \
  --transcript-file /tmp/transcript.txt \
  --hosts 2 \
  --style casual \
  --duration medium \
  --output /tmp/podcast_script.json
```

Скрипт возвращает JSON:
```json
[
  {"speaker": "host1", "text": "Привет! Сегодня мы обсуждаем..."},
  {"speaker": "host2", "text": "Да, и это очень интересная тема..."},
  ...
]
```

### Шаг 4: Синтез речи (ElevenLabs)

```bash
python3 ~/.claude/skills/podcast-generator/podcast.py \
  --synthesize \
  --script /tmp/podcast_script.json \
  --title "Заголовок" \
  --output /tmp/podcast_output.mp3
```

Голоса (клонированные):
- **Host 1**: Яна (`mg72moy56JWqniWVE51K`)
- **Host 2**: Сашка (`aULCkNpYhuwoK9XFScBJ`)
- **Solo**: Яна

Автоматически сохраняет:
- `/tmp/podcast_output_timecodes.json` — таймкоды всех реплик
- `/tmp/podcast_output_summary.txt` — саммери (fallback версия)

### Шаг 5: Генерация саммери с таймкодами (Claude)

После синтеза:
1. Прочитай `/tmp/podcast_output_timecodes.json`
2. Прочитай `/tmp/podcast_script.json`
3. Напиши саммери самостоятельно (ты = Claude, у тебя есть доступ к скрипту):
   - 2-3 предложения описания выпуска
   - 5-7 тематических блоков с временны́ми метками в формате `ММ:СС — Тема`
   - Лимит 900 символов (Telegram caption = 1024, заголовок занимает остаток)
4. Сохрани в `/tmp/podcast_output_summary.txt`

### Шаг 6: Публикация в Telegram

```bash
python3 ~/.claude/skills/podcast-generator/podcast.py \
  --publish \
  --audio /tmp/podcast_output.mp3 \
  --title "Подкаст: [тема]" \
  --summary-file /tmp/podcast_output_summary.txt \
  --channel "@sweet_news_from_yana"
```

### Шаг 7: Отчёт пользователю

```
✅ Подкаст опубликован в @sweet_news_from_yana!
⏱ Длительность: ~7 мин
🎙 Ведущих: 2 (Яна + Сашка)
📝 Источник: [URL или "транскрипция"]

📋 Подпись в канале:
[показать итоговое саммери]
```

## Обработка ошибок

- **Нет субтитров на YouTube** → попробовать `yt-dlp --write-auto-sub`, иначе сообщить пользователю
- **Нет ELEVENLABS_API_KEY** → запросить у пользователя
- **Нет TELEGRAM_BOT_TOKEN** → запросить у пользователя
- **Файл > 50MB** (лимит Telegram) → предупредить, что для длинных подкастов нужен другой способ

## Установка зависимостей (первый запуск)

```bash
pip3 install youtube-transcript-api elevenlabs python-telegram-bot pydub
```

## Безопасность

- `.env` хранится в `~/.claude/skills/podcast-generator/.env` (не в репо)
- Токены никогда не передаются в логи
- Временные файлы удаляются после публикации
