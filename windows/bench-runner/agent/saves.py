"""Registers the start save of an objective with an evaluation in the local list saves.json. It never makes a save and never writes to the one it is given.

    python -B saves.py register <name> <file.sav> --seed <seed> --duplicants 3
    python -B saves.py check <name>

register copies the file to ../saves/<name>.sav and adds its hash, its seed and the number of duplicants to ../saves.json. Neither is in git. A name that exists is never replaced, so every
attempt with it begins with the same bytes. The runner checks the hash before each attempt and gives the game a copy of its own.
Whether the colony is a valid start is checked by the game at the beginning of an attempt.
"""
import argparse
import json
from pathlib import Path
import re
import shutil
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import config           # noqa: E402
from config import Invalid, need        # noqa: E402
import history          # noqa: E402


def register(name, source, seed, duplicants, library=config.RUNNER):
    source, listed = Path(source), library / 'saves.json'
    need(re.fullmatch(config.NAME, name), f'bad save name: {name}')
    need(source.suffix.lower() == '.sav' and source.is_file(), f'not a .sav file: {source.name}')
    need(source.stat().st_size >= 16, f'{source.name} is not a whole save')
    need(re.fullmatch(r'\S(.{0,98}\S)?', seed), 'the seed is what the game shows for the colony')
    need(1 <= duplicants <= 100, 'duplicants must be 1 to 100')
    saves = config.load(listed, 'save list') if listed.exists() else {}
    copy = library / 'saves' / f'{name}.sav'
    need(name not in saves and not copy.exists(), f'{name} is registered already')
    copy.parent.mkdir(exist_ok=True)
    with open(source, 'rb') as a, open(copy, 'xb') as b:
        shutil.copyfileobj(a, b)
    entry = dict(path=config.relative(copy.resolve()), sha256=config.digest(copy), duplicants=duplicants, seed=seed)
    if entry['sha256'] != config.digest(source):
        copy.unlink()
        raise Invalid('the save changed while it was copied. Close the game first')
    history.replace(listed, json.dumps({**saves, name: entry}, indent=2) + '\n')
    return entry


def check(name, library=config.RUNNER):
    saves = config.load(library / 'saves.json', 'save list')
    need(name in saves, f'unknown save: {name}')
    need(config.digest(config.inside(config.PROJECT / saves[name]['path'])) == saves[name]['sha256'], f'save {name} is not the listed file')
    return saves[name]


if __name__ == '__main__':
    options = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    what = options.add_subparsers(dest='what', required=True)
    new = what.add_parser('register')
    new.add_argument('name')
    new.add_argument('file')
    new.add_argument('--seed', required=True)
    new.add_argument('--duplicants', type=int, required=True)
    what.add_parser('check').add_argument('name')
    given = options.parse_args()
    try:
        print(json.dumps(register(given.name, given.file, given.seed, given.duplicants) if given.what == 'register' else check(given.name), indent=2))
    except Invalid as problem:
        print('INVALID', problem)
        sys.exit(2)
