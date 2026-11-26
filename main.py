#!/usr/bin/env python3
"""TUI for syncing and downloading YouTube channels using per-folder .sync workspaces."""

import json
import re
import subprocess
from pathlib import Path

import questionary
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

console = Console()
MEDIA_EXTS = {".mp4", ".mp3", ".m4a", ".opus", ".webm", ".mkv"}
RECENT_FILE = Path.home() / ".config" / "yt-sync" / "workspaces.json"


def load_recent_workspaces() -> list[str]:
    if not RECENT_FILE.exists():
        return []
    try:
        data = json.loads(RECENT_FILE.read_text(encoding="utf-8"))
        return [p for p in data if Path(p).is_dir()]
    except Exception:
        return []


def save_recent_workspace(media_dir: Path) -> None:
    RECENT_FILE.parent.mkdir(parents=True, exist_ok=True)
    recent = [p for p in load_recent_workspaces() if p != str(media_dir)]
    recent.insert(0, str(media_dir))
    RECENT_FILE.write_text(json.dumps(recent[:10], indent=2) + "\n", encoding="utf-8")


def norm(text: str) -> str:
    return re.sub(r"[^a-z0-9\u0600-\u06ff]+", "", text.lower())


def normalize_channel_url(url: str) -> str:
    url = url.strip().rstrip("/")
    if not url.endswith(("/videos", "/shorts", "/streams")):
        url = f"{url}/videos"
    return url


def load_archive(archive_path: Path) -> set[str]:
    if not archive_path.exists():
        return set()
    ids = set()
    for line in archive_path.read_text(encoding="utf-8").splitlines():
        parts = line.strip().split()
        if len(parts) >= 2:
            ids.add(parts[1])
    return ids


def sync_channel(channel_url: str, media_dir: Path) -> None:
    sync_dir = media_dir / ".sync"
    sync_dir.mkdir(parents=True, exist_ok=True)
    archive_path = sync_dir / "archive.txt"
    list_path = sync_dir / "download_list.txt"

    local_norms = {
        norm(p.stem)
        for p in media_dir.iterdir()
        if p.is_file() and p.suffix.lower() in MEDIA_EXTS
    }
    archived_ids = load_archive(archive_path)

    with console.status(f"[bold cyan]Checking {channel_url}...[/bold cyan]", spinner="dots"):
        raw = subprocess.check_output(
            ["yt-dlp", "--flat-playlist", "--print", "%(id)s\t%(title)s", channel_url],
            text=True,
        )

    missing: list[tuple[str, str]] = []
    matched_ids: list[str] = []

    for line in raw.strip().splitlines():
        if "\t" not in line:
            continue
        vid, title = line.split("\t", 1)
        if vid in archived_ids or norm(title) in local_norms:
            if vid not in archived_ids:
                matched_ids.append(vid)
        else:
            missing.append((vid, title))

    if matched_ids:
        with archive_path.open("a", encoding="utf-8") as f:
            for vid in matched_ids:
                f.write(f"youtube {vid}\n")

    if missing:
        lines = [f"https://www.youtube.com/watch?v={vid}  # {title}" for vid, title in missing]
        list_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

        table = Table(title=f"Found {len(missing)} missing tracks", show_lines=False)
        table.add_column("#", style="dim", width=4)
        table.add_column("ID", style="cyan", width=13)
        table.add_column("Title", style="white")
        for idx, (vid, title) in enumerate(missing, 1):
            table.add_row(str(idx), vid, title)
        console.print(table)
        console.print(f"[green]Saved to:[/green] {list_path}\n")
    else:
        list_path.write_text("", encoding="utf-8")
        console.print("[bold green]Everything is up to date![/bold green]\n")


def download_tracks(media_dir: Path, mp4: bool = False) -> None:
    sync_dir = media_dir / ".sync"
    archive_path = sync_dir / "archive.txt"
    list_path = sync_dir / "download_list.txt"

    if not list_path.exists() or not list_path.read_text(encoding="utf-8").strip():
        console.print("[yellow]download_list.txt is empty. Run Sync first.[/yellow]\n")
        return

    cmd = [
        "yt-dlp",
        "--download-archive", str(archive_path),
        "-a", str(list_path),
        "-o", str(media_dir / "%(title)s.%(ext)s"),
    ]
    if mp4:
        cmd += ["-f", "bestvideo+bestaudio/best", "--merge-output-format", "mp4", "--embed-metadata"]
    else:
        cmd += [
            "-f", "bestaudio/best",
            "-x",
            "--audio-format", "mp3",
            "--audio-quality", "0",
            "--embed-metadata",
            "--embed-thumbnail",
        ]

    subprocess.run(cmd, check=True)
    console.print("[bold green]Download complete![/bold green]\n")


def open_workspace() -> tuple[str, Path] | None:
    recent = load_recent_workspaces()
    loc: str | None = None

    if recent:
        choice = questionary.select(
            "Select workspace:",
            choices=[*recent, "Browse another folder..."],
        ).ask()
        if not choice:
            return None
        if choice != "Browse another folder...":
            loc = choice

    if not loc:
        loc = questionary.path(
            "Workspace folder:",
            only_directories=True,
        ).ask()
    if not loc:
        return None

    media_dir = Path(loc).expanduser().resolve()
    config_path = media_dir / ".sync" / "config.json"
    if not config_path.exists():
        console.print(f"[red]No .sync/config.json found in {media_dir}[/red]\n")
        return None

    data = json.loads(config_path.read_text(encoding="utf-8"))
    channel_url = data.get("channel_url")
    if not channel_url:
        console.print("[red]Invalid config.json: missing channel_url[/red]\n")
        return None

    save_recent_workspace(media_dir)
    console.print(f"[green]Opened workspace:[/green] {media_dir} ({channel_url})\n")
    return channel_url, media_dir


def new_workspace() -> tuple[str, Path] | None:
    loc = questionary.path(
        "New workspace folder:",
        only_directories=True,
    ).ask()
    if not loc:
        return None

    url = questionary.text("YouTube channel URL:").ask()
    if not url:
        return None

    media_dir = Path(loc).expanduser().resolve()
    sync_dir = media_dir / ".sync"
    sync_dir.mkdir(parents=True, exist_ok=True)

    channel_url = normalize_channel_url(url)
    (sync_dir / "config.json").write_text(
        json.dumps({"channel_url": channel_url}, indent=2) + "\n",
        encoding="utf-8",
    )
    save_recent_workspace(media_dir)
    console.print(f"[green]Created workspace:[/green] {media_dir} ({channel_url})\n")
    return channel_url, media_dir


def select_workspace() -> tuple[str, Path] | None:
    while True:
        choice = questionary.select(
            "Workspace:",
            choices=[
                "Open existing workspace",
                "New workspace",
                "Exit",
            ],
        ).ask()
        if not choice or choice == "Exit":
            return None
        ws = open_workspace() if choice == "Open existing workspace" else new_workspace()
        if ws:
            return ws


def main() -> None:
    console.print(Panel.fit("[bold magenta]YT-Sync[/bold magenta] — Workspace Channel Sync & MP3 Downloader"))
    ws = select_workspace()
    if not ws:
        return
    channel_url, media_dir = ws

    while True:
        action = questionary.select(
            f"Workspace: {media_dir.name} ({channel_url})",
            choices=[
                "Sync (check channel & update download_list.txt)",
                "Download (highest quality MP3)",
                "Download (MP4 video)",
                "Switch workspace",
                "Exit",
            ],
        ).ask()

        if not action or action == "Exit":
            break
        elif action.startswith("Sync"):
            sync_channel(channel_url, media_dir)
        elif action == "Download (highest quality MP3)":
            download_tracks(media_dir, mp4=False)
        elif action == "Download (MP4 video)":
            download_tracks(media_dir, mp4=True)
        elif action == "Switch workspace":
            new_ws = select_workspace()
            if new_ws:
                channel_url, media_dir = new_ws


if __name__ == "__main__":
    main()
