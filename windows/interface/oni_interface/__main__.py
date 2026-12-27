"""Command line: serve, call, replay and scenarios."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .client import McpError, ToolFailure, connect
from .recorded import load_recorded
from .scenarios import SCENARIOS
from .server import run_stdio
from .synthetic import SyntheticBackend


def _source(parser):
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--scenario', choices=list(SCENARIOS), help='synthetic colony')
    group.add_argument('--recorded', type=Path, metavar='PATH',
                       help='Scene_ directory or snapshot export JSON')


def _source_args(args):
    return ('--scenario', args.scenario) if args.scenario else ('--recorded', args.recorded.resolve())


def _call(args):
    """Run tools through a real server process. Steps come from the command line or stdin."""
    steps = args.steps or [line for line in sys.stdin.read().splitlines() if line.strip()]
    failed = False
    with connect(*_source_args(args)) as client:
        for step in steps:
            name, _, text = step.strip().partition(' ')
            try:
                body = client.call(name, **json.loads(text or '{}'))
            except ToolFailure as error:
                failed, body = True, dict(error=error.body)
            except (McpError, ValueError, TypeError) as error:
                failed, body = True, dict(error=str(error))
            print(json.dumps(dict(tool=name, result=body), ensure_ascii=False,
                             indent=2 if args.pretty else None))
        if args.journal:
            with open(args.journal, 'x', encoding='utf-8') as out:
                json.dump(client.call('get_journal'), out)
    return 1 if failed else 0


def replay(client, entries):
    """Repeat a journal after a reset. Returns the first mismatch, or None."""
    client.call('reset')
    for entry in entries:
        client.call(entry['tool'], **entry['arguments'])
        now = client.call('get_status')['revision']
        if now != entry['revision']:
            return dict(seq=entry['seq'], tool=entry['tool'], expected=entry['revision'], got=now)
    return None


def _replay(args):
    journal = json.loads(args.journal.read_text(encoding='utf-8'))
    if not journal['complete']:
        print('The journal is missing its first entries.', file=sys.stderr)
        return 2
    with connect(*_source_args(args)) as client:
        mismatch = replay(client, journal['entries'])
    print(json.dumps(dict(entries=len(journal['entries']), match=mismatch is None, mismatch=mismatch)))
    return 0 if mismatch is None else 1


def main(argv=None):
    parser = argparse.ArgumentParser(prog='oni_interface', description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    _source(commands.add_parser('serve', help='MCP server on stdin and stdout'))
    call = commands.add_parser('call', help='run tools through the server and print results')
    _source(call)
    call.add_argument('--pretty', action='store_true')
    call.add_argument('--journal', type=Path, metavar='NEW_FILE', help='save the journal for replay')
    call.add_argument('steps', nargs='*', metavar='"tool {json}"', help='or one per line on stdin')
    again = commands.add_parser('replay', help='repeat a saved journal and compare revisions')
    _source(again)
    again.add_argument('journal', type=Path)
    commands.add_parser('scenarios', help='list synthetic colonies')
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding='utf-8')
    if args.command == 'scenarios':
        for name, build in SCENARIOS.items():
            print(name, build()['size'])
        return 0
    if args.command == 'call':
        return _call(args)
    if args.command == 'replay':
        return _replay(args)
    try:
        backend = SyntheticBackend(args.scenario) if args.scenario else load_recorded(args.recorded)
    except (ValueError, KeyError, TypeError, OSError) as error:
        print(f'cannot load source: {error}', file=sys.stderr)
        return 2
    run_stdio(backend)
    return 0


if __name__ == '__main__':
    sys.exit(main())
