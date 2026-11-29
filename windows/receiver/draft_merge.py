"""Three-way merge for camera preferences; never silently rebase a conflicting edit."""


def merge_draft(original, draft, actual, fields, same_device=True):
    if not isinstance(actual, dict) or not actual:
        return dict(original), dict(draft), ()
    baseline = dict(actual)
    edited = dict(actual)
    conflicts = []
    if same_device:
        for key, value in draft.items():
            if key not in fields or key not in original or value == original[key]:
                continue
            if key in actual and actual[key] == value:
                continue  # phone already has the requested value
            baseline[key] = original[key]
            edited[key] = value
            if key not in actual or actual[key] != original[key]:
                conflicts.append(key)
    return baseline, edited, tuple(sorted(conflicts))


def draft_conflicts(original, draft, actual, fields):
    if not isinstance(actual, dict) or not actual:
        return ()
    return merge_draft(original, draft, actual, fields)[2]


def confirmed_auto_write(acknowledged, applied, snapshot):
    if not acknowledged or not applied or not isinstance(snapshot, dict):
        return False
    actual = snapshot.get("config")
    diagnostic = snapshot.get("diagnostics")
    return (isinstance(actual, dict) and isinstance(diagnostic, dict)
            and diagnostic.get("streaming") is True
            and diagnostic.get("thermal_stopped") is not True
            and all(key in actual and actual[key] == value for key, value in applied.items()))
