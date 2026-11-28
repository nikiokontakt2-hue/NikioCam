"""Known driver/transport errors translated without exposing credentials or serials."""
def usb_error(detail):
    s = str(detail).lower()
    if "unauthorized" in s:
        return "Zezwól na debugowanie USB na ekranie telefonu."
    if "offline" in s:
        return "Telefon jest offline. Odłącz i podłącz kabel USB."
    if "more than one" in s or "multiple" in s:
        return "Podłącz tylko jeden telefon USB."
    if "no devices" in s or "device not found" in s or "no device" in s:
        return "Nie znaleziono telefonu. Sprawdź kabel i debugowanie USB."
    if "cannot bind" in s or "address already in use" in s:
        return "Port 18554 jest zajęty."
    return "Błąd ADB. Sprawdź kabel i debugowanie USB."


def camera_error(detail):
    s = str(detail).lower()
    if "not found" in s or "missing" in s or "no camera" in s or "no device" in s or "not installed" in s:
        return "Nie znaleziono sterownika kamery. Zobacz pomoc F9."
    if "already in use" in s or "already running" in s or "already started" in s or "queue" in s:
        return "Kamera zajęta. Wyłącz inny nadajnik kamery."
    if "resolution" in s or "width" in s or "height" in s:
        return "Sterownik odrzucił rozdzielczość. Zmień profil."
    if "no module named" in s or "dll load" in s:
        return "Brak składnika kamery. Zbuduj ponownie odbiornik."
    return "Błąd kamery wirtualnej. Ponawiam próbę."


def transport_error(detail, stage):
    s = str(detail).lower()
    if stage == "gpu_setup":
        return "Dekoder GPU niedostępny. Próba przez CPU."
    if stage == "decode":
        return "Błąd dekodowania obrazu."
    if "timed out" in s or "timeout" in s or "immediate exit requested" in s:
        return "Brak odpowiedzi telefonu. Ponawiam połączenie."
    if "connection refused" in s or "10061" in s:
        return "Telefon nie nadaje lub port jest zamknięty."
    if "401" in s or "unauthorized" in s:
        return "Nieprawidłowe dane logowania RTSP."
    if "network is unreachable" in s or "no route" in s:
        return "Telefon niedostępny w sieci."
    return "Przerwano połączenie RTSP. Ponawiam."
