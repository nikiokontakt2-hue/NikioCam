import unittest
from unittest.mock import MagicMock
from windows_startup import enabled, set_enabled, command_line, RUN_KEY, VALUE


class StartupTests(unittest.TestCase):
    def test_command_quoted(self):
        self.assertEqual(command_line(r"C:\Program Files\NikioCam\CamDroid.exe"), '"C:\\Program Files\\NikioCam\\CamDroid.exe"')

    def test_missing_entry(self):
        reg = MagicMock()
        reg.OpenKey.side_effect = FileNotFoundError
        self.assertFalse(enabled("x.exe", reg))
        set_enabled("x.exe", False, reg)
        reg.DeleteValue.assert_not_called()

    def test_registration_and_removal(self):
        reg = MagicMock()
        set_enabled("x.exe", True, reg)
        reg.CreateKeyEx.assert_called_once_with(reg.HKEY_CURRENT_USER, RUN_KEY, 0, reg.KEY_SET_VALUE)
        reg.SetValueEx.assert_called_once_with(reg.CreateKeyEx.return_value.__enter__.return_value, VALUE, 0, reg.REG_SZ, "x.exe")
        reg.QueryValueEx.return_value = ("x.exe", reg.REG_SZ)
        self.assertTrue(enabled("x.exe", reg))
        self.assertFalse(enabled("other.exe", reg))
        set_enabled("x.exe", False, reg)
        reg.DeleteValue.assert_called_once()
