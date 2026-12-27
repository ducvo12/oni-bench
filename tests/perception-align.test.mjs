// Run with node --test tests/perception-align.test.mjs. Raw views are the existing synthetic swatches on padding.
import assert from "node:assert/strict";
import {spawnSync} from "node:child_process";
import {existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, statSync, symlinkSync,
  writeFileSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
import test from "node:test";
import {fileURLToPath} from "node:url";
import {crc32} from "node:zlib";
import {alignPair, main} from "../perception/align.mjs";
import {encode, readImage, syntheticPair} from "../perception/images.mjs";
import {main as pilot} from "../perception/pilot.mjs";

const REPO = fileURLToPath(new URL("..", import.meta.url));
const SWATCH = 64;
const LAYOUT = [[0, 1, 2, 2], [2, 2, 0, 1], [1, 0, 1, 0]];
const MARKS = [[0, 0], [3, 0], [1, 1], [0, 2], [3, 2]];
const HUD = 250;
const PAD = 70; // more than one tile, so a shifted crop stays inside the screenshot

// Copy the top left tilePx square of each existing swatch into a padded screenshot.
function draw(source, layout, {x: left, y: top}, tilePx = SWATCH, margin = PAD) {
  const {width: stride, rgb} = readImage(source);
  const width = left + layout[0].length * tilePx + margin;
  const height = top + layout.length * tilePx + margin;
  const out = Buffer.alloc(width * height * 3, HUD);
  layout.forEach((row, cy) => row.forEach((swatch, cx) => {
    for (let y = 0; y < tilePx; y++) {
      const from = (y * stride + swatch * SWATCH) * 3;
      rgb.copy(out, ((top + cy * tilePx + y) * width + left + cx * tilePx) * 3, from, from + tilePx * 3);
    }
  }));
  return encode(out, width, height);
}

function evidenceFor(snapshot, origin, tilePx = SWATCH, marks = MARKS) {
  const size = {width: snapshot.width * tilePx, height: snapshot.height * tilePx};
  return {
    crop: {...origin, ...size},
    landmarks: marks.map(([x, y]) => ({
      cell: {x, y}, element: snapshot.cells[y * snapshot.width + x].element,
      pixel: {x: origin.x + x * tilePx + (tilePx >> 1), y: origin.y + y * tilePx + (tilePx >> 1)}
    })),
    landmarksIdentified: true,
    obstructions: [{x: 0, y: 0, width: origin.x + size.width + PAD, height: 6}],
    obstructionsListed: true
  };
}

const ORIGINS = {native: {x: 77, y: 71}, simplified: {x: 95, y: 90}};
function setup({layout = LAYOUT, tiles = {native: SWATCH, simplified: SWATCH}, marks} = {}) {
  const pair = syntheticPair();
  const snapshot = {
    ...pair.snapshot, width: layout[0].length, height: layout.length,
    cells: layout.flatMap((row, y) => row.map((swatch, x) => ({...pair.snapshot.cells[swatch], x, y})))
  };
  const {world, cycle, width, height} = snapshot;
  const c = {snapshot, evidence: {world, cycle, width, height, samePause: true}, raw: {}, expected: {}};
  for (const name of ["native", "simplified"]) {
    c.raw[name] = draw(pair[name], layout, ORIGINS[name], tiles[name]);
    c.expected[name] = draw(pair[name], layout, {x: 0, y: 0}, tiles[name], 0);
    c.evidence[name] = evidenceFor(snapshot, ORIGINS[name], tiles[name], marks);
  }
  return c;
}
const run = c => alignPair(c.snapshot, c.raw.native, c.raw.simplified, c.evidence);

function useAnchors(c, name, a = [0, 0], b = [4, 3]) {
  const view = c.evidence[name];
  const {x, y} = view.crop;
  delete view.crop;
  view.anchors = [a, b].map(([gx, gy]) =>
    ({grid: {x: gx, y: gy}, pixel: {x: x + gx * SWATCH, y: y + gy * SWATCH}}));
}

function withChunk(png, type, body) {
  const tagged = Buffer.concat([Buffer.from(type), Buffer.from(body)]);
  const length = Buffer.alloc(4);
  const crc = Buffer.alloc(4);
  length.writeUInt32BE(body.length);
  crc.writeUInt32BE(crc32(tagged));
  return Buffer.concat([png.subarray(0, 33), length, tagged, crc, png.subarray(33)]);
}

test("crop metadata and anchors both reproduce every grid pixel exactly", () => {
  const byCrop = setup();
  assert.deepEqual(run(byCrop), {tilePx: SWATCH, ...byCrop.expected});
  const byAnchors = setup();
  useAnchors(byAnchors, "native");
  useAnchors(byAnchors, "simplified", [3, 0], [1, 2]); // interior grid lines in any order
  assert.deepEqual(run(byAnchors), {tilePx: SWATCH, ...byAnchors.expected});
  const touching = setup();
  touching.evidence.native.obstructions.push({x: 0, y: 0, width: ORIGINS.native.x, height: 300});
  assert.doesNotThrow(() => run(touching));
});

test("v5 features exclude all occupied cells from alignment landmarks", () => {
  const c = setup();
  c.snapshot.version = 5;
  const cells = [{x:1,y:0},{x:2,y:0}];
  c.snapshot.entities.push({kind:"feature", id:"SetLocker", cells});
  assert.doesNotThrow(() => run(c));
  cells[1] = {x:1,y:1};
  assert.throws(() => run(c), /covered by a reported object/);
});

test("reject bad evidence in either view", () => {
  const cases = {
    "crop drifts one pixel": [v => { v.crop.x += 1; }, /middle/],
    "crop one tile right": [v => { v.crop.x += SWATCH; }, /middle/],
    "crop one tile up": [v => { v.crop.y -= SWATCH; }, /middle/],
    "half a tile left": [v => { v.crop.x -= SWATCH / 2; }, /middle/],
    "relabelled one-tile shift": [v => { v.landmarks.forEach(l => { l.cell.x = (l.cell.x + 1) % 4; }); }, /snapshot element/],
    "wrong element": [v => { v.landmarks[2].element = "Water"; }, /snapshot element/],
    "unequal axes": [v => { v.crop.height -= 3; }, /scales differ/],
    "fractional pixels": [v => { v.crop.width += 2; v.crop.height += 1.5; }, /whole numbers/],
    "wrong whole scale": [v => { v.crop.width -= 4 * 24; v.crop.height -= 3 * 24; }, /middle/],
    "crop out of bounds": [v => { v.crop.x += PAD + 1; }, /leaves the screenshot/],
    "negative crop": [v => { v.crop.x = -1; }, /whole numbers/],
    "empty crop": [v => { v.crop.width = v.crop.height = 0; }, /whole number of pixels/],
    "HUD overlaps by one pixel": [v => { v.obstructions[0].height = v.crop.y + 1; }, /overlaps/],
    "HUD inside": [v => { v.obstructions.push({x: v.crop.x + 9, y: v.crop.y + 9, width: 1, height: 1}); }, /overlaps/],
    "empty obstruction": [v => { v.obstructions[0].width = 0; }, /obstruction/],
    "obstruction out of bounds": [v => { v.obstructions[0].width += 1; }, /obstruction/],
    "missing obstructions": [v => { delete v.obstructions; }, /exactly/],
    "unlisted obstructions": [v => { v.obstructionsListed = false; }, /confirmed/],
    "uncertain landmarks": [v => { v.landmarksIdentified = "probably"; }, /confirmed/],
    "missing confirmation": [v => { delete v.landmarksIdentified; }, /exactly/],
    "private note": [v => { v.note = "x"; }, /exactly/],
    "crop and anchors": [v => { v.anchors = []; }, /exactly/],
    "neither crop nor anchors": [v => { delete v.crop; }, /exactly/],
    "two landmarks": [v => { v.landmarks.length = 2; }, /three/],
    "repeated landmark": [v => { v.landmarks[1] = v.landmarks[0]; }, /repeated/],
    "landmark outside": [v => { v.landmarks[0].cell.x = 4; }, /outside/],
    "clustered landmarks": [v => { v.landmarks.forEach((l, i) => {
      if (i !== 1) return;
      l.cell.x = 1; l.pixel.x -= 2 * SWATCH; l.element = "DirtyWater";
    }); v.landmarks.splice(4, 1); }, /half the grid/]
  };
  for (const [label, [change, message]] of Object.entries(cases)) {
    for (const name of ["native", "simplified"]) {
      const c = setup();
      change(c.evidence[name]);
      assert.throws(() => run(c), error => message.test(error.message) && error.message.startsWith(name + ":"),
        `${name} ${label}`);
    }
  }
  for (const name of ["native", "simplified"]) {
    const c = setup();
    delete c.evidence[name];
    assert.throws(() => run(c), /exactly/);
  }
});

test("reject anchors with a one-pixel, scale, ordering or grid error", () => {
  const cases = [
    [a => { a[1].pixel.x++; }, /scales differ|whole number/],
    [a => { a[0].pixel.y--; }, /scales differ|whole number/],
    [a => { a[1].pixel.x += 2; a[1].pixel.y += 1.5; }, /whole numbers/],
    [a => { a[0].grid.x++; a[1].grid.x++; }, /outside/],
    [a => { a[1].pixel.x -= SWATCH; a[1].grid.x--; a[0].pixel.x += SWATCH; }, /scales differ|whole number/],
    [a => { [a[0].pixel, a[1].pixel] = [a[1].pixel, a[0].pixel]; }, /whole number/],
    [a => { a[1].grid.x = 0; }, /half the grid/],
    [a => { a.pop(); }, /two anchors/]
  ];
  for (const [change, message] of cases) {
    const c = setup();
    useAnchors(c, "native");
    change(c.evidence.native.anchors);
    assert.throws(() => run(c), message, String(change));
  }
  // Self-consistent anchors one grid line off are caught by the independent landmarks.
  const c = setup();
  useAnchors(c, "native", [1, 0], [3, 3]);
  c.evidence.native.anchors.forEach(a => { a.grid.x++; });
  assert.throws(() => run(c), /middle/);
});

test("truthful landmarks catch every one-cell shift and repetitive scenes are refused", () => {
  // Crop and cell labels are consistently off by one tile. Only the elements actually seen can reveal it.
  const everywhere = LAYOUT.flatMap((row, y) => row.map((_, x) => [x, y]));
  const {cells} = syntheticPair().snapshot;
  for (let dy = -1; dy <= 1; dy++) {
    for (let dx = -1; dx <= 1; dx++) {
      if (!dx && !dy) continue;
      const c = setup({marks: everywhere});
      const {crop, landmarks} = c.evidence.native;
      crop.x += dx * SWATCH;
      crop.y += dy * SWATCH;
      c.evidence.native.landmarks = landmarks.flatMap(({cell, pixel}) => {
        const swatch = LAYOUT[cell.y + dy]?.[cell.x + dx];
        return swatch === undefined ? [] : [{
          cell, element: cells[swatch].element, pixel: {x: pixel.x + dx * SWATCH, y: pixel.y + dy * SWATCH}
        }];
      });
      assert.throws(() => run(c), /does not match the snapshot element/, `${dx},${dy}`);
    }
  }
  const diagonal = [[0, 1, 2], [1, 2, 0], [2, 0, 1]]; // identical after a (1,-1) shift
  const marks = diagonal.flatMap((row, y) => row.map((_, x) => [x, y]));
  assert.throws(() => run(setup({layout: diagonal, marks})), /cannot rule out/);
  assert.throws(() => run(setup({layout: [[0, 1, 2]], marks: [[0, 0], [1, 0], [2, 0]]})), /half the grid/);
});

test("fog and reported objects cannot serve as landmark evidence", () => {
  const cases = [
    [s => { s.cells[5] = {x: 1, y: 1, visible: false}; }, /visible/],
    [s => { s.cells[5].phase = "gas"; }, /solid or liquid/],
    [s => { s.entities.push({kind: "critter", id: "Hatch", cells: [{x: 1, y: 1}]}); }, /covered/]
  ];
  for (const [change, message] of cases) {
    const c = setup();
    change(c.snapshot);
    assert.throws(() => run(c), message);
  }
  for (const obscure of [
    (s, i, x, y) => { s.cells[i] = {x, y, visible: false}; },
    (s, i) => { s.cells[i].phase = "unknown"; },
    (s, i, x, y) => { s.entities.push({kind: "building", id: "Tile", cells: [{x, y}]}); }
  ]) {
    const c = setup();
    c.snapshot.cells.forEach(({x, y}, i) => {
      if (!MARKS.some(([mx, my]) => mx === x && my === y)) obscure(c.snapshot, i, x, y);
    });
    assert.throws(() => run(c), /cannot rule out/);
  }
});

test("a nonwhole tile is refused even when both axes agree", () => {
  const square = [[0, 1], [2, 0]];
  const marks = [[0, 0], [1, 0], [0, 1], [1, 1]];
  const c = setup({layout: square, marks});
  c.evidence.native.crop.width++;
  c.evidence.native.crop.height++;
  assert.throws(() => run(c), /whole number of pixels/);
});

test("alignment refuses mismatched display color metadata", () => {
  for (const type of ["gAMA", "cHRM", "sRGB", "cICP", "iCCP"]) {
    const c = setup();
    c.raw.native = withChunk(c.raw.native, type, "a");
    c.raw.simplified = withChunk(c.raw.simplified, type, "b");
    assert.throws(() => run(c), /profiles differ/, type);
  }
});

test("reject mismatched pairs, headers, scales, profiles and unsupported snapshots", () => {
  assert.throws(() => run(setup({tiles: {native: SWATCH, simplified: SWATCH - 1}})), /scales differ: 64 and 63/);
  const cases = [
    [c => { c.evidence.cycle++; }, /cycle/],
    [c => { c.evidence.world = "other"; }, /world/],
    [c => { c.evidence.width--; }, /width/],
    [c => { c.evidence.samePause = null; }, /samePause/],
    [c => { delete c.evidence.samePause; }, /exactly/],
    [c => { c.snapshot.version = 3; }, /v4/],
    [c => { c.snapshot.cells.pop(); }, /complete grid/],
    [c => { c.raw.native = withChunk(c.raw.native, "iCCP", "profile"); }, /profiles differ/],
    [c => { c.raw.simplified = c.raw.native; c.evidence.simplified = c.evidence.native; }, /identical/],
    [c => { c.raw.native = c.raw.native.subarray(0, -1); }, /native: truncated/]
  ];
  for (const [change, message] of cases) {
    const c = setup();
    change(c);
    assert.throws(() => run(c), message, String(change));
  }
});

function files(t, c = setup()) {
  const dir = mkdtempSync(join(tmpdir(), "oni-align-"));
  t.after(() => rmSync(dir, {recursive: true, force: true}));
  const input = join(dir, "input");
  mkdirSync(input);
  writeFileSync(join(input, "snapshot.json"), JSON.stringify(c.snapshot));
  writeFileSync(join(input, "native-raw.png"), c.raw.native);
  writeFileSync(join(input, "simplified-raw.png"), c.raw.simplified);
  writeFileSync(join(input, "align.json"), JSON.stringify(c.evidence));
  return {dir, input, output: join(dir, "aligned")};
}

test("the command writes an unapproved private pilot input without raw metadata or HUD pixels", t => {
  const c = setup();
  c.raw.native = Buffer.concat([withChunk(c.raw.native, "tEXt", "SECRET-chunk"), Buffer.from("SECRET-tail")]);
  const {dir, input, output} = files(t, c);
  const cli = spawnSync(process.execPath, [join(REPO, "perception/align.mjs"), input, output], {encoding: "utf8"});
  assert.equal(cli.status, 0, cli.stderr);
  assert.match(cli.stdout, /Nothing is approved/);
  assert.deepEqual(readdirSync(output).sort(), ["native.png", "review.json", "simplified.png", "snapshot.json"]);
  for (const name of ["native", "simplified"]) {
    const png = readFileSync(join(output, name + ".png"));
    assert.deepEqual(png, c.expected[name]);
    assert.ok(!readImage(png).rgb.includes(Buffer.from([HUD, HUD, HUD])));
  }
  for (const file of readdirSync(output)) assert.ok(!readFileSync(join(output, file)).includes("SECRET"));
  if (process.platform !== "win32") {
    assert.equal(statSync(output).mode & 0o777, 0o700);
    assert.equal(statSync(join(output, "native.png")).mode & 0o777, 0o600);
  }

  const path = join(output, "review.json");
  const review = JSON.parse(readFileSync(path));
  assert.deepEqual(review, {
    alignment: {world: "synthetic", cycle: 0, width: 4, height: 3, tilePx: SWATCH, samePause: false, sameCrop: false},
    cleanViews: false, questions: []
  });
  const packed = join(dir, "run");
  assert.throws(() => pilot(["pack", output, packed]), /attested/);
  assert.ok(!existsSync(packed));
  // Stand in for the operator.
  Object.assign(review.alignment, {samePause: true, sameCrop: true});
  review.cleanViews = true;
  review.questions = [{x: 3, y: 1, kind: "liquid", expected: "polluted_water", checkedBoth: true}];
  writeFileSync(path, JSON.stringify(review));
  pilot(["pack", output, packed]);
  assert.equal(readdirSync(join(packed, "packets")).length, 2);
  assert.throws(() => main([input, output]), /EEXIST/);
});

test("failures write nothing, quote no private text and refuse tracked repository paths", t => {
  const {dir, input, output} = files(t);
  const tracked = join(REPO, "perception", "align-test-must-not-exist");
  const link = join(dir, "link");
  symlinkSync(join(REPO, "perception"), link);
  for (const path of [tracked, join(link, "align-test-must-not-exist"), join(REPO, "align-test-must-not-exist")]) {
    assert.throws(() => main([input, path]), /only under runs/);
    assert.ok(!existsSync(path));
  }
  writeFileSync(join(input, "align.json"), "SECRET not json");
  assert.throws(() => main([input, output]), error => /Invalid JSON/.test(error.message) && !/SECRET/.test(error.message));
  assert.ok(!existsSync(output));
  assert.throws(() => main([input]), /Usage/);
});
