"""Owner-thread teardown; never skip later resources after a failed release."""


def release_session(slot, audio, video, container):
    failures = []
    for name, resource, method in (("preview", slot, "clear"),
                                   ("audio", audio, "reset"),
                                   ("video", video, "reset"),
                                   ("container", container, "close")):
        if resource is None:
            continue
        try:
            getattr(resource, method)()
        except Exception:
            # Only fixed stage names, never exception text or RTSP credentials.
            failures.append(name)
    return failures
