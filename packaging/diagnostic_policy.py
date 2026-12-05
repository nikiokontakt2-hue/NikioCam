"""Bounded build diagnostics. Never forward arbitrary logs or exception text."""
import re
STEPS = {
    'preflight': ('checkout', 'git-fetch', 'git-merge', 'git-pull', 'identity', 'host-idle', 'script-tests', 'release-inputs', 'dev-snapshot', 'production-apk'),
    'android': ('android-build', 'jdk', 'java-compile', 'java-tests', 'sdk', 'sdk-discover', 'sdk-missing', 'sdk-config-invalid', 'sdk-configured-missing', 'sdk-auto-missing', 'sdk-config-write', 'sdk-packages', 'gradle-clean', 'gradle-debug', 'apk-copy'),
    'setup': ('windows-setup',),
    'deployment-tests': ('deployment-suite', 'test_builder_android', 'test_update_guard', 'test_obs_deploy', 'test_obs_recovery', 'test_release_signing', 'test_installer_policy', 'test_obs_process_policy', 'test_android_outcome', 'test_diagnostic_policy', 'test_component_diagnostic', 'test_obs_install_transaction', 'test_obs_install_integration', 'test_host_transaction'),
    'windows': ('receiver-build', 'receiver-inputs', 'host-idle', 'host-recovery', 'host-rollback', 'pip-dependencies', 'python-compile', 'reporter-tests', 'receiver-tests', 'pyinstaller-install', 'pyinstaller-build', 'exe-smoke', 'exe-publish'),
    'manifest': ('artifact-check', 'integrity-record', 'manifest-publish', 'dev-completion'),
    'installer': ('obs-build', 'installer-build', 'windows-sign-inputs', 'windows-sign-setup'),
    'distribution': ('candidate-package', 'production-package', 'installed-audit'),
    'deployment': ('manual', 'automatic', 'recovery', 'signed-release'),
}
MAX_ELAPSED_MS = 7 * 24 * 60 * 60 * 1000


def normalize_diagnostic(value, stage):
    if not isinstance(value, dict):
        return {}
    result = {}
    step = value.get('step')
    if isinstance(step, str) and step in STEPS.get(stage, ()):
        result['step'] = step
    status = value.get('component_status')
    if stage == 'deployment' and status in ('attempting', 'deferred', 'success', 'recovered', 'failed'):
        result['component_status'] = status
    origin = value.get('release_origin')
    if stage in ('preflight', 'installer', 'distribution') and origin in ('auto', 'manual', 'audit'):
        result['release_origin'] = origin
    target = value.get('target_sha')
    if stage == 'preflight' and isinstance(target, str) and re.fullmatch('[0-9a-f]{40}', target):
        result['target_sha'] = target
    elapsed = value.get('elapsed_ms')
    if type(elapsed) is int and 0 <= elapsed <= MAX_ELAPSED_MS:
        result['elapsed_ms'] = elapsed
    if stage == 'android' and step in ('gradle-clean', 'gradle-debug'):
        reason = value.get('gradle_reason')
        if reason in ('tls', 'network', 'toolchain', 'sdk', 'aar-metadata', 'dependency',
                      'memory', 'resources', 'java-compile', 'daemon', 'no-output',
                      'unclassified', 'launch-failed'):
            result['gradle_reason'] = reason
        native_exit = value.get('gradle_exit')
        if type(native_exit) is int and -2147483648 <= native_exit <= 2147483647 and native_exit != 0:
            result['gradle_exit'] = native_exit
    return result
