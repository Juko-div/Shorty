"""
Tests unitaires pour le module de campagnes (tools/campaign.py).
"""

import unittest
from tools.campaign import load_campaign_profile, format_campaign_caption

class TestCampaign(unittest.TestCase):
    def test_load_campaign_profile(self):
        profile = load_campaign_profile("ladbible_snack_wars")
        self.assertIsNotNone(profile)
        self.assertEqual(profile.get("id"), "ladbible_snack_wars")
        self.assertIn("#SnackWars", profile.get("hashtags", []))
        self.assertEqual(profile.get("watermark", {}).get("position"), "bottom_left")

        # Test skullpanda_doja_cat
        sp = load_campaign_profile("skullpanda_doja_cat")
        self.assertIsNotNone(sp)
        self.assertEqual(sp.get("min_duration"), 10.0)
        self.assertIn("@popmart_us", sp.get("mentions", []))
        self.assertIn("#skullpanda", sp.get("hashtags", []))

        # Test iced_coffee_hour_greg_lav
        ich = load_campaign_profile("iced_coffee_hour_greg_lav")
        self.assertIsNotNone(ich)
        self.assertEqual(ich.get("min_duration"), 15.0)
        self.assertEqual(ich.get("max_duration"), 60.0)
        self.assertEqual(ich.get("default_mode"), "full")
        self.assertEqual(ich.get("duo_mode"), "split")
        self.assertIsNone(ich.get("guest_name"))
        self.assertIn("@GregLavI", ich.get("mentions", []))
        self.assertIn("#bloomnutrition", ich.get("hashtags", []))

        # Test solved_mark_manson
        smm = load_campaign_profile("solved_mark_manson")
        self.assertIsNotNone(smm)
        self.assertEqual(smm.get("id"), "solved_mark_manson")
        self.assertEqual(smm.get("min_duration"), 20.0)
        self.assertEqual(smm.get("max_duration"), 60.0)
        self.assertEqual(smm.get("sub_template"), "gadzhi_white")
        self.assertEqual(smm.get("default_mode"), "full")
        self.assertEqual(smm.get("duo_mode"), "speaker")
        self.assertIn("@solvedpodcast", smm.get("mentions", []))
        self.assertIn("@markmanson", smm.get("mentions", []))
        self.assertIn("@iammarkmanson", smm.get("mentions", []))
        self.assertIn("@solvedclips", smm.get("mentions", []))
        self.assertIn("#solvedpodcast", smm.get("hashtags", []))

    def test_format_campaign_caption(self):
        profile = load_campaign_profile("ladbible_snack_wars")
        caption = format_campaign_caption(profile, "MON TITRE ACCROCHEUR", "Mon accroche spécifique")
        self.assertIn("Mon accroche spécifique", caption)
        self.assertIn("@ladbible", caption)
        self.assertIn("#SnackWars", caption)
        self.assertIn("#JohnCena", caption)
        self.assertIn("#JessicaBiel", caption)

        # Test caption skullpanda
        sp = load_campaign_profile("skullpanda_doja_cat")
        sp_caption = format_campaign_caption(sp, "Happy birthday, Doja! Look who showed up to the party...")
        self.assertIn("SKULLPANDA", sp_caption)
        self.assertIn("@popmart_us", sp_caption)
        self.assertIn("#skullpanda", sp_caption)

        # Test caption iced coffee hour
        ich = load_campaign_profile("iced_coffee_hour_greg_lav")
        ich_caption = format_campaign_caption(ich, "HOW TO MAKE $1M FROM $0")
        self.assertIn("HOW TO MAKE $1M FROM $0", ich_caption)
        self.assertIn("@GregLavI", ich_caption)
        self.assertIn("@theicedcoffehour", ich_caption)
        self.assertIn("@greglav", ich_caption)
        self.assertIn("#bloomnutrition", ich_caption)

        # Test caption solved mark manson
        smm = load_campaign_profile("solved_mark_manson")
        smm_caption = format_campaign_caption(smm, "THE HARDEST TRUTH ABOUT HAPPINESS")
        self.assertIn("THE HARDEST TRUTH ABOUT HAPPINESS", smm_caption)
        self.assertIn("@solvedpodcast", smm_caption)
        self.assertIn("@markmanson", smm_caption)
        self.assertIn("@iammarkmanson", smm_caption)
        self.assertIn("@solvedclips", smm_caption)
        self.assertIn("#solvedpodcast", smm_caption)

if __name__ == "__main__":
    unittest.main()
