import os
import random
import re
import time
from datetime import datetime, timedelta
from playwright.sync_api import sync_playwright

TEAM_MATCHES_URL = "https://cricheroes.com/team-profile/9958143/falcons-x/matches"

DAILY_CHECK_HOUR = 7        # Check fixtures every morning at 7:00 AM
DAILY_CHECK_MINUTE = 0
WAKE_EARLY_MIN = 5          # Wake up 5 minutes before scheduled match time
MAX_LATE_WAIT_MIN = 240     # Keep waiting up to 4 hours if a match starts late

MIN_INTERVAL_SEC = 15       # Live score refresh interval (randomized)
MAX_INTERVAL_SEC = 30
LATE_CHECK_SEC = 60         # How often to check while waiting for a delayed start

TXT_FILE = "score.txt"
CHROME_PROFILE_DIR = os.path.abspath("chrome_profile")


def write_score(score, equation, batters):
    batters_str = " | ".join(batters)
    updated = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    txt_content = (
        f"Score: {score}\n"
        f"Status: {equation}\n"
        f"Batters: {batters_str}\n"
        f"Updated: {updated}\n"
    )
    with open(TXT_FILE, "w", encoding="utf-8") as f:
        f.write(txt_content)


def sleep_until(target_dt, reason=""):
    seconds = (target_dt - datetime.now()).total_seconds()
    if seconds <= 0:
        return
    print(f"[{datetime.now().strftime('%H:%M:%S')}] Sleeping until {target_dt.strftime('%Y-%m-%d %H:%M')} ({reason})...")
    time.sleep(seconds)


def next_morning_check():
    now = datetime.now()
    target = now.replace(hour=DAILY_CHECK_HOUR, minute=DAILY_CHECK_MINUTE, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return target


def parse_today_match_time(card_text, now):
    """If the match card is for today, returns its scheduled datetime (or `now` if time isn't listed)."""
    low = card_text.lower()
    month_abbr = now.strftime("%b").lower()
    day_unpadded = str(now.day)
    day_padded = f"{now.day:02d}"

    is_today = (
        "today" in low
        or re.search(rf"\b0?{day_unpadded}\s+{month_abbr}\b", low)
        or re.search(rf"\b{month_abbr}\s+0?{day_unpadded}\b", low)
        or f"{day_padded}-{now.month:02d}-{now.year}" in low
        or f"{day_padded}/{now.month:02d}/{now.year}" in low
    )
    if not is_today:
        return None

    m_12h = re.search(r"\b(\d{1,2}):(\d{2})\s*(am|pm)\b", low)
    if m_12h:
        hour, minute, ampm = int(m_12h.group(1)), int(m_12h.group(2)), m_12h.group(3)
        if ampm == "pm" and hour != 12:
            hour += 12
        elif ampm == "am" and hour == 12:
            hour = 0
        return now.replace(hour=hour, minute=minute, second=0, microsecond=0)

    m_24h = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", low)
    if m_24h:
        return now.replace(hour=int(m_24h.group(1)), minute=int(m_24h.group(2)), second=0, microsecond=0)

    return now


def scan_team_matches(page):
    """Returns (live_match, upcoming_today_list) from the Falcons X matches page."""
    page.goto(TEAM_MATCHES_URL, wait_until="domcontentloaded", timeout=60000)
    time.sleep(random.uniform(4.0, 6.0))

    cards = page.evaluate("""
        () => {
            const seen = new Set();
            const items = [];
            document.querySelectorAll('a[href*="/scorecard/"]').forEach(a => {
                const href = a.href.split('?')[0];
                const base = href.replace(/\\/(live|scorecard|commentary|analysis|info|summary|upcoming)$/i, '');
                if (seen.has(base)) return;
                seen.add(base);
                const text = (a.innerText || '').replace(/\\s+/g, ' ').trim();
                items.push({ href, base, text });
            });
            return items;
        }
    """)

    live_match = None
    upcoming_today = []
    now = datetime.now()

    for c in cards:
        text = c["text"]
        href_low = c["href"].lower()

        if re.search(r"\blive\b", text, re.I) or href_low.endswith("/live"):
            live_match = {"title": text[:100], "url": c["base"]}
            break

        if "upcoming" in text.lower() or href_low.endswith("/upcoming"):
            start_dt = parse_today_match_time(text, now)
            if start_dt is not None:
                upcoming_today.append({"title": text[:100], "url": c["base"], "start_dt": start_dt})

    upcoming_today.sort(key=lambda x: x["start_dt"])
    return live_match, upcoming_today


def extract_live_summary(body_text):
    lines = [line.strip() for line in body_text.splitlines() if line.strip()]
    score_lines, equation_lines, batter_lines = [], [], []

    for line in lines:
        low = line.lower()
        if re.search(r"\b\d+/\d+\b", line) or re.search(r"\(\d+(\.\d+)?\s*ov", low):
            if line not in score_lines:
                score_lines.append(line)
        elif any(k in low for k in ["need ", "won by", "elected to", "target", "trail by", "lead by", "match tied"]):
            if line not in equation_lines:
                equation_lines.append(line)

    capturing_batters = False
    for line in lines:
        low = line.lower()
        if low.startswith("batter"):
            capturing_batters = True
            continue
        if capturing_batters:
            if any(low.startswith(stop) for stop in ["bowler", "recent", "partnership", "last wkt", "crr", "commentary"]):
                break
            batter_lines.append(line)

    score = " | ".join(score_lines[:2]) if score_lines else "Live"
    equation = equation_lines[0] if equation_lines else ""
    is_finished = any(k in equation.lower() for k in ["won by", "match tied", "no result", "abandoned"])

    return score, equation, batter_lines[:6], is_finished


def track_live_match(page, match):
    live_url = f"{match['url']}/live"
    print(f"\n>>> LIVE MATCH STARTED: {match['title']}")
    print(f">>> Tracking: {live_url}\n")

    while True:
        try:
            page.goto(live_url, wait_until="domcontentloaded", timeout=60000)
            time.sleep(random.uniform(3.5, 5.5))
            score, equation, batters, is_finished = extract_live_summary(page.inner_text("body"))
        except Exception as e:
            score, equation, batters, is_finished = "Reconnecting...", str(e)[:60], [], False

        write_score(score, equation, batters)
        print(f"[{datetime.now().strftime('%H:%M:%S')}] {score} | {equation} | Batters: {batters[:2]}")

        if is_finished:
            print("\n>>> Match finished! Holding final score for 60s...")
            time.sleep(60)
            return

        wait_sec = random.uniform(MIN_INTERVAL_SEC, MAX_INTERVAL_SEC)
        print(f"Next refresh in {wait_sec:.1f}s...")
        time.sleep(wait_sec)


def run_browser_session(wait_initial=True):
    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=CHROME_PROFILE_DIR,
            channel="chrome",
            headless=False,
        )
        page = context.pages[0] if context.pages else context.new_page()

        print(f"\nOpening {TEAM_MATCHES_URL} in Chrome...")
        page.goto(TEAM_MATCHES_URL, wait_until="domcontentloaded", timeout=60000)
        if wait_initial:
            print("Waiting 30 seconds for Chrome to load...")
            time.sleep(30)

        live_match, upcoming_today = scan_team_matches(page)

        if live_match:
            track_live_match(page, live_match)
            context.close()
            return "RECHECK_NOW"

        if not upcoming_today:
            print("No Falcons X match scheduled for today.")
            write_score("Falcons X", "No match scheduled today", [])
            context.close()
            return "SLEEP_UNTIL_MORNING"

        next_match = upcoming_today[0]
        start_dt = next_match["start_dt"]
        wake_dt = start_dt - timedelta(minutes=WAKE_EARLY_MIN)
        print(f">>> Match scheduled today: {next_match['title']}")
        print(f">>> Scheduled time: {start_dt.strftime('%I:%M %p')}")

        write_score("Falcons X", f"Match scheduled at {start_dt.strftime('%I:%M %p')}", [])

        if wake_dt > datetime.now():
            context.close()
            sleep_until(wake_dt, reason="scheduled match time")
            return "RECHECK_NOW"

        print(f">>> Match time reached! Watching for live start (handles delays up to {MAX_LATE_WAIT_MIN} mins)...")
        deadline = datetime.now() + timedelta(minutes=MAX_LATE_WAIT_MIN)

        while datetime.now() < deadline:
            write_score("Falcons X", "Waiting for match to start...", [])
            live_match, _ = scan_team_matches(page)
            if live_match:
                track_live_match(page, live_match)
                context.close()
                return "RECHECK_NOW"

            wait_sec = random.uniform(LATE_CHECK_SEC, LATE_CHECK_SEC + 30)
            print(f"[{datetime.now().strftime('%H:%M:%S')}] Match not live yet (possible delay). Checking again in {wait_sec:.0f}s...")
            time.sleep(wait_sec)

        print("Match did not start within the late-wait window. Returning to daily 7:00 AM schedule.")
        context.close()
        return "SLEEP_UNTIL_MORNING"


def main():
    while True:
        try:
            action = run_browser_session(wait_initial=True)
        except Exception as e:
            print(f"Session error: {e}. Retrying in 2 minutes...")
            time.sleep(120)
            continue

        if action == "SLEEP_UNTIL_MORNING":
            sleep_until(next_morning_check(), reason="daily 7:00 AM fixture check")


if __name__ == "__main__":
    main()
