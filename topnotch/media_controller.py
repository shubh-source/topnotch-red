from __future__ import annotations

import ctypes
import json
import os
import threading
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Dict, Optional, Tuple

import psutil
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QPixmap


VK_VOLUME_MUTE = 0xAD
VK_VOLUME_DOWN = 0xAE
VK_VOLUME_UP = 0xAF
VK_MEDIA_NEXT_TRACK = 0xB0
VK_MEDIA_PREV_TRACK = 0xB1
VK_MEDIA_PLAY_PAUSE = 0xB3
KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
WM_APPCOMMAND = 0x0319
APPCOMMAND_MEDIA_NEXTTRACK = 11
APPCOMMAND_MEDIA_PREVIOUSTRACK = 12
APPCOMMAND_MEDIA_PLAY_PAUSE = 14

SPOTIFY_IDLE_TITLES = {"spotify", "spotify free", "spotify premium", "spotify - web player"}


@dataclass
class MediaInfo:
    title: str = "Nothing Playing"
    artist: str = "Play music on Spotify to control it here"
    app_name: str = ""
    is_playing: bool = False
    has_session: bool = False
    spotify_running: bool = False
    thumbnail_bytes: Optional[bytes] = None

    def to_pixmap(self) -> Optional[QPixmap]:
        if not self.thumbnail_bytes:
            return None
        pixmap = QPixmap()
        if pixmap.loadFromData(self.thumbnail_bytes):
            return pixmap
        return None


class MediaController(QObject):
    """Controls & reads Spotify / Windows media using native user32.dll (App-Control safe)."""

    media_updated = Signal(object)  # emits MediaInfo

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._stop_event = threading.Event()
        self._last_signature: Optional[tuple] = None
        self._art_cache: Dict[str, Optional[bytes]] = {}
        self._last_track_label: Tuple[str, str] = ("", "")
        self._thread = threading.Thread(target=self._poll_loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()

    def toggle_play_pause(self) -> None:
        running, titles = self._get_spotify_window_titles()
        if not running or not titles:
            threading.Thread(target=self._launch_and_play, daemon=True).start()
            return
        self._send_spotify_command(APPCOMMAND_MEDIA_PLAY_PAUSE, VK_MEDIA_PLAY_PAUSE)

    def next_track(self) -> None:
        self._send_spotify_command(APPCOMMAND_MEDIA_NEXTTRACK, VK_MEDIA_NEXT_TRACK)

    def previous_track(self) -> None:
        self._send_spotify_command(APPCOMMAND_MEDIA_PREVIOUSTRACK, VK_MEDIA_PREV_TRACK)

    def volume_up(self) -> None:
        self._send_media_key(VK_VOLUME_UP)

    def volume_down(self) -> None:
        self._send_media_key(VK_VOLUME_DOWN)

    def volume_mute(self) -> None:
        self._send_media_key(VK_VOLUME_MUTE)

    def _launch_and_play(self) -> None:
        self.open_spotify()
        for _ in range(20):
            time.sleep(0.5)
            hwnd = self._find_spotify_hwnd()
            if hwnd:
                time.sleep(1.2)
                self._send_spotify_command(APPCOMMAND_MEDIA_PLAY_PAUSE, VK_MEDIA_PLAY_PAUSE)
                return

    def open_spotify(self) -> None:
        try:
            os.startfile("spotify:")
        except Exception:
            pass

    def _find_spotify_hwnd(self) -> Optional[int]:
        pids = {
            p.pid
            for p in psutil.process_iter(["name"])
            if (p.info.get("name") or "").lower() == "spotify.exe"
        }
        if not pids:
            return None
        user32 = ctypes.windll.user32
        found: list[int] = []

        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def enum_cb(hwnd, _):
            pid = ctypes.c_ulong()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value in pids:
                cls = ctypes.create_unicode_buffer(64)
                user32.GetClassNameW(hwnd, cls, 64)
                if cls.value.startswith("Chrome_WidgetWin"):
                    length = user32.GetWindowTextLengthW(hwnd)
                    if length > 0:
                        found.append(int(hwnd))
                        return False
            return True

        try:
            user32.EnumWindows(enum_cb, 0)
        except Exception:
            pass
        return found[0] if found else None

    def _send_spotify_command(self, app_cmd: int, vk_code: int) -> None:
        hwnd = self._find_spotify_hwnd()
        if hwnd:
            try:
                ctypes.windll.user32.PostMessageW(hwnd, WM_APPCOMMAND, hwnd, app_cmd << 16)
                return
            except Exception:
                pass
        self._send_media_key(vk_code)

    @staticmethod
    def _send_media_key(vk_code: int) -> None:
        try:
            user32 = ctypes.windll.user32
            user32.keybd_event(vk_code, 0, KEYEVENTF_EXTENDEDKEY, 0)
            user32.keybd_event(vk_code, 0, KEYEVENTF_EXTENDEDKEY | KEYEVENTF_KEYUP, 0)
        except Exception:
            pass

    def _poll_loop(self) -> None:
        while not self._stop_event.is_set():
            info = self._fetch_spotify_info()
            sig = (
                info.has_session,
                info.spotify_running,
                info.title,
                info.artist,
                info.is_playing,
                len(info.thumbnail_bytes) if info.thumbnail_bytes else 0,
            )
            if sig != self._last_signature:
                self._last_signature = sig
                self.media_updated.emit(info)
            time.sleep(0.9)

    def _get_spotify_window_titles(self) -> Tuple[bool, list[str]]:
        pids = {
            p.pid
            for p in psutil.process_iter(["name"])
            if (p.info.get("name") or "").lower() == "spotify.exe"
        }
        if not pids:
            return False, []

        user32 = ctypes.windll.user32
        titles: list[str] = []

        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def enum_cb(hwnd, _):
            pid = ctypes.c_ulong()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value in pids:
                cls = ctypes.create_unicode_buffer(64)
                user32.GetClassNameW(hwnd, cls, 64)
                if not cls.value.startswith("Chrome_WidgetWin"):
                    return True
                length = user32.GetWindowTextLengthW(hwnd)
                if length > 0:
                    buf = ctypes.create_unicode_buffer(length + 1)
                    user32.GetWindowTextW(hwnd, buf, length + 1)
                    val = buf.value.strip()
                    if val and val not in {"MSCTFIME UI", "Default IME"} and not val.startswith("GDI+ Window"):
                        titles.append(val)
            return True

        try:
            user32.EnumWindows(enum_cb, 0)
        except Exception:
            pass
        return True, titles

    def _fetch_spotify_info(self) -> MediaInfo:
        running, titles = self._get_spotify_window_titles()
        if not running:
            return MediaInfo(
                title="Spotify Not Running",
                artist="Click 'Open Spotify' to launch",
                app_name="SPOTIFY",
                is_playing=False,
                has_session=False,
                spotify_running=False,
            )

        # Look for "Artist - Song Title" or single-title state (e.g. "Advertisement")
        for raw_title in titles:
            if raw_title.lower() in SPOTIFY_IDLE_TITLES:
                continue
            if " - " in raw_title:
                artist, song = raw_title.split(" - ", 1)
                artist = artist.strip()
                song = song.strip()
                self._last_track_label = (song, artist)
                art = self._fetch_album_art(artist, song)
                return MediaInfo(
                    title=song,
                    artist=artist,
                    app_name="SPOTIFY",
                    is_playing=True,
                    has_session=True,
                    spotify_running=True,
                    thumbnail_bytes=art,
                )
            # Single title like "Advertisement" or podcast/episode name
            return MediaInfo(
                title=raw_title,
                artist="Spotify · Playing",
                app_name="SPOTIFY",
                is_playing=True,
                has_session=True,
                spotify_running=True,
            )

        # Spotify is running but paused / minimized
        last_song, last_artist = self._last_track_label
        if last_song:
            return MediaInfo(
                title=last_song,
                artist=f"{last_artist} · Paused",
                app_name="SPOTIFY",
                is_playing=False,
                has_session=True,
                spotify_running=True,
                thumbnail_bytes=self._art_cache.get(f"{last_artist}::{last_song}"),
            )

        return MediaInfo(
            title="Spotify Ready",
            artist="Press Play or open Spotify to start",
            app_name="SPOTIFY",
            is_playing=False,
            has_session=True,
            spotify_running=True,
        )

    def _fetch_album_art(self, artist: str, song: str) -> Optional[bytes]:
        key = f"{artist}::{song}"
        if key in self._art_cache:
            return self._art_cache[key]

        clean_song = song.split(" (")[0].split(" [")[0].split(" - ")[0].strip()
        queries = [f"{artist} {song}"]
        if clean_song and clean_song != song:
            queries.append(f"{artist} {clean_song}")

        # 1. Try iTunes Search API
        for q_text in queries:
            try:
                query = urllib.parse.quote(q_text)
                url = f"https://itunes.apple.com/search?term={query}&limit=1&entity=song"
                req = urllib.request.Request(url, headers={"User-Agent": "TopNotch/1.0"})
                with urllib.request.urlopen(req, timeout=2.5) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                results = data.get("results") or []
                if results:
                    art_url = results[0].get("artworkUrl100", "").replace("100x100bb", "256x256bb")
                    if art_url:
                        with urllib.request.urlopen(art_url, timeout=2.5) as img_resp:
                            img_bytes = img_resp.read()
                            self._art_cache[key] = img_bytes
                            return img_bytes
            except Exception:
                pass

        # 2. Fallback: Deezer public search API
        for q_text in queries:
            try:
                query = urllib.parse.quote(q_text)
                url = f"https://api.deezer.com/search?q={query}&limit=1"
                req = urllib.request.Request(url, headers={"User-Agent": "TopNotch/1.0"})
                with urllib.request.urlopen(req, timeout=2.5) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                results = data.get("data") or []
                if results:
                    album = results[0].get("album") or {}
                    art_url = album.get("cover_medium") or album.get("cover_big") or album.get("cover")
                    if art_url:
                        with urllib.request.urlopen(art_url, timeout=2.5) as img_resp:
                            img_bytes = img_resp.read()
                            self._art_cache[key] = img_bytes
                            return img_bytes
            except Exception:
                pass

        self._art_cache[key] = None
        return None
