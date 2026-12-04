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
        self.assertIn("if not SideBySideSafe(LegacyFound) then", code)
        self.assertIn('if WinFileAttributes(Target) <> $FFFFFFFF then Exit;', code)
        self.assertIn('if DLLGetLastError <> 2 then Exit;', code)
        self.assertIn("WizardIsTaskSelected('obsplugin')", code)
        self.assertIn('wifi-cam-obs-audio', code)
        self.assertIn('camdroid-audio', code)

    def test_versioned_install_identity(self):
        setup = self.sections['setup']
        self.assertIn('AppId=NikioCam-{#NikioInstallChannel}-{#MyAppVersion}', setup)
        self.assertIn('DefaultDirName={autopf}\\NikioCam-{#NikioInstallChannel}-{#MyAppVersion}', setup)
        self.assertIn('UsePreviousAppDir=no', setup)
        self.assertIn('UsePreviousGroup=no', setup)
        self.assertIn('SetupMutex=NikioCam-Installer-Serialization', setup)
        self.assertIn('#define NikioInstallChannel "release"', self.source)
        self.assertIn('#define NikioInstallChannel "candidate"', self.source)
        self.assertTrue(all('NikioCam {#NikioInstallChannel} {#MyAppVersion}' in entry for entry in self.sections['icons']))

    def test_legacy_registration_isolated(self):
        code = '\n'.join(self.sections['code'])
        self.assertIn("LegacyKey = '{A7F75384-BA50-4B9F-B722-9C0B707C41A0}_is1';", code)
        for root in ('HKLM32', 'HKLM64', 'HKCU32', 'HKCU64'):
            self.assertIn('CheckLegacyRegistration(' + root + ', NewPath, LegacyFound)', code)
        self.assertIn('PathsOverlap(Canonical, NewPath)', code)
        self.assertIn('if WizardSilent then', code)
        self.assertIn('MB_YESNO) <> IDYES', code)
        self.assertNotIn('UninstallString', code)
        self.assertNotIn('DelTree(', code)

    def test_compiler_signing_isolated(self):
        setup = self.sections['setup']
        self.assertIn('#ifdef NikioProductionSigning', setup)
        self.assertIn('SignTool=nikio_release', setup)
        self.assertIn('SignedUninstaller=yes', setup)
        self.assertIn('SignedUninstallerDir={#NikioSignedUninstallerDir}', setup)
        self.assertIn('SignedUninstaller=no', setup)
        builder = Path(__file__).with_name('build_installer.ps1').read_text(encoding='utf-8')
        production = Path(__file__).with_name('build_production_release.ps1').read_text(encoding='utf-8')
        self.assertIn('/Snikio_release=', builder)
        self.assertIn('Signing cache must be new.', builder)
        self.assertIn('-CompilerSignTool $CompilerSignTool', production)
        self.assertIn('$SetupHash = Verify-ProductionWindows $Setup', production)
        self.assertNotIn('$SetupHash = Sign-ProductionWindows $Setup', production)

    def test_fail_closed_process_check(self):
        code = '\n'.join(self.sections['code'])
        self.assertIn('Result := False;', code)
        self.assertIn('if not DeploymentIdle then', code)
        self.assertIn('Result := DeploymentIdle;', code)
        for name in ('obs64.exe', 'obs32.exe', 'obs.exe', 'NikioCam.exe', 'CamDroid.exe'):
            self.assertIn(name, code)


if __name__ == '__main__':
    unittest.main()
