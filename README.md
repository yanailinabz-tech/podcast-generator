# 🎙️ podcast-generator — Claude Code Skill

A Claude Code skill that turns any YouTube video, webpage, or raw transcript into a Russian-language podcast and publishes it to a Telegram channel.

**Voices**: Uses your cloned ElevenLabs voices (two hosts by default).
**Language**: Always Russian.
**Output**: MP3 audio + summary with timecodes posted to Telegram.

## Demo

```
/podcast https://youtu.be/dQw4w9WgXcQ
/podcast https://vc.ru/ai/123456-statya
/podcast Вот текст транскрипции который я хочу превратить в подкаст...
```

Claude will ask about format (if not specified via flags), then:
1. Fetch transcript / scrape webpage
2. Generate a two-host Russian dialogue via Claude
3. Synthesize audio via ElevenLabs (your cloned voices)
4. Write a summary with timecodes
5. Post MP3 + caption to your Telegram channel

## Installation

### 1. Install the skill

```bash
# Clone into your Claude Code skills directory
git clone https://github.com/YOUR_USERNAME/podcast-generator \
  ~/.claude/skills/podcast-generator
```

Or if you use the Claude Code plugin marketplace — install from there.

### 2. Install Python dependencies

```bash
pip3 install youtube-transcript-api elevenlabs pydub python-telegram-bot yt-dlp
# Optional but recommended for better webpage extraction:
pip3 install trafilatura
```

### 3. Configure credentials

```bash
cp ~/.claude/skills/podcast-generator/.env.example \
   ~/.claude/skills/podcast-generator/.env
```

Edit `.env`:

```env
ELEVENLABS_API_KEY=your_elevenlabs_api_key_here
TELEGRAM_BOT_TOKEN=your_telegram_bot_token_here
```

**Getting ElevenLabs API key:** https://elevenlabs.io/app/settings/api-keys
**Getting Telegram Bot Token:** message [@BotFather](https://t.me/BotFather) → `/newbot`

### 4. Configure your voices and channel

Edit `podcast.py` — find `VOICE_IDS` and `--channel` default:

```python
# Voice IDs — get yours from ElevenLabs or use premade voices
VOICE_IDS = {
    "host1": "YOUR_VOICE_ID_1",   # e.g. your cloned voice
    "host2": "YOUR_VOICE_ID_2",   # e.g. another cloned voice
    "solo":  "YOUR_VOICE_ID_1",   # for single-host mode
}
```

To find your voice IDs:
```python
from elevenlabs.client import ElevenLabs
client = ElevenLabs(api_key="YOUR_KEY")
for v in client.voices.get_all().voices:
    print(f"{v.voice_id} | {v.name} | {v.category}")
```

Change the default Telegram channel in `main()`:
```python
parser.add_argument("--channel", default="@your_channel_name")
```

### 5. Make your Telegram bot an admin

Add your bot as an administrator of the channel with **Post Messages** permission.

### 6. Verify setup

```bash
python3 ~/.claude/skills/podcast-generator/podcast.py --check-env
# Should print: ENV_OK
```

## Usage

### Via Claude Code (recommended)

Just type in chat:

```
/podcast https://youtu.be/VIDEO_ID
/podcast https://anywebsite.com/article
/podcast [paste raw transcript text here]
```

Claude will ask about format if not specified via flags.

### Flags

| Flag | Values | Default |
|------|--------|---------|
| `--hosts` | `1`, `2` | `2` |
| `--style` | `casual`, `serious` | `casual` |
| `--duration` | `short` (~3 min), `medium` (~7 min), `long` (~15 min) | `medium` |

Examples:
```
/podcast https://youtu.be/ID --hosts=1 --style=serious --duration=short
/podcast https://vc.ru/article --hosts=2 --style=casual --duration=long
```

### Direct Python CLI

```bash
# Full pipeline
python3 podcast.py --all \
  --url "https://youtu.be/ID" \
  --hosts 2 --style casual --duration medium \
  --title "Episode title" \
  --channel "@your_channel"

# Step by step
python3 podcast.py --transcript "https://youtu.be/ID" --output /tmp/t.txt
python3 podcast.py --generate-script --transcript-file /tmp/t.txt --output /tmp/script.json
python3 podcast.py --synthesize --script /tmp/script.json --output /tmp/out.mp3
python3 podcast.py --publish --audio /tmp/out.mp3 --title "Title" --summary-file /tmp/summary.txt
```

## Architecture

```
Input (YouTube / URL / text)
    ↓
[youtube-transcript-api / yt-dlp / trafilatura]  ← transcript extraction
    ↓
[Claude claude-opus-4-5]  ← generates Russian dialogue script (JSON)
    ↓
[ElevenLabs eleven_multilingual_v2]  ← TTS for each line, two voices
    ↓
[pydub]  ← concatenate audio segments + pauses
    ↓
[Claude]  ← writes summary + timecodes from script
    ↓
[python-telegram-bot]  ← sends MP3 + caption to Telegram channel
```

## How timecodes work

During synthesis, the script tracks the exact millisecond offset of each dialogue line as it's generated. These real timecodes (not estimated) are saved to `*_timecodes.json`, then Claude reads the script + timecodes to write a meaningful summary with accurate `MM:SS` markers.

## Supported input sources

| Source | How it works |
|--------|-------------|
| YouTube URL | `youtube-transcript-api` first, `yt-dlp` as fallback |
| Any webpage | `trafilatura` (if installed) → regex HTML stripping fallback |
| Raw text | Used directly as-is |

## Requirements

- Python 3.10+
- Claude Code with an active session
- ElevenLabs account (free tier: ~10 min audio/month)
- Telegram bot with admin rights in target channel

## Troubleshooting

**`No transcript found`** — YouTube has disabled subtitles. The skill tries `youtube-transcript-api` and `yt-dlp` automatically. If both fail, paste the transcript manually.

**`ConnectTimeout` on Telegram publish** — large files need time to upload. The skill uses 300s write timeout by default.

**`ANTHROPIC_API_KEY not set` in subprocess** — Claude Code doesn't export its API key to child processes. The skill handles this: dialogue generation runs inside Claude Code's context, not as a subprocess.

## License

MIT
