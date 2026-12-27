// Original schematic symbols. Only reported cells may receive paint.
(() => {
  'use strict';
  const ink = '#162433', metal = '#8197a9', light = '#d6e4e9', gold = '#ffbf58';
  const styles = new Map();
  for (const [style, ids] of Object.entries({
    wall: ['ExteriorWall', 'Wallpaper'],
    trim: ['CornerMoulding', 'CrownMoulding'],
    bridge: ['LiquidConduitBridge', 'GasConduitBridge', 'SolidConduitBridge', 'WireBridge', 'WireRefinedBridge', 'LogicWireBridge'],
    decor: ['CanvasWide', 'FlowerVaseHanging', 'Sculpture'],
    ladder: ['Ladder', 'LadderFast', 'LadderPlastic'],
    pole: ['FirePole', 'Pole'],
    tile: ['Tile', 'InsulationTile', 'MetalTile', 'MeshTile', 'GasPermeableMembrane',
      'BunkerTile', 'PlasticTile', 'GlassTile', 'CarpetTile', 'FarmTile', 'HydroponicFarm'],
  })) {
    for (const id of ids) styles.set(id, style);
  }

  // Symbols use a 100 by 100 coordinate system. Different layers share the
  // footprint clip, including holes in a non-rectangular or disconnected shape.
  function symbol(g, type, id) {
    function rect(color, x, y, w, h) {
      g.fillStyle = color;
      g.fillRect(x, y, w, h);
    }
    function oval(color, x, y, rx, ry) {
      g.fillStyle = color;
      g.beginPath();
      g.ellipse(x, y, rx, ry, 0, 0, 2 * Math.PI);
      g.fill();
    }
    switch (type) {
      case 'decor':
        rect('#192f40', 3, 5, 94, 93);
        rect('#ba805b', 8, 10, 84, 80);
        rect('#fff7', 10, 12, 80, 6);
        g.fillStyle = 'white';
        g.font = 'bold 56px system-ui';
        g.textAlign = 'center';
        g.textBaseline = 'alphabetic';
        g.fillText(id[0], 50, 72, 78);
        break;
      case 'wall':
        rect('#263442', 0, 0, 100, 100);
        rect('#aabbc2', 2, 2, 96, 96);
        rect('#c8dadf', 3, 3, 94, 7);
        oval('#364b5b', 13, 14, 5, 5);
        oval('#364b5b', 87, 86, 5, 5);
        break;
      case 'trim':
        rect(ink, 0, 0, 100, 20);
        rect(light, 0, 3, 100, 11);
        break;
      case 'bridge':
        // Plans, rails and irregular footprints keep an open frame.
        rect(light, 5, 7, 90, 4);
        rect(light, 5, 89, 90, 4);
        rect(ink, 4, 7, 5, 86);
        rect(ink, 91, 7, 5, 86);
        break;
      case 'ladder':
        for (const x of [14, 68]) {
          rect(ink, x, 0, 18, 100);
          rect(gold, x+4, 0, 9, 100);
        }
        for (const y of [18, 65]) {
          rect(ink, 14, y, 72, 17);
          rect('#ffe5a5', 18, y+3, 64, 8);
        }
        break;
      case 'pole':
        // Keep both edges of a centred liquid pipe visible behind the pole.
        rect(ink, 44, 0, 12, 100);
        rect('#c87541', 46, 0, 8, 100);
        rect('#ffe2ab', 47, 0, 3, 100);
        break;
      case 'tile':
        rect(ink, 0, 0, 100, 100);
        if (id === 'FarmTile') {
          rect('#79543b', 5, 4, 90, 89);
          rect('#c59565', 5, 4, 90, 19);
          for (const x of [19, 45, 71]) rect(ink, x, 39, 10, 39);
          break;
        }
        rect(metal, 3, 4, 94, 90);
        rect(light, 3, 4, 94, 17);
        rect('#435365', 3, 76, 94, 18);
        for (const x of [18, 82]) oval(ink, x, 48, 6, 6);
        break;
    }
  }

  function style(entity) {
    if (entity.kind === 'building' || entity.kind === 'blueprint') return styles.get(entity.id);
  }

  // Only the recorded kind gets a marker. Identity comes from the inspector.
  function marker(g, kind, size) {
    const side = Math.min(size, 21);
    const offset = (size - side) / 2;
    g.fillStyle = 'rgb(23 30 38 / .88)';
    g.fillRect(offset, offset, side, side);
    g.fillStyle = '#f4f6f8';
    g.font = 'bold ' + side * .72 + 'px system-ui';
    g.textAlign = 'center';
    g.textBaseline = 'middle';
    g.fillText(kind[0].toUpperCase(), size / 2, size / 2, side);
  }

  function icon(g, image, w, h) {
    const scale = Math.min(w / image.width, h / image.height);
    const width = image.width * scale, height = image.height * scale;
    g.drawImage(image, (w-width)/2, h-height, width, height);
  }

  function structure(g, entity, boxOf, gas, image) {
    const plan = entity.kind === 'blueprint';
    const type = style(entity);
    const path = new Path2D();
    let left = Infinity, top = Infinity, right = -Infinity, bottom = -Infinity;
    for (const {x, y} of entity.cells) {
      const b = boxOf(x, y);
      path.rect(b.left, b.top, b.w, b.h);
      left = Math.min(left, b.left);
      top = Math.min(top, b.top);
      right = Math.max(right, b.left+b.w);
      bottom = Math.max(bottom, b.top+b.h);
    }
    g.save();
    g.clip(path);
    g.globalAlpha = gas ? 0.28 : plan ? 0.46 : type === 'wall' ? 0.4 : 0.95;
    g.save();
    g.translate(left, top);
    if (image) icon(g, image, right-left, bottom-top);
    else if (type) {
      g.scale((right-left)/100, (bottom-top)/100);
      symbol(g, type, entity.id);
    } else {
      // The bounding box's centre may be a gap or fog. Label a reported cell.
      const anchor = entity.cells[0];
      const b = boxOf(anchor.x, anchor.y);
      g.fillStyle = 'rgb(24 33 43 / .22)';
      g.fillRect(0, 0, right-left, bottom-top);
      g.strokeStyle = 'rgb(234 241 247 / .65)';
      g.lineWidth = 2;
      g.strokeRect(0, 0, right-left, bottom-top);
      g.translate(b.left-left, b.top-top);
      marker(g, entity.kind, b.w);
    }
    g.restore();
    if (plan) {
      g.globalAlpha = gas ? 0.65 : 1;
      g.fillStyle = 'rgb(15 161 220 / .29)';
      g.fill(path);
      g.lineWidth = 3;
      g.strokeStyle = '#123657';
      g.stroke(path);
      g.setLineDash([5, 3]);
      g.strokeStyle = '#7affff';
      g.stroke(path);
    }
    g.restore();
  }

  function duplicants(g, b, count, labeled) {
    // The badge must stay in the foot cell, even if the cell above is fog.
    const space = Math.max(1, labeled ? b.h - 15 : b.h);
    const size = Math.min(b.w, space, 52);
    if (size < 1) return;
    g.save();
    g.translate(b.left+b.w/2, b.top+space/2);
    g.scale(size/100, size/100);
    g.fillStyle = '#ffdc45';
    g.strokeStyle = '#3a2809';
    g.lineWidth = 5;
    g.beginPath();
    g.arc(0, 0, 45, 0, Math.PI*2);
    g.fill();
    g.stroke();
    g.fillStyle = '#39270d';
    if (count > 1) {
      g.font = 'bold 60px system-ui';
      g.textAlign = 'center';
      g.textBaseline = 'middle';
      g.fillText(String(count), 0, 0, 68);
    } else {
      g.beginPath();
      g.arc(0, -12, 15, 0, Math.PI*2);
      g.fill();
      g.beginPath();
      g.ellipse(0, 24, 24, 17, Math.PI, 0, Math.PI);
      g.fill();
    }
    g.restore();
  }

  function occupants(g, b, entries, labeled, icons) {
    const h = b.h - (labeled ? 15 : 0);
    if (h <= 0 || !b.w) return;
    const dupes = entries.filter(e => e.kind === 'duplicant').length;
    if (dupes === entries.length) return duplicants(g, b, dupes, labeled);
    let items = entries.filter(e => e.kind !== 'duplicant').reverse();
    if (dupes) items.unshift({kind: 'duplicant'});
    // A crowded ranch can hide every egg behind repeated critter icons.
    if (items.length > 4) {
      const first = new Map();
      const repeats = [];
      for (const item of items) {
        if (first.has(item.kind)) repeats.push(item);
        else first.set(item.kind, item);
      }
      items = [...first.values(), ...repeats];
    }
    const cols = items.length > 1 ? 2 : 1;
    const rows = items.length > 2 ? 2 : 1;
    const size = Math.min(b.w / cols, h / rows);
    for (let i = 0; i < Math.min(4, items.length); i++) {
      const {id, kind} = items[i];
      const left = b.left + (i % cols + .5)*b.w/cols - size/2;
      const top = b.top + h - (rows - Math.floor(i/cols))*size;
      if (kind === 'duplicant') {
        duplicants(g, {left, top, w:size, h:size}, dupes, false);
        continue;
      }
      g.save();
      g.translate(left, top);
      if (i === 3 && items.length > 4) {
        g.fillStyle = ink;
        g.fillRect(0, 0, size, size);
        g.fillStyle = 'white';
        g.font = 'bold ' + size*.62 + 'px system-ui';
        g.textAlign = 'center';
        g.textBaseline = 'middle';
        g.fillText('+' + (items.length-3), size/2, size/2, size);
      } else if (icons.has(id)) icon(g, icons.get(id), size, size);
      else marker(g, kind, size);
      g.restore();
    }
  }

  globalThis.OniLayers = {structure, occupants, style};
})();
