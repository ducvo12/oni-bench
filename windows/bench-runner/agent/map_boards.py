"""The boards of get_map, from one snapshot of the visible cells. The contract is research/mcp-design.md.

The game side (game/MapReader.cs) has already left out everything the player cannot see. This module never asks for more: it validates
a request, assigns the run's short IDs to the records it returns, and draws. It reads no files except docs/materials.csv,
which game/build.ps1 copies from research/.
"""
import csv
from decimal import Decimal, ROUND_FLOOR, ROUND_HALF_UP
from pathlib import Path

NETS = dict(power='wires', liquid='pipes', gas='pipes', conveyor='rails', automation='wires')
STATES = dict(power='load', liquid='contents', gas='contents', conveyor='contents', automation='signals')
DEFAULTS = ['structures', 'fluids', 'entities', 'orders', 'debris']
CATEGORIES = ['metal', 'mineral', 'filtration_medium', 'consumable_ore', 'organic', 'cultivable_soil', 'liquefiable', 'gas', 'liquid', 'miscellaneous']
GROUPS = dict(defaults=DEFAULTS, **{net: [f'{net}.{NETS[net]}', f'{net}.orders', f'{net}.{STATES[net]}'] for net in NETS},
              germs=['germs.types', 'germs.density'], priorities=['priorities.buildings', 'priorities.orders'])
MAX_W, MAX_H, FAR = 80, 60, 9999999
OUTSIDE, FOG = '~', '?'


class Refused(ValueError):
    """The request is invalid. The text is shown to the agent, so it says nothing about the game."""


def dictionary(path=Path(__file__).resolve().parents[1] / 'docs/materials.csv'):
    """{category: {element ID: letter}}"""
    with open(path, encoding='utf-8-sig', newline='') as file:
        rows = list(csv.DictReader(file))
    return {c: {r['element_id']: r[title] for r in rows if r[title]} for c, title in zip(CATEGORIES, list(rows[0])[5:])}


MATERIALS = dictionary()


# ---- the request

def boards_available(radiation):
    """Every individual board this run can return."""
    return [*DEFAULTS, 'oxygen', 'temperature', *GROUPS['priorities'], *('materials.' + c for c in CATEGORIES), 'rooms',
            *(b for net in NETS for b in GROUPS[net]), *GROUPS['germs'], 'light', 'decor', 'farming', *['radiation'] * bool(radiation)]


def selectors(available):
    return [*(g for g, boards in GROUPS.items() if set(boards) <= set(available)), *available]


def choose(overlays, available):
    if not isinstance(overlays, list) or not overlays:
        raise Refused('overlays must be a list with at least one selector. Omit it for the five default boards.')
    known, chosen = selectors(available), []
    for name in overlays:
        if name == 'materials':
            raise Refused('"materials" needs a category, for example "materials.metal".')
        if not isinstance(name, str) or name not in known:
            raise Refused(f'overlays: {str(name)[:60]!r} is not an available selector.')
        chosen += [b for b in GROUPS.get(name, [name]) if b not in chosen]
    return chosen


def settle(world, views, given, available):
    """The world, viewport and boards of a request over the current world and the saved {world: viewport}. Changes nothing.
    x and y are None in a world without a saved viewport, until the game has said where its revealed cells are."""
    if not isinstance(given, dict):
        raise Refused('The arguments must be an object.')
    world = given.get('world', world)
    if type(world) is not int:
        raise Refused('world must be an integer.')
    unknown = sorted(set(given) - {'world', 'x', 'y', 'w', 'h', 'anchor', 'overlays'})
    if unknown:
        raise Refused(f'Unknown parameter {unknown[0][:60]!r}.')
    view = dict(views.get(str(world), dict(x=None, y=None, w=MAX_W, h=MAX_H, anchor='center')))
    for pair in ('x', 'y'), ('w', 'h'):
        missing = [k for k in pair if k not in given]
        if len(missing) == 1:
            raise Refused(f'{pair[0]} and {pair[1]} must be given together: {missing[0]} is missing.')
        for key in pair:
            if not missing:
                low, high = (-FAR, FAR) if key in 'xy' else (1, MAX_W if key == 'w' else MAX_H)
                if type(given[key]) is not int or not low <= given[key] <= high:
                    raise Refused(f'{key} must be an integer from {low} to {high}.')
                view[key] = given[key]
    if 'anchor' in given:
        if given['anchor'] not in ('center', 'bottom_left'):
            raise Refused('anchor must be "center" or "bottom_left".')
        view['anchor'] = given['anchor']
    return world, view, choose(given['overlays'], available) if 'overlays' in given else [b for b in DEFAULTS if b in available]


def corner(view):
    """The left column and the bottom row."""
    if view['anchor'] == 'center':
        return view['x'] - view['w'] // 2, view['y'] - view['h'] // 2
    return view['x'], view['y']


def ruled(rows, left, bottom):
    """The grid with one X ruler above it and right-aligned Y labels."""
    w, h = len(rows[0]), len(rows)
    labels = [str(bottom + h - 1 - i) for i in range(h)]
    margin = max(map(len, labels))
    first, last = str(left), str(left + w - 1)
    if w == 1:
        ruler = first
    elif len(first) + 1 + len(last) > w:
        ruler = f'{first}–{last}'
    else:
        ruler, end = first, w - len(last)
        for column in range(1, w):
            text = str(left + column)
            if (left + column) % 10 == 0 and column > len(ruler) and column + len(text) < end:
                ruler = ruler.ljust(column) + text
        ruler = ruler.ljust(end) + last
    return [' ' * (margin + 1) + ruler, *(f'{label:>{margin}} {row}' for label, row in zip(labels, rows))]


# ---- numbers as the game shows them

def number(value):
    value = Decimal(value)
    return int(value) if value == value.to_integral_value() else float(value)


def rounded(value, step, how=ROUND_HALF_UP):
    step = Decimal(step)
    return (Decimal(repr(value) if isinstance(value, float) else value) / step).quantize(Decimal(1), how) * step


def shown_mass(kg):
    size = abs(kg)
    if size < Decimal('0.000005'):
        return number(rounded(kg, '0.000000001', ROUND_FLOOR))
    return number(rounded(kg, '0.0000001' if size < Decimal('0.005') else '0.0001' if size < 5 else '0.1' if size < 5000 else '100'))


def shown_plain(value):
    """Whole from 10 on, else up to two decimals: calories and rads."""
    value = Decimal(repr(value) if isinstance(value, float) else value)
    return number(rounded(value, '1' if abs(value) >= 10 else '0.01'))


def shown_kcal(kcal):
    return shown_plain(kcal) if abs(kcal) >= 1 else number(Decimal(repr(shown_plain(kcal * 1000))) / 1000)


def shown_watts(watts):
    return number(rounded(watts, '0.01' if abs(watts) <= 1000 else '10'))


def shown_kilojoules(joules):
    size = abs(joules)
    return number(rounded(joules, '0.1' if size <= 1000 else '100' if size <= 1000000 else '100000') / 1000)


# ---- the symbols

TERRAIN = ['metal', 'mineral', 'filtration medium', 'consumable ore', 'organic', 'cultivable soil', 'liquefiable', 'miscellaneous', 'uncategorized solid']
# A name of the game stands here as the player reads it. What is only a group of these boards has small letters.
BUILDINGS = dict(T='tile', I='Insulated Tile', A='Airflow Tile', M='Mesh Tile', G='Window Tile', L='ladder', D='door', S='storage', B='other base',
                 O='oxygen', P='power', F='furniture', K='food', W='plumbing', V='Ventilation', R='refinement', H='Ventilation', E='medicine', N='Operations',
                 U='utilities', C='automation', J='shipping', X='rocketry', Y='radiation', Z='uncategorized')
PLANTS = dict(a='Arbor Tree', b='Bristle Blossom', c='Swamp Chard', d='Dusk Cap', e='decorative plant', f='Oxyfern', g='Grubfruit Plant', h='Hexalent',
              i='Pincha Pepperplant', j='Bog Bucket', k='Buried Muckroot', l='Balm Lily', m='Mealwood', n='Nosh Sprout', o='Buddy Bud',
              p='Spindly Grubfruit Plant', r='Thimble Reed', s='Sleet Wheat', t='Saturn Critter Trap', u='Gas Grass', v='Dasha Saltvine',
              w='Wheezewort', y='Waterweed', z='Sporechid')
PLANT_IDS = dict(ForestTree='a', ForestTreeBranch='a', PrickleFlower='b', SwampForagePlantPlanted='c', MushroomPlant='d', PrickleGrass='e',
                 LeafyPlant='e', CactusPlant='e', Cylindrica='e', WineCups='e', ToePlant='e', Oxyfern='f', SuperWormPlant='g',
                 ForestForagePlantPlanted='h', SpiceVine='i', SwampHarvestPlant='j', BasicForagePlantPlanted='k', SwampLily='l',
                 BasicSingleHarvestPlant='m', BeanPlant='n', BulbPlant='o', WormPlant='p', BasicFabricPlant='r', ColdWheat='s',
                 CritterTrapPlant='t', GasGrass='u', SaltPlant='v', ColdBreather='w', SeaLettuce='y', EvilFlower='z')
GAS_IDS = dict(Oxygen='o', ContaminatedOxygen='p', CarbonDioxide='c', Hydrogen='h', Methane='n', ChlorineGas='l', Steam='s', SourGas='y',
               EthanolGas='e', RockGas='r', Fallout='f')
LIQUID_IDS = dict(Water='W', DirtyWater='P', SaltWater='S', Brine='B', CrudeOil='O', Petroleum='E', Naphtha='N', Ethanol='A', Magma='M',
                  MoltenGlass='G', LiquidSulfur='T', LiquidHydrogen='H', LiquidOxygen='L', LiquidCarbonDioxide='C', Chlorine='K', LiquidMethane='Y',
                  NuclearWaste='U', ViscoGel='V', SuperCoolant='Q')
FLUIDS = dict(o='Oxygen', p='Polluted Oxygen', c='Carbon Dioxide', h='Hydrogen Gas', n='Natural Gas', l='Chlorine Gas', s='Steam', y='Sour Gas', e='Ethanol Gas',
              r='Rock Gas', f='Nuclear Fallout', m='metal vapor', x='other gas', W='Water', P='Polluted Water', S='Salt Water', B='Brine', O='Crude Oil',
              E='Petroleum', N='Liquid Naphtha', A='Ethanol', M='Magma', G='Molten Glass', T='Liquid Sulfur', R='molten metal', H='Liquid Hydrogen',
              L='Liquid Oxygen', C='Liquid Carbon Dioxide', K='Liquid Chlorine', Y='Liquid Methane', U='Liquid Nuclear Waste', V='Visco-Gel Fluid', Q='Super Coolant',
              X='other liquid')
ORDERS = dict(dig='X', deconstruct='D', sweep='S', move_to='V', mop='M', harvest='H', uproot='U', wrangle='W', attack='A', disinfect='I', empty_pipe='E', configure='C')
ACTIONS = {s: action.replace('_', ' ') for action, s in ORDERS.items()}
DEBRIS = dict(F='food', S='seeds', E='eggs', M='manufactured item', C='clothing or equipment', B='bottled liquid or gas', X='other item')
CARGO = dict(r='metal ore', R='refined metal', m='mineral', f='filtration medium', c='consumable ore', o='organic', s='soil', F='food', S='seeds',
             E='eggs', P='plastic', I='industrial ingredient', X='other item')
GERMS = dict(F='Food Poisoning', S='Slimelung', Z='Zombie Spores', P='Floral Scent', R='Radioactive Contamination', X='other germs')
ROOMS = {'Barracks': 'B', 'Bedroom': 'U', 'Private Bedroom': 'P', 'Latrine': 'L', 'PlumbedBathroom': 'W', 'MessHall': 'M', 'GreatHall': 'G',
         'BanquetHall': 'Q', 'Kitchen': 'K', 'MassageClinic': 'C', 'Hospital': 'H', 'PowerPlant': 'E', 'Farm': 'F', 'CreaturePen': 'S',
         'Laboratory': 'A', 'RecRoom': 'R', 'Park': 'D', 'NatureReserve': 'N', 'MachineShop': 'T'}
ROOM_NAMES = dict(B='Barracks', U='Luxury Barracks', P='Private Bedroom', L='Latrine', W='Washroom', M='Mess Hall', G='Great Hall', Q='Banquet Hall',
                  K='Kitchen', C='Massage Clinic', H='Hospital', E='Power Plant', F='Greenhouse', S='Stable', A='Laboratory', R='Recreation Room',
                  D='Park', N='Nature Reserve', T='Machine Shop')
OXYGEN = {'3': 'Very Breathable', '2': 'Breathable', '1': 'Barely Breathable', '0': 'Unbreathable'}
FARMING = dict({str(n): f'{n}0–{n}9% grown' for n in range(1, 10)}, **{'0': '0–9% grown'}, W='wilted', S='Halted Growth', H='harvest ready', A='healthy, no harvest')


def bands(symbols, lows, unit):
    """[(lowest value, symbol, meaning)]"""
    ends = [*lows[1:], None]
    return [(low, s, f'{low} to below {end} {unit}' if end is not None else f'{low} {unit} or more') for s, low, end in zip(symbols, lows, ends)]


TEMPERATURE = [(-10 ** 9, '0', 'below -100 °C'), *bands('123456789ABC', [-100, -20, 0, 10, 20, 30, 40, 75, 100, 200, 500, 1000], '°C')]
LIGHT = [(0, '0', 'dark'), *bands('123456789A', [1, 100, 500, 1000, 2000, 5000, 10000, 20000, 50000, 100000], 'lux')]
RADIATION = [(0, '0', 'none'), (Decimal('0.0000001'), '1', 'above 0 to below 25 rads per cycle'),
             *bands('23456789A', [25, 50, 100, 200, 500, 1000, 2000, 5000, 10000], 'rads per cycle')]
DECOR = [(0, '', ''), *bands('abcde', [1, 30, 60, 90, 120], 'decor')]


def band(table, value):
    return next((s, label) for low, s, label in reversed(table) if value >= low)


# Lines by their connected sides, 1 left, 2 right, 4 up, 8 down.
LIGHT_LINE = dict(zip([0, 1, 2, 4, 8, 3, 12, 10, 9, 6, 5, 14, 13, 11, 7, 15], '•╴╶╵╷─│┌┐└┘├┤┬┴┼'))
HEAVY_LINE = dict(zip([0, 1, 2, 4, 8, 3, 12, 10, 9, 6, 5, 14, 13, 11, 7, 15], '•╸╺╹╻━┃┏┓┗┛┣┫┳┻╋'))
DOUBLE_LINE = {**LIGHT_LINE, **dict(zip([3, 12, 10, 9, 6, 5, 14, 13, 11, 7, 15], '═║╔╗╚╝╠╣╦╩╬'))}
DASHED_LINE, DASHED_HEAVY_LINE = {**LIGHT_LINE, 3: '╌', 12: '╎'}, {**HEAVY_LINE, 3: '╍', 12: '╏'}
LINES = dict(
    power=dict(Wire=(DASHED_LINE, 'Wire'), WireRefined=(LIGHT_LINE, 'Conductive Wire'), WireRubber=(DOUBLE_LINE, 'Insulated Conductive Wire'),
               HighWattageWire=(DASHED_HEAVY_LINE, 'Heavi-Watt Wire'), WireRefinedHighWattage=(HEAVY_LINE, 'Heavi-Watt Conductive Wire')),
    liquid=dict(LiquidConduit=(LIGHT_LINE, 'Liquid Pipe'), InsulatedLiquidConduit=(HEAVY_LINE, 'Insulated Liquid Pipe'), LiquidConduitRadiant=(DOUBLE_LINE, 'Radiant Liquid Pipe')),
    gas=dict(GasConduit=(LIGHT_LINE, 'Gas Pipe'), InsulatedGasConduit=(HEAVY_LINE, 'Insulated Gas Pipe'), GasConduitRadiant=(DOUBLE_LINE, 'Radiant Gas Pipe')),
    conveyor=dict(SolidConduit=(LIGHT_LINE, 'Conveyor Rail')),
    automation=dict(LogicWire=(LIGHT_LINE, 'Automation Wire'), LogicRibbon=(HEAVY_LINE, 'Automation Ribbon')))
SIDES = 'LRUD'
ARROWS = dict(input='▷△◁▽', output='▶▲◀▼')         # right, up, left, down
MARKS = dict(input='○', output='●', bidirectional='■')
PORTS = {'○': 'building input', '●': 'building output', '■': 'building input and output', '◆': 'bridge end',
         **{c: 'bridge input' for c in ARROWS['input']}, **{c: 'bridge output' for c in ARROWS['output']}}
SEGMENT, BUILDING, ORDER = ['id', 'type', 'x', 'y', 'links'], ['id', 'type', 'x', 'y', 'w', 'h'], ['id', 'action', 'target', 'x', 'y', 'w', 'h', 'priority']


def line_label(net, glyph):
    names = [name for table, name in LINES[net].values() if glyph in table.values()]
    return ' or '.join(names) + (', no visible connection' if glyph == '•' else '')


class Ids:
    """One number per individual object or order for the whole run, given when it is first returned."""

    def __init__(self, known, after):
        self.known, self.last = dict(known), after

    def number(self, items):
        """items: records whose rows are being returned. New ones are numbered in reading order."""
        fresh = {i['key']: i for i in items if i['key'] not in self.known}
        for key in sorted(fresh, key=lambda k: (fresh[k].get('at', [fresh[k].get('cell')])[0], len(k), k)):
            self.last += 1
            self.known[key] = self.last

    def give(self, keys):
        """Numbers for records without a place, in the order of the table."""
        for key in keys:
            if key not in self.known:
                self.last += 1
                self.known[key] = self.last

    def __getitem__(self, item):
        return self.known[item['key']]


class Map:
    def __init__(self, view, snapshot, ids):
        self.w, self.h, self.ids = view['w'], view['h'], ids
        self.left, self.bottom = corner(view)
        self.cells, self.elements = snapshot['cells'], snapshot['elements']
        if len(self.cells) != self.w * self.h:
            raise ValueError('the snapshot has another size')
        self.of = {kind: [o for o in snapshot['objects'] if o['kind'] == kind]
                   for kind in ('building', 'order', 'plant', 'entity', 'debris', 'segment', 'bridge', 'port')}
        self.seen = {i for i, c in enumerate(self.cells) if isinstance(c, dict)}
        if any(i not in self.seen for o in snapshot['objects'] for i in o.get('at', [o.get('cell')])):
            raise ValueError('a record outside the visible cells')
        self.solid = {i for b in self.of['building'] if b['solid'] for i in b['at']}

    # ---- helpers

    def xy(self, i):
        return [self.left + i % self.w, self.bottom + self.h - 1 - i // self.w]

    def by_cell(self, items):
        out = {}
        for item in items:
            for i in item['at']:
                out.setdefault(i, []).append(item)
        return out

    def rows(self, items, row):
        """One row per record, in reading order and then by ID."""
        self.ids.number(items)
        return [row(o) for o in sorted(items, key=lambda o: (o['at'][0], self.ids[o]))]

    def board(self, name, draw, labels, empty, tables=()):
        """draw: {visible cell: symbol}. empty: the meaning of a dot."""
        flat = ''.join(c if isinstance(c, str) else draw.get(i, '.') for i, c in enumerate(self.cells))
        meaning = {OUTSIDE: 'outside the world', FOG: 'fog', '.': empty, **labels}
        out = dict(name=name, grid=ruled([flat[i:i + self.w] for i in range(0, len(flat), self.w)], self.left, self.bottom),
                   legend={s: meaning[s] for s in dict.fromkeys(flat)})
        for table, fields, rows in tables:
            if rows:
                out[table] = dict(fields=fields, rows=rows)
        return out

    def draw(self, name):
        head, _, tail = name.partition('.')
        if head in NETS:
            return getattr(self, dict({NETS[head]: 'lines', 'orders': 'lines', 'load': 'load', 'contents': 'contents', 'signals': 'signals'})[tail])(name)
        return getattr(self, head)(name)

    def digit(self, element):
        filters = self.elements[element]['filters']
        return next((str(n + 1) for n in range(7) if n in filters), '8' if 9 in filters else '9')

    def fluid(self, element):
        e = self.elements[element]
        if e['state'] == 'Gas':
            return GAS_IDS.get(element) or ('m' if 0 in e['filters'] else 'x')
        return LIQUID_IDS.get(element) or ('R' if 0 in e['filters'] else 'X')

    def grouped(self, symbols, found):
        """Exact names behind the symbols that stand for several fluids. found: {cell: element}"""
        return 'fluids', ['x', 'y', 'type'], [[*self.xy(i), self.elements[found[i]]['name']] for i in sorted(found) if symbols[i] in 'mxRX']

    # ---- the five defaults

    def structures(self, name):
        draw, labels = {}, {str(n + 1): text for n, text in enumerate(TERRAIN)}
        buildings, plants = [b for b in self.of['building'] if not b['utility']], self.of['plant']
        for i in self.seen:
            if self.elements[self.cells[i]['element']]['state'] == 'Solid':
                draw[i] = self.digit(self.cells[i]['element'])
        tables = [('buildings', BUILDING, self.rows(buildings, lambda b: [self.ids[b], b['type'], *b['rect']])),
                  ('plants', ['id', 'species', 'x', 'y', 'w', 'h', 'wild'], self.rows(plants, lambda p: [self.ids[p], p['type'], *p['rect'], p['wild']]))]

        def over(b):        # the last one drawn stays: walls behind, then plants, then buildings
            return b.get('layer', 0), b['type'], self.ids[b]
        for group in [b for b in buildings if b['backwall']], plants, [b for b in buildings if not b['backwall']]:
            for thing in sorted(group, key=over, reverse=True):
                symbol = thing['symbol'] if thing['kind'] == 'building' else PLANT_IDS.get(thing['prefab'], '@')
                draw.update({i: symbol for i in thing['at']})
        return self.board(name, draw, {**labels, **BUILDINGS, **PLANTS, '@': 'plant without an assigned letter'}, 'empty', tables)

    def fluids(self, name):
        draw, found = {}, {}
        for i in self.seen:
            element = self.cells[i]['element']
            state = self.elements[element]['state']
            if state in ('Gas', 'Liquid'):
                draw[i], found[i] = self.fluid(element), element
            elif state == 'Vacuum':
                draw[i] = '_'
        return self.board(name, draw, {**FLUIDS, '_': 'vacuum'}, 'solid', [self.grouped(draw, found)])

    def entities(self, name):
        draw, types = {}, {}
        for i, here in self.by_cell(self.of['entity']).items():
            draw[i] = here[0]['initial'] if len(here) == 1 else '*'
            if len(here) == 1:
                types.setdefault(draw[i], set()).add(here[0]['type'])
        labels = {'*': 'multiple entities'}
        for symbol, names in types.items():
            critters = names - {'Duplicant'}
            labels[symbol] = 'duplicant' if not critters else next(iter(names)) if len(names) == 1 else \
                'duplicant or critter' if len(critters) < len(names) else 'critter'
        return self.board(name, draw, labels, 'empty', [('entities', ['id', 'type', 'name', 'x', 'y'], self.rows(
            self.of['entity'], lambda e: [self.ids[e], e['type'], e['name'], *self.xy(e['at'][0])]))])

    def order_rows(self, orders):
        return self.rows(orders, lambda o: [self.ids[o], o['action'], o['type'], *o['rect'], o['priority']])

    def orders(self, name):
        orders = [o for o in self.of['order'] if not o['utility']]
        draw = {i: '*' if len(here) > 1 else ORDERS.get(here[0]['action']) or here[0]['symbol'].lower() for i, here in self.by_cell(orders).items()}
        labels = {**{s.lower(): 'planned ' + text for s, text in BUILDINGS.items()}, **ACTIONS, '*': 'multiple orders'}
        return self.board(name, draw, labels, 'no order', [('orders', ORDER, self.order_rows(orders))])

    def piles(self):
        """{cell: {item type: its piles there}}"""
        out = {}
        for d in self.of['debris']:
            out.setdefault(d['at'][0], {}).setdefault(d['prefab'], []).append(d)
        return out

    def debris(self, name):
        draw, rows = {}, []
        for i, types in sorted(self.piles().items()):
            draw[i] = '*'
            for _, piles in sorted(types.items()):
                if len(types) == 1:
                    draw[i] = piles[0]['symbol'] or self.digit(piles[0]['element'])

                def total(key):
                    return None if piles[0][key] is None else sum(Decimal(repr(p[key])) for p in piles)
                kcal = total('kcal')
                rows.append([*self.xy(i), piles[0]['type'], shown_mass(total('kg')), None if piles[0]['count'] is None else int(total('count')),
                             None if kcal is None else shown_kcal(kcal)])
        labels = {**{str(n + 1): text for n, text in enumerate(TERRAIN)}, **DEBRIS, '*': 'multiple item types'}
        return self.board(name, draw, labels, 'empty', [('debris', ['x', 'y', 'type', 'kg', 'count', 'kcal'], rows)])

    # ---- one reading per cell

    def scale(self, name, reading, table, empty='empty'):
        draw, labels = {}, {}
        for i in self.seen:
            value = reading(self.cells[i])
            if value is not None:
                draw[i], labels[draw[i]] = band(table, value)
        return self.board(name, draw, labels, empty)

    def oxygen(self, name):
        return self.board(name, {i: self.cells[i]['air'] for i in self.seen}, OXYGEN, 'vacuum, solid or liquid')

    def temperature(self, name):
        return self.scale(name, lambda c: None if self.elements[c['element']]['state'] == 'Vacuum' else rounded(c['temperature'], '0.1'), TEMPERATURE, 'vacuum')

    def light(self, name):
        return self.scale(name, lambda c: c['light'], LIGHT)

    def radiation(self, name):
        return self.scale(name, lambda c: Decimal(repr(shown_plain(c['radiation']))), RADIATION)

    def decor(self, name):
        draw, labels = {}, {'0': 'neutral'}
        for i in self.seen:
            value = int(rounded(self.cells[i]['decor'], '1'))
            symbol, text = band(DECOR, abs(value))
            draw[i] = '0' if value == 0 else symbol.upper() if value > 0 else symbol
            if value:
                labels[draw[i]] = ('+' if value > 0 else '-') + text.replace('below ', 'below +' if value > 0 else 'above -') if ' to ' in text else \
                    '+120 decor or more' if value > 0 else '-120 decor or less'
        return self.board(name, draw, labels, 'empty')

    def rooms(self, name):
        named = {i: self.cells[i]['room'] for i in self.seen if self.cells[i]['room'] not in (None, 'Neutral')}
        return self.board(name, {i: ROOMS.get(room, '@') for i, room in named.items()}, {**ROOM_NAMES, '@': 'other room type'}, 'no specialized room')

    def farming(self, name):
        draw = {}
        for plant in sorted(self.of['plant'], key=lambda p: (p['type'], len(p['key']), p['key']), reverse=True):
            draw.update({i: plant['farm'] for i in plant['at']})
        return self.board(name, draw, FARMING, 'no plant')

    # ---- priorities, materials and germs

    def priorities(self, name):
        kind = name.split('.')[1]
        items = self.of['order'] if kind == 'orders' else [b for b in self.of['building'] if b['priority'] is not None]
        draw, crowded = {}, {}
        for i, here in self.by_cell(items).items():
            if len(here) > 1:
                draw[i] = '*'
                crowded.update({o['key']: o for o in here})
            elif here[0]['priority'] is not None:
                draw[i] = str(here[0]['priority'])
        labels = {**{str(n): f'priority {n}' for n in range(1, 10)}, '!': 'Yellow Alert', '*': 'multiple ' + kind}
        crowded = list(crowded.values())
        table = ('orders', ORDER, self.order_rows(crowded)) if kind == 'orders' else \
            ('buildings', [*BUILDING, 'priority'], self.rows(crowded, lambda b: [self.ids[b], b['type'], *b['rect'], b['priority']]))
        return self.board(name, draw, labels, 'none' if kind == 'buildings' else 'no order, or no priority', [table])

    def sources(self, i, here):
        """[(kind, element ID)] of everything in a visible cell that is made of something."""
        element, out = self.cells[i]['element'], []
        state = self.elements[element]['state']
        if state in ('Gas', 'Liquid') or state == 'Solid' and i not in self.solid:
            out.append(('terrain' if state == 'Solid' else state.lower(), element))
        out += sorted(('building', b['element']) for b in here['building'].get(i, []) if b['element'])
        return out + sorted(('debris', piles[0]['element']) for piles in here['debris'].get(i, {}).values())

    def materials(self, name):
        category = name.split('.')[1]
        letters, column = MATERIALS[category], CATEGORIES.index(category)
        here = dict(building=self.by_cell(self.of['building']), debris=self.piles())
        draw, labels, rows = {}, {'*': 'multiple sources', '@': 'material without an assigned letter'}, []
        for i in sorted(self.seen):
            found = [(kind, e) for kind, e in self.sources(i, here) if column in self.elements[e]['filters']]
            if found:
                draw[i] = '*' if len(found) > 1 else letters.get(found[0][1], '@')
                if draw[i] in '*@':
                    rows += [[*self.xy(i), kind, self.elements[e]['name']] for kind, e in found]
                else:
                    labels[draw[i]] = self.elements[found[0][1]]['name']
        return self.board(name, draw, labels, 'no match', [('materials', ['x', 'y', 'source', 'material'], rows)])

    def germs(self, name):
        found = {}
        for i in self.seen:
            cell = self.cells[i]
            if cell['germ'] and i not in self.solid:
                state = self.elements[cell['element']]['state']
                found.setdefault(i, []).append(('terrain' if state == 'Solid' else state.lower(), None, cell['germ']))
        for kind in 'building', 'plant', 'entity':
            for i, things in self.by_cell(self.of[kind]).items():
                found.setdefault(i, []).extend((kind, o, o['germ']) for o in things if o['germ'])
        for i, types in self.piles().items():
            for _, piles in sorted(types.items()):
                counts = {}
                for germ in (p['germ'] for p in piles if p['germ']):
                    counts.setdefault(germ['name'], dict(germ, count=0))['count'] += germ['count']
                found.setdefault(i, []).extend(('debris', None, g) for g in counts.values())
        draw, listed = {}, {}
        for i, here in found.items():
            if not here:
                continue
            germ = here[0][2]
            draw[i] = '*' if len(here) > 1 else germ['symbol'] if name == 'germs.types' else str(min(9, len(str(germ['count']))))
            if draw[i] in '*X':
                listed[i] = here
        self.ids.number([dict(o, at=[i]) for i, here in sorted(listed.items(), reverse=True) for _, o, _ in here if o])
        rows = [[*self.xy(i), *row] for i, here in sorted(listed.items()) for row in sorted(
            ([kind, o and self.ids[o], germ['name'], germ['count']] for kind, o, germ in here), key=lambda r: (r[1] or 0, r[0], r[2], r[3]))]
        labels = GERMS if name == 'germs.types' else {str(n): f'{10 ** (n - 1)}–{10 ** n - 1} germs' if n < 9 else '100000000 germs or more' for n in range(1, 10)}
        return self.board(name, draw, {**labels, '*': 'multiple sources'}, 'no germs', [('germs', ['x', 'y', 'source', 'id', 'type', 'count'], rows)])

    # ---- utilities

    def links(self, segment):
        return ''.join(s for n, s in enumerate(SIDES) if segment['links'] >> n & 1)

    def lines(self, name):
        """Existing pipes, wires or rails, or the orders for them, with bridge ends and building ports."""
        net, planned = name.split('.')[0], name.endswith('.orders')
        segments, ends, ports = ([dict(o, at=[o['cell']]) for o in self.of[kind] if o['net'] == net and o['planned'] == planned]
                                 for kind in ('segment', 'bridge', 'port'))
        orders = [o for o in self.of['order'] if o['net'] == net] if planned else []
        others = [o for o in orders if o['action'] != 'build']           # on a line that exists already
        # A new line keeps the ID of its order. A port names the line at its cell: the planned one, else the existing one.
        at_cell = {o['cell']: o for o in sorted((o for o in self.of['segment'] if o['net'] == net and o['planned'] <= planned), key=lambda o: o['planned'])}
        draw, labels = {}, {'*': 'multiple, see the tables', **ACTIONS, **PORTS}
        for s in segments:
            table = LINES[net].get(s['prefab'], (LIGHT_LINE,))[0]
            draw[s['cell']] = table[s['links']]
            if draw[s['cell']] not in labels:
                labels[draw[s['cell']]] = line_label(net, draw[s['cell']])
        marks = {}
        for o in ends:
            marks.setdefault(o['cell'], []).append('◆' if o['role'] == 'link' else ARROWS[o['role']][o['way']])
        for o in ports:
            marks.setdefault(o['cell'], []).append(MARKS[o['role']])
        for i, here in marks.items():
            draw[i] = here[0] if len(here) == 1 else '*'
        # A marker replaces the line under it. An order on an existing line shares its cell with any other order.
        for i, here in self.by_cell(others).items():
            draw[i] = '*' if i in draw or len(here) > 1 else ORDERS[here[0]['action']]
        found = [('orders', ORDER, self.order_rows(orders))] if planned else []
        found.append(('segments', SEGMENT, self.rows(segments, lambda s: [self.ids[s], s['type'], *self.xy(s['cell']), self.links(s)])))
        found.append(('bridges', ['id', 'type', 'x', 'y', 'role', 'other_x', 'other_y'], self.rows(
            ends, lambda o: [self.ids[o], o['type'], *self.xy(o['cell']), o['role'], *([None, None] if o['pair'] is None else self.xy(o['pair']))])))
        self.ids.number([dict(at_cell[o['cell']], at=o['at']) for o in ports if o['cell'] in at_cell])
        found.append(('ports', ['id', 'type', 'x', 'y', 'role', 'segment'], self.rows(
            ports, lambda o: [self.ids[o], o['type'], *self.xy(o['cell']), o['role'], self.ids[at_cell[o['cell']]] if o['cell'] in at_cell else None])))
        return self.board(name, draw, labels, 'none', found)

    def existing(self, net):
        return [dict(o, at=[o['cell']]) for o in self.of['segment'] if o['net'] == net and not o['planned']]

    def load(self, name):
        """Wires are grouped by what the view shows as connected, so two groups may be one circuit behind the fog without saying so."""
        segments = self.existing('power')
        self.ids.number(segments)
        lead, at = {self.ids[s]: self.ids[s] for s in segments}, {s['cell']: s for s in segments}

        def top(n):
            while lead[n] != n:
                n = lead[n]
            return n

        def join(a, b):
            a, b = sorted((top(self.ids[a]), top(self.ids[b])))
            lead[b] = a
        for s in segments:
            for side, back, step in (2, 1, 1), (8, 4, self.w):
                other = at.get(s['cell'] + step)
                if s['links'] & side and other and other['links'] & back:
                    join(s, other)
        for o in self.of['bridge']:
            if o['net'] == 'power' and not o['planned'] and o['pair'] is not None and o['cell'] in at and o['pair'] in at:
                join(at[o['cell']], at[o['pair']])
        draw = {s['cell']: s['reading']['state'] if s['reading'] else 'I' for s in segments}
        circuits = {}
        for s in sorted(segments, key=lambda s: s['cell']):
            circuits.setdefault(top(self.ids[s]), s['reading'])
        rows = [[n, *([None] * 6 if r is None else [*(shown_watts(r[k]) for k in ('used', 'needed', 'safe', 'generated', 'potential')),
                                                    shown_kilojoules(r['joules'])])] for n, r in circuits.items()]
        batteries = [b for b in self.of['building'] if b['battery']]
        return self.board(name, draw, dict(I='Inactive', A='Safe', S='Strained', X='Overloaded'), 'no wire', [
            ('circuits', ['circuit', 'load_w', 'max_load_w', 'capacity_w', 'generation_w', 'max_generation_w', 'stored_kj'], rows),
            ('segments', ['id', 'circuit', 'x', 'y'], self.rows(segments, lambda s: [self.ids[s], top(self.ids[s]), *self.xy(s['cell'])])),
            ('batteries', [*BUILDING, 'stored_kj', 'capacity_kj'], self.rows(batteries, lambda b: [
                self.ids[b], b['type'], *b['rect'], shown_kilojoules(b['battery']['joules']), shown_kilojoules(b['battery']['capacity'])]))])

    def contents(self, name):
        net = name.split('.')[0]
        segments = self.existing(net)
        full = {s['cell']: s['reading'] for s in segments if s['reading']}
        if net == 'conveyor':
            draw, labels = {i: r['symbol'] for i, r in full.items()}, CARGO
            table = 'items', ['x', 'y', 'type'], [[*self.xy(i), full[i]['type']] for i in sorted(full)]
        else:
            draw, labels = {i: self.fluid(r['element']) for i, r in full.items()}, FLUIDS
            table = self.grouped(draw, {i: r['element'] for i, r in full.items()})
        for s in segments:
            draw.setdefault(s['cell'], '_')
        return self.board(name, draw, {**labels, '_': 'empty'}, 'no rail' if net == 'conveyor' else 'no pipe', [table])

    def signals(self, name):
        draw = {}
        for s in self.existing('automation'):
            value = s['reading']['value']
            draw[s['cell']] = '%X' % value if s['reading']['ribbon'] else 'G' if value else 'R'
        return self.board(name, draw, {**{'%X' % n: f'ribbon {n:04b}, bit 1 rightmost' for n in range(16)}, 'G': 'Green', 'R': 'Red'}, 'no wire')


def render(view, boards, snapshot, known, after):
    """The answer, and the ID table that goes with it."""
    ids = Ids(known, after)
    drawn = Map(view, snapshot, ids)
    return dict(viewport={k: view[k] for k in ('x', 'y', 'w', 'h', 'anchor')}, boards=[drawn.draw(b) for b in boards]), ids
