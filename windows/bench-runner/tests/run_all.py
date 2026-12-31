"""Every offline test: all modules of this folder and the tests of ../../interface, several at a time, each in a process of its own as `python -B -m unittest` runs it.

    python -B run_all.py [--jobs N] [module ...]        after ..\\game\\build.ps1. Modules by name, such as test_map or interface, for a part of them

The modules are found by their file names, so a new one cannot be forgotten. It ends with 1 if anything failed, ran no test or could not be started, and prints the whole
output of that. ONI is not touched.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
INTERFACE = HERE.parents[1] / 'interface'
LONGEST = 'test_app', 'test_recovery', 'test_watcher', 'test_scripting', 'test_first_night', 'test_run', 'test_config', 'test_history', 'test_cancel', 'test_orders'       # these start first, so that none of them runs alone at the end


def run(name):
    """(name, whether all is well, tests, skipped, seconds, output)"""
    began = time.perf_counter()
    what, where = (['discover', '-s', 'tests'], INTERFACE) if name == 'interface' else ([name], HERE)
    done = subprocess.run([sys.executable, '-B', '-m', 'unittest', *what], cwd=where, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding='utf-8', errors='replace')
    ran, skipped = re.search(r'^Ran (\d+) tests? in ', done.stdout, re.M), re.search(r'^OK \(.*?skipped=(\d+)', done.stdout, re.M)
    tests = int(ran[1]) if ran else 0
    return name, done.returncode == 0 and tests > 0, tests, int(skipped[1]) if skipped else 0, time.perf_counter() - began, done.stdout


def main():
    sys.stdout.reconfigure(errors='backslashreplace')        # what a test prints may have letters that this window does not
    known = sorted(p.stem for p in HERE.glob('test_*.py')) + ['interface']
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    options.add_argument('--jobs', type=int, default=max(1, min(8, (os.cpu_count() or 2) // 2)), help='how many at a time. Default: half of the logical processors, at most 8')
    options.add_argument('module', nargs='*', help='default: all')
    given = options.parse_args()
    unknown = set(given.module) - set(known)
    if unknown or given.jobs < 1:
        options.error(f'no such module: {", ".join(sorted(unknown))}' if unknown else '--jobs must be at least 1')
    names = sorted(set(given.module or known), key=lambda n: (LONGEST.index(n) if n in LONGEST else len(LONGEST), n))
    print(f'{len(names)} modules, {given.jobs} at a time. Python {platform.python_version()}, {platform.platform()}, {os.cpu_count()} logical processors', flush=True)
    began, results = time.perf_counter(), []
    with ThreadPoolExecutor(given.jobs) as pool:
        for one in as_completed([pool.submit(run, n) for n in names]):
            results.append(one.result())
            name, well, tests, skipped, seconds, output = results[-1]
            print(f'{"ok  " if well else "FAIL"}  {name:<18}{tests:>4} tests{seconds:>8.1f} s' + (f'  {skipped} skipped' if skipped else ''), flush=True)
            if not well:
                print(output, flush=True)
    bad = sorted(r[0] for r in results if not r[1])
    print(f'{sum(r[2] for r in results)} tests, {sum(r[3] for r in results)} skipped, {time.perf_counter() - began:.1f} s, {sum(r[4] for r in results):.1f} s one after the other')
    print('FAILED: ' + ', '.join(bad) if bad else 'ALL OK')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
