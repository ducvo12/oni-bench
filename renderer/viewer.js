(() => {
  'use strict';

  const $ = id => document.getElementById(id);
  const {elementName, entityName, singleCell, supportsKind} = window.OniSnapshot;
  const canvas = $('map');
  const ctx = canvas.getContext('2d');

  const RULER = { left: 30, top: 22 };
  const MAX_SCALE = 160;
  const DETAIL_SCALE = 12;
  const MAX_LISTED = 200;

  // Maps, not objects: element IDs come from untrusted files ("constructor" must not match).
  const COLORS = new Map(Object.entries({
    Oxygen: '#74b9e6',
    ContaminatedOxygen: '#83b04a',
    PollutedOxygen: '#83b04a',
    CarbonDioxide: '#43464d',
    Hydrogen: '#d58bbd',
    ChlorineGas: '#d3d463',
    Methane: '#d08a4b',
    Steam: '#c3ccd2',
    Water: '#2264ad',
    DirtyWater: '#75703a',
    SandStone: '#b98a58',
    IgneousRock: '#6c6463',
    Granite: '#94858a',
    Dirt: '#6d4a33',
    CopperOre: '#665a50',
    Cuprite: '#665a50',
    Carbon: '#2f2e35',
  }));
  const UNMAPPED = { gas: '#9c94ad', liquid: '#4d7a80', solid: '#8b8b80' };

  const STATES = {
    vacuum: { name: 'Vacuum', note: 'visible, reported as empty' },
    unknown: { name: 'Unknown phase', note: 'visible, phase not known' },
    fog: { name: 'Fog', note: 'not visible, contents withheld' },
  };

  const layers = new Map(Array.from(document.querySelectorAll('#layers input'), input => [input.value, input]));
  const {structure, occupants, style} = window.OniLayers;
  const icons = new Map();
  const gates = new Set(['LogicGateBUFFER', 'LogicGateFILTER', 'LogicGateNOT']);
  function localIcon(entity) {
    if (entity.kind === 'blueprint' || entity.kind === 'duplicant' || entity.utility || entity.bridge) return;
    const type = style(entity);
    if (!type || type === 'decor') return icons.get(entity.id);
  }
  let world = null;
  let mode = 'materials';
  let focus = '';
  let selected = null; // { x, y }
  let hovered = null;
  let view = { scale: 1, x: 0, y: 0 };
  let fitted = true;
  let frame = 0;
  let loadId = 0;

  // ---------- Snapshot access ----------

  const indexOf = (x, y) => y * world.data.width + x;
  const inside = (x, y) => x >= 0 && y >= 0 && x < world.data.width && y < world.data.height;
  const cellAt = (x, y) => world.cells[indexOf(x, y)];
  const entitiesAt = (x, y) => world.entitiesAt.get(indexOf(x, y)) || [];

  /** Everything the view draws differently: fog, or the reported phase. */
  const kindOf = cell => (cell.visible ? cell.phase : 'fog');

  // ---------- Cell drawing ----------

  // Stable per-cell noise, so textures do not shimmer while panning.
  function noise(x, y, i) {
    let h = Math.imul(x + 1, 374761393) ^ Math.imul(y + 1, 668265263) ^ Math.imul(i + 1, 1274126177);
    h = Math.imul(h ^ (h >>> 13), 1103515245);
    return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
  }

  function specks(g, b, color, count, size, seed) {
    g.fillStyle = color;
    for (let i = 0; i < count; i++) {
      const side = Math.max(1, b.w * size * (0.6 + 0.8 * noise(b.x, b.y, seed + i * 3)));
      g.fillRect(
        b.left + noise(b.x, b.y, seed + i * 3 + 1) * (b.w - side),
        b.top + noise(b.x, b.y, seed + i * 3 + 2) * (b.h - side),
        side, side);
    }
  }

  function polygon(g, b, color, points) {
    g.fillStyle = color;
    g.beginPath();
    for (const [x, y] of points) g.lineTo(b.left + x * b.w, b.top + y * b.h);
    g.fill();
  }

  function line(g, b, color, points, width = 1) {
    g.strokeStyle = color;
    g.lineWidth = width;
    g.beginPath();
    for (const [x, y] of points) g.lineTo(b.left + x * b.w, b.top + y * b.h);
    g.stroke();
  }

  function oreTexture(g, b) {
    specks(g, b, '#4d433c', 3, 0.16, 1);
    for (let i = 0; i < 4; i++) {
      const radius = b.w * (0.07 + 0.07 * noise(b.x, b.y, 20 + i));
      const cx = b.left + radius + noise(b.x, b.y, 30 + i) * (b.w - 2 * radius);
      const cy = b.top + radius + noise(b.x, b.y, 40 + i) * (b.h - 2 * radius);
      g.fillStyle = '#d9773a';
      g.beginPath();
      g.arc(cx, cy, radius, 0, Math.PI * 2);
      g.fill();
      g.fillStyle = '#f5b37d';
      g.fillRect(cx - radius * 0.5, cy - radius * 0.5, radius * 0.6, radius * 0.6);
    }
  }

  const TEXTURES = new Map(Object.entries({
    SandStone(g, b) {
      g.fillStyle = '#a27546';
      g.fillRect(b.left, b.top + b.h * 0.22, b.w, b.h * 0.12);
      g.fillStyle = '#cda06c';
      g.fillRect(b.left, b.top + b.h * 0.6, b.w, b.h * 0.1);
      specks(g, b, '#8d6237', 5, 0.05, 1);
    },
    IgneousRock(g, b) {
      const bend = 0.25 + 0.5 * noise(b.x, b.y, 1);
      const end = noise(b.x, b.y, 2);
      polygon(g, b, '#7b7271', [[0, 0], [bend, 0], [0.5, bend], [0, 0.7]]);
      line(g, b, '#443e3e', [[bend, 0], [0.5, bend], [1, end]]);
      line(g, b, '#443e3e', [[0.5, bend], [end, 1]]);
    },
    Granite(g, b) {
      specks(g, b, '#6b5e64', 6, 0.09, 1);
      specks(g, b, '#c2b2b4', 6, 0.07, 40);
      specks(g, b, '#b07b80', 4, 0.08, 80);
    },
    Dirt(g, b) {
      specks(g, b, '#543624', 5, 0.15, 1);
      specks(g, b, '#8d6748', 5, 0.06, 40);
    },
    CopperOre: oreTexture,
    Cuprite: oreTexture,
    Carbon(g, b) {
      const peak = 0.3 + 0.4 * noise(b.x, b.y, 1);
      polygon(g, b, '#42414b', [[0.08, 0.5], [peak, 0.12], [0.62, 0.6]]);
      polygon(g, b, '#1e1d23', [[0.62, 0.6], [0.95, 0.3], [0.8, 0.95]]);
      line(g, b, '#6a6975', [[0.08, 0.5], [peak, 0.12]]);
    },
  }));

  function glyph(g, b, text, color) {
    g.fillStyle = color;
    g.font = `600 ${Math.round(Math.min(b.w * 0.55, 30))}px system-ui, sans-serif`;
    g.textAlign = 'center';
    g.textBaseline = 'middle';
    g.fillText(text, b.left + b.w / 2, b.top + b.h / 2 + 1);
  }

  function drawFog(g, b, detail) {
    g.fillStyle = '#1b2232';
    g.fillRect(b.left, b.top, b.w, b.h);
    if (!detail) return;
    // Endpoints meet at cell edges, so the hatch runs unbroken across neighbours.
    line(g, b, '#3b4763', [[0, 1], [1, 0]]);
    line(g, b, '#3b4763', [[0, 0.5], [0.5, 0]]);
    line(g, b, '#3b4763', [[0.5, 1], [1, 0.5]]);
  }

  /** Paints one cell into box b = { x, y, left, top, w, h }; x and y only seed the texture. */
  function drawCell(g, b, cell, viewMode, liquidSurface) {
    const kind = kindOf(cell);
    const detail = b.w >= DETAIL_SCALE;
    if (kind === 'fog') return drawFog(g, b, detail);

    if (kind === 'vacuum') {
      g.fillStyle = '#050608';
      g.fillRect(b.left, b.top, b.w, b.h);
      if (detail) {
        g.fillStyle = '#6d7480';
        g.fillRect(b.left + b.w / 2 - 1, b.top + b.h / 2 - 1, 2, 2);
      }
      return;
    }
    if (kind === 'unknown') {
      g.fillStyle = '#5a3f78';
      g.fillRect(b.left, b.top, b.w, b.h);
      if (detail) glyph(g, b, '?', '#e6d5f7');
      return;
    }

    g.fillStyle = COLORS.get(cell.element) || UNMAPPED[kind];
    g.fillRect(b.left, b.top, b.w, b.h);

    if (detail && kind === 'gas') specks(g, b, 'rgb(255 255 255 / .16)', 3, 0.06, 1);
    if (detail && kind === 'liquid') {
      line(g, b, 'rgb(255 255 255 / .22)', [[0.15, 0.45], [0.3, 0.4], [0.45, 0.45]]);
      line(g, b, 'rgb(255 255 255 / .22)', [[0.55, 0.75], [0.7, 0.7], [0.85, 0.75]]);
      if (liquidSurface) {
        g.fillStyle = 'rgb(255 255 255 / .6)';
        g.fillRect(b.left, b.top, b.w, Math.max(2, b.h * 0.07));
      }
    }
    if (detail && kind === 'solid') {
      const texture = TEXTURES.get(cell.element);
      if (texture) texture(g, b);
      else specks(g, b, 'rgb(0 0 0 / .25)', 4, 0.08, 1);
    }

    if (viewMode === 'gas' && kind !== 'gas') {
      g.fillStyle = 'rgb(16 18 24 / .74)';
      g.fillRect(b.left, b.top, b.w, b.h);
    } else if (viewMode === 'materials' && kind === 'gas') {
      g.fillStyle = 'rgb(14 17 24 / .24)';
      g.fillRect(b.left, b.top, b.w, b.h);
    }
  }

  // ---------- Map ----------

  function boxOf(x, y) {
    const left = Math.round(view.x + x * view.scale);
    const top = Math.round(view.y + y * view.scale);
    return {
      x, y, left, top,
      w: Math.round(view.x + (x + 1) * view.scale) - left,
      h: Math.round(view.y + (y + 1) * view.scale) - top,
    };
  }

  function visibleRange() {
    const { width, height } = world.data;
    return {
      x0: Math.max(0, Math.floor(-view.x / view.scale)),
      y0: Math.max(0, Math.floor(-view.y / view.scale)),
      x1: Math.min(width, Math.ceil((canvas.clientWidth - view.x) / view.scale)),
      y1: Math.min(height, Math.ceil((canvas.clientHeight - view.y) / view.scale)),
    };
  }

  function requestDraw() {
    if (!frame) frame = requestAnimationFrame(draw);
  }

  function draw() {
    frame = 0;
    if (!world) return;
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    const ratio = window.devicePixelRatio || 1;
    const pixelWidth = Math.round(width * ratio);
    const pixelHeight = Math.round(height * ratio);
    if (canvas.width !== pixelWidth || canvas.height !== pixelHeight) {
      canvas.width = pixelWidth;
      canvas.height = pixelHeight;
    }
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.fillStyle = '#12151b';
    ctx.fillRect(0, 0, width, height);

    const range = visibleRange();
    for (let y = range.y0; y < range.y1; y++) {
      for (let x = range.x0; x < range.x1; x++) {
        const above = y > 0 && kindOf(cellAt(x, y - 1));
        drawCell(ctx, boxOf(x, y), cellAt(x, y), mode, above === 'gas' || above === 'vacuum');
      }
    }
    if (view.scale >= DETAIL_SCALE) drawEdges(range);
    if (world.data.version >= 2) {
      const paint = entities => {
        for (const entity of entities) {
          if (layers.get(entity.kind).checked && entity.cells.some(p => inRange(p, range))) {
            structure(ctx, entity, boxOf, mode === 'gas', localIcon(entity));
          }
        }
      };
      paint(world.background);
      if (!focus && layers.get('building').checked) OniUtilities.draw(ctx, world, boxOf, range, '');
      paint(world.foreground);
      if (focus) {
        ctx.fillStyle = 'rgb(10 17 26 / .73)';
        ctx.fillRect(0, 0, width, height);
        OniUtilities.draw(ctx, world, boxOf, range, focus);
      } else {
        // The same ambient material colours wash over the room and its utilities.
        for (let y = range.y0; y < range.y1; y++) {
          for (let x = range.x0; x < range.x1; x++) {
            const cell = cellAt(x, y);
            if (!cell.visible || !entitiesAt(x, y).length) continue;
            if (cell.phase !== 'liquid' && cell.phase !== 'gas') continue;
            const b = boxOf(x, y);
            ctx.globalAlpha = cell.phase === 'liquid' ? .68 : mode === 'gas' ? .55 : .13;
            ctx.fillStyle = COLORS.get(cell.element) || UNMAPPED[cell.phase];
            ctx.fillRect(b.left, b.top, b.w, b.h);
          }
        }
        ctx.globalAlpha = 1;
      }
    }
    drawLabels(range);
    drawMarkers(range);
    if (hovered) outline(hovered, 'rgb(255 255 255 / .6)', 1);
    if (selected) {
      outline(selected, '#000', 5);
      outline(selected, '#fff', 2);
    }
    drawRulers(range, width, height);
  }

  function edgeColor(a, b) {
    const kindA = kindOf(a);
    const kindB = kindOf(b);
    if (kindA !== kindB) {
      const solid = kindA === 'solid' || kindB === 'solid';
      return solid ? (mode === 'gas' ? '#8b93a1' : '#0b0c10') : 'rgb(0 0 0 / .45)';
    }
    const sameElement = kindA === 'fog' || a.element === b.element;
    return sameElement ? 'rgb(0 0 0 / .16)' : 'rgb(0 0 0 / .5)';
  }

  /** Grid lines, heavier where the phase or element changes. */
  function drawEdges({ x0, y0, x1, y1 }) {
    for (let y = y0; y < y1; y++) {
      for (let x = x0; x < x1; x++) {
        const b = boxOf(x, y);
        const cell = cellAt(x, y);
        if (x + 1 < world.data.width) {
          ctx.fillStyle = edgeColor(cell, cellAt(x + 1, y));
          ctx.fillRect(b.left + b.w - 1, b.top, 1, b.h);
        }
        if (y + 1 < world.data.height) {
          ctx.fillStyle = edgeColor(cell, cellAt(x, y + 1));
          ctx.fillRect(b.left, b.top + b.h - 1, b.w, 1);
        }
      }
    }
  }

  function label(text, x, y, maxWidth) {
    const limit = Math.floor(maxWidth / 6);
    const shown = text.length > limit ? `${text.slice(0, limit - 1)}…` : text;
    ctx.lineWidth = 3;
    ctx.lineJoin = 'round';
    ctx.strokeStyle = 'rgb(8 10 14 / .85)';
    ctx.strokeText(shown, x, y);
    ctx.fillStyle = '#fff';
    ctx.fillText(shown, x, y);
  }

  /** Raw element IDs in the materials view, gas mass in kg in the gas overlay. */
  function showLabels() {
    return !focus && view.scale >= (mode === 'gas' ? 34 : 56);
  }

  function drawLabels({ x0, y0, x1, y1 }) {
    if (!showLabels()) return;
    ctx.font = '10px ui-monospace, Menlo, Consolas, monospace';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'alphabetic';
    for (let y = y0; y < y1; y++) {
      for (let x = x0; x < x1; x++) {
        const cell = cellAt(x, y);
        const kind = kindOf(cell);
        if (kind === 'fog') continue;
        const b = boxOf(x, y);
        const cx = b.left + b.w / 2;
        const bottom = b.top + b.h - 5;
        if (mode === 'materials') label(elementName(cell.element), cx, bottom, b.w - 4);
        if (mode === 'gas' && kind === 'gas') {
          const mass = Number.isFinite(cell.massKg) ? String(Number(cell.massKg.toPrecision(3))) : '–';
          label(mass, cx, bottom, b.w - 4);
        }
      }
    }
  }

  function inRange({x, y}, {x0, y0, x1, y1}) {
    return x >= x0 && y >= y0 && x < x1 && y < y1;
  }

  function drawMarkers(range) {
    const legacy = world.data.version === 1;
    for (const [i, entries] of world.entitiesAt) {
      const cell = world.cells[i];
      if (!inRange(cell, range)) continue;
      const labeled = showLabels() && (mode === 'materials' || cell.phase === 'gas');
      const b = boxOf(cell.x, cell.y);
      if (!legacy) {
        const visible = entries.filter(e => singleCell.has(e.kind) && layers.get(e.kind).checked &&
          (!focus || e.kind === 'duplicant'));
        if (visible.length) occupants(ctx, b, visible, labeled, icons);
        continue;
      }
      // Version 1 supplies anchors only.
      const space = labeled ? b.h - 15 : b.h;
      const radius = Math.max(2, Math.min(space * 0.38, 22));
      const cx = b.left + b.w / 2;
      const cy = b.top + space / 2;
      ctx.beginPath();
      ctx.moveTo(cx, cy - radius);
      ctx.lineTo(cx + radius, cy);
      ctx.lineTo(cx, cy + radius);
      ctx.lineTo(cx - radius, cy);
      ctx.closePath();
      ctx.fillStyle = '#f2c14e';
      ctx.fill();
      ctx.lineWidth = 2;
      ctx.strokeStyle = '#17130a';
      ctx.stroke();
      const count = entries.length;
      if (radius >= 9) {
        ctx.fillStyle = '#17130a';
        ctx.font = `700 ${Math.round(radius)}px system-ui, sans-serif`;
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(count > 1 ? String(count) : 'E', cx, cy + 1);
      }
    }
  }

  function outline({ x, y }, color, width) {
    const b = boxOf(x, y);
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.strokeRect(b.left, b.top, b.w, b.h);
  }

  function drawRulers({ x0, y0, x1, y1 }, width, height) {
    const step = [1, 2, 5, 10, 20, 50, 100, 200, 500].find(n => n * view.scale >= 26) || 1000;
    ctx.fillStyle = '#1a1e26';
    ctx.fillRect(0, 0, width, RULER.top);
    ctx.fillRect(0, 0, RULER.left, height);
    ctx.font = '10px ui-monospace, Menlo, Consolas, monospace';
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    const active = selected || hovered;
    for (let x = Math.ceil(x0 / step) * step; x < x1; x += step) {
      const at = view.x + (x + 0.5) * view.scale;
      if (at < RULER.left + 8) continue;
      ctx.fillStyle = active && active.x === x ? '#fff' : '#a5adba';
      ctx.fillText(String(x), at, RULER.top / 2);
    }
    for (let y = Math.ceil(y0 / step) * step; y < y1; y += step) {
      const at = view.y + (y + 0.5) * view.scale;
      if (at < RULER.top + 8) continue;
      ctx.fillStyle = active && active.y === y ? '#fff' : '#a5adba';
      ctx.fillText(String(y), RULER.left / 2, at);
    }
    ctx.fillStyle = '#1a1e26';
    ctx.fillRect(0, 0, RULER.left, RULER.top);
    ctx.fillStyle = '#a5adba';
    ctx.fillText('x→ y↓', RULER.left / 2, RULER.top / 2, RULER.left - 2);
  }

  // ---------- Pan and zoom ----------

  function fitView() {
    const { width, height } = world.data;
    const pad = 14;
    const availableWidth = Math.max(1, canvas.clientWidth - RULER.left - pad * 2);
    const availableHeight = Math.max(1, canvas.clientHeight - RULER.top - pad * 2);
    const scale = Math.min(availableWidth / width, availableHeight / height, MAX_SCALE);
    return {
      scale,
      x: RULER.left + pad + (availableWidth - width * scale) / 2,
      y: RULER.top + pad + (availableHeight - height * scale) / 2,
    };
  }

  function fit() {
    view = fitView();
    fitted = true;
    requestDraw();
  }

  // Keep part of the map in reach, so it cannot be lost off screen.
  function moveTo(x, y) {
    const keep = 60;
    const clamp = (value, low, high) => Math.max(low, Math.min(high, value));
    view.x = clamp(x, keep - world.data.width * view.scale, canvas.clientWidth - keep);
    view.y = clamp(y, keep - world.data.height * view.scale, canvas.clientHeight - keep);
    fitted = false;
    requestDraw();
  }

  function zoom(factor, px = canvas.clientWidth / 2, py = canvas.clientHeight / 2) {
    if (!world) return;
    const smallest = fitView().scale / 2;
    const scale = Math.max(smallest, Math.min(MAX_SCALE, view.scale * factor));
    const ratio = scale / view.scale;
    view.scale = scale;
    moveTo(px - (px - view.x) * ratio, py - (py - view.y) * ratio);
  }

  function reveal({ x, y }) {
    const left = view.x + x * view.scale;
    const top = view.y + y * view.scale;
    const outside = left < RULER.left || top < RULER.top
      || left + view.scale > canvas.clientWidth || top + view.scale > canvas.clientHeight;
    if (outside) {
      moveTo(
        canvas.clientWidth / 2 - (x + 0.5) * view.scale,
        canvas.clientHeight / 2 - (y + 0.5) * view.scale);
    }
  }

  // ---------- Panel ----------

  function element(tag, text, className) {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (className) node.className = className;
    return node;
  }

  function row(list, name, value, unit = '') {
    const description = element('dd');
    if (value === null) {
      description.textContent = 'unavailable (null)';
      description.className = 'absent';
    } else {
      description.textContent = `${value}${unit}`;
    }
    list.append(element('dt', name), description);
  }

  function renderInspector() {
    const panel = $('inspector');
    panel.replaceChildren();
    if (!selected) {
      panel.append(element('p', 'Click a cell to inspect its element, mass and temperature.', 'note'));
      return;
    }
    const { x, y } = selected;
    const cell = cellAt(x, y);
    panel.append(element('h3', `x ${x}, y ${y}`));
    if (!cell.visible) {
      panel.append(element('p', 'Fog. This cell is not visible, so its contents are withheld.'));
      return;
    }
    const list = element('dl');
    row(list, 'Element', elementName(cell.element));
    if (elementName(cell.element) !== cell.element) row(list, 'Element ID', cell.element);
    row(list, 'Phase', cell.phase);
    row(list, 'Mass', cell.massKg, ' kg');
    row(list, 'Temperature', cell.temperatureC, ' °C');
    for (const entity of entitiesAt(x, y)) {
      if (world.data.version === 1) {
        row(list, 'Marker', `${entity.kind} (${entity.id})`);
        continue;
      }
      const {kind, id, cells} = entity;
      if (entity.utility) {
        const {network, connections} = entity.utility;
        const links = connections === null ? 'Unknown' : connections || 'No in-view links';
        row(list, OniUtilities.styles[network].name, entityName(entity));
        if (entityName(entity) !== id) row(list, 'Prefab ID', id);
        row(list, 'Connections', links);
        continue;
      }
      const hidden = layers.get(kind).checked || entity.bridge === focus ? '' : ' · layer off';
      const shape = kind === 'duplicant' ? 'foot' : singleCell.has(kind) ? 'anchor' :
        `${cells.length} cell${cells.length === 1 ? '' : 's'}`;
      const marked = kind !== 'duplicant' && !entity.bridge && !style(entity);
      const art = localIcon(entity) ? ' · local PNG' : marked ? ' · label ' + kind[0].toUpperCase() : '';
      row(list, kind === 'resource' ? 'Loose stack' : kind[0].toUpperCase()+kind.slice(1),
        `${entityName(entity)} · ${shape}${art}${hidden}`);
      if (entityName(entity) !== id) row(list, 'Prefab ID', id);
    }
    panel.append(list);
  }

  function renderReadout() {
    const readout = $('readout');
    if (!hovered) {
      readout.textContent = '';
      return;
    }
    const cell = cellAt(hovered.x, hovered.y);
    const kind = kindOf(cell);
    const contents = kind === 'fog'
      ? STATES.fog.name
      : `${elementName(cell.element)}, ${kind}`;
    const items = entitiesAt(hovered.x, hovered.y).map(entityName);
    readout.textContent = [`x ${hovered.x}, y ${hovered.y}`, contents, ...items].join(' · ');
  }

  function legendRow(sample, name, note, count) {
    const size = 26;
    const ratio = window.devicePixelRatio || 1;
    const swatch = element('canvas');
    swatch.width = swatch.height = Math.round(size * ratio);
    swatch.setAttribute('aria-hidden', 'true');
    const g = swatch.getContext('2d');
    g.scale(ratio, ratio);
    drawCell(g, { x: 3, y: 5, left: 0, top: 0, w: size, h: size }, sample, mode, true);
    const title = element('span', name, 'name');
    if (note) title.append(element('small', note));
    const item = element('li');
    item.append(swatch, title, element('span', String(count), 'count'));
    return item;
  }

  function renderLegend() {
    const materials = new Map();
    const counts = { vacuum: 0, unknown: 0, fog: 0 };
    for (const cell of world.cells.values()) {
      const kind = kindOf(cell);
      if (kind in counts) {
        counts[kind]++;
        continue;
      }
      const key = JSON.stringify([kind, cell.element]);
      const entry = materials.get(key) || { cell, kind, count: 0 };
      entry.count++;
      materials.set(key, entry);
    }

    const order = mode === 'gas' ? ['gas', 'liquid', 'solid'] : ['solid', 'liquid', 'gas'];
    const rows = [...materials.values()]
      .sort((a, b) => order.indexOf(a.kind) - order.indexOf(b.kind) || b.count - a.count)
      .map(({ cell, kind, count }) => {
        const unmapped = !COLORS.has(cell.element);
        return legendRow(cell, elementName(cell.element),
          unmapped ? `${kind}, generic colour` : kind, count);
      });
    const samples = {
      vacuum: { visible: true, phase: 'vacuum' },
      unknown: { visible: true, phase: 'unknown' },
      fog: { visible: false },
    };
    for (const [kind, { name, note }] of Object.entries(STATES)) {
      rows.push(legendRow(samples[kind], name, note, counts[kind]));
    }
    $('legend').replaceChildren(...rows);
    $('legend-note').textContent = mode === 'gas'
      ? 'Zoom in for gas mass in kg. A dash means unavailable. Counts are cells.'
      : 'Terrain in full colour, gases softly tinted. Zoom in for raw element IDs. Counts are cells.';
  }

  function renderNetworks() {
    const groups = [...world.utilities].filter(([network, records]) =>
      records.length || world.bridges.some(e => e.bridge === network));
    $('networks').hidden = !groups.length;
    function update() {
      for (const button of $('focus-options').children) {
        button.setAttribute('aria-pressed', String(button.value === focus));
      }
      $('network-note').textContent = focus
        ? 'Buried segments visible. Hollow means unknown. Filled caps have no in-view links.'
        : world.data.version === 2 ? 'V2 reports positions only. No connections supplied.'
          : 'Select a network to reveal buried segments. Lines show connections, never flow.';
    }
    const options = [['', []], ...groups].map(([network, records]) => {
      const {name, color} = OniUtilities.styles[network] || {name: 'All', color: '#d6e4e9'};
      const button = element('button', name);
      button.value = network;
      button.type = 'button';
      button.style.setProperty('--tint', color);
      if (network) {
        const count = world.bridges.filter(e => e.bridge === network).length;
        button.title = records.length + ' reported segments · ' + count + ' bridges';
      }
      button.addEventListener('click', () => {
        focus = network;
        update();
        renderInspector();
        requestDraw();
      });
      return button;
    });
    $('focus-options').replaceChildren(...options);
    update();
  }

  function renderEntities() {
    const shown = world.entities;
    const legacy = world.data.version === 1;
    $('layers').hidden = legacy;
    for (const [kind, input] of layers) {
      input.checked = true;
      input.parentElement.hidden = !supportsKind(world.data.version, kind);
      input.parentElement.querySelector('output').textContent = shown.filter(e => e.kind === kind).length;
    }
    const notes = [shown.length
      ? legacy ? 'V1 diamonds mark positions only. No footprints were supplied.'
        : 'Dashed cyan outlines mark unfinished work. Gold badges mark feet and count shared positions. Letters mark entities without local icons.'
      : 'No markers supplied. Buildings and workers may still be present.'];
    if (shown.length > MAX_LISTED) notes.push(`Listing the first ${MAX_LISTED} of ${shown.length}.`);
    $('entity-note').textContent = notes.join(' ');
    $('entities').replaceChildren(...shown.slice(0, MAX_LISTED).map(entity => {
      const button = element('button', String(entity.kind));
      button.type = 'button';
      const {x, y} = entity.cells[0];
      button.append(element('small', `${entityName(entity)} at x ${x}, y ${y}`));
      button.addEventListener('click', () => {
        select({x, y});
        $('inspector').scrollIntoView({block: 'nearest'});
        reveal(selected);
      });
      const item = element('li');
      item.append(button);
      return item;
    }));
  }

  function select(cell) {
    selected = cell;
    renderInspector();
    requestDraw();
  }

  // ---------- Loading ----------

  function showError(message) {
    $('error-text').textContent = message;
    $('error').hidden = false;
  }

  /** Replaces the current snapshot; throws, leaving it untouched, if the data is invalid. */
  function show(input, fileName) {
    world = window.OniSnapshot.prepare(input);
    const {data} = world;
    focus = '';
    world.background = [];
    world.foreground = [];
    world.solidTiles = new Set();
    for (const entity of world.entities) {
      if (singleCell.has(entity.kind) || entity.utility || entity.bridge) continue;
      const type = style(entity);
      if (entity.kind === 'building' && type === 'tile') {
        for (const {x,y} of entity.cells) world.solidTiles.add(y * data.width + x);
      }
      const behind = entity.kind === 'building' && (type === 'wall' || type === 'trim' || gates.has(entity.id));
      (behind ? world.background : world.foreground).push(entity);
    }
    selected = null;
    hovered = null;

    const isExample = fileName === undefined;
    $('source').className = isExample ? 'example' : '';
    $('source').textContent = isExample
      ? 'Illustrative example · Synthetic data'
      : `Local file · ${fileName} · Unverified origin`;
    $('world').textContent = data.world;
    $('facts').textContent = `Cycle ${data.cycle} · ${data.width} × ${data.height} cells · v${data.version}`;
    $('error').hidden = true;
    renderInspector();
    renderReadout();
    renderLegend();
    renderEntities();
    renderNetworks();
    fit();
  }

  function showExample(factory = window.OniSnapshot.example) {
    loadId++;
    try {
      show(factory());
    } catch (error) {
      showError(`Unable to load the example. ${error.message}`);
    }
  }

  async function openFile(file) {
    const id = ++loadId;
    try {
      const text = await file.text();
      if (id !== loadId) return; // a newer file or a reset won
      let input;
      try {
        input = JSON.parse(text);
      } catch {
        throw new Error('The file is not valid JSON.'); // engine messages can quote file contents
      }
      show(input, file.name);
    } catch (error) {
      if (id !== loadId) return;
      const kept = world ? ' The previous snapshot is still shown.' : '';
      showError(`Could not open ${file.name}. ${error.message}${kept}`);
    }
  }

  // ---------- Events ----------

  function pointerCell(event) {
    const bounds = canvas.getBoundingClientRect();
    const px = event.clientX - bounds.left;
    const py = event.clientY - bounds.top;
    if (!world || px < RULER.left || py < RULER.top) return null;
    const x = Math.floor((px - view.x) / view.scale);
    const y = Math.floor((py - view.y) / view.scale);
    return inside(x, y) ? { x, y } : null;
  }

  function hover(cell) {
    hovered = cell;
    renderReadout();
    requestDraw();
  }

  let drag = null;
  canvas.addEventListener('pointerdown', event => {
    if (!world || event.button !== 0 || drag) return;
    drag = { id: event.pointerId, px: event.clientX, py: event.clientY, x: view.x, y: view.y, moved: false };
    canvas.setPointerCapture(event.pointerId);
  });
  canvas.addEventListener('pointermove', event => {
    if (drag && drag.id === event.pointerId) {
      const dx = event.clientX - drag.px;
      const dy = event.clientY - drag.py;
      if (!drag.moved && Math.hypot(dx, dy) < 4) return;
      drag.moved = true;
      canvas.classList.add('dragging');
      moveTo(drag.x + dx, drag.y + dy);
    }
    hover(pointerCell(event));
  });
  canvas.addEventListener('pointerup', event => {
    if (!drag || drag.id !== event.pointerId) return;
    if (!drag.moved) select(pointerCell(event));
  });
  // Fires after pointerup and after pointercancel.
  canvas.addEventListener('lostpointercapture', () => {
    drag = null;
    canvas.classList.remove('dragging');
  });
  canvas.addEventListener('pointerleave', () => hover(null));
  canvas.addEventListener('wheel', event => {
    event.preventDefault();
    if (drag) return;
    const pixels = event.deltaMode === 1 ? event.deltaY * 16 : event.deltaY;
    const bounds = canvas.getBoundingClientRect();
    // Trackpad pinches arrive as ctrl+wheel with much smaller deltas.
    zoom(Math.exp(-pixels * (event.ctrlKey ? 0.01 : 0.002)),
      event.clientX - bounds.left, event.clientY - bounds.top);
    hover(pointerCell(event));
  }, { passive: false });

  const ARROWS = new Map([
    ['ArrowLeft', [-1, 0]], ['ArrowRight', [1, 0]], ['ArrowUp', [0, -1]], ['ArrowDown', [0, 1]],
  ]);
  canvas.addEventListener('keydown', event => {
    if (!world || event.metaKey || event.ctrlKey || event.altKey) return;
    const step = ARROWS.get(event.key);
    if (step) {
      const { width, height } = world.data;
      const next = selected
        ? { x: selected.x + step[0], y: selected.y + step[1] }
        : { x: Math.floor(width / 2), y: Math.floor(height / 2) };
      if (inside(next.x, next.y)) {
        select(next);
        reveal(next);
      }
    } else if (event.key === '+' || event.key === '=') zoom(1.25);
    else if (event.key === '-') zoom(0.8);
    else if (event.key === '0') fit();
    else if (event.key === 'Escape') select(null);
    else return;
    event.preventDefault();
  });

  $('layers').addEventListener('change', () => {
    renderInspector();
    requestDraw();
  });

  $('zoom-in').addEventListener('click', () => zoom(1.25));
  $('zoom-out').addEventListener('click', () => zoom(0.8));
  $('fit').addEventListener('click', () => { if (world) fit(); });
  $('example').addEventListener('click', () => showExample());
  $('routes').addEventListener('click', () => showExample(window.OniSnapshot.utilityExample));
  $('ranch').addEventListener('click', () => showExample(window.OniSnapshot.ranchExample));
  $('choose-icons').addEventListener('click', () => $('icons').click());
  $('clear-icons').addEventListener('click', () => {
    for (const image of icons.values()) image.close();
    icons.clear();
    $('clear-icons').disabled = true;
    $('icon-status').textContent = 'Letter markers · No icons loaded';
    renderInspector();
    requestDraw();
  });
  $('icons').addEventListener('change', async event => {
    const files = Array.from(event.target.files);
    event.target.value = '';
    if (!files.length) return;
    // Only explicit local file selections can supply pixels. Snapshot IDs are lookup keys.
    $('choose-icons').disabled = $('clear-icons').disabled = true;
    let skipped = 0;
    for (const file of files) {
      const id = file.name.replace(/\.png$/i, '');
      try {
        if (!id || id === file.name || file.size > 4194304) throw Error('Invalid PNG');
        const header = new DataView(await file.slice(0,24).arrayBuffer());
        if (header.getUint32(0) !== 0x89504e47 || header.getUint32(4) !== 0x0d0a1a0a ||
            header.getUint32(16) > 1024 || header.getUint32(20) > 1024) throw Error('Invalid PNG');
        const image = await createImageBitmap(file);
        icons.get(id)?.close();
        icons.set(id, image);
      } catch {
        skipped++;
      }
    }
    $('choose-icons').disabled = false;
    $('clear-icons').disabled = !icons.size;
    $('icon-status').textContent = `${icons.size} local icons · This tab only` +
      (skipped ? ` · ${skipped} skipped. Use valid PNGs up to 1024×1024 and 4 MiB each.` : '');
    renderInspector();
    requestDraw();
  });
  $('error-close').addEventListener('click', () => { $('error').hidden = true; });
  $('file').addEventListener('change', event => {
    const [file] = event.target.files;
    if (file) openFile(file);
    event.target.value = ''; // lets the same file be reopened after an edit
  });
  for (const input of document.querySelectorAll('input[name="mode"]')) {
    input.addEventListener('change', () => {
      mode = input.value;
      if (!world) return;
      renderLegend();
      requestDraw();
    });
  }

  window.addEventListener('dragover', event => {
    event.preventDefault();
    if (event.dataTransfer.types.includes('Files')) document.body.classList.add('dropping');
  });
  window.addEventListener('dragleave', event => {
    if (!event.relatedTarget) document.body.classList.remove('dropping');
  });
  window.addEventListener('drop', event => {
    event.preventDefault();
    document.body.classList.remove('dropping');
    const { files } = event.dataTransfer;
    if (files.length > 1) showError('Drop one snapshot file at a time.');
    else if (files.length === 1) openFile(files[0]);
  });

  new ResizeObserver(() => {
    if (!world) return;
    if (fitted) fit();
    else requestDraw();
  }).observe(canvas);

  // Browsers may restore the previous radio choice on reload.
  mode = document.querySelector('input[name="mode"]:checked').value;
  showExample();
})();
