import argparse
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

from PIL import Image

from pod import checks, cli, compose, pricing

FEES = cli.CONFIG["etsy_fees"]
DESIGN = cli.load("family-gathering", "design.json")


class Pricing(unittest.TestCase):
    def test_hits_margin_and_never_loses_on_ads(self):
        for cost, ship in [(2926, 959), (4862, 1249), (7787, 1689)]:
            p = pricing.price_for(cost, ship, FEES, .2)
            self.assertGreaterEqual(pricing.profit(p, cost, ship, FEES), .2 * p)
            self.assertGreaterEqual(pricing.profit(p, cost, ship, FEES, ads=True), 0)
            self.assertLess(pricing.profit(p - 100, cost, ship, FEES), .2 * (p - 100))

    def test_fee_arithmetic(self):
        self.assertEqual(pricing.fees(10000, FEES), 950 + 45)


class Listing(unittest.TestCase):
    def setUp(self):
        self.good = cli.listing_for("family-gathering", "polyester")

    def test_current_listing_passes(self):
        self.assertEqual(checks.check_listing(self.good), [])
        self.assertNotIn("{details}", self.good["description"])

    def test_paper_listing_passes(self):
        for d in (cli.ROOT / "designs").iterdir():
            if {"scenes", "tile"} & cli.load(d.name, "design.json").keys():
                self.assertEqual(checks.check_listing(cli.listing_for(d.name, "paper")), [], d.name)

    def test_only_titled_designs_take_a_name(self):
        folder = cli.ROOT / "designs" / "party-animals"
        ET.fromstring(compose.compose_runner(cli.load("party-animals", "design.json"), folder))
        with self.assertRaises(ValueError):
            compose.compose_runner(cli.load("party-animals", "design.json"), folder, "Smith")

    def test_bad_copy_is_caught(self):
        for bad in ["Non-toxic fun", "waterproof", "for kids", "Disney style", "Washable and reusable", "handmade"]:
            listing = self.good | {"description": self.good["description"] + " " + bad}
            self.assertTrue(checks.check_listing(listing), bad)

    def test_ai_disclosure_required(self):
        listing = self.good | {"description": self.good["description"].replace("AI", "")}
        self.assertTrue(checks.check_listing(listing))

    def test_wash_claim_allowed_only_after_test(self):
        listing = self.good | {"description": self.good["description"] + " Reusable."}
        self.assertTrue(checks.check_listing(listing))
        self.assertEqual(checks.check_listing(listing, wash_tested=True), [])


class Lineup(unittest.TestCase):
    def test_every_code_points_to_its_own_design(self):
        slugs = [s for s, _, _ in cli.codes().values()]
        self.assertEqual(len(slugs), len(set(slugs)))
        for s in slugs:
            self.assertTrue((cli.ROOT / "designs" / s / "listing.json").exists(), s)
        for row in cli.lineup().values():
            self.assertIn(row["pick"], row["options"])

    def test_only_picks_have_a_clean_title(self):
        for slug, _, pick in cli.codes().values():
            self.assertEqual("DO NOT PUBLISH" in cli.draft_title(slug, "paper"), not pick, slug)
        self.assertIn("DO NOT PUBLISH", cli.draft_title("family-gathering", "cotton"))

    def test_on_deck_designs_cannot_be_approved_or_published(self):
        on_deck = next(s for s, _, pick in cli.codes().values() if not pick)
        a = argparse.Namespace(slug=on_deck, typed=on_deck, product="paper", confirm=cli.code_of(on_deck),
                               sample_ok=True, wash_ok=False)
        with mock.patch.object(cli.printify, "call") as call, mock.patch.object(cli, "save_state") as save, \
                mock.patch.object(cli, "state_of", return_value={"approved": "x", "draft_product_id": "d"}), \
                mock.patch.dict(cli.CONFIG["shops"], live=1):
            for command in (cli.cmd_approve, cli.cmd_publish):
                with self.assertRaisesRegex(SystemExit, "isn't one of the current picks"):
                    command(a)
        call.assert_not_called()
        save.assert_not_called()

    def test_name_and_code_must_agree(self):
        picks = [(c, s) for c, (s, _, pick) in cli.codes().items() if pick]
        (code, slug), (other, _) = picks[:2]
        for typed, confirm in ((slug, other), (code, code), (slug, "")):
            a = argparse.Namespace(slug=slug, typed=typed, product="paper", confirm=confirm)
            with mock.patch.object(cli.printify, "call") as call, \
                    mock.patch.object(cli, "state_of", return_value={"approved": "x"}), \
                    mock.patch.dict(cli.CONFIG["shops"], live=1):
                with self.assertRaisesRegex(SystemExit, "full name, then its code"):
                    cli.cmd_publish(a)
            call.assert_not_called()


class Artwork(unittest.TestCase):
    def test_every_size_is_valid_and_repeatable(self):
        for product in cli.CONFIG["products"].values():
            if product.get("layout") == "runner":
                continue
            for s in product["sizes"]:
                svg = compose.compose(DESIGN, s["width_in"], s["height_in"])
                ET.fromstring(svg)
                self.assertEqual(svg, compose.compose(DESIGN, s["width_in"], s["height_in"]))
                self.assertAlmostEqual(s["width_px"] / s["width_in"], s["height_px"] / s["height_in"], delta=3)

    def test_roll_uses_one_shared_file_in_printify_proportions(self):
        folder = cli.ROOT / "designs" / "family-reunion"
        ET.fromstring(compose.compose_runner(cli.load("family-reunion", "design.json"), folder, "O'Neil & Co"))
        self.assertEqual(len(set(cli.files_for("family-reunion", "paper").values())), 1)
        for s in cli.CONFIG["products"]["paper"]["sizes"]:
            self.assertAlmostEqual(s["width_px"] / s["width_in"], s["height_px"] / s["height_in"], delta=.1)

    def test_arranged_roll_repeats_without_cuts(self):
        import numpy as np
        from PIL import ImageDraw
        from pod.arrange import arrange
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            scene = Image.new("L", (3000, 1280), 255)
            d = ImageDraw.Draw(scene)
            d.line((0, 1100, 3000, 1100), fill=0, width=8)
            for x in (500, 1500, 2300):
                d.ellipse((x, 700, x + 300, 1096), outline=0, width=8)
            scene.save(tmp / "s.png")
            sheet = Image.new("L", (1200, 900), 255)
            d = ImageDraw.Draw(sheet)
            for i in range(12):
                x, y = i % 4 * 300 + 60, i // 4 * 300 + 60
                d.ellipse((x, y, x + 180, y + 180), outline=0, width=8)
            sheet.save(tmp / "t.png")
            self.assertGreater(arrange(tmp / "s.png", tmp / "s.png", tmp / "t.png", tmp / "o.png"), 5)
            ink = np.array(Image.open(tmp / "o.png")) < 128
            self.assertAlmostEqual(ink.shape[1] / ink.shape[0], 36 / 30.25, places=2)
            # The join must look like any other pair of neighboring columns.
            inside = (ink[:, 1:] != ink[:, :-1]).sum(0).max()
            self.assertLessEqual((ink[:, 0] != ink[:, -1]).sum(), inside)
            self.assertTrue(ink[:, 0].any())

    def test_unnamed_rolls_have_no_frames(self):
        for slug in ("party-animals", "botanical-mandala"):
            svg = compose.compose_runner(cli.load(slug, "design.json"), cli.ROOT / "designs" / slug)
            self.assertNotIn('fill="none" stroke="#000" stroke-width', svg)

    def test_joining_levels_the_ground_line(self):
        from PIL import Image, ImageDraw
        from pod.trace import join_ends
        img = Image.new("L", (1000, 400), 255)
        ImageDraw.Draw(img).line((0, 320, 999, 340), fill=0, width=5)
        out = join_ends(img)
        ends = [[y for y in range(400) if out.getpixel((x, y)) < 128] for x in (2, 997)]
        self.assertAlmostEqual(sum(ends[0]) / len(ends[0]), sum(ends[1]) / len(ends[1]), delta=1.5)

    def test_print_background_is_pure_white(self):
        with tempfile.TemporaryDirectory() as d:
            path = compose.render(compose.compose(DESIGN, 58, 58), Path(d) / "x.png", 580, 580)
            with Image.open(path) as im:
                low, high = im.convert("L").getextrema()
                self.assertEqual((im.convert("L").getpixel((1, 1)), high), (255, 255))
                self.assertLess(low, 20)

    def test_name_is_escaped_and_unknown_letters_refused(self):
        self.assertIn("O&apos;Neil &amp; Co".replace("&apos;", "'"), compose.compose(DESIGN, 58, 58, "O'Neil & Co"))
        with self.assertRaises(ValueError):
            compose.compose(DESIGN, 58, 58, "\u5c71\u7530")

    def test_roll_prints_full_width_with_clean_edges(self):
        with tempfile.TemporaryDirectory() as d:
            # A black bar on the last tenth of an inch of the far side, which used to be cut off
            (Path(d) / "tile.svg").write_text(
                '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 3600 3025" width="3600" height="3025">'
                '<rect width="3600" height="3025" fill="#fff"/><rect x="1000" width="1600" height="10" fill="#000"/></svg>')
            out = compose.render(compose.compose_runner({"tile": "tile"}, d), Path(d) / "x.png", 605, 720)
            img = Image.open(out).convert("L")
        self.assertEqual(img.getpixel((604, 360)), 0)
        for spot in [(0, 360), (604, 10), (300, 0), (300, 719)]:
            self.assertEqual(img.getpixel(spot), 255)

    def test_art_faces_nearest_edge(self):
        self.assertEqual([compose._facing(*p, 100, 58) for p in [(50, 55), (50, 3), (97, 29), (3, 29)]],
                         [0, 180, 270, 90])


class Economy(unittest.TestCase):
    def run_with(self, **changes):
        base = {"is_economy_shipping_eligible": True, "is_economy_shipping_enabled": False,
                "variants": [{"id": 1, "price": 3499, "is_enabled": True}],
                "print_areas": [{"placeholders": [{"images": [{"id": "a"}]}]}]}
        after = base | {"is_economy_shipping_enabled": True} | changes
        with mock.patch.object(cli.printify, "call", side_effect=[base, {}, after]):
            return cli.offer_economy("x", 1)

    def test_stops_if_the_setting_or_the_art_is_lost(self):
        self.assertTrue(self.run_with())
        for bad in ({"is_economy_shipping_enabled": False}, {"print_areas": [{"placeholders": [{"images": []}]}]}):
            with self.assertRaises(SystemExit):
                self.run_with(**bad)


class PublishGate(unittest.TestCase):
    def publish(self, state, confirm="1A", shop=1):
        a = argparse.Namespace(slug="hobby-night", typed="hobby-night", product="paper", confirm=confirm)
        with mock.patch.object(cli, "state_of", return_value=state), \
                mock.patch.object(cli, "save_state"), \
                mock.patch.dict(cli.CONFIG["shops"], live=shop), \
                mock.patch.object(cli.printify, "call", return_value={}) as call:
            try:
                cli.cmd_publish(a)
            except SystemExit:
                pass
            return call.called

    def test_only_an_approved_confirmed_design_goes_live(self):
        ok = {"approved": "2026-01-01", "live_product_id": "x"}
        self.assertFalse(self.publish({"live_product_id": "x"}))
        self.assertFalse(self.publish(ok, confirm=""))
        self.assertFalse(self.publish(ok | {"published": "2026-01-01"}))
        self.assertFalse(self.publish(ok, shop=None))
        self.assertTrue(self.publish(ok))


if __name__ == "__main__":
    unittest.main()
