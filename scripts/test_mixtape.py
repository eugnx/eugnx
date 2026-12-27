import json
from pathlib import Path
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
import generate_mixtape as m

CFG = json.loads((m.ROOT / "config.json").read_text())

class MixtapeTests(unittest.TestCase):
    def test_preview_and_placeholder(self):
        d = m.demo_data()
        self.assertEqual(len(d["weekly"]), 52)
        art, tracks = m.build_svg(CFG, d)
        ET.fromstring(art)
        self.assertIn("DEMO PREVIEW", art)
        self.assertIn(f"{sum(d['weekly']):,} CONTRIBUTIONS", art)
        self.assertEqual(len(tracks), 5)
        empty, tracks = m.build_svg(CFG, m.placeholder_data())
        ET.fromstring(empty)
        self.assertIn("Contribution data not yet available", empty)
        self.assertFalse(tracks)

    def test_motion_and_language_mix(self):
        svg, tracks = m.build_svg(CFG, m.demo_data())
        root = ET.fromstring(svg)
        ns = {"s": "http://www.w3.org/2000/svg"}
        self.assertEqual(root.attrib["viewBox"], "0 0 1000 762")
        self.assertIn("prefers-reduced-motion", svg)
        self.assertIn("TRACK LANGUAGE MIX", svg)
        self.assertEqual(len(root.findall(".//s:g[@class='reel-spin']", ns)), 2)
        self.assertEqual(len(root.findall(".//s:rect[@class='weekly-live']", ns)), 52)
        self.assertEqual(len(tracks), 5)

    def test_private_aggregates_do_not_disclose_names(self):
        rows = [
            {"private":True,"owner":{"login":"eugene"},"name":"SECRET-PROJECT","stargazers_count":3},
            {"private":True,"owner":{"login":"someoneelse"},"name":"OTHER-SECRET","stargazers_count":9},
            {"private":False,"owner":{"login":"eugene"},"name":"public","stargazers_count":7},
        ]
        with patch.object(m,"api_request",side_effect=[{"login":"eugene"},rows]) as api:
            stats = m.collect_private_stats("eugene","test-token")
        self.assertEqual(stats["count"],1)
        self.assertEqual(stats["stars"],3)
        self.assertEqual(set(stats),{"count","stars","as_of"})
        self.assertIn("visibility=private",api.call_args_list[1].args[0])
        data = m.demo_data()
        data["private_stats"] = stats
        data["private_live"] = True
        art, tracks = m.build_svg(CFG,data)
        ET.fromstring(art)
        self.assertIn("TOTAL REPOS",art)
        self.assertIn("PRIVATE REPOS",art)
        self.assertIn("5 PUBLIC",art)
        self.assertIn("ALL STARS",art)
        self.assertNotIn("SECRET-PROJECT",art)
        self.assertNotIn("OTHER-SECRET",art)
        self.assertNotIn("SECRET-PROJECT",m.update_credits(m.START+m.END,tracks))
        with patch.object(m,"load_private_snapshot",return_value=stats):
            cached,live = m.refresh_private_stats("eugene",None)
            self.assertEqual(cached,stats)
            self.assertFalse(live)
        with patch.object(m,"api_request",return_value={"login":"someoneelse"}):
            with self.assertRaises(ValueError):
                m.collect_private_stats("eugene","test-token")

    def test_tracks_filter_order_and_escape(self):
        d = m.demo_data()
        d["repos"].append({"name": "demo", "pushed_at":"2026-12-27"})
        d["repos"].append({"name": "fork", "fork": True, "pushed_at":"2026-12-27"})
        d["repos"].append({"name": "archived", "archived": True, "pushed_at":"2026-12-27"})
        tracks = m.pick_tracks(d["repos"], "demo", ["sudoku", "cafe-finder"])
        self.assertEqual([r["name"] for r in tracks][:2], ["Sudoku","Cafe-Finder"])
        self.assertEqual(len(tracks), 5)
        svg, _ = m.build_svg({**CFG,"display_name":"A & B <C>"},d)
        ET.fromstring(svg)
        self.assertIn("A &amp; B &lt;C&gt;", svg)

    def test_readme_update(self):
        d = m.demo_data()
        original = "Intro\n" + m.START + "\nold\n" + m.END + "\nOutro"
        updated = m.update_credits(original,d["repos"])
        self.assertIn("[Cafe-Finder](https://github.com/demo/Cafe-Finder)",updated)
        self.assertTrue(updated.startswith("Intro"))
        self.assertTrue(updated.endswith("Outro"))
        self.assertEqual(m.update_credits(updated,d["repos"]),updated)
        with self.assertRaises(ValueError):
            m.update_credits("no markers", [])

    def test_live_collection_with_mocked_api(self):
        user = {"followers": 4, "public_repos": 1}
        repo = {"name":"repo","owner":{"login":"eugene"},"stargazers_count": 8}
        graphql = {"data":{"user":{"contributionsCollection":{"contributionCalendar":
            {"weeks":[{"contributionDays":[{"contributionCount":i}]} for i in range(53)]}}}}}
        with patch.object(m,"api_request",side_effect=[user,[repo],graphql]):
            data = m.collect("eugene","test-token")
        self.assertEqual(data["weekly"],list(range(1,53)))
        self.assertEqual(data["stars"],8)
        self.assertEqual(data["repo_count"],1)
        with patch.object(m,"api_request",side_effect=[user,[repo],{"errors":[{}]}]):
            data = m.collect("eugene","test-token")
        self.assertIsNone(data["weekly"])
        self.assertEqual(data["followers"],4)

if __name__ == "__main__":
    unittest.main()
