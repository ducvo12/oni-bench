"""What a triggered Automated Notifier means for a run: its options pause and zoom. Not connected to a tool yet.

The game side (game/NotifierWatch.cs) writes every trigger to the file alarms of the session. This module says what follows from the new ones, by the rules of
research/mcp-design.md: pause interrupts like an alert of the game, and zoom moves the saved map view of that world, with or without an interrupt. `advance` will
need both. The current `wait` uses neither: a notifier that stops the game ends the run there, as every early stop does, and no view moves.

Open until `advance` is designed: which world is the current one after a zoom on another world (here it stays the same), and the fields of the answer.
"""
import json

from map_boards import MAX_H, MAX_W


def new(text, seen):
    """The triggers after number `seen`, oldest first, from the content of the file alarms."""
    return [t for t in json.loads(text)['triggers'] if t['n'] > seen]


def interrupts(triggers):
    """Did one of these stop the game on purpose? Then the early stop is a normal result and not a failure of the run."""
    return any(t['pause'] for t in triggers)


def zoomed(state, triggers):
    """(the state of map_server.py after these triggers, what the agent has to be told). Nothing is saved here.

    A zoom puts the notifier in the middle of the view of its world. Size and anchor stay. A notifier that the player cannot see has no place in the file, so it
    moves nothing. Of several in one world, the last one counts."""
    views, moved = dict(state['views']), {}
    for t in triggers:
        if not t['zoom'] or 'world' not in t:
            continue
        world = str(t['world'])
        view = dict(views.get(world) or dict(w=MAX_W, h=MAX_H, anchor='center'))
        middle = view['anchor'] == 'center'
        view.update(x=t['x'] if middle else t['x'] - view['w'] // 2, y=t['y'] if middle else t['y'] - view['h'] // 2)
        views[world] = view
        moved[world] = dict(world=t['world'], notifier=t['key'], view=view)
    changes = [m for w, m in moved.items() if m['view'] != state['views'].get(w)]
    return dict(state, views=views) if changes else state, changes
