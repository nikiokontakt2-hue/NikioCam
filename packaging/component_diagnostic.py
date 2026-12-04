"""Translate local deployment state into a bounded report without reading logs."""

MODES = ('ANDROID', 'OBS')
OPERATIONS = ('manual', 'automatic', 'recovery', 'signed-release')
OUTCOMES = {'attempting': 'incomplete', 'deferred': 'incomplete',
            'success': 'success', 'recovered': 'success', 'failed': 'failed'}


def component_report(state, mode):
    if mode not in MODES or not isinstance(state, dict):
        raise ValueError('component state')
    # Old status files lack version and operation. Never fabricate them.
    if 'version' not in state or 'operation' not in state:
        return None
    status, code, operation = (state.get(k) for k in ('status', 'code', 'operation'))
    if not isinstance(status, str) or status not in OUTCOMES or operation not in OPERATIONS or type(code) is not int:
        raise ValueError('component outcome')
    if operation == 'signed-release' and mode != 'OBS':
        raise ValueError('Signed release deployment applies to OBS only')
    if ((status == 'attempting' and code != -1) or
            (status == 'deferred' and code != 75) or
            (status in ('success', 'recovered') and code != 0) or
            (status == 'failed' and code in (0, 75)) or
            (status == 'recovered' and operation != 'recovery') or
            (status == 'success' and operation == 'recovery')):
        raise ValueError('inconsistent outcome')
    return dict(mode=mode, sha=state.get('sha'), version=state.get('version'),
                utc=state.get('utc'), stage='deployment', result=OUTCOMES[status], code=code,
                diagnostic=dict(step=operation, component_status=status, elapsed_ms=state.get('elapsed_ms')))
