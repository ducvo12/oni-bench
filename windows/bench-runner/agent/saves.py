"""Registers the start save of an objective with an evaluation in the local list saves.json. It never makes a save and never writes to the one it is given.

    python -B saves.py register <name> <file.sav>
    python -B saves.py check <name>

register copies the file to ../saves/<name>.sav and adds its hash to ../saves.json, with the number of duplicants and the seed of the world as the file itself has them, see savefile.py.
An entry without a seed means that it is unknown. Neither is in git. A name that exists is never replaced, so every
attempt with it begins with the same bytes. The runner checks the hash before each attempt and gives the game a copy of its own.
Any colony can be a start, whatever it has been ordered to do and whoever lives in it.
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
import savefile         # noqa: E402


def register(name, source, library=config.RUNNER):
    source, listed = Path(source), library / 'saves.json'
    need(re.fullmatch(config.NAME, name), f'bad save name: {name}')
    need(source.suffix.lower() == '.sav' and source.is_file(), f'not a .sav file: {source.name}')
    saves = config.load(listed, 'save list') if listed.exists() else {}
    copy = library / 'saves' / f'{name}.sav'
    need(name not in saves and not copy.exists(), f'{name} is registered already')
    copy.parent.mkdir(exist_ok=True)
    with open(source, 'rb') as a, open(copy, 'xb') as b:
        shutil.copyfileobj(a, b)
    try:
        sha256 = config.digest(copy)
        need(sha256 == config.digest(source), 'the save changed while it was copied. Close the game first')
        duplicants, seed = savefile.read(copy)
    except (savefile.Unreadable, Invalid, OSError) as problem:
        copy.unlink()
        raise Invalid(f'{source.name} is not a whole ONI save: {problem}') if isinstance(problem, savefile.Unreadable) else problem
    entry = dict(path=config.relative(copy.resolve()), sha256=sha256, duplicants=duplicants, **(dict(seed=seed) if seed else {}))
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
    what.add_parser('check').add_argument('name')
    given = options.parse_args()
    try:
        print(json.dumps(register(given.name, given.file) if given.what == 'register' else check(given.name), indent=2))
    except Invalid as problem:
        print('INVALID', problem)
        sys.exit(2)
