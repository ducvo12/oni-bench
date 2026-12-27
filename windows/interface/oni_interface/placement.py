"""Decide whether dig, ladder and tile orders are valid. Pure: reads, never places."""
from __future__ import annotations

from .model import BUILDS, ORDER_TYPES, RAW_MINERALS

# These share a cell with ladders and tiles because they sit on other layers.
OTHER_LAYERS = frozenset('''ExteriorWall ThermalBlock Wire WireRefined HighWattageWire
WireRefinedHighWattage LogicWire LogicRibbon GasConduit InsulatedGasConduit GasConduitRadiant
LiquidConduit InsulatedLiquidConduit LiquidConduitRadiant SolidConduit GasConduitBridge
LiquidConduitBridge SolidConduitBridge WireBridge WireRefinedBridge LogicWireBridge
LogicRibbonBridge'''.split())
UNDIGGABLE = frozenset({'Unobtanium'})
SKILLED_DIG = frozenset({'Katairite', 'Wolframite'})
EDGE = 4      # A five-wide building reaches this far into view when its footprint is cut off.


def blockers(observation, x, y):
    """Occupants on the building layer. Unlisted buildings count as blocking."""
    return [e for e in observation.at(x, y)
            if e['kind'] in ('plant', 'feature') or
            (e['kind'] in ('building', 'blueprint') and e['id'] not in OTHER_LAYERS
             and 'utility' not in e)]


def constructed(observation, x, y):
    """True or False for a solid cell, or None when it cannot be told apart from rock."""
    flag = observation.cell(x, y).get('constructed')
    if flag is not None:
        return flag
    if observation.entities is None or (x, y) in observation.partial_cells:
        return None
    return any(e['kind'] == 'building' for e in blockers(observation, x, y))


def _near_unknown(observation, x, y):
    return any(observation.cell(cx, cy) is None
               for cy in range(y - EDGE, y + EDGE + 1) for cx in range(x - EDGE, x + EDGE + 1))


def _warn(code, message, **facts):
    return dict(code=code, message=message, **facts)


def loose_in_view(observation, viewport, element):
    """Loose mass of an element in view, or None if any stack has no reading."""
    if observation.entities is None or 'resource' in observation.not_recorded:
        return None
    masses = [e.get('massKg') for e in observation.entities
              if e['kind'] == 'resource' and e['id'] == element and viewport.contains(*e['cells'][0])]
    return None if None in masses else round(sum(masses), 3)


def _pick_material(item, observation, reserved, need):
    panel = observation.colony_resources
    if item.get('material') or panel is None:
        return item.get('material')
    # First mineral that covers the cost after earlier orders, else the one in best supply.
    return next((m for m in RAW_MINERALS if panel.get(m, 0) - reserved.get(m, 0) >= need),
                max(RAW_MINERALS, key=lambda m: panel.get(m, 0)))


def _material_warning(observation, viewport, material, need, reserved):
    panel = observation.colony_resources
    if panel is None:
        return _warn('material_availability_unknown',
                     'This source does not record colony stock, so supply cannot be checked.',
                     material=material, neededKg=need,
                     looseInViewKg=loose_in_view(observation, viewport, material) if material else None)
    held, available = reserved.get(material, 0), panel.get(material, 0)
    if available - held >= need:
        return None
    return _warn('insufficient_materials',
                 'The plan can be placed but cannot be built until more material is available.',
                 material=material, neededKg=need, availableKg=round(available, 3),
                 heldByEarlierOrdersKg=held, shortKg=round(need - max(0, available - held), 3))


def check_orders(observation, viewport, active, items, capabilities=ORDER_TYPES):
    """Check items in order. Earlier valid items count as placed for later ones.

    active and items are dicts with type, x, y and optional material. Returns one dict per
    item: {'ok': True, 'material', 'warnings'} or {'ok': False, 'reason', 'message'}.
    Pass an observation that has been through model.clean().
    """
    placed, reserved, decisions = [], {}, []

    def hold(kind, x, y, material):
        placed.append(dict(type=kind, x=x, y=y))
        if material:
            reserved[material] = reserved.get(material, 0) + BUILDS[kind]['massKg']

    for order in active:
        hold(order['type'], order['x'], order['y'], order.get('material'))
    for item in items:
        decision = _check(observation, viewport, placed, item, reserved, capabilities)
        decisions.append(decision)
        if decision['ok']:
            hold(item['type'], item['x'], item['y'], decision['material'])
    return decisions


def _check(observation, viewport, placed, item, reserved, capabilities):
    kind, x, y = item['type'], item['x'], item['y']

    def skip(reason, message, **facts):
        return dict(ok=False, reason=reason, message=message, **facts)

    if kind not in capabilities:
        return skip('not_supported', f'This source does not accept {kind} orders.')
    if not observation.inside(x, y):
        return skip('outside_window', 'The cell is outside the observed window.')
    if not viewport.contains(x, y):
        return skip('outside_viewport', 'Move the camera so the cell is in view first.')
    cell = observation.cell(x, y)
    if cell is None:
        return skip('unknown_cell', 'The cell is hidden. Nothing is known about it.')
    if observation.entities is None or (x, y) in observation.partial_cells:
        return skip('occupancy_unknown', 'What occupies this cell was not fully recorded.')

    here = [o['type'] for o in placed if (o['x'], o['y']) == (x, y)]
    if kind in here:
        return skip('already_planned', f'A {kind} order already exists at this cell.')
    solid = cell['phase'] == 'solid'
    built = solid and constructed(observation, x, y)
    warnings = []

    if kind == 'dig':
        if item.get('material'):
            return skip('invalid_material', 'Dig orders take no material.')
        if not solid:
            return skip('nothing_to_dig', f'The cell holds {cell["element"]}, not solid rock.')
        if built:
            return skip('constructed_tile', 'A built tile needs deconstruction, not digging.')
        if cell['element'] in UNDIGGABLE:
            return skip('undiggable', f'{cell["element"]} cannot be dug.')
        if cell['element'] in SKILLED_DIG:
            warnings.append(_warn('dig_skill_unknown', f'{cell["element"]} needs a digging skill. '
                                                       'Skills are not checked.'))
        if cell.get('constructed') is None and _near_unknown(observation, x, y):
            warnings.append(_warn('edge_uncertain', 'A building cut off by fog or the window edge '
                                                    'is not recorded, so this could be a built tile.'))
        return dict(ok=True, material=None, warnings=warnings)

    other = next((t for t in here if t in BUILDS), None)
    if other:
        return skip('conflicts_with_order', f'A {other} order is already at this cell.')
    found = blockers(observation, x, y)
    names = sorted({e['id'] for e in found})
    if names == [BUILDS[kind]['id']]:
        if any(e['kind'] == 'building' for e in found):
            return skip('already_built', f'{names[0]} is already built here.')
        return skip('already_planned', f'A {names[0]} blueprint is already here.')
    if names or built:
        return skip('occupied', f'{", ".join(names) or "A built tile"} already occupies this cell.')
    if solid and cell['element'] in UNDIGGABLE:
        return skip('undiggable', f'{cell["element"]} cannot be dug out for a building.')
    if item.get('material') and item['material'] not in RAW_MINERALS:
        return skip('invalid_material', 'That is not a supported raw mineral.',
                    supported=list(RAW_MINERALS))
    if solid and 'dig' not in here:
        warnings.append(_warn('needs_excavation', 'The rock here must be dug out before building.'))
    if _near_unknown(observation, x, y):
        warnings.append(_warn('edge_uncertain', 'A building cut off by fog or the window edge is '
                                                'not recorded, so this cell could be occupied.'))
    need = BUILDS[kind]['massKg']
    material = _pick_material(item, observation, reserved, need)
    shortage = _material_warning(observation, viewport, material, need, reserved)
    if shortage:
        warnings.append(shortage)
    return dict(ok=True, material=material, warnings=warnings)
