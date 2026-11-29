"""Offline desktop translations. Polish source strings remain internal protocol/UI keys."""
import re
from functools import lru_cache
from i18n_extra_europe import CORE as EUROPE, RUNTIME as EUROPE_RUNTIME
from i18n_extra_world import CORE as WORLD, RUNTIME as WORLD_RUNTIME
from i18n_runtime_legacy import RUNTIME as LEGACY_RUNTIME

LANGUAGES = {
    "en": "English", "pl": "Polski", "de": "Deutsch", "es": "Español",
    "fr": "Français", "pt": "Português", "it": "Italiano", "nl": "Nederlands",
    "uk": "Українська", "ru": "Русский", "tr": "Türkçe", "zh-CN": "简体中文", "ja": "日本語",
}
FONTS = {"zh-CN": "Microsoft YaHei UI", "ja": "Yu Gothic UI"}

def picker_positions(width=388, start_y=186):
    """Two columns, seven rows at current locale count; stable native ordering."""
    return [(code, native, (index % 2) * ((width + 8) // 2),
             start_y + (index // 2) * 44, (width - 8) // 2, 38)
            for index, (code, native) in enumerate(LANGUAGES.items())]
DEFAULT = "en"

# Source | English | German | Spanish | French. Keep technical IDs untranslated.
_ROWS = """
Motyw|Theme|Design|Tema|Thème
Ukryj|Hide|Ausblenden|Ocultar|Masquer
Sieć|Network|Netz|Red|Réseau
Kamera|Camera|Kamera|Cámara|Caméra
Ustaw.|Settings|Optionen|Ajustes|Réglages
Diag.|Stats|Diagnose|Datos|Infos
O nas|About|Über uns|Acerca de|À propos
Telefon jako kamera komputerowa|Phone as a webcam|Handy als Webcam|Móvil como cámara|Téléphone en webcam
Zapisany adres sieciowy (RTSP)|Saved network address (RTSP)|Netzwerkadresse (RTSP)|Dirección de red (RTSP)|Adresse réseau (RTSP)
Wklej adres|Paste URL|URL einfügen|Pegar URL|Coller URL
Rozłącz|Disconnect|Trennen|Desconectar|Déconnecter
Połącz (sieć)|Connect (network)|Verbinden (Netz)|Conectar (red)|Connecter (réseau)
Połącz przez USB|Connect via USB|Per USB verbinden|Conectar por USB|Connecter par USB
WYJŚCIE OBRAZU|VIDEO OUTPUT|VIDEOAUSGABE|SALIDA DE VÍDEO|SORTIE VIDÉO
Mostek OBS|OBS bridge|OBS-Brücke|Puente OBS|Pont OBS
Kamera OBS|OBS camera|OBS-Kamera|Cámara OBS|Caméra OBS
Profil kamery (tylko kamera Windows)|Camera profile (Windows camera only)|Kameraprofil (nur Windows-Kamera)|Perfil (solo cámara de Windows)|Profil (caméra Windows uniquement)
Podgląd|Preview|Vorschau|Vista previa|Aperçu
Oszczędny|Eco|Sparmodus|Ahorro|Éco
WŁ.|ON|AN|SÍ|OUI
WYŁ.|OFF|AUS|NO|NON
POŁĄCZENIE PRZEWODOWE|WIRED CONNECTION|KABELVERBINDUNG|CONEXIÓN POR CABLE|CONNEXION FILAIRE
Automatyczne USB przy starcie|USB on launch|USB beim Start|USB al iniciar|USB au démarrage
Ponowne połączenie dotyczy tego samego telefonu.|Reconnect uses the same phone.|Verbindet dasselbe Handy erneut.|Reconecta el mismo móvil.|Reconnecte le même téléphone.
STEROWANIE TELEFONEM (ADB)|PHONE CONTROL (ADB)|HANDYSTEUERUNG (ADB)|CONTROL DEL MÓVIL (ADB)|CONTRÔLE DU TÉLÉPHONE (ADB)
Otwórz na telefonie|Open on phone|Auf Handy öffnen|Abrir en móvil|Ouvrir sur téléphone
Sprawdź stan telefonu|Check phone status|Handystatus prüfen|Estado del móvil|État du téléphone
Uruchom i połącz|Start and connect|Starten und verbinden|Iniciar y conectar|Démarrer et connecter
Zatrzymaj kamerę|Stop camera|Kamera stoppen|Detener cámara|Arrêter la caméra
START wymaga odblokowanego telefonu i zgody ADB.|START needs an unlocked phone and ADB consent.|START: Handy entsperren und ADB erlauben.|START: móvil desbloqueado y permiso ADB.|START : téléphone déverrouillé et accord ADB.
Start z Windowsem (tylko EXE)|Windows startup (EXE only)|Windows-Start (nur EXE)|Inicio con Windows (solo EXE)|Démarrage Windows (EXE seul)
Start z Windowsem|Start with Windows|Mit Windows starten|Iniciar con Windows|Démarrer avec Windows
Auto czarny ekran|Auto black screen|Auto-Schwarzbild|Pantalla negra auto|Écran noir auto
Podwójne dotknięcie przywraca ekran telefonu.|Double-tap restores the phone screen.|Doppeltippen zeigt den Bildschirm.|Dos toques restauran la pantalla.|Deux touches rétablissent l'écran.
Odczytaj|Read|Lesen|Leer|Lire
Cofnij zapis|Undo save|Rückgängig|Deshacer|Annuler
Transmisja|Stream|Stream|Emisión|Flux
Ekspozycja|Exposure|Belichtung|Exposición|Exposition
Obraz|Image|Bild|Imagen|Image
Sprzęt|Hardware|Hardware|Equipo|Matériel
Rozdzielczość|Resolution|Auflösung|Resolución|Résolution
Mikrofon|Microphone|Mikrofon|Micrófono|Micro
Stałe 60 (test)|Fixed 60 (test)|Fix 60 (Test)|60 fijos (prueba)|60 fixes (test)
Ręczna eksp.|Manual exp.|Manuelle Bel.|Exp. manual|Expo manuelle
Czas eksp.|Exposure time|Belichtungszeit|Tiempo exp.|Durée expo
Adapt. eksp.|Adaptive exp.|Adaptive Bel.|Exp. adaptativa|Expo adaptative
Balans bieli|White balance|Weißabgleich|Balance blancos|Balance blancs
Ostrość|Focus|Fokus|Enfoque|Mise au point
Bez podglądu|No preview|Keine Vorschau|Sin vista previa|Sans aperçu
Przyciemnienie|Dim screen|Display dimmen|Atenuar pantalla|Écran atténué
Aparat|Lens|Kamera|Lente|Objectif
Wejście audio|Audio input|Audioeingang|Entrada audio|Entrée audio
Tryb tła|Background mode|Hintergrund|Modo fondo|Mode arrière-plan
Dzień|Daylight|Tageslicht|Luz diurna|Lumière du jour
Chmury|Cloudy|Bewölkt|Nublado|Nuageux
Żarowe|Incandescent|Glühlampe|Incandescente|Incandescent
Świetlówka|Fluorescent|Leuchtstoff|Fluorescente|Fluorescent
Niedostępne|Unavailable|Nicht verfügbar|No disponible|Indisponible
Przedni|Front|Vorne|Frontal|Avant
Tylny|Rear|Hinten|Trasera|Arrière
Czarny AMOLED|Black AMOLED|Schwarz AMOLED|AMOLED negro|AMOLED noir
Pokaż ekran|Show screen|Display zeigen|Mostrar pantalla|Afficher écran
Zapisz + restart|Save + restart|Speichern + Neustart|Guardar + reiniciar|Enregistrer + relancer
Zapisz|Save|Speichern|Guardar|Enregistrer
Raport telefonu|Phone report|Handybericht|Informe móvil|Rapport téléphone
Odśwież odbiornik|Refresh receiver|Empfänger neu laden|Actualizar receptor|Relancer récepteur
DEKODOWANIE I OPÓŹNIENIE|DECODING AND LATENCY|DEKODIERUNG UND LATENZ|DECODIFICACIÓN Y LATENCIA|DÉCODAGE ET LATENCE
Wątki CPU|CPU threads|CPU-Threads|Hilos CPU|Threads CPU
Antylag|Anti-lag|Anti-Lag|Anti-lag|Anti-lag
Zmiany dekodera działają po ponownym połączeniu.|Decoder changes apply after reconnect.|Decoderwechsel nach Neuverbindung.|Cambios tras reconectar.|Changements après reconnexion.
DŹWIĘK|AUDIO|TON|AUDIO|AUDIO
Dźwięk OBS|OBS audio|OBS-Audio|Audio OBS|Audio OBS
Odsłuch|Monitor audio|Mithören|Monitor audio|Écoute audio
Kamera wirtualna przesyła tylko obraz.|Virtual camera sends video only.|Virtuelle Kamera sendet nur Video.|Cámara virtual: solo vídeo.|Caméra virtuelle : vidéo seule.
WYDAJNOŚĆ PODGLĄDU|PREVIEW PERFORMANCE|VORSCHAULEISTUNG|RENDIMIENTO DE VISTA|PERFORMANCE APERÇU
Małe obciążenie|Low load|Geringe Last|Baja carga|Faible charge
Pełny podgląd|Full preview|Volle Vorschau|Vista completa|Aperçu complet
DEKODER|DECODER|DECODER|DECODIFICADOR|DÉCODEUR
WYJŚCIE|OUTPUT|AUSGABE|SALIDA|SORTIE
PODGLĄD|PREVIEW|VORSCHAU|VISTA|APERÇU
Zapisz diagnostykę (F8)|Save diagnostics (F8)|Diagnose speichern (F8)|Guardar diagnóstico (F8)|Enregistrer diagnostic (F8)
Otwórz folder|Open folder|Ordner öffnen|Abrir carpeta|Ouvrir dossier
Pomoc (F9)|Help (F9)|Hilfe (F9)|Ayuda (F9)|Aide (F9)
Darmowa kamera do OBS • bez znaku wodnego|Free OBS camera • no watermark|Gratis OBS-Kamera • ohne Wasserzeichen|Cámara OBS gratis • sin marca de agua|Caméra OBS gratuite • sans filigrane
Obserwuj twórcę i wspieraj rozwój projektu|Follow the creator and support development|Folge dem Entwickler und unterstütze das Projekt|Sigue al creador y apoya el proyecto|Suis le créateur et soutiens le projet
Strona|Website|Webseite|Web|Site web
MIT • na bazie CamDroid, z zachowaniem licencji|MIT • based on CamDroid|MIT • basiert auf CamDroid|MIT • basado en CamDroid|MIT • basé sur CamDroid
F1 panel  •  F2 start/stop  •  F3 USB  •  F8 raport|F1 panel • F2 start/stop • F3 USB • F8 report|F1 Panel • F2 Start/Stopp • F3 USB • F8 Bericht|F1 panel • F2 iniciar/parar • F3 USB • F8 informe|F1 panneau • F2 marche/arrêt • F3 USB • F8 rapport
Podgląd wyłączony|Preview off|Vorschau aus|Vista desactivada|Aperçu désactivé
Oczekiwanie na obraz|Waiting for video|Warte auf Video|Esperando vídeo|Attente de vidéo
Wyjście kamery działa niezależnie od podglądu|Camera output works without preview|Kameraausgabe auch ohne Vorschau|La salida funciona sin vista previa|La sortie fonctionne sans aperçu
Pokaż panel|Show panel|Panel zeigen|Mostrar panel|Afficher panneau
ZAMYKANIE|CLOSING|SCHLIESSEN|CERRANDO|FERMETURE
ROZŁĄCZANIE|DISCONNECTING|TRENNEN|DESCONECTANDO|DÉCONNEXION
ROZŁĄCZONO|DISCONNECTED|GETRENNT|DESCONECTADO|DÉCONNECTÉ
OCZEKIWANIE|WAITING|WARTEN|ESPERANDO|EN ATTENTE
OBRAZ NA ŻYWO|LIVE VIDEO|LIVE-VIDEO|VÍDEO EN DIRECTO|VIDÉO EN DIRECT
Zmiany|Changes|Änderungen|Cambios|Modifications
kliknij pole, aby zmienić|click a field to edit|Feld anklicken|pulsa para editar|cliquer pour modifier
Oczekiwanie na konfigurację • kliknij Odczytaj|Waiting for settings • click Read|Warte auf Einstellungen • Lesen|Esperando ajustes • pulsa Leer|Attente des réglages • Lire
Telemetria: odczytaj telefon|Telemetry: read phone|Telemetrie: Handy lesen|Telemetría: leer móvil|Télémétrie : lire téléphone
Matryca: brak aktualnego pomiaru|Sensor: no fresh measurement|Sensor: keine aktuelle Messung|Sensor: sin medición reciente|Capteur : pas de mesure récente
Matryca|Sensor|Sensor|Sensor|Capteur
Telefon: STOP termiczny|Phone: thermal STOP|Handy: Temperatur-STOP|Móvil: STOP térmico|Téléphone : STOP thermique
Telefon: prawdopodobny STOP termiczny|Phone: likely thermal STOP|Handy: vermutlich Temperatur-STOP|Móvil: probable STOP térmico|Téléphone : STOP thermique probable
Telefon: kamera zatrzymana|Phone: camera stopped|Handy: Kamera gestoppt|Móvil: cámara detenida|Téléphone : caméra arrêtée
Telefon|Phone|Handy|Móvil|Téléphone
Brak telemetrii|No telemetry|Keine Telemetrie|Sin telemetría|Pas de télémétrie
Temperatura krytyczna — schłodź telefon.|Critical temperature — cool the phone.|Kritische Temperatur — Handy kühlen.|Temperatura crítica — enfría el móvil.|Température critique — refroidir le téléphone.
Gorący telefon — wyłącz podgląd, schłodź.|Hot phone — disable preview and cool.|Handy heiß — Vorschau aus, kühlen.|Móvil caliente — desactiva vista y enfría.|Téléphone chaud — couper aperçu et refroidir.
STOP termiczny — uruchom ręcznie po schłodzeniu.|Thermal STOP — restart manually after cooling.|Temperatur-STOP — nach Abkühlung manuell starten.|STOP térmico — reinicia tras enfriar.|STOP thermique — relancer après refroidissement.
Narastanie lagów|Growing delay|Wachsende Latenz|Retardo creciente|Retard croissant
sprawdź GPU/H.264|check GPU/H.264|GPU/H.264 prüfen|revisa GPU/H.264|vérifier GPU/H.264
Bateria|Battery|Akku|Batería|Batterie
brak danych|no data|keine Daten|sin datos|pas de données
bez zasilania|unplugged|nicht angeschlossen|sin alimentación|non branché
bezprz.|wireless|drahtlos|inalámbrico|sans fil
zasilanie ?|power ?|Strom ?|alimentación ?|alimentation ?
mA netto|mA net|mA netto|mA netos|mA nets
prąd —|current —|Strom —|corriente —|courant —
bateria oddaje energię|battery discharging|Akku entlädt|batería descargándose|batterie en décharge
ładowanie wstrzymane|charging paused|Laden pausiert|carga pausada|charge suspendue
ładowanie|charging|Laden|cargando|en charge
Limit energii|Power limit|Stromlimit|Límite energía|Limite énergie
Wejście|Input|Eingang|Entrada|Entrée
Wyjście|Output|Ausgabe|Salida|Sortie
pominięte|dropped|verworfen|omitidos|perdus
Przyrost opóźnienia|Delay growth|Latenzanstieg|Aumento de retardo|Hausse du retard
dekoder|decoder|Decoder|decodificador|décodeur
ms/kl.|ms/frame|ms/Bild|ms/fotograma|ms/image
Próby|Attempts|Versuche|Intentos|Essais
wznowienia|reconnects|Neuverbindungen|reconexiones|reconnexions
przerwa|pause|Pause|pausa|pause
nadaje|streaming|sendet|emitiendo|diffusion
oczekuje|waiting|wartet|esperando|attente
Błąd mostka OBS. Sprawdź połączenie.|OBS bridge error. Check connection.|OBS-Brückenfehler. Verbindung prüfen.|Error puente OBS. Revisa conexión.|Erreur pont OBS. Vérifier connexion.
Gotowy do połączenia|Ready to connect|Bereit zum Verbinden|Listo para conectar|Prêt à connecter
Sterowanie wymaga zgody w telefonie.|Phone control requires consent.|Handysteuerung benötigt Zustimmung.|Control requiere permiso del móvil.|Contrôle soumis à accord du téléphone.
AUTO wyłączone|AUTO off|AUTO aus|AUTO desactivado|AUTO désactivé
AUTO: zbieram pomiary|AUTO: collecting samples|AUTO: Messungen|AUTO: recopilando datos|AUTO : mesures
AUTO: obserwuję obraz|AUTO: monitoring video|AUTO: Video überwachen|AUTO: supervisando vídeo|AUTO : surveillance vidéo
AUTO: gorący telefon, bez restartu|AUTO: hot phone, no restart|AUTO: Handy heiß, kein Neustart|AUTO: móvil caliente, sin reinicio|AUTO : téléphone chaud, sans relance
AUTO: potwierdzam problem|AUTO: confirming issue|AUTO: Problem prüfen|AUTO: confirmando problema|AUTO : confirmation du problème
AUTO: bitrate bez restartu|AUTO: bitrate without restart|AUTO: Bitrate ohne Neustart|AUTO: bitrate sin reinicio|AUTO : débit sans relance
AUTO: zapis i restart kamery|AUTO: save and restart camera|AUTO: speichern und neu starten|AUTO: guardar y reiniciar|AUTO : enregistrer et relancer
AUTO: odświeżam odbiornik|AUTO: refreshing receiver|AUTO: Empfänger neu laden|AUTO: actualizando receptor|AUTO : relance du récepteur
AUTO: zaktualizuj APK|AUTO: update APK|AUTO: APK aktualisieren|AUTO: actualiza APK|AUTO : mettre à jour APK
AUTO: kamera zatrzymana|AUTO: camera stopped|AUTO: Kamera gestoppt|AUTO: cámara detenida|AUTO : caméra arrêtée
AUTO: oczekuję na zapis zmian|AUTO: waiting for save|AUTO: wartet auf Speichern|AUTO: esperando guardado|AUTO : attente d'enregistrement
AUTO: ochrona termiczna / brak danych|AUTO: thermal protection / no data|AUTO: Temperaturschutz / keine Daten|AUTO: protección térmica / sin datos|AUTO : protection thermique / pas de données
AUTO: zapis niepotwierdzony|AUTO: save not confirmed|AUTO: Speichern unbestätigt|AUTO: guardado sin confirmar|AUTO : enregistrement non confirmé
AUTO: przejęto sterowanie ręczne|AUTO: manual control|AUTO: manuelle Steuerung|AUTO: control manual|AUTO : contrôle manuel
AUTO: ręczny STOP|AUTO: manual STOP|AUTO: manueller STOP|AUTO: STOP manual|AUTO : STOP manuel
AUTO: rozłączono|AUTO: disconnected|AUTO: getrennt|AUTO: desconectado|AUTO : déconnecté
Zezwól na debugowanie USB na ekranie telefonu.|Allow USB debugging on the phone.|USB-Debugging am Handy erlauben.|Permite la depuración USB en el móvil.|Autoriser le débogage USB sur le téléphone.
Telefon jest offline. Odłącz i podłącz kabel USB.|Phone offline. Reconnect USB.|Handy offline. USB neu verbinden.|Móvil sin conexión. Reconecta USB.|Téléphone hors ligne. Reconnecter USB.
Podłącz tylko jeden telefon USB.|Connect only one USB phone.|Nur ein USB-Handy anschließen.|Conecta solo un móvil USB.|Connecter un seul téléphone USB.
Nie znaleziono telefonu. Sprawdź kabel i debugowanie USB.|Phone not found. Check cable and USB debugging.|Handy nicht gefunden. Kabel und USB-Debugging prüfen.|Móvil no encontrado. Revisa cable y depuración USB.|Téléphone introuvable. Vérifier câble et débogage USB.
Port 18554 jest zajęty.|Port 18554 is in use.|Port 18554 ist belegt.|Puerto 18554 ocupado.|Port 18554 occupé.
Błąd ADB. Sprawdź kabel i debugowanie USB.|ADB error. Check cable and USB debugging.|ADB-Fehler. Kabel und USB-Debugging prüfen.|Error ADB. Revisa cable y depuración USB.|Erreur ADB. Vérifier câble et débogage USB.
Nie znaleziono sterownika kamery. Zobacz pomoc F9.|Camera driver not found. See F9 help.|Kameratreiber fehlt. Hilfe F9.|Controlador de cámara no encontrado. Ayuda F9.|Pilote caméra introuvable. Aide F9.
Kamera zajęta. Wyłącz inny nadajnik kamery.|Camera busy. Stop the other camera output.|Kamera belegt. Andere Ausgabe stoppen.|Cámara ocupada. Detén la otra salida.|Caméra occupée. Arrêter l'autre sortie.
Sterownik odrzucił rozdzielczość. Zmień profil.|Driver rejected resolution. Change profile.|Treiber lehnt Auflösung ab. Profil ändern.|Resolución rechazada. Cambia perfil.|Résolution refusée. Changer de profil.
Brak składnika kamery. Zbuduj ponownie odbiornik.|Camera component missing. Rebuild receiver.|Kamerakomponente fehlt. Empfänger neu bauen.|Falta componente. Recompila receptor.|Composant caméra manquant. Reconstruire le récepteur.
Błąd kamery wirtualnej. Ponawiam próbę.|Virtual camera error. Retrying.|Virtuelle Kamera: Fehler. Neuer Versuch.|Error cámara virtual. Reintentando.|Erreur caméra virtuelle. Nouvel essai.
Dekoder GPU niedostępny. Próba przez CPU.|GPU decoder unavailable. Trying CPU.|GPU-Decoder fehlt. CPU-Versuch.|Decodificador GPU no disponible. Probando CPU.|Décodeur GPU indisponible. Essai CPU.
Błąd dekodowania obrazu.|Video decoding error.|Videodekodierungsfehler.|Error de decodificación.|Erreur de décodage vidéo.
Brak odpowiedzi telefonu. Ponawiam połączenie.|Phone not responding. Reconnecting.|Handy antwortet nicht. Neu verbinden.|Móvil no responde. Reconectando.|Téléphone sans réponse. Reconnexion.
Telefon nie nadaje lub port jest zamknięty.|Phone not streaming or port closed.|Handy sendet nicht oder Port geschlossen.|Móvil no emite o puerto cerrado.|Téléphone inactif ou port fermé.
Nieprawidłowe dane logowania RTSP.|Invalid RTSP credentials.|Ungültige RTSP-Zugangsdaten.|Credenciales RTSP incorrectas.|Identifiants RTSP invalides.
Telefon niedostępny w sieci.|Phone unreachable on network.|Handy im Netz nicht erreichbar.|Móvil inaccesible en red.|Téléphone inaccessible sur le réseau.
Przerwano połączenie RTSP. Ponawiam.|RTSP disconnected. Retrying.|RTSP getrennt. Neuer Versuch.|RTSP desconectado. Reintentando.|RTSP déconnecté. Nouvel essai.
"""
# Less common runtime messages use English fallback until localized.
_EN = """
Nie udało się zapisać ustawień na dysku.|Could not save settings to disk.
Rozłącz odbiornik przed zmianą wyjścia obrazu.|Disconnect before changing video output.
Najpierw wybierz kamerę Windows jako wyjście.|Select Windows camera output first.
Poprzednie wyjście jeszcze się zamyka. Ponów.|Previous output is still closing. Retry.
Wyjście obrazu zmienione. Połącz telefon.|Video output changed. Connect phone.
Odpowiedź innego telefonu odrzucona. Odczytaj ponownie.|Other phone response rejected. Read again.
Zmieniono pole. Kliknij Zapisz + restart.|Field changed. Click Save + restart.
Pole niedostępne w konfiguracji telefonu.|Field unavailable on phone.
STOP: telefon nierozpoznany. Ponów polecenie.|STOP: phone unidentified. Retry.
Rozłączono|Disconnected
Błąd dźwięku. Sprawdź urządzenie odtwarzania.|Audio error. Check playback device.
Najpierw uruchom kamerę i połącz USB.|Start camera and connect USB first.
Przygotowano cofnięcie. Zapisz + restart.|Undo staged. Save + restart.
Brak poprzedniej konfiguracji do cofnięcia.|No previous configuration to undo.
Profil przygotowany. Kliknij Zapisz + restart.|Profile staged. Click Save + restart.
Brak innych dostępnych wartości.|No other available values.
Trwa zapis lub polecenie USB. Spróbuj ponownie.|USB write or command busy. Retry.
Odświeżanie połączenia bez restartu telefonu…|Refreshing connection without restarting phone…
Najpierw połącz odbiornik.|Connect receiver first.
Nie można otworzyć przeglądarki.|Cannot open browser.
Zmieniono liczbę wątków. Rozłącz i połącz ponownie.|Thread count changed. Reconnect.
Zmieniono GPU. Rozłącz i połącz ponownie.|GPU changed. Reconnect.
Zmieniono antylag. Rozłącz i połącz ponownie.|Anti-lag changed. Reconnect.
Autostart dostępny w zbudowanym EXE.|Startup available in packaged EXE.
Zmieniono autostart bieżącego użytkownika Windows.|Windows startup updated.
Nie udało się zmienić autostartu Windows.|Could not update Windows startup.
Polecenie oczekuje na zakończenie odczytu…|Command waiting for read…
Trwa polecenie USB. Spróbuj ponownie.|USB command busy. Retry.
Najpierw rozłącz sieć. Sterowanie przez USB.|Disconnect network first. Control uses USB.
Poczekaj na identyfikację telefonu USB.|Waiting for USB phone identity.
Brak zmian. Najpierw odczytaj telefon.|No changes. Read phone first.
Komunikacja z telefonem…|Communicating with phone…
STOP oczekuje na zakończenie polecenia…|STOP waiting for current command…
Rozłącz sieć przed uruchomieniem przez USB.|Disconnect network before USB start.
Wysyłanie polecenia do telefonu…|Sending command to phone…
Najpierw rozłącz bieżące połączenie.|Disconnect current connection first.
Rozłącz odbiornik przed zmianą adresu.|Disconnect before changing address.
Adres wklejony. Naciśnij Połącz.|Address pasted. Click Connect.
Schowek nie zawiera poprawnego adresu RTSP.|Clipboard has no valid RTSP address.
Oszczędny podgląd: 960 px / 30 FPS.|Eco preview: 960 px / 30 FPS.
Nie można otworzyć folderu diagnostyki.|Cannot open diagnostics folder.
Zapisano:|Saved:
Nie zapisano diagnostyki:|Diagnostics not saved:
Audio OBS włączone; oczekiwanie na AAC z telefonu.|OBS audio on; waiting for phone AAC.
Audio OBS wyłączone.|OBS audio off.
Odsłuch niedostępny: brak sounddevice/PortAudio.|Monitoring unavailable: missing sounddevice/PortAudio.
Odsłuch włączony; oczekiwanie na AAC z telefonu.|Monitoring on; waiting for phone AAC.
Odsłuch włączony. Użyj słuchawek, aby uniknąć sprzężenia.|Monitoring on. Use headphones to avoid feedback.
Odsłuch wyłączony.|Monitoring off.
Poprzednie wyjście jeszcze się zamyka. Spróbuj ponownie.|Previous output still closing. Retry.
Łączenie RTSP/TCP…|Connecting RTSP/TCP…
Zatrzymywanie odbiornika…|Stopping receiver…
Zamykanie odbiornika…|Closing receiver…
Odczytano ustawienia i diagnostykę.|Settings and diagnostics received.
Telefon przyjął START. Oczekuj na obraz.|Phone accepted START. Waiting for video.
Telefon przyjął STOP.|Phone accepted STOP.
Włącz sterowanie ADB w aplikacji telefonu.|Enable ADB control in phone app.
Odblokuj telefon i pozostaw NikioCam na ekranie.|Unlock phone and keep NikioCam visible.
Aparat niegotowy lub zbyt gorący. Sprawdź telefon.|Camera not ready or too hot. Check phone.
Włącz powiadomienia NikioCam na telefonie.|Enable NikioCam notifications on phone.
Telefon koduje obraz (świeży pomiar FPS).|Phone encoding video (fresh FPS).
Telefon uruchamia kamerę lub brak aktualnego FPS.|Camera starting or no fresh FPS.
Kamera telefonu zatrzymana.|Phone camera stopped.
Czarny ekran AMOLED włączony.|Black AMOLED screen on.
Ekran telefonu przywrócony.|Phone screen restored.
Brak zgody mikrofonu lub wybrane wejście niedostępne.|Microphone permission missing or input unavailable.
Zapisano ustawienia telefonu.|Phone settings saved.
Zapisano ustawienia; kamera uruchamia się ponownie.|Settings saved; camera restarting.
Kamera pracuje. Wybierz Zapisz + restart.|Camera running. Choose Save + restart.
Nieprawidłowe ustawienia lub błąd telefonu.|Invalid settings or phone error.
Ustawienia zmieniły się na telefonie. Odczytaj ponownie.|Phone settings changed. Read again.
Aparat nie obsługuje wybranej rozdzielczości lub FPS.|Camera does not support selected resolution or FPS.
Zapisano ustawienia, ale kamera nie wystartowała.|Settings saved but camera did not start.
Bitrate zapisany; enkoder odrzucił zmianę na żywo.|Bitrate saved; encoder rejected live change.
Bitrate zapisany bez restartu; obowiązują limity ochronne.|Bitrate saved without restart; safety caps apply.
Brak odpowiedzi NikioCam. Otwórz aplikację i sprawdź zgodę.|No NikioCam reply. Open app and check consent.
Brak odpowiedzi. Zaktualizuj APK i sprawdź zgodę ADB.|No reply. Update APK and check ADB consent.
"""
_TABLE = {lang: {} for lang in LANGUAGES if lang != "pl"}
for row in _ROWS.strip().splitlines():
    source, *values = row.split("|")
    for lang, value in zip(("en", "de", "es", "fr"), values):
        _TABLE[lang][source] = value
for row in _EN.strip().splitlines():
    source, value = row.split("|")
    _TABLE["en"][source] = value
for lang in ("de", "es", "fr"):
    if set(LEGACY_RUNTIME[lang]) != {row.split("|")[0] for row in _EN.strip().splitlines()}:
        raise ValueError("Incomplete runtime localization: " + lang)
    _TABLE[lang] = {**_TABLE["en"], **_TABLE[lang], **LEGACY_RUNTIME[lang]}
for lang, core in {**EUROPE, **WORLD}.items():
    runtime = {**EUROPE_RUNTIME, **WORLD_RUNTIME}[lang]
    if set(core) != {row.split("|")[0] for row in _ROWS.strip().splitlines()}:
        raise ValueError("Incomplete core localization: " + lang)
    if set(runtime) != {row.split("|")[0] for row in _EN.strip().splitlines()}:
        raise ValueError("Incomplete runtime localization: " + lang)
    _TABLE[lang] = {**_TABLE["en"], **core, **runtime}
_CONTROL_STRINGS = {
  "en": {
    "Cofnij AUTO": "Undo AUTO",
    "Odrzuć zmiany": "Discard edits",
    "Najpierw zapisz lub odrzuć zmiany.": "Save or discard edits first.",
    "Brak zmian AUTO do cofnięcia.": "No AUTO changes to undo.",
    "Odrzucono niezapisane zmiany.": "Unsaved edits discarded."
  },
  "de": {
    "Cofnij AUTO": "AUTO rückgängig",
    "Odrzuć zmiany": "Änderungen verwerfen",
    "Najpierw zapisz lub odrzuć zmiany.": "Zuerst Änderungen speichern oder verwerfen.",
    "Brak zmian AUTO do cofnięcia.": "Keine AUTO-Änderungen zum Rückgängigmachen.",
    "Odrzucono niezapisane zmiany.": "Ungespeicherte Änderungen verworfen."
  },
  "es": {
    "Cofnij AUTO": "Deshacer AUTO",
    "Odrzuć zmiany": "Descartar cambios",
    "Najpierw zapisz lub odrzuć zmiany.": "Guarda o descarta los cambios primero.",
    "Brak zmian AUTO do cofnięcia.": "No hay cambios AUTO que deshacer.",
    "Odrzucono niezapisane zmiany.": "Cambios sin guardar descartados."
  },
  "fr": {
    "Cofnij AUTO": "Annuler AUTO",
    "Odrzuć zmiany": "Abandonner les modifications",
    "Najpierw zapisz lub odrzuć zmiany.": "Enregistrer ou abandonner les modifications d'abord.",
    "Brak zmian AUTO do cofnięcia.": "Aucune modification AUTO à annuler.",
    "Odrzucono niezapisane zmiany.": "Modifications non enregistrées abandonnées."
  },
  "pt": {
    "Cofnij AUTO": "Anular AUTO",
    "Odrzuć zmiany": "Descartar alterações",
    "Najpierw zapisz lub odrzuć zmiany.": "Guarda ou descarta as alterações primeiro.",
    "Brak zmian AUTO do cofnięcia.": "Sem alterações AUTO para anular.",
    "Odrzucono niezapisane zmiany.": "Alterações não guardadas descartadas."
  },
  "it": {
    "Cofnij AUTO": "Annulla AUTO",
    "Odrzuć zmiany": "Scarta modifiche",
    "Najpierw zapisz lub odrzuć zmiany.": "Prima salva o scarta le modifiche.",
    "Brak zmian AUTO do cofnięcia.": "Nessuna modifica AUTO da annullare.",
    "Odrzucono niezapisane zmiany.": "Modifiche non salvate scartate."
  },
  "nl": {
    "Cofnij AUTO": "AUTO ongedaan",
    "Odrzuć zmiany": "Wijzigingen verwerpen",
    "Najpierw zapisz lub odrzuć zmiany.": "Sla wijzigingen eerst op of verwerp ze.",
    "Brak zmian AUTO do cofnięcia.": "Geen AUTO-wijzigingen om ongedaan te maken.",
    "Odrzucono niezapisane zmiany.": "Niet-opgeslagen wijzigingen verworpen."
  },
  "uk": {
    "Cofnij AUTO": "Скасувати AUTO",
    "Odrzuć zmiany": "Відкинути зміни",
    "Najpierw zapisz lub odrzuć zmiany.": "Спочатку збережіть або відкиньте зміни.",
    "Brak zmian AUTO do cofnięcia.": "Немає змін AUTO для скасування.",
    "Odrzucono niezapisane zmiany.": "Незбережені зміни відкинуто."
  },
  "ru": {
    "Cofnij AUTO": "Отменить AUTO",
    "Odrzuć zmiany": "Отбросить изменения",
    "Najpierw zapisz lub odrzuć zmiany.": "Сначала сохраните или отбросьте изменения.",
    "Brak zmian AUTO do cofnięcia.": "Нет изменений AUTO для отмены.",
    "Odrzucono niezapisane zmiany.": "Несохранённые изменения отброшены."
  },
  "tr": {
    "Cofnij AUTO": "AUTO geri al",
    "Odrzuć zmiany": "Değişiklikleri at",
    "Najpierw zapisz lub odrzuć zmiany.": "Önce değişiklikleri kaydet veya at.",
    "Brak zmian AUTO do cofnięcia.": "Geri alınacak AUTO değişikliği yok.",
    "Odrzucono niezapisane zmiany.": "Kaydedilmemiş değişiklikler atıldı."
  },
  "zh-CN": {
    "Cofnij AUTO": "撤销AUTO",
    "Odrzuć zmiany": "放弃更改",
    "Najpierw zapisz lub odrzuć zmiany.": "请先保存或放弃更改。",
    "Brak zmian AUTO do cofnięcia.": "没有可撤销的AUTO更改。",
    "Odrzucono niezapisane zmiany.": "已放弃未保存的更改。"
  },
  "ja": {
    "Cofnij AUTO": "AUTOを取り消す",
    "Odrzuć zmiany": "変更を破棄",
    "Najpierw zapisz lub odrzuć zmiany.": "先に変更を保存または破棄してください。",
    "Brak zmian AUTO do cofnięcia.": "取り消せるAUTO変更がありません。",
    "Odrzucono niezapisane zmiany.": "未保存の変更を破棄しました。"
  }
}
for lang, values in _CONTROL_STRINGS.items():
    _TABLE[lang].update(values)
_RELEASE_STRINGS = {
  "en": {
    "Aktualizuj APK przez USB": "Update APK via USB",
    "Najpierw rozłącz odbiornik i zatrzymaj kamerę.": "Disconnect receiver and stop camera first.",
    "Aktualizowanie APK…": "Updating APK…",
    "APK zaktualizowany. Otwórz NikioCam na telefonie.": "APK updated. Open NikioCam on phone.",
    "Aktualizacja APK niepotwierdzona. Sprawdź builder, USB i stan kamery.": "APK update unconfirmed. Check build, USB and camera.",
    "PROFILE KAMERY": "CAMERA PROFILES",
    "Możliwe przyczyny spadku FPS": "Possible FPS bottlenecks"
  },
  "de": {
    "Aktualizuj APK przez USB": "APK per USB aktualisieren",
    "Najpierw rozłącz odbiornik i zatrzymaj kamerę.": "Zuerst Empfänger trennen und Kamera stoppen.",
    "Aktualizowanie APK…": "APK wird aktualisiert…",
    "APK zaktualizowany. Otwórz NikioCam na telefonie.": "APK aktualisiert. NikioCam am Handy öffnen.",
    "Aktualizacja APK niepotwierdzona. Sprawdź builder, USB i stan kamery.": "APK-Update unbestätigt. Build, USB und Kamera prüfen.",
    "PROFILE KAMERY": "KAMERAPROFILE",
    "Możliwe przyczyny spadku FPS": "Mögliche FPS-Engpässe"
  },
  "es": {
    "Aktualizuj APK przez USB": "Actualizar APK por USB",
    "Najpierw rozłącz odbiornik i zatrzymaj kamerę.": "Desconecta el receptor y detén la cámara.",
    "Aktualizowanie APK…": "Actualizando APK…",
    "APK zaktualizowany. Otwórz NikioCam na telefonie.": "APK actualizado. Abre NikioCam en el móvil.",
    "Aktualizacja APK niepotwierdzona. Sprawdź builder, USB i stan kamery.": "Actualización sin confirmar. Revisa build, USB y cámara.",
    "PROFILE KAMERY": "PERFILES DE CÁMARA",
    "Możliwe przyczyny spadku FPS": "Posibles causas de caída de FPS"
  },
  "fr": {
    "Aktualizuj APK przez USB": "Mettre à jour APK par USB",
    "Najpierw rozłącz odbiornik i zatrzymaj kamerę.": "Déconnecter le récepteur et arrêter la caméra.",
    "Aktualizowanie APK…": "Mise à jour APK…",
    "APK zaktualizowany. Otwórz NikioCam na telefonie.": "APK mis à jour. Ouvrir NikioCam sur le téléphone.",
    "Aktualizacja APK niepotwierdzona. Sprawdź builder, USB i stan kamery.": "Mise à jour non confirmée. Vérifier build, USB et caméra.",
    "PROFILE KAMERY": "PROFILS CAMÉRA",
    "Możliwe przyczyny spadku FPS": "Causes possibles de baisse FPS"
  },
  "pt": {
    "Aktualizuj APK przez USB": "Atualizar APK por USB",
    "Najpierw rozłącz odbiornik i zatrzymaj kamerę.": "Desliga o recetor e para a câmara.",
    "Aktualizowanie APK…": "A atualizar APK…",
    "APK zaktualizowany. Otwórz NikioCam na telefonie.": "APK atualizado. Abre NikioCam no telemóvel.",
    "Aktualizacja APK niepotwierdzona. Sprawdź builder, USB i stan kamery.": "Atualização não confirmada. Verifica build, USB e câmara.",
    "PROFILE KAMERY": "PERFIS DE CÂMARA",
    "Możliwe przyczyny spadku FPS": "Possíveis causas de queda de FPS"
  },
  "it": {
    "Aktualizuj APK przez USB": "Aggiorna APK via USB",
    "Najpierw rozłącz odbiornik i zatrzymaj kamerę.": "Disconnetti il ricevitore e ferma la camera.",
    "Aktualizowanie APK…": "Aggiornamento APK…",
    "APK zaktualizowany. Otwórz NikioCam na telefonie.": "APK aggiornato. Apri NikioCam sul telefono.",
    "Aktualizacja APK niepotwierdzona. Sprawdź builder, USB i stan kamery.": "Aggiornamento non confermato. Controlla build, USB e camera.",
    "PROFILE KAMERY": "PROFILI CAMERA",
    "Możliwe przyczyny spadku FPS": "Possibili cause calo FPS"
  },
  "nl": {
    "Aktualizuj APK przez USB": "APK bijwerken via USB",
    "Najpierw rozłącz odbiornik i zatrzymaj kamerę.": "Verbreek ontvanger en stop camera eerst.",
    "Aktualizowanie APK…": "APK bijwerken…",
    "APK zaktualizowany. Otwórz NikioCam na telefonie.": "APK bijgewerkt. Open NikioCam op telefoon.",
    "Aktualizacja APK niepotwierdzona. Sprawdź builder, USB i stan kamery.": "Update onbevestigd. Controleer build, USB en camera.",
    "PROFILE KAMERY": "CAMERAPROFIELEN",
    "Możliwe przyczyny spadku FPS": "Mogelijke FPS-knelpunten"
  },
  "uk": {
    "Aktualizuj APK przez USB": "Оновити APK через USB",
    "Najpierw rozłącz odbiornik i zatrzymaj kamerę.": "Спочатку від'єднайте приймач і зупиніть камеру.",
    "Aktualizowanie APK…": "Оновлення APK…",
    "APK zaktualizowany. Otwórz NikioCam na telefonie.": "APK оновлено. Відкрийте NikioCam на телефоні.",
    "Aktualizacja APK niepotwierdzona. Sprawdź builder, USB i stan kamery.": "Оновлення не підтверджено. Перевірте збірку, USB і камеру.",
    "PROFILE KAMERY": "ПРОФІЛІ КАМЕРИ",
    "Możliwe przyczyny spadku FPS": "Можливі причини падіння FPS"
  },
  "ru": {
    "Aktualizuj APK przez USB": "Обновить APK по USB",
    "Najpierw rozłącz odbiornik i zatrzymaj kamerę.": "Сначала отключите приёмник и остановите камеру.",
    "Aktualizowanie APK…": "Обновление APK…",
    "APK zaktualizowany. Otwórz NikioCam na telefonie.": "APK обновлён. Откройте NikioCam на телефоне.",
    "Aktualizacja APK niepotwierdzona. Sprawdź builder, USB i stan kamery.": "Обновление не подтверждено. Проверьте сборку, USB и камеру.",
    "PROFILE KAMERY": "ПРОФИЛИ КАМЕРЫ",
    "Możliwe przyczyny spadku FPS": "Возможные причины падения FPS"
  },
  "tr": {
    "Aktualizuj APK przez USB": "APK'yi USB ile güncelle",
    "Najpierw rozłącz odbiornik i zatrzymaj kamerę.": "Önce alıcıyı ayır ve kamerayı durdur.",
    "Aktualizowanie APK…": "APK güncelleniyor…",
    "APK zaktualizowany. Otwórz NikioCam na telefonie.": "APK güncellendi. Telefonda NikioCam'i aç.",
    "Aktualizacja APK niepotwierdzona. Sprawdź builder, USB i stan kamery.": "Güncelleme doğrulanmadı. Derleme, USB ve kamerayı kontrol et.",
    "PROFILE KAMERY": "KAMERA PROFİLLERİ",
    "Możliwe przyczyny spadku FPS": "Olası FPS düşüş nedenleri"
  },
  "zh-CN": {
    "Aktualizuj APK przez USB": "通过USB更新APK",
    "Najpierw rozłącz odbiornik i zatrzymaj kamerę.": "请先断开接收端并停止摄像头。",
    "Aktualizowanie APK…": "正在更新APK…",
    "APK zaktualizowany. Otwórz NikioCam na telefonie.": "APK已更新，请在手机上打开NikioCam。",
    "Aktualizacja APK niepotwierdzona. Sprawdź builder, USB i stan kamery.": "更新未确认，请检查构建、USB和摄像头状态。",
    "PROFILE KAMERY": "摄像头配置",
    "Możliwe przyczyny spadku FPS": "可能的帧率瓶颈"
  },
  "ja": {
    "Aktualizuj APK przez USB": "USBでAPK更新",
    "Najpierw rozłącz odbiornik i zatrzymaj kamerę.": "先に受信側を切断しカメラを停止してください。",
    "Aktualizowanie APK…": "APK更新中…",
    "APK zaktualizowany. Otwórz NikioCam na telefonie.": "APK更新完了。スマホでNikioCamを開いてください。",
    "Aktualizacja APK niepotwierdzona. Sprawdź builder, USB i stan kamery.": "更新未確認。ビルド、USB、カメラを確認してください。",
    "PROFILE KAMERY": "カメラプロファイル",
    "Możliwe przyczyny spadku FPS": "FPS低下の可能性"
  }
}
for lang, values in _RELEASE_STRINGS.items():
    _TABLE[lang].update(values)
for lang, values in {"en":{"AUTO przy sesji USB":"AUTO on USB session"},"de":{"AUTO przy sesji USB":"AUTO bei USB-Sitzung"},"es":{"AUTO przy sesji USB":"AUTO en sesión USB"},"fr":{"AUTO przy sesji USB":"AUTO en session USB"},"pt":{"AUTO przy sesji USB":"AUTO na sessão USB"},"it":{"AUTO przy sesji USB":"AUTO nella sessione USB"},"nl":{"AUTO przy sesji USB":"AUTO bij USB-sessie"},"uk":{"AUTO przy sesji USB":"AUTO у сеансі USB"},"ru":{"AUTO przy sesji USB":"AUTO в сеансе USB"},"tr":{"AUTO przy sesji USB":"USB oturumunda AUTO"},"zh-CN":{"AUTO przy sesji USB":"USB会话自动优化"},"ja":{"AUTO przy sesji USB":"USBセッションでAUTO"}}.items():
    _TABLE[lang].update(values)
for lang, values in {"en":{"Ostatni sprawdzony profil":"Last verified profile","Brak sprawdzonego profilu.":"No verified profile."},"de":{"Ostatni sprawdzony profil":"Letztes geprüftes Profil","Brak sprawdzonego profilu.":"Kein geprüftes Profil."},"es":{"Ostatni sprawdzony profil":"Último perfil verificado","Brak sprawdzonego profilu.":"Sin perfil verificado."},"fr":{"Ostatni sprawdzony profil":"Dernier profil vérifié","Brak sprawdzonego profilu.":"Aucun profil vérifié."},"pt":{"Ostatni sprawdzony profil":"Último perfil verificado","Brak sprawdzonego profilu.":"Sem perfil verificado."},"it":{"Ostatni sprawdzony profil":"Ultimo profilo verificato","Brak sprawdzonego profilu.":"Nessun profilo verificato."},"nl":{"Ostatni sprawdzony profil":"Laatst geverifieerd profiel","Brak sprawdzonego profilu.":"Geen geverifieerd profiel."},"uk":{"Ostatni sprawdzony profil":"Останній перевірений профіль","Brak sprawdzonego profilu.":"Немає перевіреного профілю."},"ru":{"Ostatni sprawdzony profil":"Последний проверенный профиль","Brak sprawdzonego profilu.":"Нет проверенного профиля."},"tr":{"Ostatni sprawdzony profil":"Son doğrulanan profil","Brak sprawdzonego profilu.":"Doğrulanmış profil yok."},"zh-CN":{"Ostatni sprawdzony profil":"上次验证的配置","Brak sprawdzonego profilu.":"没有已验证的配置。"},"ja":{"Ostatni sprawdzony profil":"最後に確認したプロファイル","Brak sprawdzonego profilu.":"確認済みプロファイルなし。"}}.items():
    _TABLE[lang].update(values)
_PATTERNS = {
    lang: re.compile(r"(?<!\w)(?:" + "|".join(re.escape(k) for k in sorted(table, key=len, reverse=True)) + r")(?!\w)")
    for lang, table in _TABLE.items()
}

def saved_language(settings):
    value = settings.get("language")
    return value if isinstance(value, str) and value in LANGUAGES else None

@lru_cache(maxsize=512)
def translate(language, message):
    if language == "pl" or not message:
        return message
    language = language if language in _TABLE else DEFAULT
    table = _TABLE[language]
    if message in table:
        return table[message]
    return _PATTERNS[language].sub(lambda m: table[m.group(0)], message)


AUTO_CONSENT = {
    "en": "AUTO may save phone settings and restart the active stream up to twice. It never starts a stopped camera. Changes remain saved and can be edited manually. AUTO turns off after disconnect or manual control. Enable?",
    "pl": "AUTO może zapisać ustawienia telefonu i do dwóch razy zrestartować aktywną transmisję. Nie uruchamia zatrzymanej kamery. Zmiany pozostają zapisane; można je zmienić ręcznie. AUTO wyłącza się po rozłączeniu lub przejęciu sterowania. Włączyć?",
    "de": "AUTO kann Handy-Einstellungen speichern und den aktiven Stream bis zu zweimal neu starten. Eine gestoppte Kamera wird nie gestartet. Änderungen bleiben gespeichert und sind manuell änderbar. AUTO endet bei Trennung oder manueller Steuerung. Aktivieren?",
    "es": "AUTO puede guardar ajustes del móvil y reiniciar la emisión activa hasta dos veces. Nunca inicia una cámara detenida. Los cambios se guardan y pueden editarse manualmente. AUTO se desactiva al desconectar o tomar el control manual. ¿Activar?",
    "fr": "AUTO peut enregistrer les réglages du téléphone et relancer le flux actif deux fois au maximum. Il ne démarre jamais une caméra arrêtée. Les modifications restent enregistrées et modifiables manuellement. AUTO s’arrête à la déconnexion ou au contrôle manuel. Activer ?",
}

HELP = {
    "en": "1. Start streaming on the phone.\n2. Select video output before connecting.\n3. Connect via USB or network.\n\nOBS camera requires OBS Virtual Camera. Do not run the OBS virtual camera output at the same time. Unity Capture requires its own driver. Native OBS bridge uses the NikioCam plugin.\nVirtual camera sends video only. F8 saves diagnostics without the RTSP address.",
    "pl": "1. Uruchom transmisję w telefonie.\n2. Wybierz wyjście obrazu przed połączeniem.\n3. Połącz przez USB lub sieć.\n\nKamera OBS wymaga sterownika OBS Virtual Camera. Nie włączaj równocześnie kamery wirtualnej w OBS. Unity Capture wymaga osobnego sterownika. Mostek OBS korzysta z wtyczki NikioCam.\nKamera wirtualna przekazuje tylko obraz. F8 zapisuje raport bez adresu RTSP.",
    "de": "1. Stream am Handy starten.\n2. Videoausgabe vor dem Verbinden wählen.\n3. Über USB oder Netzwerk verbinden.\n\nOBS-Kamera benötigt OBS Virtual Camera. OBS-Virtual-Camera-Ausgabe nicht gleichzeitig starten. Unity Capture benötigt einen eigenen Treiber. Die OBS-Brücke nutzt das NikioCam-Plugin.\nVirtuelle Kamera sendet nur Video. F8 speichert Diagnose ohne RTSP-Adresse.",
    "es": "1. Inicia la emisión en el móvil.\n2. Elige la salida de vídeo antes de conectar.\n3. Conecta por USB o red.\n\nLa cámara OBS requiere OBS Virtual Camera. No actives a la vez la salida de cámara virtual de OBS. Unity Capture requiere su propio controlador. El puente OBS usa el plugin NikioCam.\nLa cámara virtual solo envía vídeo. F8 guarda el diagnóstico sin dirección RTSP.",
    "fr": "1. Démarrer le flux sur le téléphone.\n2. Choisir la sortie vidéo avant la connexion.\n3. Connecter par USB ou réseau.\n\nLa caméra OBS nécessite OBS Virtual Camera. Ne pas activer simultanément la sortie caméra virtuelle OBS. Unity Capture nécessite son pilote. Le pont OBS utilise le plugin NikioCam.\nLa caméra virtuelle transmet seulement la vidéo. F8 enregistre le diagnostic sans adresse RTSP.",
}

AUTO_CONSENT.update({
    "pt": "O AUTO pode guardar definições no telemóvel e reiniciar a transmissão ativa até duas vezes. Nunca inicia uma câmara parada. As alterações ficam guardadas e podem ser editadas manualmente. O AUTO desliga-se ao perder a ligação ou ao assumir o controlo manual. Ativar?",
    "it": "AUTO può salvare le impostazioni del telefono e riavviare lo streaming attivo fino a due volte. Non avvia mai una camera ferma. Le modifiche rimangono salvate e possono essere cambiate manualmente. AUTO si disattiva alla disconnessione o al controllo manuale. Attivare?",
    "nl": "AUTO kan telefooninstellingen opslaan en de actieve stream maximaal twee keer herstarten. Het start nooit een gestopte camera. Wijzigingen blijven opgeslagen en kunnen handmatig worden aangepast. AUTO schakelt uit bij verbreken of handmatige bediening. Inschakelen?",
    "uk": "AUTO може зберігати налаштування телефона й до двох разів перезапускати активну трансляцію. Зупинену камеру він не запускає. Зміни зберігаються та доступні для ручного редагування. AUTO вимикається після від'єднання або переходу до ручного керування. Увімкнути?",
    "ru": "AUTO может сохранить настройки телефона и до двух раз перезапустить активную трансляцию. Остановленную камеру он не запускает. Изменения сохраняются и доступны для ручного редактирования. AUTO выключается при отключении или ручном управлении. Включить?",
    "tr": "AUTO telefon ayarlarını kaydedebilir ve etkin yayını en fazla iki kez yeniden başlatabilir. Durdurulmuş kamerayı asla başlatmaz. Değişiklikler kaydedilir ve elle düzenlenebilir. Bağlantı kesildiğinde veya manuel kontrole geçildiğinde AUTO kapanır. Etkinleştirilsin mi?",
    "zh-CN": "AUTO可以保存手机设置，并最多两次重启正在进行的推流。不会启动已停止的摄像头。更改会被保存，也可以手动修改。断开连接或切换到手动控制时，AUTO将关闭。是否启用？",
    "ja": "AUTOはスマホの設定を保存し、配信中のカメラを最大2回再起動することがあります。停止中のカメラは起動しません。変更は保存され、手動で編集できます。切断または手動操作でAUTOはオフになります。有効にしますか？",
})
HELP.update({
    "pt": "1. Inicia a transmissão no telemóvel.\n2. Escolhe a saída de vídeo antes de ligar.\n3. Liga por USB ou rede.\n\nA câmara OBS requer OBS Virtual Camera. Não atives em simultâneo a saída de câmara virtual do OBS. Unity Capture requer controlador próprio. A ponte OBS usa o plugin NikioCam.\nA câmara virtual só envia vídeo. F8 guarda diagnóstico sem endereço RTSP.",
    "it": "1. Avvia lo streaming sul telefono.\n2. Scegli l'uscita video prima di connetterti.\n3. Connetti via USB o rete.\n\nLa camera OBS richiede OBS Virtual Camera. Non attivare contemporaneamente l'uscita camera virtuale di OBS. Unity Capture richiede un driver proprio. Il bridge OBS usa il plugin NikioCam.\nLa camera virtuale invia solo video. F8 salva la diagnostica senza indirizzo RTSP.",
    "nl": "1. Start de stream op de telefoon.\n2. Kies de video-uitvoer vóór verbinding.\n3. Verbind via USB of netwerk.\n\nOBS-camera vereist OBS Virtual Camera. Activeer de virtuele camera-uitvoer van OBS niet tegelijk. Unity Capture vereist een eigen stuurprogramma. De OBS-brug gebruikt de NikioCam-plugin.\nVirtuele camera stuurt alleen video. F8 bewaart diagnose zonder RTSP-adres.",
    "uk": "1. Запустіть трансляцію на телефоні.\n2. Виберіть відеовихід перед підключенням.\n3. Підключіться через USB або мережу.\n\nКамера OBS потребує OBS Virtual Camera. Не вмикайте одночасно вихід віртуальної камери OBS. Unity Capture потребує власного драйвера. Міст OBS використовує плагін NikioCam.\nВіртуальна камера передає лише відео. F8 зберігає діагностику без адреси RTSP.",
    "ru": "1. Запустите трансляцию на телефоне.\n2. Выберите видеовыход перед подключением.\n3. Подключитесь через USB или сеть.\n\nКамера OBS требует OBS Virtual Camera. Не включайте одновременно выход виртуальной камеры OBS. Unity Capture требует собственный драйвер. Мост OBS использует плагин NikioCam.\nВиртуальная камера передаёт только видео. F8 сохраняет диагностику без адреса RTSP.",
    "tr": "1. Telefonda yayını başlat.\n2. Bağlanmadan önce video çıkışını seç.\n3. USB veya ağ üzerinden bağlan.\n\nOBS kamerası OBS Virtual Camera gerektirir. OBS sanal kamera çıkışını aynı anda başlatma. Unity Capture kendi sürücüsünü gerektirir. OBS köprüsü NikioCam eklentisini kullanır.\nSanal kamera yalnızca video gönderir. F8 tanıyı RTSP adresi olmadan kaydeder.",
    "zh-CN": "1. 在手机上启动推流。\n2. 连接前选择视频输出。\n3. 通过USB或网络连接。\n\nOBS摄像头需要OBS Virtual Camera。请勿同时启动OBS虚拟摄像头输出。Unity Capture需要独立驱动。OBS桥接使用NikioCam插件。\n虚拟摄像头仅传输视频。F8保存不含RTSP地址的诊断报告。",
    "ja": "1. スマホで配信を開始します。\n2. 接続前に映像出力を選択します。\n3. USBまたはネットワークで接続します。\n\nOBSカメラにはOBS Virtual Cameraが必要です。OBSの仮想カメラ出力を同時に開始しないでください。Unity Captureには専用ドライバーが必要です。OBSブリッジはNikioCamプラグインを使用します。\n仮想カメラは映像のみ送信します。F8でRTSPアドレスを含まない診断を保存します。",
})

APK_CONSENT = {
    "en": "Install the matching locally built APK on the connected USB phone? Stop the camera first and keep NikioCam open with ADB control enabled. The app will not start automatically. Android checks update signatures.",
    "pl": "Zainstalować zgodny lokalny APK na telefonie USB? Najpierw zatrzymaj kamerę i pozostaw NikioCam otwarte ze zgodą ADB. Kamera nie uruchomi się automatycznie. Android sprawdza podpis aktualizacji.",
    "de": "Passende lokal erstellte APK auf dem USB-Handy installieren? Kamera zuerst stoppen, NikioCam mit ADB-Steuerung geöffnet lassen. Kein automatischer Kamerastart. Android prüft die Update-Signatur.",
    "es": "¿Instalar el APK local correspondiente en el móvil USB? Detén la cámara y deja NikioCam abierto con control ADB. No se iniciará automáticamente. Android comprueba la firma.",
    "fr": "Installer l'APK local correspondant sur le téléphone USB ? Arrêter la caméra et laisser NikioCam ouvert avec ADB activé. Pas de démarrage automatique. Android vérifie la signature.",
    "pt": "Instalar o APK local correspondente no telemóvel USB? Para a câmara e mantém NikioCam aberto com controlo ADB. Sem início automático. O Android verifica a assinatura.",
    "it": "Installare l'APK locale corrispondente sul telefono USB? Ferma la camera e lascia NikioCam aperto con controllo ADB. Nessun avvio automatico. Android verifica la firma.",
    "nl": "Overeenkomstige lokale APK op USB-telefoon installeren? Stop de camera en laat NikioCam open met ADB-bediening. Geen automatische camerastart. Android controleert de handtekening.",
    "uk": "Встановити відповідний локальний APK на телефон USB? Зупиніть камеру й залиште NikioCam відкритим із дозволом ADB. Автоматичного запуску не буде. Android перевіряє підпис.",
    "ru": "Установить соответствующий локальный APK на USB-телефон? Остановите камеру и оставьте NikioCam открытым с разрешением ADB. Автозапуска не будет. Android проверяет подпись.",
    "tr": "Eşleşen yerel APK USB telefona yüklensin mi? Kamerayı durdur ve ADB kontrolü açık NikioCam'i açık bırak. Otomatik kamera başlatılmaz. Android imzayı denetler.",
    "zh-CN": "在USB手机上安装对应的本地APK？请先停止摄像头，保持NikioCam打开并启用ADB控制。不会自动启动摄像头。Android会验证更新签名。",
    "ja": "対応するローカルAPKをUSBスマホにインストールしますか？カメラを停止し、ADB操作を有効にしたNikioCamを開いたままにしてください。カメラは自動起動しません。Androidが署名を検証します。",
}

QUALITY_LABELS = {
  "en": {
    "NO_DATA": "No fresh data",
    "THERMAL_STOP": "Thermal stop",
    "STOPPED": "Camera stopped",
    "THERMAL": "Heat",
    "POWER": "Power limit",
    "EXPOSURE": "Long exposure",
    "SENSOR": "Sensor FPS",
    "ENCODER": "Encoder",
    "DECODE": "Decoder load",
    "TRANSPORT_OR_DECODE": "Transport / decode",
    "BACKLOG": "Growing delay",
    "OUTPUT": "Video output",
    "NO_FRAME": "No fresh frame",
    "OK": "No issue detected"
  },
  "pl": {
    "NO_DATA": "Brak świeżych danych",
    "THERMAL_STOP": "STOP termiczny",
    "STOPPED": "Kamera zatrzymana",
    "THERMAL": "Temperatura",
    "POWER": "Limit energii",
    "EXPOSURE": "Długa ekspozycja",
    "SENSOR": "FPS matrycy",
    "ENCODER": "Koder",
    "DECODE": "Obciążenie dekodera",
    "TRANSPORT_OR_DECODE": "Transfer / dekoder",
    "BACKLOG": "Rosnące opóźnienie",
    "OUTPUT": "Wyjście obrazu",
    "NO_FRAME": "Brak świeżej klatki",
    "OK": "Nie wykryto problemu"
  },
  "de": {
    "NO_DATA": "Keine aktuellen Daten",
    "THERMAL_STOP": "Temperatur-STOP",
    "STOPPED": "Kamera gestoppt",
    "THERMAL": "Temperatur",
    "POWER": "Stromlimit",
    "EXPOSURE": "Lange Belichtung",
    "SENSOR": "Sensor-FPS",
    "ENCODER": "Encoder",
    "DECODE": "Decoderlast",
    "TRANSPORT_OR_DECODE": "Transport / Decoder",
    "BACKLOG": "Wachsende Latenz",
    "OUTPUT": "Videoausgabe",
    "NO_FRAME": "Kein aktuelles Bild",
    "OK": "Kein Problem erkannt"
  },
  "es": {
    "NO_DATA": "Sin datos recientes",
    "THERMAL_STOP": "STOP térmico",
    "STOPPED": "Cámara detenida",
    "THERMAL": "Temperatura",
    "POWER": "Límite energía",
    "EXPOSURE": "Exposición larga",
    "SENSOR": "FPS del sensor",
    "ENCODER": "Codificador",
    "DECODE": "Carga del decodificador",
    "TRANSPORT_OR_DECODE": "Transporte / decodificador",
    "BACKLOG": "Retardo creciente",
    "OUTPUT": "Salida de vídeo",
    "NO_FRAME": "Sin fotograma reciente",
    "OK": "Sin problema detectado"
  },
  "fr": {
    "NO_DATA": "Pas de données récentes",
    "THERMAL_STOP": "Arrêt thermique",
    "STOPPED": "Caméra arrêtée",
    "THERMAL": "Température",
    "POWER": "Limite énergie",
    "EXPOSURE": "Exposition longue",
    "SENSOR": "FPS capteur",
    "ENCODER": "Encodeur",
    "DECODE": "Charge décodeur",
    "TRANSPORT_OR_DECODE": "Transport / décodage",
    "BACKLOG": "Retard croissant",
    "OUTPUT": "Sortie vidéo",
    "NO_FRAME": "Pas d'image récente",
    "OK": "Aucun problème détecté"
  },
  "pt": {
    "NO_DATA": "Sem dados recentes",
    "THERMAL_STOP": "Paragem térmica",
    "STOPPED": "Câmara parada",
    "THERMAL": "Temperatura",
    "POWER": "Limite energia",
    "EXPOSURE": "Exposição longa",
    "SENSOR": "FPS do sensor",
    "ENCODER": "Codificador",
    "DECODE": "Carga do descodificador",
    "TRANSPORT_OR_DECODE": "Transporte / descodificação",
    "BACKLOG": "Atraso crescente",
    "OUTPUT": "Saída de vídeo",
    "NO_FRAME": "Sem fotograma recente",
    "OK": "Sem problema detetado"
  },
  "it": {
    "NO_DATA": "Dati non recenti",
    "THERMAL_STOP": "Stop termico",
    "STOPPED": "Camera ferma",
    "THERMAL": "Temperatura",
    "POWER": "Limite energia",
    "EXPOSURE": "Esposizione lunga",
    "SENSOR": "FPS sensore",
    "ENCODER": "Encoder",
    "DECODE": "Carico decoder",
    "TRANSPORT_OR_DECODE": "Trasporto / decodifica",
    "BACKLOG": "Ritardo crescente",
    "OUTPUT": "Uscita video",
    "NO_FRAME": "Nessun frame recente",
    "OK": "Nessun problema rilevato"
  },
  "nl": {
    "NO_DATA": "Geen recente gegevens",
    "THERMAL_STOP": "Thermische stop",
    "STOPPED": "Camera gestopt",
    "THERMAL": "Temperatuur",
    "POWER": "Energielimiet",
    "EXPOSURE": "Lange belichting",
    "SENSOR": "Sensor-FPS",
    "ENCODER": "Encoder",
    "DECODE": "Decoderbelasting",
    "TRANSPORT_OR_DECODE": "Transport / decoder",
    "BACKLOG": "Toenemende vertraging",
    "OUTPUT": "Video-uitvoer",
    "NO_FRAME": "Geen recent frame",
    "OK": "Geen probleem gevonden"
  },
  "uk": {
    "NO_DATA": "Немає свіжих даних",
    "THERMAL_STOP": "Термічна зупинка",
    "STOPPED": "Камеру зупинено",
    "THERMAL": "Температура",
    "POWER": "Ліміт енергії",
    "EXPOSURE": "Довга експозиція",
    "SENSOR": "FPS сенсора",
    "ENCODER": "Кодер",
    "DECODE": "Навантаження декодера",
    "TRANSPORT_OR_DECODE": "Передача / декодер",
    "BACKLOG": "Зростання затримки",
    "OUTPUT": "Відеовихід",
    "NO_FRAME": "Немає свіжого кадру",
    "OK": "Проблем не виявлено"
  },
  "ru": {
    "NO_DATA": "Нет свежих данных",
    "THERMAL_STOP": "Тепловой STOP",
    "STOPPED": "Камера остановлена",
    "THERMAL": "Температура",
    "POWER": "Лимит питания",
    "EXPOSURE": "Длинная выдержка",
    "SENSOR": "FPS сенсора",
    "ENCODER": "Кодер",
    "DECODE": "Нагрузка декодера",
    "TRANSPORT_OR_DECODE": "Передача / декодер",
    "BACKLOG": "Рост задержки",
    "OUTPUT": "Видеовыход",
    "NO_FRAME": "Нет свежего кадра",
    "OK": "Проблем не обнаружено"
  },
  "tr": {
    "NO_DATA": "Güncel veri yok",
    "THERMAL_STOP": "Termal duruş",
    "STOPPED": "Kamera durdu",
    "THERMAL": "Sıcaklık",
    "POWER": "Güç sınırı",
    "EXPOSURE": "Uzun pozlama",
    "SENSOR": "Sensör FPS",
    "ENCODER": "Kodlayıcı",
    "DECODE": "Kod çözücü yükü",
    "TRANSPORT_OR_DECODE": "Aktarım / kod çözme",
    "BACKLOG": "Artan gecikme",
    "OUTPUT": "Video çıkışı",
    "NO_FRAME": "Güncel kare yok",
    "OK": "Sorun algılanmadı"
  },
  "zh-CN": {
    "NO_DATA": "暂无新数据",
    "THERMAL_STOP": "过热保护停止",
    "STOPPED": "摄像头已停止",
    "THERMAL": "温度",
    "POWER": "功耗限制",
    "EXPOSURE": "长曝光",
    "SENSOR": "传感器帧率",
    "ENCODER": "编码器",
    "DECODE": "解码负载",
    "TRANSPORT_OR_DECODE": "传输或解码",
    "BACKLOG": "延迟增长",
    "OUTPUT": "视频输出",
    "NO_FRAME": "无最新画面",
    "OK": "未发现异常"
  },
  "ja": {
    "NO_DATA": "最新データなし",
    "THERMAL_STOP": "熱保護停止",
    "STOPPED": "カメラ停止",
    "THERMAL": "温度",
    "POWER": "電力制限",
    "EXPOSURE": "長時間露出",
    "SENSOR": "センサーFPS",
    "ENCODER": "エンコーダー",
    "DECODE": "デコーダー負荷",
    "TRANSPORT_OR_DECODE": "転送／デコード",
    "BACKLOG": "遅延増加",
    "OUTPUT": "映像出力",
    "NO_FRAME": "最新フレームなし",
    "OK": "問題未検出"
  }
}

AUTO_USB_CONSENT = {
  "en": "Remember permission to enable AUTO in future USB sessions once live video is confirmed? This never starts the phone camera.",
  "pl": "Zapamiętać zgodę na AUTO w kolejnych sesjach USB po potwierdzeniu obrazu? Kamera nie uruchomi się automatycznie.",
  "de": "AUTO-Erlaubnis für künftige USB-Sitzungen nach bestätigtem Livebild speichern? Die Kamera startet nicht automatisch.",
  "es": "¿Recordar permiso AUTO en futuras sesiones USB tras confirmar vídeo? No inicia la cámara automáticamente.",
  "fr": "Mémoriser l'autorisation AUTO pour les prochaines sessions USB après confirmation vidéo ? Aucun démarrage automatique.",
  "pt": "Guardar autorização AUTO para futuras sessões USB após confirmar vídeo? Não inicia a câmara automaticamente.",
  "it": "Ricordare il consenso AUTO per future sessioni USB dopo conferma video? Non avvia la camera automaticamente.",
  "nl": "AUTO-toestemming voor toekomstige USB-sessies bewaren na bevestigd beeld? Start de camera nooit automatisch.",
  "uk": "Зберегти дозвіл AUTO для наступних USB-сеансів після підтвердження відео? Камера не запускається автоматично.",
  "ru": "Запомнить разрешение AUTO для будущих USB-сеансов после подтверждения видео? Камера не запускается автоматически.",
  "tr": "Görüntü doğrulandıktan sonra sonraki USB oturumlarında AUTO izni hatırlansın mı? Kamera otomatik başlatılmaz.",
  "zh-CN": "确认实时视频后，记住以后USB会话的AUTO授权？不会自动启动摄像头。",
  "ja": "ライブ映像確認後、今後のUSBセッションでAUTOを有効にする許可を保存しますか？カメラは自動起動しません。"
}

POWER_ADVICE = {
  "en": {
    "POWER_DEFICIT": "Sustained battery drain on power",
    "POWER_POSITIVE": "Positive net battery current"
  },
  "pl": {
    "POWER_DEFICIT": "Bateria nadal traci energię na zasilaniu",
    "POWER_POSITIVE": "Dodatni prąd netto baterii"
  },
  "de": {
    "POWER_DEFICIT": "Akku entlädt trotz Stromversorgung",
    "POWER_POSITIVE": "Positiver Netto-Akkustrom"
  },
  "es": {
    "POWER_DEFICIT": "Descarga sostenida con alimentación",
    "POWER_POSITIVE": "Corriente neta positiva"
  },
  "fr": {
    "POWER_DEFICIT": "Décharge persistante sous alimentation",
    "POWER_POSITIVE": "Courant net positif"
  },
  "pt": {
    "POWER_DEFICIT": "Descarga persistente com alimentação",
    "POWER_POSITIVE": "Corrente líquida positiva"
  },
  "it": {
    "POWER_DEFICIT": "Scarica persistente con alimentazione",
    "POWER_POSITIVE": "Corrente netta positiva"
  },
  "nl": {
    "POWER_DEFICIT": "Accu ontlaadt ondanks voeding",
    "POWER_POSITIVE": "Positieve netto accustroom"
  },
  "uk": {
    "POWER_DEFICIT": "Батарея розряджається при живленні",
    "POWER_POSITIVE": "Додатний струм батареї"
  },
  "ru": {
    "POWER_DEFICIT": "Батарея разряжается при питании",
    "POWER_POSITIVE": "Положительный ток батареи"
  },
  "tr": {
    "POWER_DEFICIT": "Güç bağlıyken pil boşalıyor",
    "POWER_POSITIVE": "Pozitif net pil akımı"
  },
  "zh-CN": {
    "POWER_DEFICIT": "接电时电池仍持续放电",
    "POWER_POSITIVE": "电池净电流为正"
  },
  "ja": {
    "POWER_DEFICIT": "給電中も放電が継続",
    "POWER_POSITIVE": "バッテリー正味電流は正"
  }
}
