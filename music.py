# -*- coding: utf-8 -*-
"""小满桌宠 - 音乐引擎 (网易云音乐搜索 + Meting API 播放)"""

import json
import urllib.request
import urllib.parse
import urllib.error
import os
from typing import Optional

NETEASE_SEARCH = "https://music.163.com/api/search/get"
METING_API = "https://api.injahow.cn/meting/"


def _netease_search(query: str, limit: int = 5) -> list[dict]:
    """搜索网易云音乐"""
    params = urllib.parse.urlencode({"s": query, "type": "1", "limit": limit})
    url = f"{NETEASE_SEARCH}?{params}"
    try:
        req = urllib.request.Request(url, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Referer": "https://music.163.com/",
            "Accept": "application/json",
        })
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return []

    songs = []
    for item in data.get("result", {}).get("songs", [])[:limit]:
        try:
            artists = "/".join(a.get("name", "") for a in item.get("artists", []))
            album = item.get("album", {})
            duration = item.get("duration", 0) / 1000  # ms → s
            mins, secs = divmod(int(duration), 60)
            songs.append({
                "title": item.get("name", "未知歌曲"),
                "artist": artists,
                "video_id": str(item.get("id", "")),
                "duration": f"{mins}:{secs:02d}",
                "duration_sec": int(duration),
                "source": "netease",
                "cover": album.get("picUrl", ""),
                "album": album.get("name", ""),
            })
        except Exception:
            continue
    return songs


def _meting_song(song_id: str) -> Optional[dict]:
    """获取歌曲详情"""
    try:
        req = urllib.request.Request(
            f"{METING_API}?server=netease&type=song&id={song_id}",
            headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        if isinstance(data, list) and data:
            return data[0]
        if isinstance(data, dict) and "title" in data:
            return data
    except Exception:
        pass
    return None


def _meting_url(song_id: str) -> Optional[str]:
    """获取歌曲播放 URL"""
    try:
        req = urllib.request.Request(
            f"{METING_API}?server=netease&type=url&id={song_id}",
            headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        url = None
        if isinstance(data, dict):
            url = data.get("url")
        elif isinstance(data, list) and data:
            url = data[0].get("url") if isinstance(data[0], dict) else str(data[0])
        if url and url.startswith("http"):
            return url
    except Exception:
        pass
    return None


def search_music(query: str, max_results: int = 5) -> list[dict]:
    """搜索歌曲"""
    songs = _netease_search(query, max_results)
    if songs:
        return songs
    return [{"error": "搜索失败，请稍后再试"}]


def get_audio_url(video_id: str) -> Optional[str]:
    """获取歌曲播放链接"""
    if not video_id:
        return None
    # 已经是 URL
    if video_id.startswith("http"):
        return video_id
    # 网易云 ID → Meting 直接返回音频流 URL
    return f"{METING_API}?server=netease&type=url&id={video_id}"


def download_audio(audio_url: str, output_dir: str) -> Optional[str]:
    """下载音频到指定目录"""
    if not audio_url or not audio_url.startswith("http"):
        return None
    try:
        filename = f"music_{abs(hash(audio_url)) % 100000}.mp3"
        filepath = os.path.join(output_dir, filename)
        req = urllib.request.Request(audio_url, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        })
        with urllib.request.urlopen(req, timeout=60) as resp:
            with open(filepath, "wb") as f:
                f.write(resp.read())
        return filepath
    except Exception:
        return None
