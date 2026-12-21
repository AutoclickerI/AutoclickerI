from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from scripts import solved_card as card


def profile(**changes):
    # Synthetic data. The longest streak is intentionally not the current one.
    return {"handle": card.HANDLE, "tier": 25, "rating": 2655, "class": 6,
            "solvedCount": 4444, "currentStreak": 134, "maxStreak": 567, **changes}


class CardTests(unittest.TestCase):
    def test_visible_values(self):
        root = ET.fromstring(card.render(profile()))
        lines = [el.text for el in root.iter("{http://www.w3.org/2000/svg}text")]
        for s in ("1", "2,655", "4,444", "6", "134 days", "55%", "2,655 / 2,700"):
            self.assertIn(s, lines)
        self.assertNotIn("567 days", lines)
        self.assertIn("Diamond I", root.find("{*}title").text)
        self.assertIn("55% to Ruby V", root.find("{*}desc").text)

    def test_classic_layout(self):
        svg = card.render(profile())
        root = ET.fromstring(svg)
        self.assertEqual(root.get("viewBox"), "0 0 350 170")
        self.assertEqual(root.find("{*}image").get("href"), card.TITLES["Diamond"])
        labels = root.findall(".//{*}text[@class='subtitle']")
        self.assertEqual([t.text for t in labels], ["rate", "solved", "class", "streak"])
        self.assertEqual([t.get("x") for t in labels], ["135"] * 4)
        self.assertIn('x2="175.25"', svg)
        self.assertNotIn("@import", svg)
        self.assertNotIn("$", svg)

    def test_streak_alone_leaves_the_design_intact(self):
        before = card.render(profile(currentStreak=1542))
        after = card.render(profile(currentStreak=1543))
        self.assertEqual(before.replace("1,542 days", "1,543 days"), after)

    def test_title_follows_a_tier_change(self):
        root = ET.fromstring(card.render(profile(tier=26, rating=2700)))
        self.assertEqual(root.find("{*}image").get("href"), card.TITLES["Ruby"])
        self.assertEqual(root.find(".//{*}text[@class='tier-number']").text, "5")
        self.assertIn("Ruby V", root.find("{*}title").text)
        self.assertIn("0%", root.find(".//{*}text[@class='percentage']").text)

    def test_all_tiers(self):
        for tier, floor in enumerate(card.FLOORS):
            with self.subTest(tier=tier):
                ET.fromstring(card.render(profile(tier=tier, rating=floor)))
        self.assertIn("Ruby V", card.render(profile(tier=26, rating=2700)))
        self.assertIn("Master", card.render(profile(tier=31, rating=3000)))

    def test_each_stat_changes_the_image(self):
        for key in ("tier", "rating", "class", "solvedCount", "currentStreak"):
            with self.subTest(key=key):
                self.assertNotEqual(card.render(profile()), card.render(profile(**{key: profile()[key]+1})))

    def test_no_churn_and_real_streak_reset(self):
        with TemporaryDirectory() as root, patch.object(card, "fetch_profile") as fetch:
            path = Path(root) / "card.svg"
            fetch.return_value = profile()
            self.assertTrue(card.refresh(path))
            self.assertFalse(card.refresh(path))
            for num, label in ((135, "135 days"), (0, "0 days"), (1, "1 day")):
                fetch.return_value = profile(currentStreak=num)
                self.assertTrue(card.refresh(path))
                self.assertIn(f">{label}</text>", path.read_text(encoding="utf-8"))

    def test_incomplete_data_keeps_previous_card(self):
        with TemporaryDirectory() as root, patch.object(card, "fetch_profile") as fetch:
            path = Path(root) / "card.svg"
            path.write_bytes(b"last good card")
            for obj in ({}, profile(tier=None), profile(currentStreak=-1), profile(tier=32),
                        profile(handle="someone_else"),profile(rating=False),profile(solvedCount="<text>")):
                fetch.return_value = obj
                with self.assertRaises(card.CardError):
                    card.refresh(path)
                self.assertEqual(path.read_bytes(), b"last good card")

    @patch.dict("os.environ", {}, clear=True)
    def test_no_credentials_no_request(self):
        with patch.object(card.http.client, "HTTPSConnection") as conn:
            with self.assertRaises(card.CardError):
                card.fetch_profile()
            conn.assert_not_called()

    @patch.dict("os.environ", {"SOLVED_AC_CLIENT_ID": "demo", "SOLVED_AC_CLIENT_SECRET": "test-value"})
    def test_request_contract_and_failures(self):
        with patch.object(card.http.client, "HTTPSConnection") as make:
            conn = make.return_value
            res = conn.getresponse.return_value
            res.status = 200
            res.read.return_value = b'{"currentStreak": 0}'
            self.assertEqual(card.fetch_profile()["currentStreak"], 0)
            make.assert_called_once_with("solved.ac", timeout=20)
            args, kwargs = conn.request.call_args
            self.assertEqual(args, ("GET", "/api/v4/users/" + card.HANDLE))
            self.assertEqual(kwargs["headers"]["x-client-id"], "demo")
            self.assertEqual(kwargs["headers"]["x-client-secret"], "test-value")
            for status in (200, 302, 401, 403, 429, 500):
                res.status = status
                res.read.return_value = b"invalid JSON"
                with self.assertRaises(card.CardError) as caught:
                    card.fetch_profile()
                self.assertNotIn("test-value", str(caught.exception))
            conn.request.side_effect = TimeoutError()
            with self.assertRaises(card.CardError):
                card.fetch_profile()
