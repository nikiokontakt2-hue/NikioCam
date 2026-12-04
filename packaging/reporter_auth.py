"""Choose an existing credential by checking the fixed diagnostic destination."""
from urllib.error import HTTPError


def select_credential(candidates, probe):
    """Try the next existing credential only for access denial, never log secrets.

    Privacy and Issues checks remain mandatory in the caller before any mutation.
    An accessible but unsuitable repository must not cause another attempt.
    """
    denied = None
    seen = set()
    for token in candidates:
        if not token or token in seen:
            continue
        seen.add(token)
        try:
            probe(token)
        except HTTPError as exc:
            if exc.code not in (401, 403, 404):
                raise
            denied = exc
            continue
        return token
    if denied is not None:
        raise denied
    return None
