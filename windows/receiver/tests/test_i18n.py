import unittest
from i18n import LANGUAGES, DEFAULT, saved_language, translate

class LanguageTests(unittest.TestCase):
    def test_first_launch_and_invalid(self):
        self.assertEqual(DEFAULT, "en")
        for value in (None, [], "xx", 5):
            self.assertIsNone(saved_language({"language":value}))
        self.assertIsNone(saved_language({}))

    def test_saved_choice(self):
        for lang in LANGUAGES:
            self.assertEqual(saved_language({"language":lang}),lang)

    def test_buttons_and_dynamic_fields(self):
        for lang in ("en","de","es","fr"):
            self.assertNotEqual(translate(lang,"Zapisz"),"Zapisz")
            self.assertNotIn("Stałe",translate(lang,"Stałe 60 (test): WŁ."))
            self.assertNotIn("WYŁ.",translate(lang,"Podgląd: WYŁ."))
        self.assertEqual(translate("en","Stałe 60 (test): WYŁ."),"Fixed 60 (test): OFF")
        self.assertEqual(translate("pl","Zapisz"),"Zapisz")

    def test_fallback_and_numbers(self):
        self.assertEqual(translate("xx","Zapisz"),"Save")
        self.assertEqual(translate("en","Matryca: 59.7 FPS • 16.7 ms • ISO 1250"),"Sensor: 59.7 FPS • 16.7 ms • ISO 1250")
        self.assertEqual(translate("de","Telefon przyjął STOP."),"Phone accepted STOP.")
        self.assertEqual(translate("en","nikio.pl"),"nikio.pl")

    def test_modal_languages(self):
        from i18n import AUTO_CONSENT, HELP
        self.assertEqual(set(AUTO_CONSENT),set(LANGUAGES))
        self.assertEqual(set(HELP),set(LANGUAGES))
        for lang in LANGUAGES:
            self.assertTrue(AUTO_CONSENT[lang])
            self.assertIn("USB",HELP[lang])
