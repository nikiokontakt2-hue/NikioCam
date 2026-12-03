"""Static source-policy checks, not an Inno compiler or Windows runtime test."""
import unittest
from pathlib import Path


class InstallerPolicyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = Path(__file__).with_name('CamDroid.iss').read_text(encoding='utf-8')
        cls.sections = {}
        current = None
        for line in cls.source.splitlines():
            if line.startswith('[') and line.endswith(']'):
                current = line[1:-1].lower()
                cls.sections[current] = []
            elif current and line.strip():
                cls.sections[current].append(line.strip())

    def test_no_recursive_delete_sections(self):
        self.assertNotIn('installdelete', self.sections)
        self.assertNotIn('uninstalldelete', self.sections)

    def test_never_close_running_apps(self):
        self.assertIn('CloseApplications=no', self.sections['setup'])
        self.assertIn('RestartApplications=no', self.sections['setup'])

    def test_existing_files_never_overwritten(self):
        self.assertTrue(self.sections['files'])
        for entry in self.sections['files']:
            self.assertIn('onlyifdoesntexist', entry)
            self.assertNotIn('ignoreversion', entry)

    def test_plugin_optional_and_not_uninstalled(self):
        entries = [e for e in self.sections['files'] if 'obs-studio' in e]
        self.assertEqual(len(entries), 2)
        for entry in entries:
            self.assertIn('uninsneveruninstall', entry)
            self.assertIn('Tasks: obsplugin', entry)
        task = next(e for e in self.sections['tasks'] if 'Name: "obsplugin"' in e)
        self.assertIn('Flags: unchecked', task)

    def test_fresh_only_preflight(self):
        code = '\n'.join(self.sections['code'])
        self.assertIn('function PrepareToInstall(var NeedsRestart: Boolean): String;', code)
        self.assertIn("DirExists(ExpandConstant('{app}'))", code)
        self.assertIn("WizardIsTaskSelected('obsplugin')", code)
        self.assertIn('wifi-cam-obs-audio', code)
        self.assertIn('camdroid-audio', code)

    def test_fail_closed_process_check(self):
        code = '\n'.join(self.sections['code'])
        self.assertIn('Result := False;', code)
        self.assertIn('if not DeploymentIdle then', code)
        self.assertIn('Result := DeploymentIdle;', code)
        for name in ('obs64.exe', 'obs32.exe', 'obs.exe', 'NikioCam.exe', 'CamDroid.exe'):
            self.assertIn(name, code)


if __name__ == '__main__':
    unittest.main()
