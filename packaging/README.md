# NikioCam — lokalne wydanie testowe v0.6.38

**Aktualizacja Windows:** z katalogu repozytorium uruchom `Aktualizuj-i-zbuduj-Windows.bat`. Dla obu aplikacji użyj `Aktualizuj-i-zbuduj-wszystko.bat`. Nie używamy GitHub Actions.

- Android: `release/NikioCam-Android-v0.6.38-nikio-debug.apk`.
- Windows: `windows/receiver/dist/CamDroid/CamDroid.exe` (cały katalog wymagany).
- Log budowania i manifest SHA256: `release/build-*.log`, `release/build-*.json`.
- Poprzedni odbiornik po udanej podmianie: `windows/receiver/dist/CamDroid.previous`.
- Istniejąca wtyczka OBS jest kompatybilna na poziomie ABI; nie trzeba jej przebudowywać do testowania tej paczki.
- Zamknij starszy odbiornik przed uruchomieniem nowego.

Build uruchamia testy Java i Python oraz smoke test zbudowanego EXE. Nie zastępują one testów sprzętowych. Zobacz `docs/LOCAL_ACCEPTANCE_PL.md`.

## Historyczny instalator CamDroid

Skrypty Inno Setup i instalator v0.6.2 pozostają jako materiały upstream. Nie są aktualnym wydaniem NikioCam. Do publicznego wydania potrzebna będzie osobna aktualizacja instalatora oraz podpis APK kluczem przechowywanym poza repozytorium. Zachowujemy application ID `com.wificamobs.app`, nazwę mostka `CamDroidVideoV1` i identyfikator źródła OBS.

Wydanie 0.6.38 wymaga aktualizacji APK, aby działało sterowanie telefonem z komputera. Szczegóły w docs/USB_STATYW_PL.md.

Dla testów 0.6.38 zbuduj obie aplikacje jednym skryptem. Raport F8 i log buildera są kluczowe przy zgłoszeniu błędu.
