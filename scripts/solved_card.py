"""Render one GitHub profile card from the public solved.ac v4 user endpoint."""
from __future__ import annotations

import http.client
import json
import os
from pathlib import Path
from string import Template
import sys
from xml.etree import ElementTree

HANDLE = "lycoris1600"
OUTPUT = Path(__file__).resolve().parents[1] / "assets" / "solved-ac.svg"
LIMIT = 1_048_576
# Index is the API tier. See https://solved.ac/en/help/stats/ac-rating
FLOORS = (
    0, 30, 60, 90, 120, 150, 200, 300, 400, 500, 650,
    800, 950, 1100, 1250, 1400, 1600, 1750, 1900, 2000, 2100,
    2200, 2300, 2400, 2500, 2600, 2700, 2800, 2850, 2900, 2950, 3000,
)
RANKS = ("Bronze", "Silver", "Gold", "Platinum", "Diamond", "Ruby")
DIVISIONS = ("V", "IV", "III", "II", "I")
# Match the colors and handwritten tier titles of the original Mazassumnida
# v2 badge. See https://github.com/mazassumnida/mazassumnida/tree/master/api
COLORS = {
    "Unrated": ("#666666", "#2D2D2D", "#040202"),
    "Novice": ("#8CC584", "#45B2D3", "#51A795"),
    "Bronze": ("#F49347", "#984400", "#492000"),
    "Silver": ("#939195", "#6B7E91", "#1F354A"),
    "Gold": ("#FFC944", "#FFAF44", "#FF9632"),
    "Platinum": ("#8CC584", "#45B2D3", "#51A795"),
    "Diamond": ("#96B8DC", "#3EA5DB", "#4D6399"),
    "Ruby": ("#E45B62", "#E14476", "#CA0059"),
    "Master": ("#83f8fe", "#b297fc", "#fc7ea8"),
}
HERE = Path(__file__).resolve().parent
BADGE = Template((HERE / "card.svg.template").read_text(encoding="utf-8"))
TITLES = json.loads((HERE / "tier-titles.json").read_text(encoding="utf-8"))


class CardError(Exception):
    """A safe diagnostic suitable for a public Actions log."""


def fetch_profile():
    client_id = os.environ.get("SOLVED_AC_CLIENT_ID", "").strip()
    secret = os.environ.get("SOLVED_AC_CLIENT_SECRET", "").strip()
    if not client_id or not secret:
        raise CardError("Set SOLVED_AC_CLIENT_ID and SOLVED_AC_CLIENT_SECRET in Actions secrets.")
    # A fixed HTTPS origin, no redirects, no personal access token.
    conn = http.client.HTTPSConnection("solved.ac", timeout=20)
    try:
        conn.request("GET", f"/api/v4/users/{HANDLE}", headers={
            "Accept": "application/json",
            "User-Agent": "AutoclickerI-profile/1.0",
            "x-client-id": client_id,
            "x-client-secret": secret,
        })
        res = conn.getresponse()
        if res.status != 200:
            raise CardError(f"solved.ac returned HTTP {res.status}.")
        data = res.read(LIMIT + 1)
        if len(data) > LIMIT:
            raise CardError("Profile response exceeded the size limit.")
        return json.loads(data)
    except (OSError, ValueError, http.client.HTTPException, RecursionError):
        raise CardError("Could not read a valid JSON profile from solved.ac.") from None
    finally:
        conn.close()


def tier_name(tier, rating):
    if tier == 0:
        return ("Novice" if rating > 0 else "Unrated"), ""
    if tier == 31:
        return "Master", ""
    group, level = divmod(tier - 1, 5)
    return RANKS[group], DIVISIONS[level]


def render(data):
    if not isinstance(data, dict) or data.get("handle") != HANDLE:
        raise CardError("Missing or unexpected solved.ac handle.")
    for key, upper in (("tier", 31), ("class", 10), ("rating", 99999),
                       ("solvedCount", 9999999), ("currentStreak", 99999)):
        if type(data.get(key)) is not int or not 0 <= data[key] <= upper:
            raise CardError(f"Missing or invalid {key}.")
    tier, rating = data["tier"], data["rating"]
    # The current streak can reset or be frozen. Never infer it from elapsed days.
    streak, count, level = data["currentStreak"], data["solvedCount"], data["class"]
    days = f"{streak:,} day" + ("" if streak == 1 else "s")
    rank, division = tier_name(tier, rating)
    full_rank = f"{rank} {division}".strip()
    start, middle, end = COLORS[rank]
    if tier == 31:
        fraction, progress, total = 1.0, "Master", f"{rating:,} rating"
    else:
        low, high = FLOORS[tier:tier + 2]
        fraction = max(0.0, min(1.0, (rating - low) / (high - low)))
        target = " ".join(tier_name(tier + 1, high)).strip()
        progress = f"{fraction:.0%} to {target}"
        total = f"{rating:,} / {high:,}"
    # The original badge prints 1–5 in the shield, with the formal tier
    # name in the accessible title. All strings come from local assets or
    # validated numeric values. No markup is taken from an API response.
    numeral = str(5 - DIVISIONS.index(division)) if division else ("M" if tier == 31 else "–")
    if rank in TITLES:
        wordmark = (f'<image href="{TITLES[rank]}" x="18" y="12" height="50px" '
                    'width="100px" class="tier-title"/>')
    else:
        wordmark = (f'<text class="tier-title" x="67" y="43" text-anchor="middle" '
                    f'font-size="21" font-style="italic">{rank}</text>')
    return BADGE.substitute(
        handle=HANDLE, full_rank=full_rank, start=start, middle=middle, end=end,
        numeral=numeral, wordmark=wordmark, rating=f"{rating:,}", solved=f"{count:,}",
        level=level, days=days, progress=progress, total=total,
        bar_end=f"{35 + 255 * fraction:.2f}", bar_opacity=int(fraction > 0),
        percentage=f"{fraction:.0%}",
    )


def refresh(path=OUTPUT):
    svg = render(fetch_profile()).encode("utf-8")
    ElementTree.fromstring(svg)
    if path.exists() and path.read_bytes() == svg:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".svg.tmp")
    temporary.write_bytes(svg)
    temporary.replace(path)
    return True


if __name__ == "__main__":
    try:
        print("Card updated." if refresh() else "Card already current.")
    except CardError as error:
        sys.exit(f"{error} Previous card kept.")
