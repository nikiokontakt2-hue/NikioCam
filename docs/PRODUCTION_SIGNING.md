# NikioCam — local production signing (preparation)

The existing builder DEV and RELEASE candidate remain debug-APK based. Neither is a signed production distribution. A release-signing build is a separate explicit operation, not an automatic update.

Android: keep a securely backed up production keystore outside the checkout. Supply these environment variables locally without printing them or putting credentials into shell history, reports, source files or command arguments:
- NIKIO_RELEASE_SIGNING=1
- NIKIO_RELEASE_KEYSTORE (absolute external file path)
- NIKIO_RELEASE_STORE_PASSWORD
- NIKIO_RELEASE_KEY_ALIAS
- NIKIO_RELEASE_KEY_PASSWORD

With a working JDK/SDK, run the Gradle wrapper assembleRelease in a separate clean checkout or with the shared builder stopped. Verify the resulting release APK with SDK apksigner verify --print-certs. Independently compare its certificate fingerprint with the intended production signer. Clear environment values after use. Do not copy signing material or raw Gradle logs to GitHub. Debug and release APK certificates differ unless deliberately configured identically; do not uninstall the existing app merely to bypass signature checks. A migration from debug to production requires an explicit user-approved data migration and verified compatibility. The builder does not automatically install the production APK.

Windows: use a locally available trusted signing certificate and Windows SDK signing tools; sign the final binaries and installer, verify signature and intended signer before distribution. No certificate, timestamping service, signing automation or production package is asserted here. Do not mark RELEASE successful until signing, packaging and actual Windows/Android/OBS acceptance are verified.

## v0.6.91
Optional explicit `packaging/build_signed_apk.ps1 -Java <absolute java.exe> -ApksignerJar <absolute apksigner.jar>` uses existing local signing variables plus `NIKIO_RELEASE_CERT_SHA256` (64 hex digits, independently obtained from intended certificate). Run from clean checkout with receiver closed. Never share passwords. Output is a unique `release/production/apk-*` directory with APK and receipt; not a full RELEASE, not auto-installed. On failure staging is discarded; inspect local build output only under controlled local debugging. Existing candidates/DEV are unchanged. Real signature verification and Windows signing still required.

## v0.6.92
Verification publishes via exclusive same-volume hard link from a flushed temporary APK. Unsupported filesystems fail closed; use local NTFS and verify. Old generated Gradle release output is removed before the explicit build, not previous published production packages. Windows signing and full RELEASE remain incomplete.

## v0.6.93
Installer source safety policy checked statically only. Production signing still requires the owner's external key/certificate and actual Windows and Android build verification. Do not distribute unsigned/debug candidates as v1.0.

## v0.7.05 — assemble a signed candidate

After the same clean HEAD passes DEV and the separate signed Android build above produces its unique apk directory, use the following explicit local entry point. These are placeholders, not actual keys or paths.

- Set NIKIO_RELEASE_CERT_SHA256 and NIKIO_WINDOWS_CERT_SHA256 to independently obtained certificate SHA256 pins locally. The Windows certificate with private key must be installed in the current user's store, trusted by Windows, and selected via its SHA1 thumbprint (not the same as the SHA256 pin). Supply an explicit HTTPS RFC3161 timestamp service approved for your certificate.
- Run in Windows PowerShell, with receiver closed:

```powershell
.\packaging\build_production_release.ps1 -ApkDirectory "<verified apk output directory>" -Java "<java.exe>" -ApksignerJar "<apksigner.jar>" -SignTool "<signtool.exe>" -WindowsThumbprint "<40 hex characters>" -TimestampUrl "<approved HTTPS timestamp URL>"
```

- The script checks source identity and DEV receipt, verifies/copies the production APK, builds OBS separately, signs isolated host and plugin copies, seals their verified hashes, builds Inno from those inputs, signs and verifies the setup, and publishes only the local signed candidate ZIP with its checksum and manifest under release/production/distribution-*. The debug APK, active host and previous outputs are not replaced. It does not publish to GitHub Releases or install anything.
- Manifest distinguishes signed own binaries from the unverified generated uninstaller and pending device acceptance. This is not a final v1.0 release. Actual signer trust, timestamping, installer contents, dependency compatibility, upgrade/migration, and hardware acceptance need local evidence. No secrets in reports. Production packaging failures report safe stage/step and exit code; no raw signing logs sent.
- Isolated Linux tests used fixture binaries and simulated signer output, not genuine Windows or APK signatures. Windows script still requires actual execution. Do not use the script to bypass debug-to-production Android certificate incompatibility.

## v0.7.06
OBS legacy migration and installation recovery are integrated in manual builder update; no destructive backup rotation. See LOCAL_ACCEPTANCE_PL.md. Production Windows host installer still fresh-only; full host migration, uninstaller signature and real signed release acceptance remain open. No automatic production deployment.

## v0.7.07
Builder receiver distribution now uses journaled publication/rollback with a manual recovery hold, archives old DEV proof and requires fresh successful DEV before signed packaging. Program Files/Inno upgrade migration remains unimplemented; do not treat builder dist recovery as installer upgrade support. Actual signed production build and physical acceptance remain open.

## v0.7.08 — signing at installer compilation and isolated registration
Production script passes a controlled ISCC /Snikio_release command using the previously selected local SignTool, SHA1 certificate selector and approved HTTPS timestamp URL; the Inno compiler configuration sets SignTool=nikio_release, SignedUninstaller=yes and a unique fresh SignedUninstallerDir in the isolated candidate staging. Debug candidate omits these flags. No passwords are sent to the compiler. The final Setup must pass existing trusted Authenticode, timestamp and independent SHA256 signer pin checks, without post-compilation re-signing. Manifest records required compiler uninstaller-signing policy, not proof of installed uninstaller authenticity; uninstaller_signing stays unverified. On an isolated Windows test installation, verify the actual installed unins*.exe with Get-AuthenticodeSignature, certificate SHA256 pin and timestamp before claiming success. 
Installer AppId, folder, name and shortcut distinguish candidate/release and version, preventing reuse of the known old uninstall registration. This is side-by-side migration, not an in-place upgrade or automatic cleanup. See LOCAL_ACCEPTANCE_PL.md. Production keys, certificates, installed uninstaller, actual Inno/PowerShell and device acceptance still require real local verification.
References: https://jrsoftware.org/ishelp/topic_setup_appid.htm ; https://jrsoftware.org/ishelp/topic_setup_signtool.htm ; https://jrsoftware.org/ishelp/topic_setup_signeduninstaller.htm ; https://jrsoftware.org/ishelp/topic_setup_signeduninstallerdir.htm ; https://jrsoftware.org/ishelp/topic_compilercmdline.htm .

## v0.7.09
No signed distribution was built in the assistant environment. Existing v0.7.08 installer and signer gates remain; actual trusted certificates, local SignTool, Inno Setup, installed uninstaller signature and device acceptance are prerequisites. Runtime observations do not constitute release signing evidence.
