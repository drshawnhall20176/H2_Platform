"""research/peek_feeds.py -- why the official feeds return non-JSON on the runner (status + first bytes)."""
import requests
for u in ("https://cdn.nba.com/static/json/staticData/scheduleLeagueV2.json",
          "https://cdn.nba.com/static/json/liveData/boxscore/boxscore_0022500350.json",
          "https://api-web.nhle.com/v1/score/2026-12-08", "https://api-web.nhle.com/v1/schedule/2026-12-08"):
    for h in ({}, {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36",
                   "Accept": "application/json", "Referer": "https://www.nba.com/"}):
        try:
            r = requests.get(u, headers=h, timeout=30)
            print("FEED", u[-45:], bool(h), r.status_code, r.headers.get("content-type"), r.url[-40:], repr(r.text[:120]))
        except Exception as e:  # noqa: BLE001
            print("FEED", u[-45:], bool(h), type(e).__name__, str(e)[:120])
try:
    from curl_cffi import requests as CR
    r = CR.get("https://cdn.nba.com/static/json/staticData/scheduleLeagueV2.json", impersonate="chrome", timeout=30)
    print("FEED curl_cffi nba", r.status_code, repr(r.text[:80]))
    r = CR.get("https://api-web.nhle.com/v1/score/2026-12-08", impersonate="chrome", timeout=30)
    print("FEED curl_cffi nhl", r.status_code, repr(r.text[:80]))
except Exception as e:  # noqa: BLE001
    print("FEED curl_cffi", type(e).__name__, str(e)[:120])
