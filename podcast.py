#!/usr/bin/env python3
"""
Podcast Generator
YouTube URL / webpage URL / raw transcript → Russian dialogue → ElevenLabs TTS → Telegram

Usage:
  python3 podcast.py --check-env
  python3 podcast.py --transcript "https://youtube.com/..."
  python3 podcast.py --generate-script --transcript-file /tmp/t.txt --hosts 2 --style casual --duration medium --output /tmp/script.json
  python3 podcast.py --synthesize --script /tmp/script.json --output /tmp/out.mp3
  python3 podcast.py --publish --audio /tmp/out.mp3 --title "Title" --channel "@sweet_news_from_yana"
  python3 podcast.py --all --url "https://youtube.com/..." --hosts 2 --style casual --duration medium --title "Auto title"
  python3 podcast.py --all --url "https://somesite.com/article" --hosts 2 --style casual --duration medium
  python3 podcast.py --all --url "просто текст транскрипции..." --hosts 2 --style casual --duration medium
"""

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

# ─── Load .env ────────────────────────────────────────────────────────────────
ENV_FILE = Path(__file__).parent / ".env"

def load_env():
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())

load_env()

# ─── Check env ────────────────────────────────────────────────────────────────
def check_env():
    missing = []
    for key in ["ELEVENLABS_API_KEY", "TELEGRAM_BOT_TOKEN"]:
        if not os.environ.get(key):
            missing.append(key)
    if missing:
        print(f"MISSING_KEYS:{','.join(missing)}")
        sys.exit(1)
    else:
        print("ENV_OK")

# ─── Source detection ─────────────────────────────────────────────────────────
import re

def detect_source_type(input_str: str) -> str:
    """Detect: 'youtube', 'webpage', or 'text'."""
    s = input_str.strip()
    if re.search(r'(?:youtube\.com/watch|youtu\.be/|youtube\.com/shorts/)', s):
        return "youtube"
    if s.startswith("http://") or s.startswith("https://"):
        return "webpage"
    return "text"


# ─── Transcript ───────────────────────────────────────────────────────────────
def get_content(input_str: str) -> tuple[str, str]:
    """
    Universal content fetcher.
    Returns (text, detected_title).
    """
    source_type = detect_source_type(input_str)

    if source_type == "youtube":
        text = _get_youtube_transcript(input_str)
        title = _get_youtube_title(input_str)
        return text, title

    elif source_type == "webpage":
        return _get_webpage_text(input_str)

    else:
        # Raw text — use as-is
        return input_str.strip(), ""


def _get_youtube_title(url: str) -> str:
    """Try to get YouTube video title."""
    try:
        import urllib.request
        import re
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as r:
            html = r.read().decode("utf-8", errors="ignore")
        m = re.search(r'<title>(.+?)</title>', html)
        if m:
            title = m.group(1).replace(" - YouTube", "").strip()
            return title
    except Exception:
        pass
    return ""


def _get_youtube_transcript(url: str) -> str:
    """Fetch YouTube transcript via youtube-transcript-api."""
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
        from youtube_transcript_api._errors import TranscriptsDisabled, NoTranscriptFound
    except ImportError:
        print("ERROR: youtube-transcript-api not installed. Run: pip3 install youtube-transcript-api", file=sys.stderr)
        sys.exit(1)

    patterns = [r'(?:v=|youtu\.be/|embed/|shorts/)([A-Za-z0-9_-]{11})']
    video_id = None
    for p in patterns:
        m = re.search(p, url)
        if m:
            video_id = m.group(1)
            break

    if not video_id:
        print(f"ERROR: Cannot extract video ID from URL: {url}", file=sys.stderr)
        sys.exit(1)

    try:
        langs_to_try = [['ru'], ['en'], None]
        transcript_data = None
        for langs in langs_to_try:
            try:
                if langs:
                    transcript_data = YouTubeTranscriptApi.get_transcript(video_id, languages=langs)
                else:
                    transcript_list = YouTubeTranscriptApi.list_transcripts(video_id)
                    for t in transcript_list:
                        transcript_data = t.fetch()
                        break
                if transcript_data:
                    break
            except (NoTranscriptFound, Exception):
                continue

        if not transcript_data:
            print("ERROR: No transcript found for this video", file=sys.stderr)
            sys.exit(1)

        return " ".join(entry["text"] for entry in transcript_data)

    except TranscriptsDisabled:
        print("ERROR: Transcripts are disabled for this video", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)


def _get_webpage_text(url: str) -> tuple[str, str]:
    """Extract main text content from any webpage."""
    try:
        import urllib.request
        req = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36",
            "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.8",
        })
        with urllib.request.urlopen(req, timeout=15) as r:
            html = r.read().decode("utf-8", errors="ignore")
    except Exception as e:
        print(f"ERROR: Cannot fetch URL: {e}", file=sys.stderr)
        sys.exit(1)

    # Extract title
    title = ""
    m = re.search(r'<title>(.+?)</title>', html, re.IGNORECASE)
    if m:
        title = m.group(1).strip()

    # Try trafilatura first (best article extractor)
    try:
        import trafilatura
        text = trafilatura.extract(html, include_comments=False, include_tables=False)
        if text and len(text) > 200:
            return text.strip(), title
    except ImportError:
        pass

    # Fallback: strip HTML tags manually
    # Remove scripts, styles, nav, footer
    html_clean = re.sub(r'<(script|style|nav|footer|header)[^>]*>.*?</\1>', '', html, flags=re.DOTALL | re.IGNORECASE)
    # Remove all remaining tags
    text = re.sub(r'<[^>]+>', ' ', html_clean)
    # Clean whitespace
    text = re.sub(r'\s+', ' ', text).strip()
    # Remove very short lines (menus etc)
    lines = [l.strip() for l in text.split('. ') if len(l.strip()) > 40]
    text = '. '.join(lines)

    if len(text) < 100:
        print("ERROR: Could not extract meaningful text from the webpage", file=sys.stderr)
        sys.exit(1)

    return text[:15000], title


# Keep old name for --transcript CLI flag backward compat
def get_transcript(url: str) -> str:
    text, _ = get_content(url)
    return text


# ─── Script generation ────────────────────────────────────────────────────────
DURATION_WORDS = {
    "short": 600,
    "medium": 1400,
    "long": 3000,
}

STYLE_PROMPTS = {
    "casual": "разговорный, дружелюбный, с юмором, как беседа двух умных друзей",
    "serious": "аналитический, глубокий, как экспертный разбор на профессиональном подкасте",
}

def generate_script(transcript: str, hosts: int, style: str, duration: str, title: str = "") -> list:
    """Generate podcast dialogue using Anthropic Claude API."""
    try:
        import anthropic
    except ImportError:
        print("ERROR: anthropic not installed. Run: pip3 install anthropic", file=sys.stderr)
        sys.exit(1)

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("ERROR: ANTHROPIC_API_KEY not set", file=sys.stderr)
        sys.exit(1)

    target_words = DURATION_WORDS.get(duration, 1400)
    style_desc = STYLE_PROMPTS.get(style, STYLE_PROMPTS["casual"])

    if hosts == 1:
        format_desc = "Один ведущий (host1) — монолог"
        example = '[{"speaker": "host1", "text": "Сегодня мы разберём..."}]'
        host_instruction = "Все реплики от одного ведущего host1 — это Яна."
    else:
        format_desc = "Два ведущих: host1 (Яна) и host2 (Сашка) — диалог"
        example = '[{"speaker": "host1", "text": "..."}, {"speaker": "host2", "text": "..."}]'
        host_instruction = """host1 — Яна: инициирует темы, ведёт линию разговора, объясняет суть живо и доступно.
host2 — Сашка: задаёт уточняющие вопросы, добавляет примеры из жизни, иногда скептически возражает или шутит."""

    # Load tone-of-voice files if exist
    skill_dir = Path(__file__).parent
    tov_block = ""
    tov1_path = skill_dir / "tov.txt"
    tov2_path = skill_dir / "tov_host2.txt"
    if hosts == 1 and tov1_path.exists():
        tov_content = tov1_path.read_text(encoding="utf-8").strip()
        tov_block = f"\n\nТОН ГОЛОСА ВЕДУЩЕГО host1 — Яна (строго соблюдать):\n{tov_content}"
    elif hosts == 2:
        tov_parts = []
        if tov1_path.exists():
            tov_parts.append("ТОН ГОЛОСА host1 — Яна (строго соблюдать):\n" + tov1_path.read_text(encoding="utf-8").strip())
        if tov2_path.exists():
            tov_parts.append("ТОН ГОЛОСА host2 — Сашка (строго соблюдать):\n" + tov2_path.read_text(encoding="utf-8").strip())
        if tov_parts:
            tov_block = "\n\n" + "\n\n".join(tov_parts)

    prompt = f"""Ты — сценарист подкастов. Создай сценарий подкаста на РУССКОМ языке на основе транскрипции.

ФОРМАТ: {format_desc}
СТИЛЬ: {style_desc}
ЦЕЛЕВОЙ ОБЪЁМ: ~{target_words} слов в диалоге
{f'ТЕМА/ЗАГОЛОВОК: {title}' if title else ''}{tov_block}

ВЕДУЩИЕ:
{host_instruction}

ТРЕБОВАНИЯ:
- Язык: только русский, живой разговорный
- НЕ начинай с шаблонного «Привет, друзья! Сегодня у нас...» — смотри тон голоса выше
- Раскрой 3-5 ключевых тезиса из транскрипции с деталями
- Добавь собственные комментарии, аналогии, примеры из жизни
- Закончи не сухим итогом, а живой мыслью или вопросом — смотри тон голоса выше
- НЕ упоминай "транскрипция", "видео", "ютуб" — говори как будто это живое обсуждение
- Реплики должны быть естественной длины (3-6 предложений каждая), ритм разный

ТРАНСКРИПЦИЯ:
{transcript[:8000]}

Верни ТОЛЬКО валидный JSON массив, без пояснений:
{example}"""

    client = anthropic.Anthropic(api_key=api_key)
    response = client.messages.create(
        model="claude-opus-4-5",
        max_tokens=8000,
        messages=[{"role": "user", "content": prompt}],
    )

    raw = response.content[0].text.strip()

    # Extract JSON from response
    import re
    json_match = re.search(r'\[.*\]', raw, re.DOTALL)
    if not json_match:
        print(f"ERROR: Could not parse JSON from response: {raw[:200]}", file=sys.stderr)
        sys.exit(1)

    script = json.loads(json_match.group())
    return script


# ─── ElevenLabs TTS ───────────────────────────────────────────────────────────

# Voice IDs — клонированные голоса
VOICE_IDS = {
    "host1": "mg72moy56JWqniWVE51K",  # Яна (cloned)
    "host2": "aULCkNpYhuwoK9XFScBJ",  # Сашка (cloned)
    "solo":  "mg72moy56JWqniWVE51K",  # Яна (cloned) — для монолога
}

def synthesize_audio(script: list, output_path: str) -> list:
    """
    Synthesize speech for each line, concatenate into MP3.
    Returns list of timecodes: [{"index": i, "speaker": ..., "text": ..., "start_ms": int}]
    """
    try:
        from elevenlabs.client import ElevenLabs
        from elevenlabs import VoiceSettings
    except ImportError:
        print("ERROR: elevenlabs not installed. Run: pip3 install elevenlabs", file=sys.stderr)
        sys.exit(1)

    try:
        from pydub import AudioSegment
    except ImportError:
        print("ERROR: pydub not installed. Run: pip3 install pydub", file=sys.stderr)
        sys.exit(1)

    api_key = os.environ.get("ELEVENLABS_API_KEY")
    if not api_key:
        print("ERROR: ELEVENLABS_API_KEY not set", file=sys.stderr)
        sys.exit(1)

    client = ElevenLabs(api_key=api_key)

    segments = []
    timecodes = []   # {"index", "speaker", "text", "start_ms"}
    current_ms = 0
    total = len(script)

    with tempfile.TemporaryDirectory() as tmpdir:
        for i, line in enumerate(script):
            speaker = line.get("speaker", "host1")
            text = line.get("text", "").strip()
            if not text:
                continue

            voice_id = VOICE_IDS.get(speaker, VOICE_IDS["host1"])
            print(f"  TTS [{i+1}/{total}] {speaker}: {text[:50]}...", file=sys.stderr)

            audio_gen = client.text_to_speech.convert(
                voice_id=voice_id,
                text=text,
                model_id="eleven_multilingual_v2",
                voice_settings=VoiceSettings(
                    stability=0.5,
                    similarity_boost=0.75,
                    style=0.0,
                    use_speaker_boost=True,
                ),
            )

            chunk_path = os.path.join(tmpdir, f"chunk_{i:04d}.mp3")
            with open(chunk_path, "wb") as f:
                for chunk in audio_gen:
                    f.write(chunk)

            seg = AudioSegment.from_mp3(chunk_path)

            # Record timecode at start of this segment
            timecodes.append({
                "index": i,
                "speaker": speaker,
                "text": text,
                "start_ms": current_ms,
            })
            current_ms += len(seg)
            segments.append(seg)

            # Small pause between speakers (300ms)
            if i < total - 1 and script[i+1].get("speaker") != speaker:
                pause = AudioSegment.silent(duration=300)
                segments.append(pause)
                current_ms += 300

        if not segments:
            print("ERROR: No audio segments generated", file=sys.stderr)
            sys.exit(1)

        combined = segments[0]
        for seg in segments[1:]:
            combined += seg

        combined.export(output_path, format="mp3", bitrate="128k")
        total_ms = len(combined)
        print(f"AUDIO_READY:{output_path} ({total_ms//1000}s)", file=sys.stderr)

    return timecodes


# ─── Summary + timecodes ──────────────────────────────────────────────────────
def generate_summary(script: list, timecodes: list, title: str) -> str:
    """
    Build a human-readable summary with timecodes from the script.
    Uses Claude to write 3-5 bullet topics, then attaches real timecodes.
    Falls back to auto-generated summary if Claude is unavailable.
    """
    # Build a lightweight text of the script for summarisation
    script_text = "\n".join(
        f"[{tc['start_ms']//1000}s] {tc['speaker']}: {tc['text']}"
        for tc in timecodes
    )

    # Identify "topic change" moments — every ~3-4 replies = new topic
    topic_timecodes = []
    chunk_size = max(3, len(timecodes) // 5)  # aim for ~5 topics
    for idx in range(0, len(timecodes), chunk_size):
        topic_timecodes.append(timecodes[idx])

    # Try Claude for topic labels
    try:
        import anthropic
        client = anthropic.Anthropic()

        prompt = f"""Ты — редактор подкаста. На основе сценария ниже напиши:
1. Краткое описание выпуска (2-3 предложения, живым языком, без воды)
2. 4-6 тематических блоков с их примерным временем начала

Формат ответа — СТРОГО такой (без лишнего текста):
DESCRIPTION: <текст описания>
TOPICS:
00:00 — <название темы 1>
01:30 — <название темы 2>
...

Временны́е метки бери из скрипта (формат [Xs] в начале каждой реплики).
Округляй до ближайших 30 секунд.

ЗАГОЛОВОК: {title}

СЦЕНАРИЙ:
{script_text[:4000]}"""

        response = client.messages.create(
            model="claude-haiku-4-5",
            max_tokens=600,
            messages=[{"role": "user", "content": prompt}],
        )
        raw = response.content[0].text.strip()

        # Parse response
        description = ""
        topics_lines = []
        in_topics = False
        for line in raw.splitlines():
            if line.startswith("DESCRIPTION:"):
                description = line.replace("DESCRIPTION:", "").strip()
            elif line.startswith("TOPICS:"):
                in_topics = True
            elif in_topics and line.strip():
                topics_lines.append(line.strip())

        if description and topics_lines:
            summary = f"📋 {description}\n\n⏱ Таймкоды:\n" + "\n".join(f"  {t}" for t in topics_lines)
            return summary

    except Exception as e:
        print(f"  (summary via Claude failed: {e}, using fallback)", file=sys.stderr)

    # ── Fallback: auto-generate without Claude ────────────────────────────────
    def ms_to_mmss(ms: int) -> str:
        s = ms // 1000
        return f"{s//60:02d}:{s%60:02d}"

    lines = [f"🎙️ Подкаст: {title}", "", "⏱ Таймкоды:"]
    for tc in topic_timecodes:
        snippet = tc["text"][:60].rstrip() + ("…" if len(tc["text"]) > 60 else "")
        lines.append(f"  {ms_to_mmss(tc['start_ms'])} — {snippet}")
    return "\n".join(lines)


# ─── Telegram publish ─────────────────────────────────────────────────────────
def publish_to_telegram(audio_path: str, title: str, channel: str, caption: str = ""):
    """Send audio file to Telegram channel with optional caption (summary + timecodes)."""
    import asyncio

    try:
        from telegram import Bot
        from telegram.constants import ParseMode
    except ImportError:
        print("ERROR: python-telegram-bot not installed. Run: pip3 install python-telegram-bot", file=sys.stderr)
        sys.exit(1)

    bot_token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not bot_token:
        print("ERROR: TELEGRAM_BOT_TOKEN not set", file=sys.stderr)
        sys.exit(1)

    file_size = os.path.getsize(audio_path) / (1024 * 1024)
    if file_size > 49:
        print(f"ERROR: File too large ({file_size:.1f}MB). Telegram limit is 50MB. Use --duration=short or medium.", file=sys.stderr)
        sys.exit(1)

    # Build caption: title + summary (Telegram caption limit = 1024 chars)
    if not caption:
        caption = f"🎙️ *{title}*"
    else:
        full = f"🎙️ *{title}*\n\n{caption}"
        caption = full[:1024]  # Telegram hard limit

    async def send():
        from telegram.request import HTTPXRequest
        request = HTTPXRequest(connect_timeout=30, read_timeout=300, write_timeout=300, media_write_timeout=300)
        bot = Bot(token=bot_token, request=request)
        with open(audio_path, "rb") as audio_file:
            msg = await bot.send_audio(
                chat_id=channel,
                audio=audio_file,
                caption=caption,
                parse_mode=ParseMode.MARKDOWN,
                title=title,
                performer="Подкаст AI",
            )
        return msg.message_id

    msg_id = asyncio.run(send())
    print(f"PUBLISHED:message_id={msg_id}")


# ─── All-in-one pipeline ──────────────────────────────────────────────────────
def run_all(url: str, hosts: int, style: str, duration: str, title: str, channel: str):
    source_type = detect_source_type(url)
    print(f"📥 Источник: {source_type} — получаю текст...", file=sys.stderr)

    transcript, detected_title = get_content(url)

    print(f"📝 Текст получен: {len(transcript)} символов", file=sys.stderr)

    # Use detected title if user didn't specify
    if not title:
        if detected_title:
            title = detected_title
        else:
            words = transcript.split()[:8]
            title = "Подкаст: " + " ".join(words)

    print("✍️  Генерирую сценарий...", file=sys.stderr)
    script = generate_script(transcript, hosts, style, duration, title)
    print(f"✅ Сценарий: {len(script)} реплик", file=sys.stderr)

    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
        json.dump(script, f, ensure_ascii=False, indent=2)
        script_path = f.name

    with tempfile.NamedTemporaryFile(suffix=".mp3", delete=False) as f:
        audio_path = f.name

    print("🎙️  Синтезирую речь (ElevenLabs)...", file=sys.stderr)
    timecodes = synthesize_audio(script, audio_path)

    file_size = os.path.getsize(audio_path) / (1024 * 1024)
    print(f"📦 Аудио готово: {file_size:.1f}MB", file=sys.stderr)

    print("📋 Генерирую саммери с таймкодами...", file=sys.stderr)
    summary = generate_summary(script, timecodes, title)
    # Save timecodes+summary to file so skill runner can enhance it with Claude
    summary_path = audio_path.replace(".mp3", "_summary.txt")
    Path(summary_path).write_text(summary, encoding="utf-8")
    # Also save timecodes JSON for external use
    tc_path = audio_path.replace(".mp3", "_timecodes.json")
    with open(tc_path, "w", encoding="utf-8") as f:
        json.dump(timecodes, f, ensure_ascii=False, indent=2)
    print(f"SUMMARY_SAVED:{summary_path}", file=sys.stderr)
    print(f"TIMECODES_SAVED:{tc_path}", file=sys.stderr)

    print("📤 Публикую в Telegram...", file=sys.stderr)
    publish_to_telegram(audio_path, title, channel, caption=summary)

    # Cleanup
    os.unlink(script_path)
    os.unlink(audio_path)


# ─── Main ─────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description="Podcast Generator")

    parser.add_argument("--check-env", action="store_true")
    parser.add_argument("--transcript", metavar="URL")
    parser.add_argument("--transcript-file", metavar="FILE")
    parser.add_argument("--generate-script", action="store_true")
    parser.add_argument("--synthesize", action="store_true")
    parser.add_argument("--publish", action="store_true")
    parser.add_argument("--all", action="store_true")

    parser.add_argument("--url", metavar="URL_OR_TEXT")
    parser.add_argument("--script", metavar="FILE")
    parser.add_argument("--audio", metavar="FILE")
    parser.add_argument("--output", metavar="FILE")
    parser.add_argument("--title", default="")
    parser.add_argument("--channel", default="@sweet_news_from_yana")
    parser.add_argument("--hosts", type=int, default=2, choices=[1, 2])
    parser.add_argument("--style", default="casual", choices=["casual", "serious"])
    parser.add_argument("--duration", default="medium", choices=["short", "medium", "long"])
    parser.add_argument("--summary-file", metavar="FILE", help="Path to .txt file with pre-generated summary to use as caption")
    parser.add_argument("--timecodes-file", metavar="FILE", help="Path to timecodes JSON (output of --synthesize)")

    args = parser.parse_args()

    if args.check_env:
        check_env()

    elif args.transcript:
        text = get_transcript(args.transcript)
        out = args.output or "/tmp/transcript.txt"
        Path(out).write_text(text, encoding="utf-8")
        print(f"TRANSCRIPT_SAVED:{out}")
        print(f"LENGTH:{len(text)}")

    elif args.generate_script:
        if args.transcript_file:
            transcript = Path(args.transcript_file).read_text(encoding="utf-8")
        else:
            transcript = sys.stdin.read()
        script = generate_script(transcript, args.hosts, args.style, args.duration, args.title)
        out = args.output or "/tmp/podcast_script.json"
        with open(out, "w", encoding="utf-8") as f:
            json.dump(script, f, ensure_ascii=False, indent=2)
        print(f"SCRIPT_SAVED:{out}")
        print(f"LINES:{len(script)}")

    elif args.synthesize:
        script_path = args.script or "/tmp/podcast_script.json"
        with open(script_path, encoding="utf-8") as f:
            script = json.load(f)
        out = args.output or "/tmp/podcast_output.mp3"
        timecodes = synthesize_audio(script, out)
        # Save timecodes alongside audio
        tc_path = out.replace(".mp3", "_timecodes.json")
        with open(tc_path, "w", encoding="utf-8") as f:
            json.dump(timecodes, f, ensure_ascii=False, indent=2)
        print(f"TIMECODES_SAVED:{tc_path}")
        # Generate fallback summary
        title = args.title or "Подкаст"
        summary = generate_summary(script, timecodes, title)
        summary_path = out.replace(".mp3", "_summary.txt")
        Path(summary_path).write_text(summary, encoding="utf-8")
        print(f"SUMMARY_SAVED:{summary_path}")

    elif args.publish:
        if not args.audio:
            print("ERROR: --audio required", file=sys.stderr)
            sys.exit(1)
        # Load summary from file if provided
        caption = ""
        if args.summary_file and Path(args.summary_file).exists():
            caption = Path(args.summary_file).read_text(encoding="utf-8").strip()
        publish_to_telegram(args.audio, args.title or "Подкаст", args.channel, caption=caption)

    elif args.all:
        url_or_text = args.url
        if not url_or_text:
            print("ERROR: --url required for --all mode", file=sys.stderr)
            sys.exit(1)
        run_all(url_or_text, args.hosts, args.style, args.duration, args.title, args.channel)

    else:
        parser.print_help()


if __name__ == "__main__":
    main()
