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
        for lang in (code for code in LANGUAGES if code != "pl"):
            self.assertNotEqual(translate(lang,"Zapisz"),"Zapisz")
            self.assertNotIn("Stałe",translate(lang,"Stałe 60 (test): WŁ."))
            self.assertNotIn("WYŁ.",translate(lang,"Podgląd: WYŁ."))
        self.assertEqual(translate("en","Stałe 60 (test): WYŁ."),"Fixed 60 (test): OFF")
        self.assertEqual(translate("pl","Zapisz"),"Zapisz")

    def test_fallback_and_numbers(self):
        self.assertEqual(translate("xx","Zapisz"),"Save")
        self.assertEqual(translate("en","Matryca: 59.7 FPS • 16.7 ms • ISO 1250"),"Sensor: 59.7 FPS • 16.7 ms • ISO 1250")
        self.assertEqual(translate("de","Telefon przyjął STOP."),"Handy hat STOP angenommen.")
        self.assertEqual(translate("en","nikio.pl"),"nikio.pl")

    def test_modal_languages(self):
        from i18n import AUTO_CONSENT, HELP
        self.assertEqual(set(AUTO_CONSENT),set(LANGUAGES))
        self.assertEqual(set(HELP),set(LANGUAGES))
        for lang in LANGUAGES:
            self.assertTrue(AUTO_CONSENT[lang])
            self.assertIn("USB",HELP[lang])

    def test_all_new_catalogs_complete(self):
        from i18n import _TABLE, _ROWS, _EN
        from i18n_extra_europe import CORE as EU, RUNTIME as ER
        from i18n_extra_world import CORE as WO, RUNTIME as WR
        core = {row.split("|")[0] for row in _ROWS.strip().splitlines()}
        runtime = {row.split("|")[0] for row in _EN.strip().splitlines()}
        for lang, entries in {**EU, **WO}.items():
            self.assertEqual(set(entries), core)
            self.assertEqual(set({**ER, **WR}[lang]), runtime)
            self.assertTrue(core | runtime <= set(_TABLE[lang]))
            self.assertTrue(all(isinstance(s,str) and s.strip() for s in _TABLE[lang].values()))

    def test_language_picker_geometry(self):
        from i18n import picker_positions
        positions = picker_positions()
        self.assertEqual(len(positions),13)
        self.assertEqual({p[0] for p in positions},set(LANGUAGES))
        for code, name, x, dy, w, h in positions:
            self.assertGreaterEqual(x,0)
            self.assertLessEqual(x+w,388)
            self.assertGreaterEqual(740-dy,0)
            self.assertLessEqual(740-dy+h,740)
        for n,a in enumerate(positions):
            for b in positions[n+1:]:
                _,_,x,y,w,h=a
                _,_,X,Y,W,H=b
                self.assertTrue(x+w<=X or X+W<=x or y<=Y-H or Y<=y-h)

    def test_native_scripts_and_safety(self):
        self.assertEqual(translate("zh-CN","Zapisz"),"保存")
        self.assertEqual(translate("ja","Zapisz"),"保存")
        self.assertEqual(translate("uk","Zapisz"),"Зберегти")
        self.assertEqual(translate("tr","Zapisz"),"Kaydet")
        for lang in ("pt","it","nl","uk","ru","tr","zh-CN","ja"):
            self.assertNotEqual(translate(lang,"Telefon przyjął STOP."),"Phone accepted STOP.")

    def test_legacy_runtime_complete(self):
        from i18n import _EN
        from i18n_runtime_legacy import RUNTIME
        keys = {row.split('|')[0] for row in _EN.strip().splitlines()}
        for lang in ('de','es','fr'):
            self.assertEqual(set(RUNTIME[lang]),keys)
            self.assertTrue(all(v.strip() for v in RUNTIME[lang].values()))

    def test_control_strings_all_languages(self):
        from i18n import _CONTROL_STRINGS
        self.assertEqual(set(_CONTROL_STRINGS),set(LANGUAGES)-{'pl'})
        keys=set(_CONTROL_STRINGS['en'])
        for lang, values in _CONTROL_STRINGS.items():
            self.assertEqual(set(values),keys)
            for source in keys:
                self.assertEqual(translate(lang,source),values[source])
            self.assertEqual(translate(lang,'Cofnij AUTO (2)'),values['Cofnij AUTO']+' (2)')
