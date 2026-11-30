import asyncio
import base64
import os
import shutil
import tempfile
import uuid
from pathlib import Path
import yt_dlp

DOWNLOAD_DIR = Path("downloads")
DOWNLOAD_DIR.mkdir(exist_ok=True)


class MediaDownloadError(Exception):
    """Понятный код ошибки для обработки в bot.py."""
    def __init__(self, code: str):
        self.code = code
        super().__init__(code)


def _find_ffmpeg() -> str | None:
    env_path = os.getenv("FFMPEG_LOCATION")
    if env_path and os.path.exists(env_path):
        return env_path
    return shutil.which("ffmpeg")


def _resolve_cookies_file() -> str | None:
    """Создаёт временный cookies.txt из COOKIES_B64 или использует файл на диске."""
    cookies_b64 = os.getenv("COOKIES_B64", "").strip()
    if cookies_b64:
        try:
            raw = base64.b64decode(cookies_b64)
            tmp_path = Path(tempfile.gettempdir()) / "yt_dlp_cookies.txt"
            tmp_path.write_bytes(raw)
            return str(tmp_path)
        except Exception:
            pass

    cookies_file = os.getenv("COOKIES_FILE", "cookies.txt")
    if os.path.exists(cookies_file):
        return cookies_file

    return None


def _build_ydl_opts(mode: str, out_tmpl: str) -> dict:
    ffmpeg_path = _find_ffmpeg()
    cookies_path = _resolve_cookies_file()

    opts: dict = {
        "outtmpl": out_tmpl,
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "extractor_args": {
            "youtube": {
                "player_client": ["android", "web", "tv"],
            }
        },
        "http_headers": {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36"
            )
        },
    }

    if ffmpeg_path:
        opts["ffmpeg_location"] = ffmpeg_path

    if cookies_path:
        opts["cookiefile"] = cookies_path

    proxy_url = os.getenv("PROXY_URL", "").strip()
    if proxy_url:
        opts["proxy"] = proxy_url

    if mode == "mp3":
        opts.update({
            "format": "bestaudio/best",
            "postprocessors": [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }],
        })
    else:
        if ffmpeg_path:
            opts["format"] = (
                "bestvideo[height<=720][ext=mp4]+bestaudio[ext=m4a]/"
                "best[height<=720][ext=mp4]/best[height<=720]"
            )
            opts["merge_output_format"] = "mp4"
        else:
            opts["format"] = "best[height<=720][ext=mp4]/best[height<=720]"

    return opts


def _sync_download(url: str, mode: str) -> str:
    unique_prefix = uuid.uuid4().hex[:12]
    out_tmpl = str(DOWNLOAD_DIR / f"{unique_prefix}_%(title).40s.%(ext)s")
    opts = _build_ydl_opts(mode, out_tmpl)

    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
            filename = Path(ydl.prepare_filename(info))

            if mode == "mp3":
                mp3_path = filename.with_suffix(".mp3")
                if mp3_path.exists():
                    return str(mp3_path)

            if filename.exists():
                return str(filename)

            matches = sorted(
                DOWNLOAD_DIR.glob(f"{unique_prefix}_*"),
                key=os.path.getmtime,
                reverse=True,
            )
            if matches:
                return str(matches[0])

        raise MediaDownloadError("not_found")

    except yt_dlp.utils.DownloadError as e:
        err_text = str(e).lower()
        auth_markers = (
            "sign in to confirm",
            "not a bot",
            "429",
            "too many requests",
            "login",
            "rate-limit",
            "cookies",
            "checkpoint",
        )
        if any(marker in err_text for marker in auth_markers):
            raise MediaDownloadError("auth_or_limit")
        raise MediaDownloadError("download_failed")


async def download_media(url: str, mode: str = "video") -> str:
    return await asyncio.to_thread(_sync_download, url, mode)