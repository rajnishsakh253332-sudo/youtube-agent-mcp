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


def _api(path: str, params: dict) -> dict:
    params = dict(params, key=YT_API_KEY)
    url = f"https://www.googleapis.com/youtube/v3/{path}?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=20) as r:
        return _json.loads(r.read().decode())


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


def _api_search(query: str, count: int) -> list | None:
    if not YT_API_KEY:
        return None
    data = _api("search", {"part": "snippet", "q": query, "type": "video",
                           "maxResults": max(1, min(count, 20))})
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
        out.append({"title": sn.get("title"), "channel": sn.get("channelTitle"),
                    "views": views, "duration": "?",
                    "url": f"https://youtu.be/{vid}"})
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
def youtube_search(query: str, count: int = 10) -> list:
    """YouTube par topic search karke top videos: title, channel, views.
    Competitor research ke liye best."""
    try:
        api = _api_search(query, count)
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
    """Video me boli gayi baat text me (subtitles se). language: hi ya en.
    Script samajhne, summary, Shorts banane ke liye."""
    try:
        info = _extract(url)
    except Exception as e:
        return _err(e)
    subs = {}
    for src in (info.get("subtitles") or {}, info.get("automatic_captions") or {}):
        for lang, tracks in src.items():
            subs.setdefault(lang, tracks)
    chosen = None
    for cand in (language, f"{language}-IN", "hi", "en"):
        if cand in subs:
            chosen = cand
            break
    if not chosen:
        return {"error": "Is video me subtitles nahi mile.",
                "available_languages": list(subs.keys())[:10]}
    track = next((t for t in subs[chosen] if t.get("ext") in ("json3", "srv3", "vtt")), subs[chosen][0])
    import urllib.request, json as _json
    try:
        req = urllib.request.Request(track["url"], headers={"User-Agent": "Mozilla/5.0 Chrome/120"})
        raw = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore")
    except Exception as e:
        return _err(e)
    text = ""
    if track.get("ext") == "json3":
        try:
            data = _json.loads(raw)
            parts = []
            for ev in data.get("events", []):
                for seg in ev.get("segs", []):
                    if seg.get("utf8"):
                        parts.append(seg["utf8"])
            text = " ".join(parts)
        except Exception:
            text = raw
    else:
        text = re.sub(r"<[^>]+>", " ", raw)
        text = "\n".join(l for l in text.splitlines()
                         if l.strip() and "-->" not in l and not l.strip().isdigit())
    text = re.sub(r"\s+", " ", text).strip()
    return {"title": info.get("title"), "language": chosen,
            "transcript": text[:12000], "characters": len(text)}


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

    return {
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


if __name__ == "__main__":
    transport = os.environ.get("MCP_TRANSPORT", "stdio")
    if transport == "http":
        mcp.run(transport="streamable-http")
    else:
        mcp.run()
