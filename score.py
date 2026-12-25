import random
import re
import time
from datetime import datetime
from playwright.sync_api import sync_playwright

LIVE_URL = "https://cricheroes.com/scorecard/29104244/sunrisers-tri-series-16/kd-kings-vs-major-commanders/live"
MIN_INTERVAL_SEC = 15
MAX_INTERVAL_SEC = 30
MAX_CYCLES = 20
OUTPUT_FILE = "cricheroes_live_summary.txt"


def extract_live_summary(body_text):
    lines = [line.strip() for line in body_text.splitlines() if line.strip()]

    score_lines = []
    equation_lines = []
    batter_lines = []

    # 1. Score & Needed Runs Equation
    for line in lines:
        low = line.lower()
        # Match score patterns like "124/4 (15.2 Ov)" or "124/4"
        if re.search(r"\b\d+/\d+\b", line) or re.search(r"\(\d+(\.\d+)?\s*ov", low):
            if line not in score_lines:
                score_lines.append(line)
        # Match chase/status equation
        elif any(k in low for k in ["need ", "won by", "elected to", "target", "trail by", "lead by", "match tied"]):
            if line not in equation_lines:
                equation_lines.append(line)

    # 2. Current Batters (extract section between "Batters" and "Bowlers"/"Bowler")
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

    return score_lines[:4], equation_lines[:2], batter_lines[:12]


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=False)
        context = browser.new_context()
        page = context.new_page()

        print(f"Opening {LIVE_URL} in Chrome...")
        page.goto(LIVE_URL, wait_until="domcontentloaded", timeout=60000)

        input("\n>>> Wait until you see the live score in Chrome, then press ENTER here... ")

        with open(OUTPUT_FILE, "a", encoding="utf-8") as f:
            for cycle in range(1, MAX_CYCLES + 1):
                timestamp = datetime.now().strftime("%H:%M:%S")
                try:
                    page.goto(LIVE_URL, wait_until="domcontentloaded", timeout=60000)
                    time.sleep(random.uniform(3.5, 5.5))
                    body_text = page.inner_text("body")
                    scores, equations, batters = extract_live_summary(body_text)
                except Exception as e:
                    scores, equations, batters = [f"Error: {e}"], [], []

                summary = (
                    f"\n=== Update #{cycle}/{MAX_CYCLES} [{timestamp}] ===\n"
                    f"Score:    {' | '.join(scores) if scores else 'N/A'}\n"
                    f"Equation: {' | '.join(equations) if equations else 'N/A'}\n"
                    f"Batters:\n  " + ("\n  ".join(batters) if batters else "N/A") + "\n"
                )

                print(summary)
                f.write(summary)
                f.flush()

                if cycle < MAX_CYCLES:
                    wait_sec = random.uniform(MIN_INTERVAL_SEC, MAX_INTERVAL_SEC)
                    print(f"Next refresh in {wait_sec:.1f}s...")
                    time.sleep(wait_sec)

        browser.close()
        print(f"\nDone! Saved to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
