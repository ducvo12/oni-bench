"""Tool behaviour over any backend: camera, inspection, orders, time, journal."""
from __future__ import annotations

import hashlib
import json
import string
import sys
import traceback

from . import placement
from .backend import Backend, BackendError
from .model import BUILDS, DUPLICANT_STATUS, ORDER_TYPES, RAW_MINERALS, Order, Viewport, clean

NETWORKS = ('gas', 'liquid', 'wire', 'rail', 'automation')
UNTIL = ('time', 'order_completed', 'order_blocked', 'alert', 'orders_settled')
STATES = ('planned', 'in_progress', 'completed', 'cancelled', 'unconfirmed', 'unverified')
DONE = ('completed', 'cancelled')
MAX_VIEW = (48, 25)       # The largest recorded player crop.
MIN_VIEW = 5
MAX_ORDERS = 200
MAX_SECONDS = 600
MAX_EVENTS = 100
MAX_JOURNAL = 1000
SYMBOLS = string.ascii_uppercase + string.ascii_lowercase + string.digits
EVENT_FIELDS = ('atSeconds', 'type', 'orderId', 'orderType', 'cell', 'count', 'code', 'title')


class ToolError(Exception):
    def __init__(self, code, message, **facts):
        super().__init__(message)
        self.body = dict(code=code, message=message, **facts)


# ---- tool definitions

def _schema(optional=(), **props):
    return dict(type='object', properties=props,
                required=[k for k in props if k not in optional], additionalProperties=False)


def _int(low, high, description):
    return dict(type='integer', minimum=low, maximum=high, description=description)


def _text(limit, description):
    return dict(type='string', minLength=1, maxLength=limit, description=description)


def _choice(values, description):
    return dict(type='string', enum=list(values), description=description)


def _xy():
    return dict(x=_int(0, 9999, 'Window column, 0 at the left'),
                y=_int(0, 9999, 'Window row, 0 at the top'))


def tool_specs():
    order = _schema(('material',), type=_choice(ORDER_TYPES, 'What to plan'), **_xy(),
                    material=_text(60, 'Raw mineral for a ladder or tile, such as SandStone'))
    table = [
        ('get_status', 'Source, clock, pause state, camera, limits and what is unknown.',
         _schema(), True),
        ('set_camera', 'Center the view on a cell. Size is up to 48 by 25. Stops at window edges.',
         _schema(('width', 'height'), **_xy(), width=_int(MIN_VIEW, MAX_VIEW[0], 'Columns in view'),
                 height=_int(MIN_VIEW, MAX_VIEW[1], 'Rows in view')), False),
        ('view', 'The current view as rows of element symbols, plus objects, duplicants and orders. '
                 '? is hidden. Add a network to list its pipes or wires.',
         _schema(('network',), network=_choice(NETWORKS, 'Network to list')), True),
        ('inspect_tile', 'One cell in view: element, mass, temperature, occupants and orders.',
         _schema(**_xy()), True),
        ('inspect_building', 'Buildings, blueprints and map features touching one cell in view.',
         _schema(**_xy()), True),
        ('inspect_duplicant', 'Duplicants in view, or one by name. Unread vitals are null.',
         _schema(('name',), name=_text(100, 'Duplicant name')), True),
        ('get_resources', 'Colony stock if known, loose stacks in view and mass held by open orders.',
         _schema(), True),
        ('get_alerts', 'Notifications if known, warning badges in view and blocked orders.',
         _schema(), True),
        ('place_orders', 'Plan dig, ladder and tile orders in priority order. Invalid cells are '
                         'skipped with a reason. This only plans. Nothing is built until time passes.',
         _schema(('dryRun', 'expectedRevision'),
                 orders=dict(type='array', minItems=1, maxItems=MAX_ORDERS, items=order),
                 dryRun=dict(type='boolean', description='Check without placing'),
                 expectedRevision=_text(16, 'Refuse the batch if the state is no longer this one')),
         False),
        ('get_orders', 'Every order with its state. completed means the result was observed.',
         _schema(('state',), state=_choice(STATES, 'Only this state')), True),
        ('cancel_orders', 'Cancel open orders by id. Finished work is not undone.',
         _schema(orderIds=dict(type='array', minItems=1, maxItems=MAX_ORDERS,
                               items=_text(40, 'An orderId'))), False),
        ('pause', 'Make sure the game is paused. Time passes only during advance_time.',
         _schema(), False),
        ('advance_time', 'Run up to seconds of game time, then pause. until can stop it earlier.',
         _schema(('until',), seconds=_int(1, MAX_SECONDS, 'Most game seconds to run'),
                 until=_choice(UNTIL, 'Default time. orders_settled stops when every order is '
                                      'finished or blocked')), False),
        ('reset', 'Return to the starting state. Clears orders, camera and journal.',
         _schema(), False),
        ('get_journal', 'State-changing calls since the last reset, for replay.',
         _schema(('fromSeq',), fromSeq=_int(1, 10**6, 'First entry to return')), True),
    ]
    return [dict(name=name, description=text, inputSchema=schema,
                 annotations=dict(readOnlyHint=read, openWorldHint=False,
                                  destructiveHint=name in ('reset', 'cancel_orders')))
            for name, text, schema, read in table]


def check_args(value, schema, where='arguments'):
    """Check the small JSON Schema subset used above. Returns an error text or None."""
    kind = schema['type']
    types = dict(object=dict, array=list, string=str, integer=int, boolean=bool)
    if not isinstance(value, types[kind]) or (kind == 'integer' and isinstance(value, bool)):
        return f'{where} must be of type {kind}'
    nested = []
    if kind == 'object':
        for key in value:
            if key not in schema['properties']:
                return f'{where} has an unknown field'
        for key in schema['required']:
            if key not in value:
                return f'{where} is missing {key}'
        nested = [(v, schema['properties'][k], f'{where}.{k}') for k, v in value.items()]
    elif kind == 'array':
        if not schema['minItems'] <= len(value) <= schema['maxItems']:
            return f'{where} needs {schema["minItems"]} to {schema["maxItems"]} items'
        nested = [(v, schema['items'], f'{where}[{i}]') for i, v in enumerate(value)]
    elif kind == 'integer' and not schema['minimum'] <= value <= schema['maximum']:
        return f'{where} must be {schema["minimum"]} to {schema["maximum"]}'
    elif kind == 'string':
        if 'enum' in schema and value not in schema['enum']:
            return f'{where} must be one of {", ".join(schema["enum"])}'
        if 'enum' not in schema and not schema['minLength'] <= len(value) <= schema['maxLength']:
            return f'{where} needs {schema["minLength"]} to {schema["maxLength"]} characters'
    return next(filter(None, (check_args(*n) for n in nested)), None)


class Session:
    def __init__(self, backend: Backend):
        self.backend = backend
        self.tools = tool_specs()
        self._schemas = {t['name']: t['inputSchema'] for t in self.tools}
        self.episode = 1
        self._start()

    def _start(self):
        self._orders = {}
        self._journal = []
        self._journal_seq = 0
        self._next_order = 1
        self._symbols = {}
        self._viewport = None
        self._observe()

    def call(self, name, arguments=None):
        """Run one tool. Returns the result, or {'error': {'code', 'message', ...}}."""
        arguments = {} if arguments is None else arguments
        try:
            if name not in self._schemas:
                raise ToolError('unknown_tool', 'No such tool.')
            problem = check_args(arguments, self._schemas[name])
            if problem:
                raise ToolError('invalid_arguments', problem)
            return getattr(self, '_tool_' + name)(**arguments)
        except ToolError as error:
            return {'error': error.body}
        except BackendError as error:
            return {'error': dict(code=error.code, message=error.message)}
        except Exception:
            traceback.print_exc(file=sys.stderr)
            return {'error': dict(code='backend_failure', message='The source failed. State may have '
                                  'changed. Check get_status and get_orders before retrying.')}

    # ---- state

    def _observe(self):
        self._obs = clean(self.backend.observe())
        if self._viewport is None:
            w, h = self._obs.width, self._obs.height
            x, y = self.backend.describe().get('camera') or (w // 2, h // 2)
            self._viewport = self._frame(x, y, *MAX_VIEW)
        self._reconcile()
        return self._obs

    def _observe_after(self, notes):
        """Observe after a change. If that fails, keep the outcome and say it was not checked."""
        try:
            self._observe()
        except Exception as error:
            traceback.print_exc(file=sys.stderr)
            notes.append(self._failure('observation_failed', 'The state could not be read afterwards. '
                                       'States below are what the source reported, unchecked.', error))

    @staticmethod
    def _failure(code, message, error):
        note = dict(code=code, message=message)
        if isinstance(error, BackendError):
            note.update(cause=error.code, causeMessage=error.message)
        return note

    def _frame(self, x, y, width, height):
        obs = self._obs
        width, height = min(width, obs.width), min(height, obs.height)
        return Viewport(max(0, min(x - width // 2, obs.width - width)),
                        max(0, min(y - height // 2, obs.height - height)), width, height)

    def _evidence(self, order):
        """What the observation itself shows at an order's cell."""
        obs, x, y = self._obs, order['x'], order['y']
        cell = obs.cell(x, y)
        if cell is None or obs.entities is None:
            return 'unknown'
        here = {(e['kind'], e['id']) for e in obs.at(x, y)}
        if order['type'] == 'dig':
            # A built tile counts as cleared, because the rock had to go first.
            if cell['phase'] != 'solid' or placement.constructed(obs, x, y):
                return 'cleared'
            return 'marked' if any(kind == 'digMarker' for kind, _ in here) else 'rock'
        wanted = BUILDS[order['type']]['id']
        if ('building', wanted) in here:
            return 'built'
        return 'blueprint' if ('blueprint', wanted) in here else 'absent'

    def _reconcile(self):
        """Set order states from evidence first, then from what the backend claims."""
        claims = self.backend.order_states()
        for key, order in self._orders.items():
            if order['state'] in DONE:
                continue
            seen, claim = self._evidence(order), claims.get(key) or {}
            order['evidence'], order['blocked'] = seen, claim.get('blocked')
            if seen in ('built', 'cleared'):
                order['state'], order['blocked'] = 'completed', None
            elif claim.get('state') == 'completed':
                order['state'] = 'unverified'
            elif claim.get('state') in ('planned', 'in_progress', 'cancelled'):
                order['state'] = claim['state']
            elif seen in ('blueprint', 'marked'):
                order['state'] = 'planned'
            elif seen == 'absent':
                order['state'] = 'unconfirmed'

    def _active(self):
        return [o for o in self._orders.values() if o['state'] not in DONE]

    def revision(self):
        """Changes whenever anything the player could see, or an order, changes."""
        obs = self._obs
        body = [obs.width, obs.height, obs.cells, obs.entities, obs.paused, obs.clock,
                obs.colony_resources, obs.alerts,
                [[k, o['state'], o['blocked']] for k, o in self._orders.items()]]
        return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:16]

    def _log(self, tool, arguments):
        self._journal_seq += 1
        self._journal.append(dict(seq=self._journal_seq, tool=tool, arguments=arguments,
                                  revision=self.revision()))
        del self._journal[:-MAX_JOURNAL]

    # ---- shared output

    def _require_view(self, x, y):
        if not self._obs.inside(x, y):
            raise ToolError('outside_window', 'The cell is outside the observed window.',
                            window=[self._obs.width, self._obs.height])
        if not self._viewport.contains(x, y):
            raise ToolError('outside_viewport', 'Move the camera so the cell is in view first.',
                            viewport=self._viewport.as_dict())

    def _clip(self, entity):
        """The entity limited to cells in view. cells is empty when it is out of view."""
        inside = [p for p in entity['cells'] if self._viewport.contains(*p)]
        if len(inside) == len(entity['cells']):
            return entity
        item = dict(entity, cells=inside, clippedByView=True)
        if 'ports' in item:
            item['ports'] = [p for p in item['ports'] if self._viewport.contains(p[0], p[1])]
        return item

    def _entities_in_view(self):
        return [e for e in map(self._clip, self._obs.entities or ()) if e['cells']]

    def _order_out(self, order):
        out = {'orderId': order['id'], **{k: order[k] for k in ('type', 'x', 'y', 'state', 'evidence')}}
        for key in ('material', 'blocked'):
            if order[key]:
                out[key] = order[key]
        return out

    def _counts(self):
        counts = {}
        for order in self._orders.values():
            counts[order['state']] = counts.get(order['state'], 0) + 1
        return counts

    def _symbol(self, element):
        # Handed out as elements come into view, so symbols say nothing about hidden cells.
        if element not in self._symbols:
            n = len(self._symbols)
            self._symbols[element] = SYMBOLS[n] if n < len(SYMBOLS) else chr(0x100 + n)
        return self._symbols[element]

    def _clock(self):
        return self._obs.clock or {'known': False}

    # ---- tools: reading

    def _tool_get_status(self):
        obs, about = self._observe(), self.backend.describe()
        unknown = [f'{kind} entities' for kind in obs.not_recorded]
        unknown += [name for name, value in (
            ('all entities', obs.entities), ('colony stock', obs.colony_resources),
            ('notifications', obs.alerts), ('clock', obs.clock)) if value is None]
        return dict(source=about['source'], synthetic=about['synthetic'], timeModel=about['timeModel'],
                    **({'details': about['details']} if about.get('details') else {}),
                    capabilities=sorted(self.backend.capabilities), paused=obs.paused,
                    clock=self._clock(), window=[obs.width, obs.height],
                    viewport=self._viewport.as_dict(), notRecorded=unknown, orders=self._counts(),
                    episode=self.episode, revision=self.revision(),
                    costsKg={k: v['massKg'] for k, v in BUILDS.items()}, materials=list(RAW_MINERALS),
                    limits=dict(viewport=list(MAX_VIEW), orders=MAX_ORDERS, seconds=MAX_SECONDS))

    def _tool_set_camera(self, x, y, width=None, height=None):
        obs, old = self._observe(), self._viewport
        if not obs.inside(x, y):
            raise ToolError('outside_window', 'The camera stays inside the observed window.',
                            window=[obs.width, obs.height])
        view = self._viewport = self._frame(x, y, width or old.width, height or old.height)
        given = dict(x=x, y=y, width=width, height=height)
        self._log('set_camera', {k: v for k, v in given.items() if v is not None})
        centered = (view.left, view.top) == (x - view.width // 2, y - view.height // 2)
        return dict(viewport=view.as_dict(), centered=centered)

    def _tool_view(self, network=None):
        obs, view = self._observe(), self._viewport
        rows, legend = [], {}
        for y in range(view.top, view.top + view.height):
            row = ''
            for x in range(view.left, view.left + view.width):
                cell = obs.cell(x, y)
                char = '?' if cell is None else self._symbol(cell['element'])
                if cell:
                    legend[char] = [cell['element'], cell['phase']]
                row += char
            rows.append(row)
        out = dict(viewport=view.as_dict(), paused=obs.paused, clock=self._clock(),
                   legend=dict(sorted(legend.items())), rows=rows,
                   hiddenCells=sum(r.count('?') for r in rows), revision=self.revision(),
                   orders=[[o['id'], o['type'], o['x'], o['y'], o['state']]
                           for o in self._orders.values() if view.contains(o['x'], o['y'])])
        if obs.entities is None:
            return dict(out, objects=None, duplicants=None, utilitySegments=None)
        groups, segments, people = {}, {}, []
        for item in self._entities_in_view():
            if item['kind'] == 'duplicant':
                people.append([item['id'], *item['cells'][0]])
            elif 'utility' in item:
                name = item['utility'].get('network')
                segments[name] = segments.get(name, 0) + 1
            elif 'orderId' not in item:
                places = item['cells'] if len(item['cells']) > 1 else item['cells'][0]
                groups.setdefault((item['kind'], item['id'], item.get('badge') or ''), []).append(places)
        # Same grouping as C_Structured.json: [kind, id, badge, placements].
        out.update(objects=[[kind, key, badge or None, places]
                            for (kind, key, badge), places in sorted(groups.items())],
                   duplicants=people, utilitySegments=segments)
        if network:
            items = self._entities_in_view()
            out['network'] = dict(
                name=network,
                segments=[[e['id'], *e['cells'][0], e['utility'].get('connections'), e.get('transport')]
                          for e in items if e.get('utility', {}).get('network') == network],
                ports=[[e['id'], *p] for e in items for p in e.get('ports', ()) if p[2] == network])
        return out

    def _tool_inspect_tile(self, x, y):
        obs = self._observe()
        self._require_view(x, y)
        cell = obs.cell(x, y)
        if cell is None:
            return dict(x=x, y=y, visible=False, unknown=True)
        built = placement.constructed(obs, x, y) if cell['phase'] == 'solid' else False
        return dict(x=x, y=y, visible=True, cell=dict(cell, constructed=built),
                    occupantsKnown=obs.entities is not None and (x, y) not in obs.partial_cells,
                    occupants=None if obs.entities is None else [self._clip(e) for e in obs.at(x, y)],
                    orders=[self._order_out(o) for o in self._orders.values()
                            if (o['x'], o['y']) == (x, y)])

    def _tool_inspect_building(self, x, y):
        tile = self._tool_inspect_tile(x, y)
        if not tile['visible']:
            return tile
        found = tile['occupants']
        return dict(x=x, y=y, visible=True, occupantsKnown=tile['occupantsKnown'],
                    buildings=None if found is None else
                    [e for e in found if e['kind'] in ('building', 'blueprint', 'feature')])

    def _tool_inspect_duplicant(self, name=None):
        obs = self._observe()
        if obs.entities is None or 'duplicant' in obs.not_recorded:
            return dict(known=False, duplicants=None)
        found = [dict(name=e['id'], cell=e['cells'][0],
                      **(e.get('status') or dict.fromkeys(DUPLICANT_STATUS)))
                 for e in self._entities_in_view()
                 if e['kind'] == 'duplicant' and name in (None, e['id'])]
        if name is not None and not found:
            raise ToolError('not_in_view', 'No duplicant with that name is in view. They may be '
                                           'elsewhere or may not exist.')
        return dict(known=True, scope='current view only', duplicants=found)

    def _tool_get_resources(self):
        obs, panel = self._observe(), self._obs.colony_resources
        loose = None
        if obs.entities is not None and 'resource' not in obs.not_recorded:
            loose = {}
            for e in self._entities_in_view():
                if e['kind'] == 'resource':
                    entry = loose.setdefault(e['id'], dict(stacks=0, kg=0))
                    entry['stacks'] += 1
                    known = entry['kg'] is not None and e.get('massKg') is not None
                    entry['kg'] = round(entry['kg'] + e['massKg'], 3) if known else None
            loose = dict(sorted(loose.items()))
        held = {}
        for order in self._active():
            if order['type'] in BUILDS:
                name = order['material'] or 'unspecified'
                held[name] = held.get(name, 0) + BUILDS[order['type']]['massKg']
        return dict(colony=dict(known=False) if panel is None else dict(known=True, kg=panel),
                    looseInView=loose, heldByOpenOrdersKg=held,
                    note='Container contents are never listed. Loose stacks may be out of reach.')

    def _tool_get_alerts(self):
        obs = self._observe()
        badges = None
        if obs.entities is not None:
            badges = [{k: e.get(k) for k in ('kind', 'id', 'badge', 'cells', 'reading')}
                      for e in self._entities_in_view() if e.get('badge')]
        return dict(notifications=dict(known=False) if obs.alerts is None else
                    dict(known=True, items=obs.alerts), badgesInView=badges,
                    blockedOrders=[self._order_out(o) for o in self._active() if o['blocked']])

    # ---- tools: orders

    def _tool_place_orders(self, orders, dryRun=False, expectedRevision=None):
        obs = self._observe()
        if expectedRevision and expectedRevision != self.revision():
            raise ToolError('stale_revision', 'The state changed. Look again before ordering.',
                            revision=self.revision())
        if obs.paused is not True:
            raise ToolError('not_paused', 'Orders need a state that is known to be paused.')
        decisions = placement.check_orders(obs, self._viewport, self._active(), orders,
                                           self.backend.capabilities)
        results, accepted = [], []
        for i, (item, decision) in enumerate(zip(orders, decisions)):
            row = dict(index=i, type=item['type'], x=item['x'], y=item['y'],
                       status='valid' if decision['ok'] else 'skipped')
            row.update({k: v for k, v in decision.items() if k != 'ok' and v})
            results.append(row)
            if decision['ok'] and not dryRun:
                row['orderId'] = f'o{self._next_order}'
                self._next_order += 1
                accepted.append((row, Order(row['orderId'], item['type'], item['x'], item['y'],
                                            decision['material'])))
        notes = self._dispatch(accepted) if accepted else []
        gaps = sorted(set(obs.not_recorded) & {'plant', 'feature'})
        if gaps and any(r['type'] in BUILDS and r['status'] != 'skipped' for r in results):
            notes.append(dict(code='occupants_not_recorded', kinds=gaps,
                              message='This source does not record these, so a cell may be occupied.'))
        if not dryRun:
            self._log('place_orders', dict(orders=orders))
        summary = {}
        for row in results:
            summary[row['status']] = summary.get(row['status'], 0) + 1
        return dict(dryRun=dryRun, summary=summary, results=results, batchWarnings=notes,
                    revision=self.revision(),
                    note='Checked only. Nothing was placed.' if dryRun else
                         'These are plans. Only get_orders shows completion.')

    def _dispatch(self, accepted):
        """Send checked orders once. A failure leaves them unconfirmed and is never retried."""
        notes, receipts = [], {}
        try:
            for receipt in self.backend.submit([order for _, order in accepted]):
                receipts.setdefault(receipt.order_id, receipt)
        except Exception as error:
            traceback.print_exc(file=sys.stderr)
            notes.append(self._failure('dispatch_failed', 'The source failed while placing. Some orders '
                                       'may exist. Inspect the cells before trying again.', error))
        for row, order in accepted:
            receipt = receipts.get(order.order_id)
            if receipt and receipt.status == 'rejected':
                del row['orderId']
                row.update(status='skipped', reason=receipt.reason or 'rejected_by_source',
                           message=receipt.message or 'The source refused this order.')
                continue
            self._orders[order.order_id] = dict(
                id=order.order_id, type=order.type, x=order.x, y=order.y, material=order.material,
                state='planned' if receipt and receipt.status == 'planned' else 'unconfirmed',
                evidence=None, blocked=None)
            if receipt and receipt.message:
                row['message'] = receipt.message
        self._observe_after(notes)
        for row, order in accepted:
            if order.order_id in self._orders:
                row['status'] = self._orders[order.order_id]['state']
        return notes

    def _tool_get_orders(self, state=None):
        notes = []
        self._observe_after(notes)
        out = dict(counts=self._counts(), orders=[
            self._order_out(o) for o in self._orders.values() if state in (None, o['state'])])
        return dict(out, warnings=notes) if notes else out

    def _tool_cancel_orders(self, orderIds):
        self._observe()
        if 'cancel' not in self.backend.capabilities:
            raise ToolError('not_supported', 'This source cannot cancel orders.')
        rows, open_ids = {}, []
        for key in orderIds:
            order = self._orders.get(key)
            if order and order['state'] not in DONE:
                rows[key] = None
                if key not in open_ids:
                    open_ids.append(key)
            else:
                rows.setdefault(key, dict(orderId=key, status='skipped', reason='unknown_order'
                                          if order is None else 'already_' + order['state']))
        notes = []
        receipts = {r.order_id: r for r in self.backend.cancel(open_ids)} if open_ids else {}
        for key in open_ids:
            if key in receipts and receipts[key].status == 'cancelled':
                self._orders[key].update(state='cancelled', blocked=None)
        self._observe_after(notes)
        for key in open_ids:
            order = self._orders[key]
            order['evidence'] = None if notes else self._evidence(order)
            if order['state'] == 'cancelled' and order['evidence'] in ('blueprint', 'marked'):
                order['state'] = 'unverified'     # still there, whatever the source said
            rows[key] = dict(orderId=key, status=order['state'] if order['state'] in
                             ('cancelled', 'unverified') else 'not_cancelled')
            if key in receipts and receipts[key].reason:
                rows[key]['reason'] = receipts[key].reason
        self._log('cancel_orders', dict(orderIds=orderIds))
        return dict(results=list(rows.values()), batchWarnings=notes, counts=self._counts(),
                    revision=self.revision())

    # ---- tools: time and replay

    def _tool_pause(self):
        paused = self.backend.pause()
        self._observe()
        self._log('pause', {})
        return dict(paused=paused, clock=self._clock())

    def _tool_advance_time(self, seconds, until='time'):
        self._observe()
        if 'advance' not in self.backend.capabilities:
            raise ToolError('time_not_available', 'This source cannot run time, so orders stay plans.')
        before = self._clock()
        outcome = self.backend.advance(seconds, until)
        obs = self._observe()
        self._log('advance_time', dict(seconds=seconds, until=until))
        events = [{k: e[k] for k in EVENT_FIELDS if e.get(k) is not None} for e in outcome['events']
                  if not e.get('cell') or obs.cell(*e['cell']) is not None]
        return dict(elapsedSeconds=outcome['elapsedSeconds'], stopReason=outcome['stopReason'],
                    paused=obs.paused, clockBefore=before, clock=self._clock(),
                    events=events[-MAX_EVENTS:], earlierEventsOmitted=max(0, len(events) - MAX_EVENTS),
                    orders=self._counts(), revision=self.revision())

    def _tool_reset(self):
        if 'reset' not in self.backend.capabilities:
            raise ToolError('not_supported', 'This source cannot be reset.')
        self.backend.reset()
        self.episode += 1
        self._start()
        return dict(reset=True, episode=self.episode, revision=self.revision(),
                    viewport=self._viewport.as_dict())

    def _tool_get_journal(self, fromSeq=1):
        first = self._journal[0]['seq'] if self._journal else 1
        return dict(episode=self.episode, total=self._journal_seq, complete=first <= fromSeq,
                    entries=[e for e in self._journal if e['seq'] >= fromSeq])
