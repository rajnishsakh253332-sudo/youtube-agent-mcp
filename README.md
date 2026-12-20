# YouTube Agent MCP — by Rajnish Kumar

Professional MCP server (21 tools) jo Claude/ChatGPT/Cursor ko YouTube agent banata hai.
Data: YouTube Data API v3 (YOUTUBE_API_KEY env var). Transcript: youtube-transcript-api (PROXY_URL optional).

## Tools
| Tool | Kaam | Example |
|---|---|---|
| video_jankari | Video ki jankari | video_jankari(url) |
| channel_jankari | Channel + recent videos | channel_jankari("@KhuliFileIndia") |
| youtube_search | Search (din/region/duration filter, views/day) | youtube_search("ai hindi", din=7) |
| video_transcript | Timestamps ke saath transcript | video_transcript(url) |
| transcript_to_shorts | Best 5 Shorts moments | transcript_to_shorts(url) |
| seo_pack | Title/description/tags | seo_pack("ai video") |
| chapters_banao | Chapters | chapters_banao(url) |
| shorts_ideas | Shorts ideas | shorts_ideas("ai") |
| thumbnail_text | Thumbnail text | thumbnail_text("ai video") |
| competitor_analysis | Competitor research | competitor_analysis("ai hindi") |
| video_deep_analysis | Viral kyun, score, kami, language, channel average compare | video_deep_analysis(url) |
| title_check | Title score + reasons | title_check("...") |
| apna_video_sudharo | Analysis + naya title/description/tags | apna_video_sudharo(url) |
| health_check | Kaunsa tool chal raha hai | health_check() |
| comments_analysis | Audience kya maang rahi hai | comments_analysis(url) |
| channel_audit | Last 20 videos pattern, best din | channel_audit(channel_url) |
| trending_topics | Niche me abhi kya chal raha hai | trending_topics("ai", din=7) |
| tag_extractor | Competitor common tags | tag_extractor("ai hindi") |
| thumbnail_review | Thumbnail size/check + salah | thumbnail_review(url) |
| hashtag_pack | Hashtags | hashtag_pack("ai video") |
| description_writer | Hook+CTA+chapters description | description_writer("ai video") |

## Chalana
- Local: `python server.py` (stdio)
- Remote: `MCP_TRANSPORT=http PORT=8000 python server.py` → /mcp
- Env: YOUTUBE_API_KEY (zaroori), PROXY_URL (optional, transcript ke liye)
- Cache 1 ghanta, retry with backoff, quota khatam par saaf Hinglish error.
