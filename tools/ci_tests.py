"""Run Studio suites concurrently on one Actions runner, keeping separate diagnostics."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import os
from pathlib import Path
import subprocess
import sys
import time


def run_suite(name, args, root):
    start = time.monotonic()
    log = root / (name + '.log')
    with log.open('wb') as stream:
        result = subprocess.run([sys.executable, '-I', '-u', '-X', 'utf8', *args],
                                stdout=stream, stderr=subprocess.STDOUT)
    return name, result.returncode, round(time.monotonic() - start, 1), log


def main():
    sys.stdout.reconfigure(encoding='utf-8', errors='backslashreplace')
    sys.stderr.reconfigure(encoding='utf-8', errors='backslashreplace')
    root = Path(os.environ['RUNNER_TEMP']) / 'studio-tests'
    root.mkdir(exist_ok=True)
    suites = {'selftest': ['tools/selftest.py'], 'performance': ['tools/performance.py'], 'regressions': ['tools/regressions.py']}
    for part in ('main', 'build', 'chat', 'layout'):
        suites[part] = ['tools/uitest.py', '--' + part, '--shots', str(root / part)]
    failed = []
    with (
        open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as report,
        ThreadPoolExecutor(max_workers=len(suites)) as pool,
    ):
        print('### Studio\n\n| Suite | Result | Seconds |\n|---|---|---:|', file=report)
        jobs = [pool.submit(run_suite, name, args, root) for name, args in suites.items()]
        for job in as_completed(jobs):
            name, code, seconds, log = job.result()
            status = f'Failed ({code})' if code else 'OK'
            print(f'| {name} | {status} | {seconds} |', file=report, flush=True)
            print(f'{name}: {status} ({seconds}s)')
            if code:
                failed.append(name)
                print(f'::error::{name} failed. See {log.name} in test results.')
                for line in log.read_text(encoding='utf-8', errors='replace').splitlines()[-40:]:
                    print(f'[{name}] {line}')
    return int(bool(failed))


if __name__ == '__main__':
    sys.exit(main())
