// Half-segments stop at the cell edge. The decoder checks the opposite half.
(() => {
  'use strict';
  const {directions} = OniSnapshot;
  const styles = {
    gas:        {name: 'Gas',        color: '#a1e5b2', width: .43, offset: 0},
    liquid:     {name: 'Liquid',     color: '#53c9ff', width: .25, offset: 0},
    wire:       {name: 'Power',      color: '#ffd166', width: .09, offset: 0},
    rail:       {name: 'Rail',       color: '#ef9e79', width: .13, offset: -.32},
    automation: {name: 'Automation', color: '#ec9bec', width: .08, offset: .32},
  };

  const dark = '#0d2233';
  function pen(b, network) {
    const {width, offset, color} = styles[network];
    const size = Math.min(b.w, b.h);
    const x = b.left + b.w * (.5 + offset);
    const y = b.top + b.h * (.5 + offset);
    const thickness = Math.max(1, size * width);
    const rim = Math.max(0.7, size * .035);
    return {x, y, size, thickness, rim, color};
  }

  function segment(g, b, utility, focus) {
    if (!b.w || !b.h) return;
    const {network, connections} = utility;
    const {x, y, size, thickness, rim, color} = pen(b, network);
    g.save();
    g.beginPath();
    g.rect(b.left, b.top, b.w, b.h);
    g.clip();
    g.globalAlpha = focus ? 1 : .70;
    const circle = (r, fill) => {
      g.fillStyle = fill;
      g.beginPath();
      g.arc(x, y, r, 0, Math.PI * 2);
      g.fill();
    };
    if (!connections) {
      // Unknown stays hollow. Known zero has a filled, flat-ended cap.
      const r = focus ? size * .19 : Math.max(1, thickness * .45);
      circle(r + rim, dark);
      circle(r, color);
      if (connections === null) circle(r * .61, dark);
      g.restore();
      return;
    }

    const arms = new Path2D();
    for (const d of connections) {
      const [dx, dy] = directions[d];
      arms.moveTo(x, y);
      arms.lineTo(x + dx * b.w, y + dy * b.h);
    }
    g.strokeStyle = dark;
    g.lineWidth = thickness + rim * 2;
    g.stroke(arms);
    circle(thickness / 2 + rim, dark);
    g.strokeStyle = color;
    g.lineWidth = thickness;
    g.stroke(arms);
    circle(thickness / 2, color);
    if (connections.length >= 3) {
      const r = Math.max(thickness * .63, size * .11);
      circle(r + rim, dark);
      circle(r, color);
      circle(r * .48, dark);
    }
    g.restore();
  }

  function buried(world, x, y) {
    const i = y * world.data.width + x;
    return world.cells[i].phase === 'solid' || world.solidTiles.has(i);
  }

  function drawBridge(g, world, boxOf, {bridge, cells}, focus) {
    const clip = new Path2D();
    const [a, mid, b] = cells.map(({x, y}) => {
      const box = boxOf(x, y);
      if (focus || !buried(world, x, y)) clip.rect(box.left, box.top, box.w, box.h);
      return pen(box, bridge);
    });
    if (!mid.size) return;
    const horizontal = cells[0].y === cells[2].y;
    // A quadratic reaches half the control point's displacement at its apex.
    const clearance = (.5 + styles[bridge].offset) * mid.size - mid.thickness / 2 - mid.rim;
    const rise = Math.max(0, Math.min(.32 * mid.size, clearance));
    g.save();
    g.clip(clip);
    g.globalAlpha = focus ? 1 : .70;
    g.lineCap = 'round';
    g.beginPath();
    g.moveTo(a.x, a.y);
    g.quadraticCurveTo(mid.x - (horizontal ? 0 : rise * 2),
      mid.y - (horizontal ? rise * 2 : 0), b.x, b.y);
    g.strokeStyle = dark;
    g.lineWidth = mid.thickness + 2 * mid.rim;
    g.stroke();
    g.strokeStyle = mid.color;
    g.lineWidth = mid.thickness;
    g.stroke();
    g.restore();
  }

  function draw(g, world, boxOf, range, focus) {
    for (const [network, entities] of world.utilities) {
      if (focus && network !== focus) continue;
      for (const {cells, utility} of entities) {
        const {x, y} = cells[0];
        if (x < range.x0 || x >= range.x1 || y < range.y0 || y >= range.y1) continue;
        if (!focus && buried(world, x, y)) continue;
        segment(g, boxOf(x, y), utility, focus);
      }
    }
    for (const entity of world.bridges) {
      if (focus && entity.bridge !== focus) continue;
      if (entity.cells.some(({x, y}) => x >= range.x0 && x < range.x1 && y >= range.y0 && y < range.y1)) {
        drawBridge(g, world, boxOf, entity, focus);
      }
    }
  }

  globalThis.OniUtilities = {draw, styles};
})();
