# YouTube Agent MCP Server 🎬
**By Rajnish Kumar** — AI assistants ko YouTube agent ki taakat dene wala
professional MCP server. Koi API key nahi chahiye.

## Tools (12)
| Tool | Kaam |
|---|---|
| `video_jankari` | Video ki poori details: views, likes, tags |
| `channel_jankari` | Channel + taaza videos |
| `youtube_search` | Topic par top videos |
| `video_transcript` | Video ki boli baat text me (hi/en) |
| `seo_pack` | Title options, description, tags, hashtags |
| `chapters_banao` | Video chapters time ke saath |
| `shorts_ideas` | 10 Shorts hook ideas |
| `thumbnail_text` | Click-wale thumbnail text |
| `competitor_analysis` | Top videos, average views analysis |
| `video_deep_analysis` | URL paste karo: viral kyun hua, title/description/tags score, kami |
| `title_check` | Upload se pehle title score |
| `apna_video_sudharo` | Apne video ka analysis + naya title/description/tags |

## Chalana
```bash
pip install -r requirements.txt
python server.py                 # computer AI apps ke liye (stdio)
MCP_TRANSPORT=http python server.py   # internet URL ke liye (/mcp)
```
Claude custom connector me server ka `https://.../mcp` URL daalein.

## Note
Data public YouTube pages se aata hai. Kuch videos par YouTube
datacenter IP ko bot-check me rok sakta hai; tab saaf error aayega.
