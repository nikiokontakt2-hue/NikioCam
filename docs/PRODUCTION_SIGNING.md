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
