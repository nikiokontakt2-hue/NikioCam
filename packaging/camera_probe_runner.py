"""Bounded COM probe execution; never infer success from printed PASS alone."""
import argparse
import json
from pathlib import Path
import subprocess

PASS = b'PASS: NikioCam COM activation and 1080p60/30 + portrait caps (not video capture)'


def run_probe(argv, cwd=None, timeout=20):
    try:
        completed = subprocess.run(argv, cwd=cwd, stdin=subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                   timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        return {'result': 'timeout', 'exit_hex': ''}
    except OSError:
        return {'result': 'launch-error', 'exit_hex': ''}
    code = completed.returncode & 0xffffffff
    marker = completed.stdout.splitlines().count(PASS) == 1
    result = 'nonzero' if code else ('ok' if marker else 'missing-marker')
    return {'result': result, 'exit_hex': f'{code:08X}'}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('probe', type=Path)
    parser.add_argument('mode', choices=('dll', 'registered'))
    parser.add_argument('dll', type=Path, nargs='?')
    args = parser.parse_args()
    if (args.mode == 'dll') != (args.dll is not None):
        parser.error('DLL argument required only in dll mode')
    probe = args.probe.absolute()
    command = [str(probe), '--' + args.mode]
    if args.dll is not None:
        command.append(str(args.dll.absolute()))
    result = run_probe(command, cwd=probe.parent)
    print(json.dumps(result, sort_keys=True))
    return 0 if result['result'] == 'ok' else 1


if __name__ == '__main__':
    raise SystemExit(main())
