"""Owner-thread teardown; retain decoder until timed-out output has exited."""


def release_session(slot, audio, video, container, *, on_video_wait=None):
    failures = []
    for name, resource, method in (("preview", slot, "clear"),
                                   ("audio", audio, "reset"),
                                   ("video", video, "reset"),
                                   ("container", container, "close")):
        if resource is None:
            continue
        try:
            if name == "preview" and hasattr(resource, "drain"):
                resource.drain()
            else:
                getattr(resource, method)()
        except Exception:
            # Only fixed stage names, never exception text or RTSP credentials.
            failures.append(name)
        if name == "video" and hasattr(resource, "wait_for_terminal_owner"):
            # On timeout reset is terminal, but its native writer may still own
            # a decoded surface. Wait on the receiver thread, not the GUI thread.
            if resource.lifecycle_snapshot()["closed"]:
                if "video" not in failures:
                    failures.append("video")
                if on_video_wait is not None:
                    on_video_wait(tuple(failures))
                resource.wait_for_terminal_owner()
    return failures
