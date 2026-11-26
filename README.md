# yt-sync

Interactive TUI for syncing YouTube channels into local folder workspaces using `yt-dlp`.

## Features
- **Per-folder workspaces** (`.sync/config.json`, `archive.txt`, `download_list.txt`)
- **Open / New workspace** menu
- **Sync** channel with loading spinner and missing-track table
- **Download** as highest-quality MP3 (`bestaudio/best`, `--audio-quality 0`) or MP4

## Usage
```fish
uv run main.py
```
