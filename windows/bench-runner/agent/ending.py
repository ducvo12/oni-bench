"""How an attempt with an evaluation ended: the file ending.json in the session folder.

The game (game/Evaluation.cs), the controller, the MCP server and the contestant driver can each end one. The first claim counts, whoever makes it, and nothing changes it later:

    success   barracks_completed     by the game
    failure   duplicant_death        by the game
              simulation_deadline    by the game
              surrendered            by the server. detail has the reason of the agent
              budget_exceeded        by the driver. detail says whether it was tokens or wall time
              contestant_exit        by the driver: the model ended its turn without surrender
    invalid   start_check            by the controller: the game cannot tell who lives in the colony, so nothing can be evaluated
              evaluator_failure      by the game or the controller
              contestant_crashed     by the controller: the driver is gone without a word
              infrastructure_failure  the detail is for the operator only and never in the history
    stopped   subscription_guard     by the driver: the plan's included use could be left
              operator_abort         STOP, or the file stop in the session

Only success and failure say something about the contestant. game/Ending.cs writes the same file from the other side.
"""
import _winapi
import json
import msvcrt
import os
from pathlib import Path
import time
import uuid

NAME = 'ending.json'
JUDGED = 'success', 'failure'


def there(folder):
    return (Path(folder) / NAME).exists()


def shared(path):
    """The file open for reading, so that another process can replace it meanwhile. open() of Python does not allow that, and then the bridge in the game cannot write its status."""
    handle = _winapi.CreateFile(str(path), _winapi.GENERIC_READ, 1 | 2 | 4, 0, _winapi.OPEN_EXISTING, 0, 0)        # FILE_SHARE_READ, WRITE and DELETE
    try:
        number = msvcrt.open_osfhandle(handle, os.O_RDONLY)
    except OSError:
        _winapi.CloseHandle(handle)
        raise
    return open(number, encoding='utf-8-sig')


def text_of(path):
    """A small file that another process can be replacing at this moment"""
    for wait in [.01] * 100 + [0]:
        try:
            with shared(path) as f:
                return f.read()
        except PermissionError:
            time.sleep(wait)
    raise OSError(f'{path.name} could not be read')


def read(folder):
    """None if the attempt still goes on."""
    try:
        return json.loads(text_of(Path(folder) / NAME))
    except FileNotFoundError:
        return None


def claim(folder, outcome, reason, by, detail=None, simulated_seconds=None):
    """False if something else had ended the attempt before."""
    if there(folder):
        return False
    to = Path(folder) / NAME
    own = to.with_name(f'{NAME}.{uuid.uuid4().hex}')
    own.write_text(json.dumps(dict(outcome=outcome, reason=reason, by=by, at=round(time.time(), 3), simulated_seconds=simulated_seconds, detail=detail)), encoding='utf-8')
    try:
        os.rename(own, to)              # Windows refuses this if the file is there.
        return True
    except FileExistsError:
        own.unlink()
        return False


# What agent/codex.py calls the reason for which it stopped. Everything else is a failure of the infrastructure.
STOPS = dict(wall_limit=('failure', 'budget_exceeded', 'wall time'), token_limit=('failure', 'budget_exceeded', 'tokens'),
             paid_state=('stopped', 'subscription_guard', None), account_changed=('stopped', 'subscription_guard', None))


def of_stop(code, detail):
    """(outcome, reason, detail) for a Stop of the driver"""
    outcome, reason, what = STOPS.get(code, ('invalid', 'infrastructure_failure', code))
    if code == 'game_lost' and detail == 'stop':        # The controller says why it stops before it does. So this is the operator.
        outcome, reason, what = 'stopped', 'operator_abort', None
    elif code in ('codex_error', 'turn_failed') and 'usage limit' in (detail or '').lower():
        outcome, reason, what = 'stopped', 'subscription_guard', None
    return outcome, reason, ': '.join(p for p in (what, detail) if p) or None
