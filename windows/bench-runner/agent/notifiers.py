"""What the option zoom of a triggered Automated Notifier means for the saved map views, by the rules of research/mcp-design.md. advance.py uses it.

The game side (game/NotifierWatch.cs) keeps every trigger, and advance gets those of its own time. The option pause ends an advance (game/AdvanceWatch.cs). `wait` of baseline-v1 uses
neither: a notifier that stops the game ends the run there, as every early stop does, and no view moves.
"""
from map_boards import MAX_H, MAX_W


def zoomed(state, triggers):
    """(the state of map_server.py after these triggers, what the agent has to be told). Nothing is saved here.

    A zoom puts the notifier in the middle of the view of its world and shows that world. Size and anchor stay, and so do the views of other worlds. A notifier that the player cannot see
    has no place, so it moves nothing. Of several in one world the last one counts, and the last one of all chooses the world."""
    views, moved = dict(state['views']), {}
    for t in triggers:
        if not t['zoom'] or 'world' not in t:
            continue
        world = str(t['world'])
        view = dict(views.get(world) or dict(w=MAX_W, h=MAX_H, anchor='center'))
        middle = view['anchor'] == 'center'
        view.update(x=t['x'] if middle else t['x'] - view['w'] // 2, y=t['y'] if middle else t['y'] - view['h'] // 2)
        views[world] = view
        moved.pop(world, None)          # so that the last one is at the end
        moved[world] = dict(world=t['world'], x=t['x'], y=t['y'])
    if not moved:
        return state, []
    current = [*moved.values()][-1]['world']
    changes = [m for w, m in moved.items() if views[w] != state['views'].get(w) or m['world'] == current != state['world']]
    return dict(state, views=views, world=current) if changes else state, changes
