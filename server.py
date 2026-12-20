#!/usr/bin/env python3
"""
YouTube Agent MCP Server — by Rajnish Kumar
Professional MCP server jo AI assistants (Claude, ChatGPT, Cursor) ko
YouTube agent ki taakat deta hai:
  video/channel jankari, search, transcript, SEO pack, chapters,
  Shorts ideas, thumbnail text, competitor analysis.
Data public YouTube pages se aata hai (yt-dlp). Koi API key nahi chahiye.
Note: Kuch videos par YouTube datacenter IP se rok sakta hai; tab error
saaf shabdon me aayega. Apne channel ke liye best kaam karta hai.
"""
import os
import re

import yt_dlp
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("youtube-agent", host="0.0.0.0",
              port=int(os.environ.get("PORT", "8000")))

BASE_OPTS = {
    **({"proxy": os.environ["https_proxy"]} if os.environ.get("https_proxy") else {}),
    "quiet": True, "no_warnings": True, "nocheckcertificate": True,
    "skip_download": True, "socket_timeout": 20, "retries": 2,
}


def _extract(url: str, extra: dict | None = None) -> dict:
    opts = dict(BASE_OPTS)
    try:
        from yt_dlp.networking.impersonate import ImpersonateTarget
        opts["impersonate"] = ImpersonateTarget.from_str("chrome")
    except Exception:
        pass
    if extra:
        opts.update(extra)
    with yt_dlp.YoutubeDL(opts) as ydl:
        return ydl.extract_info(url, download=False)



# ---------- YouTube Data API (official, bot-check nahi lagta) ----------
import json as _json
import urllib.parse
import urllib.request

YT_API_KEY = os.environ.get("YOUTUBE_API_KEY", "").strip()


_CACHE: dict = {}
_CACHE_TTL = 3600  # 1 ghanta


def _api(path: str, params: dict) -> dict:
    import time as _time
    import urllib.error
    cache_key = path + "?" + urllib.parse.urlencode(sorted(params.items()))
    hit = _CACHE.get(cache_key)
    if hit and _time.time() - hit[0] < _CACHE_TTL:
        return hit[1]
    params = dict(params, key=YT_API_KEY)
    url = f"https://www.googleapis.com/youtube/v3/{path}?" + urllib.parse.urlencode(params)
    last_err = None
    for attempt in range(3):  # retry with backoff
        try:
            with urllib.request.urlopen(url, timeout=20) as r:
                data = _json.loads(r.read().decode())
            _CACHE[cache_key] = (_time.time(), data)
            return data
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="ignore")
            if "quotaExceeded" in body or "dailyLimitExceeded" in body:
                raise RuntimeError("YouTube API ka aaj ka quota khatam ho gaya hai. "
                                   "Kal subah reset hoga, tab dobara try karein.")
            last_err = e
            if e.code < 500:
                break
        except Exception as e:
            last_err = e
        _time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"YouTube API se data nahi aaya ({last_err}). "
                       "Thodi der baad dobara try karein.")


def _video_id(url: str) -> str:
    m = re.search(r"(?:v=|youtu\.be/|shorts/|live/)([A-Za-z0-9_-]{11})", url or "")
    return m.group(1) if m else (url or "").strip()


def _api_video(url: str) -> dict | None:
    if not YT_API_KEY:
        return None
    vid = _video_id(url)
    data = _api("videos", {"part": "snippet,statistics,contentDetails", "id": vid})
    items = data.get("items") or []
    if not items:
        return {"error": "Video nahi mila (private ya galat link ho sakta hai)."}
    it = items[0]
    sn, st = it.get("snippet", {}), it.get("statistics", {})
    subs = None
    try:
        ch = _api("channels", {"part": "statistics", "id": sn.get("channelId", "")})
        if ch.get("items"):
            subs = int(ch["items"][0]["statistics"].get("subscriberCount") or 0) or None
    except Exception:
        pass
    dur_iso = it.get("contentDetails", {}).get("duration", "")
    m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", dur_iso)
    dur = 0
    if m:
        dur = int(m.group(1) or 0) * 3600 + int(m.group(2) or 0) * 60 + int(m.group(3) or 0)
    return {
        "title": sn.get("title"), "channel": sn.get("channelTitle"),
        "channel_subscribers": subs,
        "views": int(st.get("viewCount") or 0), "likes": int(st.get("likeCount") or 0),
        "duration_seconds": dur, "duration": _fmt_duration(dur),
        "upload_date": (sn.get("publishedAt") or "")[:10].replace("-", ""),
        "tags": (sn.get("tags") or [])[:15],
        "description": sn.get("description") or "",
        "description_start": (sn.get("description") or "")[:500],
        "thumbnail": (sn.get("thumbnails", {}).get("high", {}) or {}).get("url"),
        "url": f"https://youtu.be/{vid}", "source": "YouTube Data API (official)",
    }


def _api_search(query: str, count: int, din: int = 0, region: str = "IN", duration: str = "") -> list | None:
    if not YT_API_KEY:
        return None
    import datetime as _dt
    sp = {"part": "snippet", "q": query, "type": "video",
          "maxResults": max(1, min(count, 20)), "regionCode": region or "IN"}
    if din:
        sp["publishedAfter"] = (_dt.datetime.now(_dt.timezone.utc) - _dt.timedelta(days=din)).strftime("%Y-%m-%dT%H:%M:%SZ")
        sp["order"] = "viewCount"
    if duration in ("short", "medium", "long"):
        sp["videoDuration"] = duration
    data = _api("search", sp)
    out = []
    for it in data.get("items", []):
        vid = it.get("id", {}).get("videoId")
        sn = it.get("snippet", {})
        views = None
        try:
            v = _api("videos", {"part": "statistics,contentDetails", "id": vid})
            if v.get("items"):
                views = int(v["items"][0]["statistics"].get("viewCount") or 0)
        except Exception:
            pass
        import datetime as _dt2
        pub = sn.get("publishedAt") or ""
        vpd = None
        try:
            days = max(1, (_dt2.datetime.now(_dt2.timezone.utc) - _dt2.datetime.fromisoformat(pub.replace("Z", "+00:00"))).days)
            vpd = round(views / days) if views else None
        except Exception:
            pass
        out.append({"title": sn.get("title"), "channel": sn.get("channelTitle"),
                    "views": views, "views_per_day": vpd, "published": pub[:10],
                    "duration": "?", "url": f"https://youtu.be/{vid}"})
    return out



def _api_channel(channel_url: str, video_count: int) -> dict | None:
    if not YT_API_KEY:
        return None
    m = re.search(r"@([A-Za-z0-9_.-]+)", channel_url or "")
    params = {"part": "snippet,statistics,contentDetails"}
    if m:
        params["forHandle"] = "@" + m.group(1)
    else:
        m2 = re.search(r"channel/([A-Za-z0-9_-]+)", channel_url or "")
        if not m2:
            return None
        params["id"] = m2.group(1)
    data = _api("channels", params)
    if not data.get("items"):
        return {"error": "Channel nahi mila."}
    ch = data["items"][0]
    uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    try:
        pl = _api("playlistItems", {"part": "snippet", "playlistId": uploads,
                                    "maxResults": max(1, min(video_count, 30))})
    except Exception:
        pl = {"items": []}  # channel par public video nahi hai
    videos = []
    for it in pl.get("items", []):
        sn = it.get("snippet", {})
        vid = sn.get("resourceId", {}).get("videoId")
        views = None
        try:
            v = _api("videos", {"part": "statistics", "id": vid})
            if v.get("items"):
                views = int(v["items"][0]["statistics"].get("viewCount") or 0)
        except Exception:
            pass
        videos.append({"title": sn.get("title"), "views": views,
                       "published": (sn.get("publishedAt") or "")[:10],
                       "url": f"https://youtu.be/{vid}"})
    return {"channel": ch["snippet"].get("title"),
            "subscribers": int(ch["statistics"].get("subscriberCount") or 0) or None,
            "total_videos": int(ch["statistics"].get("videoCount") or 0),
            "videos": videos, "source": "YouTube Data API (official)"}


def _err(e: Exception) -> dict:
    msg = str(e)
    if "Sign in to confirm" in msg or "bot" in msg.lower():
        return {"error": "YouTube ne is server ki IP ko bot-check me roka hai. "
                         "Thodi der baad try karein ya dusri video dein."}
    return {"error": f"YouTube se data nahi mila: {msg[:200]}"}


def _fmt_duration(sec) -> str:
    if sec is None:
        return "?"
    if sec == 0:
        return "0:00"
    sec = int(sec)
    h, m, s = sec // 3600, (sec % 3600) // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


@mcp.tool()
def video_jankari(url: str) -> dict:
    """Kisi YouTube video ki poori jankari: title, channel, views, likes,
    duration, upload date, tags, description ka pehla hissa."""
    try:
        api = _api_video(url)
        if api:
            return api
    except Exception:
        pass
    try:
        info = _extract(url)
    except Exception as e:
        return _err(e)
    return {
        "title": info.get("title"), "channel": info.get("uploader"),
        "channel_subscribers": info.get("channel_follower_count"),
        "views": info.get("view_count"), "likes": info.get("like_count"),
        "duration": _fmt_duration(info.get("duration")), "duration_seconds": info.get("duration"),
        "upload_date": info.get("upload_date"),
        "description": info.get("description") or "",
        "tags": (info.get("tags") or [])[:15],
        "description_start": (info.get("description") or "")[:500],
        "thumbnail": info.get("thumbnail"),
        "url": info.get("webpage_url"),
    }


@mcp.tool()
def channel_jankari(channel_url: str, video_count: int = 10) -> dict:
    """Channel ki jankari + uski taaza videos ki list (title, views, date).
    channel_url jaise https://www.youtube.com/@KhuliFileIndia"""
    try:
        api = _api_channel(channel_url, video_count)
        if api:
            return api
    except Exception:
        pass
    try:
        info = _extract(channel_url.rstrip("/") + "/videos",
                        {"extract_flat": True, "playlistend": max(1, min(video_count, 30))})
    except Exception:
        try:
            info = _extract(channel_url, {"extract_flat": True,
                                          "playlistend": max(1, min(video_count, 30))})
        except Exception as e:
            return _err(e)
    videos = []
    for e in info.get("entries") or []:
        if e:
            videos.append({"title": e.get("title"), "views": e.get("view_count"),
                           "duration": _fmt_duration(e.get("duration")),
                           "url": e.get("url") or f"https://youtu.be/{e.get('id')}"})
    return {"channel": info.get("channel") or info.get("uploader"),
            "subscribers": info.get("channel_follower_count"),
            "videos": videos}


@mcp.tool()
def youtube_search(query: str, count: int = 10, din: int = 0, region: str = "IN", duration: str = "") -> list:
    """YouTube par topic search karke top videos: title, channel, views.
    Competitor research ke liye best."""
    try:
        api = _api_search(query, count, din=din, region=region, duration=duration)
        if api is not None:
            return api
    except Exception:
        pass
    try:
        info = _extract(f"ytsearch{max(1, min(count, 20))}:{query}",
                        {"extract_flat": True})
    except Exception as e:
        return [_err(e)]
    out = []
    for e in info.get("entries") or []:
        if e:
            out.append({"title": e.get("title"), "channel": e.get("uploader") or e.get("channel"),
                        "views": e.get("view_count"),
                        "duration": _fmt_duration(e.get("duration")),
                        "url": e.get("url") or f"https://youtu.be/{e.get('id')}"})
    return out


@mcp.tool()
def video_transcript(url: str, language: str = "hi") -> dict:
    """Video me boli gayi baat text me, timestamps ke saath.
    Language order: hi, en, auto-generated. PROXY_URL env se proxy support."""
    vid = _video_id(url)
    segments = []
    used_lang = None
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
        proxy = os.environ.get("PROXY_URL", "").strip()
        kwargs = {}
        if proxy:
            try:
                from youtube_transcript_api.proxies import GenericProxyConfig
                kwargs["proxy_config"] = GenericProxyConfig(http_url=proxy, https_url=proxy)
            except Exception:
                pass
        api = YouTubeTranscriptApi(**kwargs)
        try:
            fetched = api.fetch(vid, languages=[language, "hi", "en"])
        except Exception:
            fetched = api.fetch(vid)
        used_lang = getattr(fetched, "language_code", language)
        for sn in fetched:
            segments.append({"start": round(sn.start, 1), "time": _fmt_duration(int(sn.start)),
                             "text": sn.text})
    except Exception:
        segments = []
    if not segments:
        data = video_jankari(url)
        desc = data.get("description") or ""
        found = re.findall(r"(?m)^\s*(\d{1,2}:\d{2}(?::\d{2})?)\s*[-–—]?\s*(.+)$", desc)
        if found:
            return {"transcript_mila": False,
                    "note": "Transcript nahi mila (bot-check ya captions band). Description ke chapters de raha hun.",
                    "chapters": [{"time": t, "heading": h.strip()} for t, h in found],
                    "summary": "Transcript nahi mila, chapters se video ka dhacha samajh lo."}
        return {"error": "Transcript nahi mila. YouTube ne server ko roka ya captions band hain. "
                         "PROXY_URL set karne se chal sakta hai, ya dusri video try karein."}
    full = " ".join(seg["text"] for seg in segments)
    words = full.split()
    return {"language": used_lang, "segments": segments[:200],
            "poora_text": full[:8000],
            "chhota_summary": " ".join(words[:60]) + ("..." if len(words) > 60 else ""),
            "summary": f"Transcript mil gaya ({used_lang}), {len(segments)} hisse. Timestamps ke saath upar hai."}


@mcp.tool()
def seo_pack(topic: str, language: str = "hinglish") -> dict:
    """Topic ke liye ready SEO pack: 5 title options, description template,
    tags, hashtags. language: hinglish / hindi / english."""
    t = topic.strip()
    if language == "english":
        titles = [f"{t} — Complete Guide Nobody Tells You",
                  f"I Tried {t} for 30 Days (Honest Results)",
                  f"{t}: 7 Mistakes Beginners Make",
                  f"How to Start {t} in 2027 (Step by Step)",
                  f"The Truth About {t} 😳"]
    else:
        titles = [f"{t} — Poori Jankari Jo Koi Nahi Batata 😳",
                  f"Maine {t} Try Kiya, Result Dekh Kar Hairan Reh Gaya!",
                  f"{t} Me 7 Galtiyaan Jo Sab Karte Hain ❌",
                  f"{t} Kaise Shuru Karein 2027 Me (Step by Step)",
                  f"{t} Ki Asli Sachchai — Saboot Ke Saath 🔥"]
    words = [w.lower() for w in re.findall(r"[A-Za-z0-9]+", t) if len(w) > 2]
    tags = [t.lower()] + words + [f"{' '.join(words)} hindi", f"{' '.join(words)} 2027",
                                  "hindi me", "poori jankari", "step by step"]
    hashtags = ["#" + "".join(w.capitalize() for w in words[:3])] if words else []
    hashtags += ["#Hindi", "#YouTubeIndia", "#Viral"]
    desc = (f"Is video me hum baat karenge: {t}\n\n"
            "📌 Video me kya milega:\n• Poori jankari simple bhasha me\n"
            "• Asli examples aur saboot\n• Aam galtiyaan aur unse bachna\n\n"
            "👍 Video pasand aaye to Like karein, channel ko Subscribe karein "
            "aur bell icon dabayein.\n💬 Apna sawal comment me likhein.\n\n"
            + " ".join(hashtags))
    return {"topic": t, "titles": titles, "description": desc,
            "tags": tags, "hashtags": hashtags}


@mcp.tool()
def chapters_banao(url: str) -> dict:
    """Video ke chapters (time + heading). Agar video me chapters hain to wahi,
    nahi to duration ke hisaab se sujhav."""
    info = None
    try:
        api = _api_video(url)
        if api and "error" not in api:
            desc = api.get("description") or ""
            found = re.findall(r"(?m)^\s*(\d{1,2}:\d{2}(?::\d{2})?)\s*[-–—]?\s*(.+)$", desc)
            if len(found) >= 3:
                return {"title": api["title"], "source": "description ke timestamps (API)",
                        "chapters": [{"time": t, "heading": h.strip()} for t, h in found]}
            info = {"title": api["title"], "duration": api["duration_seconds"], "chapters": []}
    except Exception:
        pass
    if info is None:
        try:
            info = _extract(url)
        except Exception as e:
            return _err(e)
    ch = info.get("chapters") or []
    if ch:
        return {"title": info.get("title"), "source": "video ke apne chapters",
                "chapters": [{"time": _fmt_duration(c.get("start_time")),
                              "heading": c.get("title")} for c in ch]}
    dur = info.get("duration") or 0
    parts = ["Intro / Hook", "Problem kya hai", "Asli kahani / jankari",
             "Sabse bada twist", "Seekh aur natija", "Outro / Subscribe"]
    step = dur / len(parts) if dur else 0
    return {"title": info.get("title"), "source": "sujhav (video me chapters nahi)",
            "chapters": [{"time": _fmt_duration(int(i * step)), "heading": p}
                         for i, p in enumerate(parts)]}


@mcp.tool()
def shorts_ideas(topic: str) -> dict:
    """Topic par 10 YouTube Shorts ke hook ideas (pehli line jo roke)."""
    t = topic.strip()
    hooks = [
        f"Ruko! {t} ke baare me ye baat koi nahi batata 😳",
        f"{t} me sabse badi galti ye hai ❌",
        f"Sirf 30 second me {t} samjho ⏱️",
        f"{t} ka wo sach jo chhupaya gaya 🔥",
        f"Agar {t} shuru karna hai to pehle ye dekho",
        f"{t}: pehle vs ab — farq dekho!",
        f"3 cheezein jo {t} me paisa barbaad karti hain 💸",
        f"Maine {t} try kiya, ye hua...",
        f"{t} expert bhi ye nahi batayega 🤫",
        f"Comment karo: {t.split()[0].upper() if t.split() else 'YES'} — poori video bhejunga",
    ]
    return {"topic": t, "shorts_hooks": hooks,
            "tip": "Har Short 30-45 second, pehle 2 second me hook, bade neon captions."}


@mcp.tool()
def thumbnail_text(topic: str) -> dict:
    """Thumbnail par likhne ke liye 8 chhote, click-wale text options."""
    t = topic.strip()
    short = " ".join(t.split()[:3]).upper()
    return {"topic": t, "options": [
        short, f"{short} 😳", "SACH KYA HAI?", "KOI NAHI BATATA!",
        "₹0 SE SHURU", "GALTI MAT KARNA ❌", "100% ASLI", "DEKHO PHIR BOLO 🔥"],
        "tip": "3-4 shabd max, bada bold font, peeche chehra/hairani wala expression."}


@mcp.tool()
def competitor_analysis(query: str) -> dict:
    """Topic par top videos ka analysis: average views, best title pattern,
    kis duration ki videos chal rahi hain."""
    results = youtube_search(query, 15)
    if results and "error" in results[0]:
        return results[0]
    views = [r["views"] for r in results if r.get("views")]
    avg = int(sum(views) / len(views)) if views else 0
    top = max(results, key=lambda r: r.get("views") or 0) if results else {}
    return {"query": query, "videos_checked": len(results),
            "average_views": avg, "top_video": top,
            "all_videos": results,
            "salah": "Top video ke title pattern ko apne style me use karein, copy na karein."}




# ---------- Deep Analysis (skills: yt-audit, yt-viral, yt-seo, yt-package) ----------
POWER_WORDS = ["sach", "truth", "secret", "raaz", "galti", "mistake", "free", "paisa",
               "money", "viral", "shocking", "hairan", "kyun", "why", "kaise", "how",
               "best", "top", "galat", "warning", "ruk", "stop", "hidden", "chhupa"]


def _title_analysis(title: str) -> dict:
    t = title or ""
    score, good, kami = 0, [], []
    if 30 <= len(t) <= 70:
        score += 25; good.append("Title ki lambai sahi hai (30-70 akshar)")
    elif len(t) < 30:
        score += 10; kami.append("Title bahut chhota hai, keyword jodein")
    else:
        score += 10; kami.append("Title bahut lamba hai, mobile par kat jayega")
    if re.search(r"\d", t):
        score += 20; good.append("Number hai — click badhta hai")
    else:
        kami.append("Number jodein (jaise 5 galtiyaan, 30 din)")
    if any(w in t.lower() for w in POWER_WORDS):
        score += 25; good.append("Power word hai (sach/galti/kaise jaisa)")
    else:
        kami.append("Power word jodein: sach, galti, kaise, kyun")
    if re.search(r"[😳🔥❌✅💸🤫⏱️]", t):
        score += 15; good.append("Emoji hai — feed me dikhta hai")
    else:
        kami.append("Ek emoji jodein taaki feed me alag dikhe")
    if "?" in t or "!" in t:
        score += 15; good.append("Sawal/hairani wala nishan hai")
    else:
        kami.append("? ya ! jodein, jigyasa badhegi")
    return {"title": t, "score_100": min(score, 100), "achhi_baatein": good, "kami": kami}


def _description_analysis(desc: str, title: str) -> dict:
    d = desc or ""
    score, good, kami = 0, [], []
    if len(d) >= 300:
        score += 30; good.append("Description lamba aur detail wala hai")
    elif len(d) >= 100:
        score += 15; kami.append("Description aur lamba karein (300+ akshar)")
    else:
        kami.append("Description bahut chhota/khali hai — SEO marega")
    first = d[:150].lower()
    title_words = [w.lower() for w in re.findall(r"[A-Za-z]+", title or "") if len(w) > 3]
    if any(w in first for w in title_words):
        score += 25; good.append("Pehli line me main keyword hai")
    else:
        kami.append("Pehli 2 line me video ka main keyword likhein")
    if "#" in d:
        score += 20; good.append("Hashtags hain")
    else:
        kami.append("3 hashtags jodein")
    if re.search(r"\d{1,2}:\d{2}", d):
        score += 15; good.append("Chapters/timestamps hain")
    else:
        kami.append("Chapters (0:00, 1:30...) jodein, retention badhega")
    if any(w in d.lower() for w in ["subscribe", "like", "comment"]):
        score += 10; good.append("Like/Subscribe bolna hai (CTA)")
    else:
        kami.append("Like, Subscribe, Comment ka CTA jodein")
    return {"score_100": min(score, 100), "characters": len(d),
            "achhi_baatein": good, "kami": kami}


def _tags_analysis(tags: list, title: str) -> dict:
    tags = tags or []
    score, good, kami = 0, [], []
    if len(tags) >= 10:
        score += 40; good.append(f"{len(tags)} tags hain, achha hai")
    elif tags:
        score += 20; kami.append(f"Sirf {len(tags)} tags hain, 10-15 karein")
    else:
        kami.append("Tags khali hain! Search me video nahi milega")
    title_words = set(w.lower() for w in re.findall(r"[A-Za-z]+", title or "") if len(w) > 3)
    tag_text = " ".join(tags).lower()
    if title_words and any(w in tag_text for w in title_words):
        score += 30; good.append("Title ke keyword tags me hain")
    elif tags:
        kami.append("Title ka main keyword pehle tag me rakhein")
    if any("hindi" in t.lower() for t in tags):
        score += 15; good.append("Hindi tag hai, Hindi audience milegi")
    elif tags:
        kami.append("'hindi' wala tag jodein")
    if any(len(t.split()) >= 3 for t in tags):
        score += 15; good.append("Lambe keyword tags hain (long-tail)")
    elif tags:
        kami.append("3-4 shabd wale lambe tags jodein")
    return {"score_100": min(score, 100), "tags_count": len(tags),
            "tags": tags[:15], "achhi_baatein": good, "kami": kami}


@mcp.tool()
def video_deep_analysis(url: str) -> dict:
    """Kisi bhi YouTube video URL ka poora analysis: viral kyun hua,
    title/description/tags/keywords sahi hain ya nahi, kya kami hai,
    aur sudhaar ke sujhav. Apne video ka bhi, dusre ke video ka bhi."""
    # video_jankari wala hi data function reuse (API first, bot-check nahi)
    data = video_jankari(url)
    if "error" in data:
        return data
    info = {"title": data.get("title"), "uploader": data.get("channel"),
            "view_count": data.get("views"), "like_count": data.get("likes"),
            "channel_follower_count": data.get("channel_subscribers"),
            "duration": data.get("duration_seconds"),
            "upload_date": data.get("upload_date"), "tags": data.get("tags"),
            "description": data.get("description") or data.get("description_start") or ""}
    title = info.get("title") or ""
    views = info.get("view_count") or 0
    likes = info.get("like_count") or 0
    subs = info.get("channel_follower_count") or 0
    dur = info.get("duration") or 0
    like_ratio = round(likes / views * 100, 2) if views else 0
    views_per_sub = round(views / subs, 2) if subs else None

    viral_reasons = []
    if views_per_sub and views_per_sub >= 5:
        viral_reasons.append(f"Views subscriber se {views_per_sub}x zyada — video channel se bahar phaila (browse/suggested)")
    elif views_per_sub and views_per_sub >= 1:
        viral_reasons.append("Views subscriber ke barabar se zyada — achhi reach")
    if like_ratio >= 3:
        viral_reasons.append(f"Like ratio {like_ratio}% — logon ko sach me pasand aaya")
    elif like_ratio >= 1:
        viral_reasons.append(f"Like ratio {like_ratio}% — theek-thaak pasand")
    ta = _title_analysis(title)
    if ta["score_100"] >= 70:
        viral_reasons.append("Title majboot hai — click milne ki badi wajah")
    if dur and dur <= 60:
        viral_reasons.append("Short format hai — Shorts feed se phaila hoga")
    elif 180 <= dur <= 720:
        viral_reasons.append("Duration 3-12 minute — retention ke liye sahi lambai")
    if not viral_reasons:
        viral_reasons.append("Data se koi ek badi wajah saaf nahi; packaging + topic dono ka yogdaan lagta hai")

    da = _description_analysis(info.get("description") or "", title)
    ga = _tags_analysis(info.get("tags") or [], title)
    overall = round((ta["score_100"] + da["score_100"] + ga["score_100"]) / 3)
    sabse_badi_kami = (ta["kami"] + da["kami"] + ga["kami"])[:1] or ["Koi badi kami nahi, packaging sahi hai"]

    # --- v3 enhancements ---
    lang = _detect_language(title + " " + (info.get("description") or "") + " " + " ".join(info.get("tags") or []))
    fresh = None
    try:
        pub = _dt.datetime.strptime(info.get("upload_date") or "", "%Y%m%d").replace(tzinfo=_dt.timezone.utc)
        hours = max(1, (_dt.datetime.now(_dt.timezone.utc) - pub).total_seconds() / 3600)
        if hours <= 48:
            fresh = {"note": "Video abhi bahut fresh hai, viral ka faisla jaldi hoga",
                     "views_per_hour": round(views / hours)}
    except Exception:
        pass
    title_reasons = []
    title_reasons.append(f"Length {len(title)} akshar — " + ("sahi hai" if 30 <= len(title) <= 60 else "30-60 akshar best hota hai"))
    title_reasons.append("Number hai — click badhta hai" if re.search(r"\d", title) else "Number nahi hai — number jodo")
    title_reasons.append("Sawaal/curiosity hai" if ("?" in title or "!" in title) else "Curiosity wala ? ya ! nahi hai")
    better_titles = seo_pack(title, language="english" if lang == "english" else "hinglish")["titles"][:3]
    channel_avg = _channel_average(info.get("uploader") or "", url)
    compare = None
    if channel_avg and channel_avg["average_views"]:
        ratio = round(views / channel_avg["average_views"], 2)
        compare = {"channel_average_views": channel_avg["average_views"],
                   "ye_video_average_se": f"{ratio}x",
                   "matlab": "Average se achha chal raha hai" if ratio >= 1 else "Average se kam chal raha hai"}

    return {
        "language_detected": lang,
        "fresh_video": fresh,
        "title_score_reasons": title_reasons,
        "behtar_title_options": better_titles,
        "channel_average_se_compare": compare,
        "summary": f"Overall {overall}/100. Sabse badi kami: {sabse_badi_kami[0]}",
        "video": {"title": title, "channel": info.get("uploader"),

                  "views": views, "likes": likes, "like_ratio_percent": like_ratio,
                  "subscribers": subs, "views_per_subscriber": views_per_sub,
                  "duration": _fmt_duration(dur), "upload_date": info.get("upload_date")},
        "viral_kyun_hua": viral_reasons,
        "title_analysis": ta,
        "description_analysis": da,
        "tags_keywords_analysis": ga,
        "overall_score_100": overall,
        "sabse_badi_kami_pehle_theek_karein": sabse_badi_kami,
        "note": "Ye analysis public data par hai; retention/CTR sirf channel owner ko dikhta hai.",
    }


@mcp.tool()
def title_check(title: str) -> dict:
    """Sirf title check karein: score, achhi baatein, kami. Upload se pehle."""
    return _title_analysis(title)


@mcp.tool()
def apna_video_sudharo(url: str) -> dict:
    """Apne video ka URL dein — analysis ke saath naya behtar title,
    description aur tags ke sujhav milenge."""
    analysis = video_deep_analysis(url)
    if "error" in analysis:
        return analysis
    topic = analysis["video"]["title"]
    pack = seo_pack(topic)
    return {"analysis": analysis,
            "naya_title_options": pack["titles"],
            "nayi_description": pack["description"],
            "naye_tags": pack["tags"], "hashtags": pack["hashtags"]}



# ================= UPGRADE v3 (Claude feedback) =================
import datetime as _dt


def _detect_language(text: str) -> str:
    t = text or ""
    if re.search(r"[ऀ-ॿ]", t):
        return "hindi"
    hinglish = len(re.findall(r"\b(kya|kaise|kyun|hai|mein|aur|nahi|karo|bhai|wala|karke)\b", t.lower()))
    return "hinglish" if hinglish >= 2 else "english"


def _channel_average(channel_title: str, exclude_url: str = "") -> dict | None:
    try:
        results = _api_search(channel_title, 10) or []
        views = [r["views"] for r in results if r.get("views") and exclude_url not in (r.get("url") or "")]
        if views:
            return {"average_views": round(sum(views) / len(views)), "videos_checked": len(views)}
    except Exception:
        pass
    return None


@mcp.tool()
def health_check() -> dict:
    """Batata hai kaunsa tool chal raha hai aur kaunsa nahi."""
    checks = {}
    checks["api_key"] = "hai" if YT_API_KEY else "NAHI hai — YOUTUBE_API_KEY env var set karein"
    try:
        d = video_jankari("https://youtu.be/dQw4w9WgXcQ")
        checks["video_jankari/deep_analysis"] = "chal raha hai" if "error" not in d else d["error"]
    except Exception as e:
        checks["video_jankari/deep_analysis"] = f"band: {e}"
    try:
        r = youtube_search("ai hindi", 2)
        checks["search/competitor"] = "chal raha hai" if r else "khali result"
    except Exception as e:
        checks["search/competitor"] = f"band: {e}"
    checks["seo/title/shorts/thumbnail"] = "chal raha hai (API nahi chahiye)"
    checks["transcript"] = "kabhi kabhi bot-check rok sakta hai; PROXY_URL set karne se behtar hoga"
    return {"status": checks,
            "summary": "Jo tool 'chal raha hai' hai wo pakka kaam karega. Transcript sabse kamzor hai."}


@mcp.tool()
def comments_analysis(url: str, count: int = 50) -> dict:
    """Top comments se audience kya maang rahi hai, baar baar aane wale sawaal."""
    if not YT_API_KEY:
        return {"error": "API key nahi hai. YOUTUBE_API_KEY set karein."}
    vid = _video_id(url)
    try:
        data = _api("commentThreads", {"part": "snippet", "videoId": vid,
                                        "maxResults": max(1, min(count, 100)), "order": "relevance"})
    except Exception as e:
        return {"error": f"Comments nahi aaye: {e}. Ho sakta hai comments band hon."}
    comments = []
    for it in data.get("items", []):
        sn = it["snippet"]["topLevelComment"]["snippet"]
        comments.append({"text": sn.get("textDisplay", "")[:300], "likes": sn.get("likeCount", 0)})
    if not comments:
        return {"error": "Is video par comments nahi mile (band ho sakte hain)."}
    questions = [c for c in comments if "?" in c["text"]][:10]
    words = {}
    for c in comments:
        for w in re.findall(r"[a-zA-Zऀ-ॿ]{4,}", c["text"].lower()):
            words[w] = words.get(w, 0) + 1
    top_words = sorted(words.items(), key=lambda x: -x[1])[:12]
    return {"total_comments_checked": len(comments),
            "top_comments": sorted(comments, key=lambda c: -c["likes"])[:10],
            "baar_baar_sawaal": questions,
            "sabse_zyada_shabd": [{"shabd": w, "baar": n} for w, n in top_words],
            "summary": f"{len(comments)} comments dekhe. Audience ke sawaal aur zyada bole gaye shabd upar hain — agli video inhi par banao."}


@mcp.tool()
def channel_audit(channel_url: str) -> dict:
    """Channel ke last 20 videos ka pattern: best/worst, upload frequency, best din."""
    data = channel_jankari(channel_url, 20)
    if "error" in data:
        return data
    videos = [v for v in data.get("videos", []) if v.get("views") is not None]
    if not videos:
        return {"channel": data.get("channel"), "error": "Public videos nahi mile audit ke liye."}
    best = max(videos, key=lambda v: v["views"])
    worst = min(videos, key=lambda v: v["views"])
    avg = round(sum(v["views"] for v in videos) / len(videos))
    days = {}
    dates = []
    for v in videos:
        try:
            d = _dt.date.fromisoformat(v["published"])
            dates.append(d)
            name = ["Somvaar", "Mangalvaar", "Budhvaar", "Guruvaar", "Shukravaar", "Shanivaar", "Ravivaar"][d.weekday()]
            days.setdefault(name, []).append(v["views"])
        except Exception:
            pass
    best_day = max(days.items(), key=lambda kv: sum(kv[1]) / len(kv[1]))[0] if days else "?"
    freq = None
    if len(dates) >= 2:
        span = (max(dates) - min(dates)).days or 1
        freq = round(len(dates) / span * 7, 1)
    return {"channel": data.get("channel"), "subscribers": data.get("subscribers"),
            "videos_checked": len(videos), "average_views": avg,
            "best_video": best, "worst_video": worst,
            "upload_frequency_per_week": freq, "best_upload_din": best_day,
            "summary": f"Average {avg} views. Best din {best_day} raha. Best video ke topic par aur banao."}


@mcp.tool()
def trending_topics(niche: str, din: int = 7) -> dict:
    """Kisi niche me abhi kya chal raha hai (recent + zyada views)."""
    results = youtube_search(niche, 15, din=din)
    if not results:
        return {"error": "Kuch nahi mila. Niche ka naam badal kar try karein."}
    results = sorted(results, key=lambda r: -(r.get("views_per_day") or 0))
    return {"niche": niche, "din": din, "trending": results[:10],
            "summary": f"Pichhle {din} din me '{niche}' me ye videos sabse tez chal rahe hain (views/day ke hisaab se)."}


@mcp.tool()
def tag_extractor(query: str) -> dict:
    """Competitor ke top videos ke common tags nikalo."""
    results = youtube_search(query, 8)
    tag_count = {}
    for r in results[:8]:
        d = video_jankari(r["url"])
        for t in d.get("tags", []) or []:
            tag_count[t.lower()] = tag_count.get(t.lower(), 0) + 1
    common = sorted(tag_count.items(), key=lambda x: -x[1])
    return {"query": query, "videos_checked": min(8, len(results)),
            "common_tags": [{"tag": t, "videos_me": n} for t, n in common[:25]],
            "summary": "Jo tag zyada videos me hai, wahi is niche ka pakka keyword hai — apne tags me pehle rakho."}


@mcp.tool()
def thumbnail_review(url: str) -> dict:
    """Thumbnail check: size, brightness/contrast ka andaza, salah."""
    data = video_jankari(url)
    if "error" in data:
        return data
    thumb = data.get("thumbnail")
    info = {"thumbnail_url": thumb, "title": data.get("title")}
    try:
        req = urllib.request.Request(thumb, headers={"User-Agent": "Mozilla/5.0"})
        raw = urllib.request.urlopen(req, timeout=15).read()
        info["file_size_kb"] = round(len(raw) / 1024)
        # JPEG size parse (SOF marker)
        m = re.search(rb"\xff\xc0.{3}(..)(..)", raw, re.S)
        if m:
            h = int.from_bytes(m.group(1), "big"); w = int.from_bytes(m.group(2), "big")
            info["size"] = f"{w}x{h}"
            info["size_sahi_hai"] = w >= 1280
        info["rang_bhara_hai"] = info["file_size_kb"] > 60
    except Exception as e:
        info["note"] = f"Thumbnail file check nahi hua: {e}"
    info["salah"] = ["3-4 shabd se zyada text mat rakho, mobile par padhna chahiye",
                     "Ek bada chehra/expression click badhata hai",
                     "Background se alag tez rang rakho (contrast)",
                     "Title aur thumbnail ek hi baat na dohraayein"]
    info["summary"] = "Size aur file check upar hai. Text/face ka pakka check aankh se hoga — salah follow karo."
    return info


@mcp.tool()
def hashtag_pack(topic: str) -> dict:
    """Topic ke liye hashtag pack."""
    words = [w.lower() for w in re.findall(r"[a-zA-Z0-9]+", topic) if len(w) > 2]
    base = ["#" + "".join(words)] if words else []
    tags = base + ["#" + w for w in words[:5]] + ["#shorts", "#viral", "#hindi", "#trending"]
    return {"topic": topic, "hashtags": list(dict.fromkeys(tags))[:12],
            "summary": "Description ke aakhir me 3-5 hashtag hi rakho, zyada spam lagta hai."}


@mcp.tool()
def description_writer(topic: str, chapters: str = "") -> dict:
    """Hook, CTA, chapters ke saath poori description."""
    pack = seo_pack(topic)
    desc = (f"{topic} — poori jankari is video me milegi, aakhir tak dekho!\n\n"
            f"{pack['description']}\n\n")
    if chapters:
        desc += "Chapters:\n" + chapters + "\n\n"
    desc += ("👉 Channel ko subscribe karo aur bell icon dabao\n"
             "👉 Apna sawaal comment me likho, jawab milega\n\n"
             + " ".join(pack["hashtags"][:5]))
    return {"topic": topic, "description": desc,
            "summary": "Pehli 2 line hook hai, beech me jankari, aakhir me CTA + hashtag. Copy karke chipka do."}


@mcp.tool()
def transcript_to_shorts(url: str) -> dict:
    """Transcript se best 5 clip moments: start-end, hook line, caption."""
    tr = video_transcript(url)
    if "error" in tr:
        return tr
    segments = tr.get("segments") or []
    if not segments:
        return {"error": "Transcript ke hisse nahi mile, Shorts moments nahi ban sakte."}
    scored = []
    for i, seg in enumerate(segments):
        text = seg.get("text", "")
        score = len(text.split())
        if any(w in text.lower() for w in ["kyun", "kaise", "sach", "galti", "paisa", "secret", "kabhi", "sabse"]):
            score += 10
        if "?" in text:
            score += 6
        scored.append((score, i, seg))
    scored.sort(reverse=True)
    clips = []
    used = []
    for score, i, seg in scored:
        start = seg.get("start", 0)
        if any(abs(start - u) < 45 for u in used):
            continue
        used.append(start)
        window = [s for s in segments if start <= s.get("start", 0) < start + 40]
        hook = window[0]["text"] if window else seg["text"]
        clips.append({"start": _fmt_duration(int(start)), "end": _fmt_duration(int(start) + 40),
                      "hook_line": hook[:120],
                      "caption": hook[:60]})
        if len(clips) >= 5:
            break
    return {"clips": clips, "summary": f"{len(clips)} best moments mile. Har clip 40 second ka rakho, hook line pehle 2 second me bolo."}


if __name__ == "__main__":
    transport = os.environ.get("MCP_TRANSPORT", "stdio")
    if transport == "http":
        mcp.run(transport="streamable-http")
    else:
        mcp.run()
