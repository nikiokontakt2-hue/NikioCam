"""Pinned USB forwarding policy; discovery is read-only, writes never rebound."""

LOCAL = "tcp:18554"
REMOTE = "tcp:8554"


class UsbSetupError(RuntimeError):
    pass


def valid_serial(serial):
    return (isinstance(serial, str) and 0 < len(serial) <= 256
            and serial != "unknown" and all(33 <= ord(ch) <= 126 for ch in serial))


def prepare_forward(read, write, *, expected_serial=None, check_cancel=None, on_serial=None):
    def check():
        if check_cancel is not None:
            check_cancel()

    check()
    if expected_serial is not None and not valid_serial(expected_serial):
        raise UsbSetupError("Nieprawidlowy identyfikator sesji USB.")
    target = ("-d",) if expected_serial is None else ("-s", expected_serial)
    serial = read(*target, "get-serialno").strip()
    check()
    if not valid_serial(serial):
        raise UsbSetupError("Podłącz jeden telefon USB i zezwól na debugowanie.")
    if expected_serial is not None and serial != expected_serial:
        raise UsbSetupError("Podłącz poprzedni telefon lub rozłącz i rozpocznij nową sesję USB.")
    # Pin before the fallible forwarding phase, even when it fails or is cancelled.
    if on_serial is not None:
        on_serial(serial)
    check()
    rows = [line.split() for line in read("forward", "--list").splitlines()]
    check()
    matches = [row for row in rows if len(row) >= 2 and row[1] == LOCAL]
    if matches:
        if matches == [[serial, LOCAL, REMOTE]]:
            return serial
        raise UsbSetupError("Port USB 18554 jest już używany przez inne przekierowanie.")
    check()
    write("-s", serial, "forward", "--no-rebind", LOCAL, REMOTE)
    return serial
