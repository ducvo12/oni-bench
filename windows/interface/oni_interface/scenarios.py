"""Hand-made synthetic colonies. No game data. Each function builds a fresh scenario."""
from __future__ import annotations

VITALS = dict(stressPercent=5, caloriesKcal=3200, healthPercent=100)


class _Map:
    def __init__(self, width, height, element='SandStone', mass=1000):
        self.width, self.height = width, height
        self.cells = [[self._cell(element, 'solid', mass) for _ in range(width)] for _ in range(height)]
        self.entities, self.discovered = [], set()

    @staticmethod
    def _cell(element, phase, mass, constructed=False):
        return dict(element=element, phase=phase, massKg=mass, temperatureC=20, lux=0,
                    constructed=constructed)

    def fill(self, x0, y0, x1, y1, element, phase='solid', mass=1000):
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                self.cells[y][x] = self._cell(element, phase, mass)

    def room(self, x0, y0, x1, y1):
        self.fill(x0, y0, x1, y1, 'Oxygen', 'gas', 1.8)

    def tiles(self, x0, x1, y, element='SandStone'):
        for x in range(x0, x1 + 1):
            self.cells[y][x] = self._cell(element, 'solid', 200, True)
            self.add('building', 'Tile', [[x, y]])

    def add(self, kind, key, cells, **facts):
        self.entities.append(dict(kind=kind, id=key, cells=cells, **facts))

    def reveal(self, x0, y0, x1, y1):
        self.discovered |= {(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)}

    def finish(self, dupes, stored, camera, alerts=()):
        return dict(size=(self.width, self.height), cells=self.cells, entities=self.entities,
                    discovered=self.discovered, dupes=dupes, stored=stored, vitals=VITALS,
                    camera=camera, alerts=list(alerts))


def shaft():
    """A living room above a second, known room. Wider than one view, with fog around it."""
    m = _Map(60, 34)
    m.fill(0, 32, 59, 33, 'Unobtanium')
    m.fill(28, 10, 32, 18, 'Granite', mass=1200)
    m.fill(16, 17, 18, 18, 'Katairite', mass=500)
    m.room(8, 10, 26, 13)
    m.room(8, 20, 26, 23)
    m.fill(20, 23, 26, 23, 'Water', 'liquid', 800)
    m.tiles(14, 20, 14)
    for x in range(14, 21):
        links = 'E' if x == 14 else 'W' if x == 20 else 'EW'
        m.add('building', 'Wire', [[x, 14]], utility=dict(network='wire', connections=links),
              reading=f'wire  /  Links {links}')
    m.add('building', 'Headquarters', [[x, y] for y in range(13, 9, -1) for x in range(14, 18)])
    m.add('building', 'StorageLocker', [[20, 13], [20, 12]], reading='Storing 350 / 20000 kg (2%)')
    m.add('building', 'OxygenDiffuser', [[22, 13], [23, 13], [22, 12], [23, 12]],
          reading='No power', badge='No power', ports=[[22, 13, 'wire', 'Input']])
    m.add('plant', 'BasicSingleHarvestPlant', [[25, 13], [25, 12]], reading='Growth 40%')
    m.add('critter', 'Hatch', [[24, 22]])
    m.add('resource', 'SandStone', [[9, 13]], massKg=150)
    # Crosses the fog line at x = 34, so a player sees only part of it.
    m.room(31, 20, 38, 23)
    m.add('feature', 'SetLocker', [[34, 23], [35, 23]])
    # Entirely hidden. Nothing about these may ever leave the backend.
    m.room(44, 6, 54, 12)
    m.fill(44, 12, 54, 12, 'Gold')
    m.add('feature', 'GeyserGeneric_hidden', [[48, 11], [49, 11]])
    m.add('resource', 'Diamond', [[46, 11]], massKg=777)
    m.add('critter', 'SecretCritter', [[50, 11]])
    m.reveal(4, 6, 34, 26)
    return m.finish([('Ada', 10, 13), ('Bo', 19, 13), ('Cy', 24, 13)],
                    dict(SandStone=350, Granite=0, Algae=600), (20, 16),
                    [dict(title='Building lacks power', cells=[[22, 13]]),
                     dict(title='Hidden geyser erupting', cells=[[48, 11]])])


def _bridge(width, left, gap, floor, stored, mirrored=False):
    """A ledge, a gap and a far ledge. The stock covers only part of a tile bridge."""
    m = _Map(width, 26, 'SandStone', 900)
    m.room(3, floor - 5, width - 4, floor - 1)
    m.room(left + 1, floor, left + gap, floor + 6)
    m.fill(3, floor - 4, 4, floor - 1, 'SandStone', mass=900)
    m.reveal(1, floor - 7, width - 2, floor + 8)
    start = 7
    if mirrored:
        for row in m.cells:
            row.reverse()
        m.discovered = {(width - 1 - x, y) for x, y in m.discovered}
        start = width - 1 - start
    m.add('critter', 'Hatch', [[start, floor - 1]])
    return m.finish([('Eve', start, floor - 1)], dict(SandStone=stored), (width // 2, floor))


def bridge():
    return _bridge(36, 13, 5, 13, 450)


def bridge_wide():
    return _bridge(44, 11, 8, 12, 250)


def bridge_mirrored():
    return _bridge(40, 14, 6, 14, 620, mirrored=True)


SCENARIOS = {'shaft': shaft, 'bridge': bridge, 'bridge-wide': bridge_wide,
             'bridge-mirrored': bridge_mirrored}
