"""Fetch only two exact public source blobs. No binary downloads or execution."""
import hashlib
import pathlib
import sys
import urllib.request

PIN = "3ed54c325e0ad71afcf4f246c07e5e17b3d7f2d2"
FILES = {
    "streams.cpp": (417171, "e3add3edb767d1e7275fa09506b337cd7c28b22e"),
    "streams.h": (137717, "4bedc818befc43bf6564cee42a3f698e28212ce7"),
}

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

def verified(data, size, oid):
    return len(data) == size and hashlib.sha1(
        b"blob " + str(len(data)).encode("ascii") + b"\0" + data
    ).hexdigest() == oid

def fetch(directory):
    directory.mkdir(parents=True, exist_ok=True)
    opener = urllib.request.build_opener(NoRedirect())
    for name, (size, oid) in FILES.items():
        dest = directory / name
        if dest.exists():
            if not verified(dest.read_bytes(), size, oid):
                raise ValueError("Invalid cached DirectShow source")
            continue
        url = "https://raw.githubusercontent.com/schellingb/UnityCapture/" + PIN + "/Source/" + name
        with opener.open(url, timeout=30) as response:
            data = response.read(size + 1)
        if not verified(data, size, oid):
            raise ValueError("DirectShow source pin mismatch")
        with dest.open("xb") as stream:
            stream.write(data)

if __name__ == "__main__":
    fetch(pathlib.Path(sys.argv[1]))
