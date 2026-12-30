# ╭───────────────────── ✦ ─────────────────────╮
#        S H U B H    M U S I C
# ╰───────────────────── ✦ ─────────────────────╯
#   ◆ Modified & maintained by : Shubh Kumar Mishra (Madara)
#   ◆ GitHub : https://github.com/dev-shubh-madara
#   ◆ Repo   : https://github.com/dev-shubh-madara/shubh-music-bot
# ───────────────────────────────────────────────

# ---------------------------------------------------------------
# 🔸 Shashank YT-API Project
# 🔹 Developed & Maintained by: Shashank Shukla (https://github.com/itzshukla)
# 📅 Copyright © 2025 – All Rights Reserved
# ---------------------------------------------------------------

import asyncio
import logging
import os
import re
import time
import urllib.parse
from typing import Union
import yt_dlp
from pyrogram.enums import MessageEntityType
from pyrogram.types import Message
from py_yt import VideosSearch, Playlist
import aiohttp

LOGGER = logging.getLogger(__name__)

# Songs are downloaded through this API. Put the API address and key between the quotes.
# Do not push your real key to a public repo.
API_URL = "https://apii-d8a3c7eb5f1a.herokuapp.com".rstrip("/")
API_KEY = "stranger_1d697c7ca0124e93"

DOWNLOAD_DIR = "downloads"
KEEP_FILES_SECONDS = 6 * 3600   # downloaded songs are reused for a while, then deleted
_RETRY_STATUS = (429, 500, 502, 503, 504)
FAIL_REASON: dict = {}          # video id -> why the API refused it, shown to the listener
_file_locks: dict = {}
_warned_no_key = False

# One /play used to look the same video up several times (details, track, thumbnail on skip...).
# Results are kept for a while and a lookup that is already running is shared, not repeated.
SEARCH_KEEP_SECONDS = 30 * 60
SEARCH_KEEP_MAX = 500
_search_cache: dict = {}
_search_locks: dict = {}


def time_to_seconds(time):
    stringt = str(time)
    return sum(int(x) * 60 ** i for i, x in enumerate(reversed(stringt.split(":"))))


def extract_video_id(link: str) -> str:
    value = (link or "").strip()
    if not value:
        return ""
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", value):
        return value
    try:
        parsed = urllib.parse.urlparse(value)
        host = (parsed.hostname or "").lower()
        if host.endswith("youtu.be"):
            vid = parsed.path.strip("/").split("/")[0]
        elif parsed.path == "/watch":
            vid = urllib.parse.parse_qs(parsed.query).get("v", [""])[0]
        elif parsed.path.startswith(("/shorts/", "/embed/", "/live/")):
            parts = parsed.path.split("/")
            vid = parts[2] if len(parts) > 2 else ""
        else:
            vid = ""
        if re.fullmatch(r"[A-Za-z0-9_-]{11}", vid):
            return vid
    except Exception:
        pass
    match = re.search(r"(?:v=|youtu\.be/|shorts/|embed/|live/)([A-Za-z0-9_-]{11})", value)
    return match.group(1) if match else ""


async def _search(query: str, limit: int = 1) -> list:
    """The `result` list of a YouTube search, cached. Failed or empty searches are never cached."""
    key = (query, limit)
    now = time.monotonic()
    hit = _search_cache.get(key)
    if hit and now - hit[0] < SEARCH_KEEP_SECONDS:
        return hit[1]
    lock = _search_locks.setdefault(key, asyncio.Lock())
    try:
        async with lock:
            hit = _search_cache.get(key)   # another caller may have filled it while this one waited
            if hit and time.monotonic() - hit[0] < SEARCH_KEEP_SECONDS:
                return hit[1]
            found = (await VideosSearch(query, limit=limit).next())["result"]
            if found:
                if len(_search_cache) >= SEARCH_KEEP_MAX:
                    for old in sorted(_search_cache, key=lambda k: _search_cache[k][0])[:SEARCH_KEEP_MAX // 5]:
                        _search_cache.pop(old, None)
                _search_cache[key] = (time.monotonic(), found)
            return found
    finally:
        _search_locks.pop(key, None)


def fail_message(vidid: str, default: str) -> str:
    reason = FAIL_REASON.pop(vidid, "")
    if reason == "too_long":
        return "That video is too long to play. Please pick a single song."
    if reason == "unavailable":
        return "That video is private, removed or blocked, so I cannot play it. Please try another song."
    if reason == "limit":
        return "The music service has reached its limit for now. Please try again later."
    if reason == "key":
        return "The music service key is missing or wrong. The bot owner needs to check API_KEY."
    return default


def _clean_old_files():
    now = time.time()
    try:
        for name in os.listdir(DOWNLOAD_DIR):
            path = os.path.join(DOWNLOAD_DIR, name)
            if name.endswith((".mp3", ".mp4", ".part")) and now - os.path.getmtime(path) > KEEP_FILES_SECONDS:
                os.remove(path)
    except Exception:
        pass


def _archive(vidid, path, kind):
    try:
        from SHUBHMUSIC.utils.archive import archive_song
        archive_song(vidid, path, kind)
    except Exception as error:
        LOGGER.warning("Archive skipped: %s", error)


async def _fetch(link: str, kind: str, total: int):
    """Download a song (audio) or a video from the API once and return the local file path.

    The file is kept for a while and reused, so seeking or replaying does not use the API again.
    A short hiccup on the API side (timeout, 429, 5xx) is retried; anything else stops at once."""
    global _warned_no_key
    video_id = extract_video_id(link)
    if not video_id:
        return None
    if not API_URL.startswith("http") or API_KEY in ("", "PASTE_API_KEY_HERE"):
        if not _warned_no_key:
            LOGGER.error("API_URL or API_KEY is not set, songs cannot be downloaded. Fill them in at the top of youtube.py.")
            _warned_no_key = True
        FAIL_REASON[video_id] = "key"
        return None

    os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    file_path = os.path.join(DOWNLOAD_DIR, f"{video_id}.{'mp4' if kind == 'video' else 'mp3'}")
    async with _file_locks.setdefault(file_path, asyncio.Lock()):
        if os.path.exists(file_path) and os.path.getsize(file_path) > 0:
            os.utime(file_path, None)
            _archive(video_id, file_path, kind)
            return file_path
        _clean_old_files()
        part = file_path + ".part"
        for attempt in range(3):
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.get(
                        f"{API_URL}/download",
                        params={"url": video_id, "type": kind, "api_key": API_KEY},
                        timeout=aiohttp.ClientTimeout(total=total, sock_read=180),
                    ) as resp:
                        if resp.status == 200:
                            with open(part, "wb") as f:
                                async for chunk in resp.content.iter_chunked(131072):
                                    f.write(chunk)
                            if os.path.getsize(part) > 0:
                                os.replace(part, file_path)
                                _archive(video_id, file_path, kind)
                                return file_path
                            LOGGER.warning("API sent an empty file for %s", video_id)
                        else:
                            LOGGER.error("API download of %s failed: HTTP %s", video_id, resp.status)
                            FAIL_REASON[video_id] = {401: "key", 403: "key", 404: "unavailable",
                                                     413: "too_long", 402: "limit"}.get(resp.status, "")
                            if resp.status not in _RETRY_STATUS:
                                return None
            except (aiohttp.ClientError, asyncio.TimeoutError) as error:
                LOGGER.warning("API download of %s: %s", video_id, error)
            finally:
                if os.path.exists(part):
                    os.remove(part)
            await asyncio.sleep(2 * (attempt + 1))
        return None


async def download_song(link: str) -> str:
    return await _fetch(link, "audio", 300)


async def download_video(link: str) -> str:
    return await _fetch(link, "video", 600)


class YouTubeAPI:
    def __init__(self):
        self.base = "https://www.youtube.com/watch?v="
        self.regex = r"(?:youtube\.com|youtu\.be)"
        self.status = "https://www.youtube.com/oembed?url="
        self.listbase = "https://youtube.com/playlist?list="
        self.reg = re.compile(r"(?:[@-Z\-_]|\[[0-?]*[ -/]*[@-~])")

    async def exists(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        return bool(re.search(self.regex, link))

    async def url(self, message_1: Message) -> Union[str, None]:
        messages = [message_1]
        if message_1.reply_to_message:
            messages.append(message_1.reply_to_message)
        for message in messages:
            if message.entities:
                for entity in message.entities:
                    if entity.type == MessageEntityType.URL:
                        text = message.text or message.caption
                        return text[entity.offset: entity.offset + entity.length]
            elif message.caption_entities:
                for entity in message.caption_entities:
                    if entity.type == MessageEntityType.TEXT_LINK:
                        return entity.url
        return None

    async def details(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        for result in await _search(link, 1):
            title = result["title"]
            duration_min = result["duration"]
            thumbnail = result["thumbnails"][0]["url"].split("?")[0]
            vidid = result["id"]
            duration_sec = int(time_to_seconds(duration_min)) if duration_min else 0
        return title, duration_min, duration_sec, thumbnail, vidid

    async def warm(self, links, videoid: Union[bool, str] = None, workers: int = 6):
        """Looks up many songs at once (a playlist), so the loop that queues them finds every answer ready."""
        gate = asyncio.Semaphore(workers)

        async def one(link):
            async with gate:
                await self.details(link, videoid)
        await asyncio.gather(*(one(link) for link in links), return_exceptions=True)

    async def title(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        for result in await _search(link, 1):
            return result["title"]

    async def duration(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        for result in await _search(link, 1):
            return result["duration"]

    async def thumbnail(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        for result in await _search(link, 1):
            return result["thumbnails"][0]["url"].split("?")[0]

    async def video(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        try:
            downloaded_file = await download_video(link)
            if downloaded_file:
                return 1, downloaded_file
            return 0, "Video download failed"
        except Exception as e:
            return 0, f"Video download error: {e}"

    async def playlist(self, link, limit, user_id, videoid: Union[bool, str] = None):
        if videoid:
            link = self.listbase + link
        if "&" in link:
            link = link.split("&")[0]
        try:
            plist = await Playlist.get(link)
        except Exception:
            return []
        videos = plist.get("videos") or []
        ids = []
        for data in videos[:limit]:
            if not data:
                continue
            vid = data.get("id")
            if not vid:
                continue
            ids.append(vid)
        return ids

    async def track(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        for result in await _search(link, 1):
            title = result["title"]
            duration_min = result["duration"]
            vidid = result["id"]
            yturl = result["link"]
            thumbnail = result["thumbnails"][0]["url"].split("?")[0]
        track_details = {
            "title": title,
            "link": yturl,
            "vidid": vidid,
            "duration_min": duration_min,
            "thumb": thumbnail,
        }
        return track_details, vidid

    async def formats(self, link: str, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        ytdl_opts = {"quiet": True}
        ydl = yt_dlp.YoutubeDL(ytdl_opts)
        with ydl:
            formats_available = []
            r = ydl.extract_info(link, download=False)
            for format in r["formats"]:
                try:
                    if "dash" not in str(format["format"]).lower():
                        formats_available.append(
                            {
                                "format": format["format"],
                                "filesize": format.get("filesize"),
                                "format_id": format["format_id"],
                                "ext": format["ext"],
                                "format_note": format["format_note"],
                                "yturl": link,
                            }
                        )
                except Exception:
                    continue
        return formats_available, link

    async def slider(self, link: str, query_type: int, videoid: Union[bool, str] = None):
        if videoid:
            link = self.base + link
        if "&" in link:
            link = link.split("&")[0]
        result = await _search(link, 10)
        title = result[query_type]["title"]
        duration_min = result[query_type]["duration"]
        vidid = result[query_type]["id"]
        thumbnail = result[query_type]["thumbnails"][0]["url"].split("?")[0]
        return title, duration_min, thumbnail, vidid

    async def download(
        self,
        link: str,
        mystic,
        video: Union[bool, str] = None,
        videoid: Union[bool, str] = None,
        songaudio: Union[bool, str] = None,
        songvideo: Union[bool, str] = None,
        format_id: Union[bool, str] = None,
        title: Union[bool, str] = None,
    ) -> str:
        if videoid:
            link = self.base + link
        if video:
            downloaded_file = await download_video(link)
        else:
            downloaded_file = await download_song(link)
        if not downloaded_file:
            # callers catch this and show "could not play"; they never get an empty path
            raise RuntimeError("The music API could not provide this song")
        return downloaded_file, True


YouTube = YouTubeAPI()
