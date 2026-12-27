// Cut the exported grid out of two raw screenshots of one pause. See ALIGNMENT.md.
// Copies whole pixels, never resamples, and leaves every approval in the output false.
import {mkdirSync, readFileSync, realpathSync, writeFileSync} from "node:fs";
import {basename, dirname, join, relative, resolve, sep} from "node:path";
import {fileURLToPath, pathToFileURL} from "node:url";
import "../renderer/snapshot.js";
import {encode, readImage} from "./images.mjs";

const REPO = realpathSync.native(fileURLToPath(new URL("..", import.meta.url)));
const VIEW_KEYS = "landmarks,landmarksIdentified,obstructions,obstructionsListed";

function check(ok, message) {
  if (!ok) throw Error(message);
}

// Exact fields catch typos and stop private notes from travelling with the evidence.
function only(value, keys, name) {
  check(value && typeof value === "object" && Object.keys(value).sort().join() === keys,
    `${name} must have exactly these fields: ${keys}`);
}

function integers(value, keys, name) {
  only(value, keys, name);
  check(Object.values(value).every(n => Number.isSafeInteger(n) && n >= 0),
    `${name} must use nonnegative whole numbers`);
}

// Nearby points hide scale errors.
function spread(points, grid, name) {
  for (const [axis, size] of [["x", grid.width], ["y", grid.height]]) {
    const values = points.map(p => p[axis]);
    check((Math.max(...values) - Math.min(...values)) * 2 >= size,
      `${name} must span at least half the grid in both directions`);
  }
}

function cropFrom({crop, anchors}, grid) {
  if (crop !== undefined) {
    integers(crop, "height,width,x,y", "crop");
    return crop;
  }
  check(Array.isArray(anchors) && anchors.length === 2, "exactly two anchors are required");
  for (const anchor of anchors) {
    only(anchor, "grid,pixel", "anchor");
    integers(anchor.grid, "x,y", "anchor grid");
    integers(anchor.pixel, "x,y", "anchor pixel");
    check(anchor.grid.x <= grid.width && anchor.grid.y <= grid.height, "anchor is outside the grid");
  }
  spread(anchors.map(a => a.grid), grid, "anchors");
  const [a, b] = anchors;
  const tileX = (b.pixel.x - a.pixel.x) / (b.grid.x - a.grid.x);
  const tileY = (b.pixel.y - a.pixel.y) / (b.grid.y - a.grid.y);
  return {
    x: a.pixel.x - a.grid.x * tileX, y: a.pixel.y - a.grid.y * tileY,
    width: grid.width * tileX, height: grid.height * tileY
  };
}

function checkLandmarks(landmarks, crop, tilePx, world) {
  const {width, height} = world.data;
  check(Array.isArray(landmarks) && landmarks.length >= 3, "at least three landmarks are required");
  const seen = new Set();
  for (const landmark of landmarks) {
    only(landmark, "cell,element,pixel", "landmark");
    const {cell, pixel, element} = landmark;
    integers(cell, "x,y", "landmark cell");
    integers(pixel, "x,y", "landmark pixel");
    const name = `landmark (${cell.x},${cell.y})`;
    check(cell.x < width && cell.y < height, `${name} is outside the grid`);
    const i = cell.y * width + cell.x;
    check(!seen.has(i), `${name} is repeated`);
    seen.add(i);
    const known = world.cells[i];
    check(known.visible && ["solid", "liquid"].includes(known.phase), `${name} must be visible solid or liquid terrain`);
    check(!world.entitiesAt.has(i), `${name} is covered by a reported object`);
    check(known.element === element, `${name} does not match the snapshot element`);
    for (const axis of ["x", "y"]) {
      const center = crop[axis] + Math.floor((cell[axis] + 0.5) * tilePx);
      check(pixel[axis] === center, `${name} pixel is not in the middle of that cell under this crop`);
    }
  }
  spread(landmarks.map(l => l.cell), {width, height}, "landmarks");

  // If the crop were off by one cell, some landmark would have to contradict the snapshot.
  // Fog, cells off the grid and missing objects prove nothing.
  for (let dy = -1; dy <= 1; dy++) {
    for (let dx = -1; dx <= 1; dx++) {
      if (!dx && !dy) continue;
      check(landmarks.some(({cell, element}) => {
        const x = cell.x + dx;
        const y = cell.y + dy;
        if (x < 0 || x >= width || y < 0 || y >= height) return false;
        const i = y * width + x;
        const other = world.cells[i];
        return other.visible && other.phase !== "unknown" && !world.entitiesAt.has(i) && other.element !== element;
      }), `landmarks cannot rule out a one-cell shift of (${dx},${dy}). Add one whose neighbor there is a different element`);
    }
  }
}

function cut(view, image, world) {
  const keys = view && typeof view === "object" ? Object.keys(view).sort().join() : "";
  check(keys === "anchors," + VIEW_KEYS || keys === "crop," + VIEW_KEYS,
    `evidence must have either crop or anchors, plus exactly these fields: ${VIEW_KEYS}`);
  check(view.landmarksIdentified === true && view.obstructionsListed === true,
    "landmarksIdentified and obstructionsListed must both be confirmed");
  const grid = world.data;
  const crop = cropFrom(view, grid);
  const tilePx = crop.width / grid.width;
  check(tilePx === crop.height / grid.height, "horizontal and vertical scales differ");
  check(Number.isInteger(tilePx) && tilePx > 0, "each tile must cover a whole number of pixels");
  const inImage = r => r.x >= 0 && r.y >= 0 && r.x + r.width <= image.width && r.y + r.height <= image.height;
  check(inImage(crop), "crop leaves the screenshot");

  check(Array.isArray(view.obstructions), "obstructions must be a list");
  for (const box of view.obstructions) {
    integers(box, "height,width,x,y", "obstruction");
    check(box.width && box.height && inImage(box), "obstruction is empty or leaves the screenshot");
    check(box.x >= crop.x + crop.width || box.x + box.width <= crop.x ||
      box.y >= crop.y + crop.height || box.y + box.height <= crop.y, "an obstruction or HUD area overlaps the crop");
  }
  checkLandmarks(view.landmarks, crop, tilePx, world);

  const rows = Array.from({length: crop.height}, (_, y) => {
    const start = ((crop.y + y) * image.width + crop.x) * 3;
    return image.rgb.subarray(start, start + crop.width * 3);
  });
  return {tilePx, png: encode(Buffer.concat(rows), crop.width, crop.height)};
}

export function alignPair(snapshot, nativePNG, simplifiedPNG, evidence) {
  check([4, 5].includes(snapshot?.version), "a v4 or v5 snapshot is required");
  const world = globalThis.OniSnapshot.prepare(snapshot);
  only(evidence, "cycle,height,native,samePause,simplified,width,world", "align.json");
  for (const key of ["world", "cycle", "width", "height"]) {
    check(evidence[key] === snapshot[key], `${key} does not match the snapshot`);
  }
  check(evidence.samePause === true, "samePause must be confirmed");
  const view = (name, png) => {
    try {
      const image = readImage(png);
      return {profile: image.profile, ...cut(evidence[name], image, world)};
    } catch (error) {
      throw Error(`${name}: ${error.message}`, {cause: error});
    }
  };
  const native = view("native", nativePNG);
  const simplified = view("simplified", simplifiedPNG);
  check(native.tilePx === simplified.tilePx,
    `scales differ: ${native.tilePx} and ${simplified.tilePx} pixels per tile. Recapture, do not resize`);
  check(native.profile.equals(simplified.profile), "embedded color profiles differ");
  check(!native.png.equals(simplified.png), "both crops contain identical pixels");
  return {tilePx: native.tilePx, native: native.png, simplified: simplified.png};
}

function readJSON(path) {
  const text = readFileSync(path, "utf8").replace(/^\uFEFF/, "");
  try { return JSON.parse(text); }
  catch { throw Error("Invalid JSON in " + path); } // the parser's message would quote the file
}

// Inside this repository only runs/ and artifacts/ are ignored by Git.
function privatePath(output) {
  const path = join(realpathSync.native(dirname(resolve(output))), basename(resolve(output)));
  const parts = relative(REPO, path).split(sep);
  check(parts[0] === ".." || parts[0] === "runs" || parts[0] === "artifacts",
    "Inside the repository, write only under runs/ or artifacts/.");
  return path;
}

export function main(args) {
  check(args.length === 2, "Usage: node perception/align.mjs INPUT OUTPUT");
  const [input, output] = args;
  const dir = privatePath(output);
  const snapshot = readJSON(join(input, "snapshot.json"));
  const {tilePx, native, simplified} = alignPair(snapshot, readFileSync(join(input, "native-raw.png")),
    readFileSync(join(input, "simplified-raw.png")), readJSON(join(input, "align.json")));
  const {world, cycle, width, height} = snapshot;
  const review = {
    alignment: {world, cycle, width, height, tilePx, samePause: false, sameCrop: false},
    cleanViews: false, questions: []
  };
  mkdirSync(dir, {mode: 0o700}); // fails if it exists
  const save = (name, data) => writeFileSync(join(dir, name), data, {mode: 0o600, flag: "wx"});
  save("snapshot.json", JSON.stringify(snapshot) + "\n");
  save("native.png", native);
  save("simplified.png", simplified);
  save("review.json", JSON.stringify(review, null, 2) + "\n");
  return `Cropped both views at ${tilePx} pixels per tile. Nothing is approved. ` +
    "Inspect both crops, then complete review.json by hand before running pilot.mjs pack.";
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try { console.log(main(process.argv.slice(2))); }
  catch (error) { console.error(error.message); process.exitCode = 1; }
}
