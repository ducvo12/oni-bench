"""The scripted rehearsal of baseline-v1 and map-v1: the same server, tools and controller as the contestant, without a model.

    python -B scripted.py run <session>       started by BenchRunner.exe attend rehearse
"""
import json
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import config       # noqa: E402


class Client:
    def __init__(self, folder, server):
        self.p = subprocess.Popen([sys.executable, '-B', str(server), str(folder)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding='utf-8')
        self.n = 0
        self.send('initialize', protocolVersion='2025-06-18', capabilities={}, clientInfo=dict(name='scripted', version='1'))
        self.p.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n')

    def send(self, method, **params):
        self.n += 1
        self.p.stdin.write(json.dumps(dict(jsonrpc='2.0', id=self.n, method=method, params=params)) + '\n')
        self.p.stdin.flush()
        return json.loads(self.p.stdout.readline())['result']

    def __call__(self, name, **given):
        text = self.send('tools/call', name=name, arguments=given)['content'][0]['text']
        print(name, given or '', '->', text, flush=True)
        return text


def facts(path):
    for _ in range(50):         # Windows can refuse a file while the other side replaces it.
        try:
            text = path.read_text(encoding='utf-8-sig')
            return dict(line.split('=', 1) for line in text.splitlines() if '=' in line)
        except (PermissionError, FileNotFoundError):
            time.sleep(.01)
    raise OSError(f'{path.name} could not be read')


def dug(answer):
    """The answer of baseline-v1 as it is, or from that of map-v1 how many tiles are marked now and were before"""
    return (json.loads(answer)['marked'], json.loads(answer)['already_marked']) if answer.startswith('{"marked"') else answer


def run(folder):
    def expect(ok, what):
        print('ok   ' if ok else 'FAIL ', what, flush=True)
        good.append(bool(ok))

    def clock():
        return float(facts(folder / 'host.state')['clock'])
    chosen = config.of_session(folder)
    total = chosen['settings']['game_seconds']
    good, call, scout = [], Client(folder, config.PROJECT / chosen['profile']['server']), facts(folder / 'scout')
    whole = 'advance' in chosen['profile']['tools']         # of map-v1, in the place of wait

    def pass_time(seconds):
        """The seconds that are left"""
        return json.loads(call('advance', seconds=seconds, interrupts=[]))['remaining_seconds'] if whole else float(call('wait', seconds=seconds))
    stock, before = float(call('get_sandstone')), clock()
    left = pass_time(5)
    call('get_sandstone')
    after = clock()
    expect(4.999 <= after - before <= 5.75 and abs(total - left - (after - before)) <= .11, f'5 s ran {after - before:.3f} s, {left} left')
    time.sleep(5)
    expect(clock() == after, 'the clock stood still for 5 real seconds')
    # An advance would use up the time instead
    expect(whole or (total > 304 or call('wait', seconds=min(300, total)) == 'Error') and clock() == after, 'more than the time left runs nothing')
    x, y = map(int, scout['dig'].split(','))
    expect(dug(call('dig', x=x, y=y)) in ('Success', (1, 0)), 'dig')
    expect(dug(call('dig', x=x, y=y)) in ('Error', (0, 1)), 'the same dig again')
    for _ in range(4):
        pass_time(20)
        now = float(call('get_sandstone'))
        if now > stock:
            break
    expect(now > stock, f'sandstone went from {stock} to {now} after the dig')
    x, y = map(int, scout['cot'].split(','))
    expect(call('build_cot', x=x, y=y) == 'Success', 'build_cot')
    expect(json.loads(call('get_cots')) == dict(completed=[], pending=[dict(x=x, y=y)]), 'one pending cot')
    expect(float(call('get_sandstone')) == round(now - 200, 1), '200 kg reserved')
    for _ in range(4):
        pass_time(30)
        cots = json.loads(call('get_cots'))
        if cots['completed']:
            break
    expect(cots == dict(completed=[dict(x=x, y=y)], pending=[]), 'the cot was built')
    expect(call('submit') == 'Submitted', 'submit')
    expect(call('get_sandstone') == 'Error', 'nothing after submit')
    call.p.stdin.close()
    return 0 if all(good) else 1


if __name__ == '__main__':
    session = Path(sys.argv[2]) if '\\' in sys.argv[2] else Path.home() / 'ONI-Bench/BenchRunnerLogs' / sys.argv[2]
    sys.stdout = open(session / 'scripted.log', 'w', encoding='utf-8')
    sys.exit(run(session))
