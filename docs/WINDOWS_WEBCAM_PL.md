# Wirtualna kamera Windows
1. Zainstaluj standardowy OBS Studio z komponentem Virtual Camera. Jeśli urządzenia brakuje, użyj oficjalnej instrukcji: https://obsproject.com/kb/virtual-camera-troubleshooting
2. Zamknij inne nadajniki używające OBS Virtual Camera (w tym przycisk Uruchom kamerę wirtualną OBS).
3. W NikioCam, przed połączeniem wybierz Wyjście: Kamera OBS i profil 1920×1080/60.
4. Uruchom kamerę w telefonie, następnie Połącz USB.
5. W OBS dodaj Urządzenie do przechwytywania wideo → OBS Virtual Camera. W innych programach wybierz tę samą kamerę, jeśli aplikacja obsługuje DirectShow lub dany sterownik.
6. Jeśli chcesz jednocześnie używać wyjścia OBS Virtual Camera do innej aplikacji, użyj Mostka OBS albo osobnego sterownika Unity Capture (https://github.com/schellingb/UnityCapture), wybierając Kamera Unity. Nie instalujemy sterowników automatycznie.
7. Kamera przesyła obraz, nie tworzy mikrofonu Windows. Dotychczasowy mostek audio jest oddzielny.
8. Po rozłączeniu nadajnik zwalnia urządzenie. Odbiornik pokazuje rzeczywiste wysłane FPS, nie gwarantuje 60 FPS przy 30 FPS z telefonu.
9. Wersja testowa: zweryfikuj OBS, inne aplikacje, reconnect, portret, obciążenie i brak sterownika. Nazwa urządzenia nadal należy do sterownika; to nie jest własny podpisany sterownik NikioCam.

## Aktualizacja samego Windows
Zamknij odbiornik, pobierz aktualizację (`git pull`) i uruchom `Aktualizuj-i-zbuduj-Windows.bat`. Nie trzeba ponownie budować APK dla zmian 0.6.27–28. F9 pokazuje pomoc w aplikacji, F8 zapisuje diagnostykę.

## Nowy pulpit 0.6.31
Zakładka Połączenie: bezpośrednie przyciski trzech wyjść, profil kamery, adres i USB. Ustawienia: dekoder, dźwięk, ECO. Diagnostyka: FPS wejścia/wyjścia/podglądu, raport, folder. F1 panel, F2 start/stop, F3 USB, F4 tryb podglądu, F8 raport, F9 pomoc. Profile kamery mają również rozdzielczości pionowe 1080×1920 i 720×1280. Sterownik musi akceptować wybraną rozdzielczość.

### Stan weryfikacji
52/52 testów Python przeszło w izolowanym środowisku Linux (w tym rzeczywista pamięć współdzielona, UDP i symulowany sterownik kamery). Kompilacja programu Windows, jego wygląd na konkretnym ekranie i działanie rzeczywistego sterownika wymagają uruchomienia lokalnego buildera. Nie jest potrzebna nowa wersja APK dla zmian pulpitu 0.6.29–31.
