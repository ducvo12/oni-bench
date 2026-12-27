// Run with node --test tests/perception-images.test.mjs. Synthetic data only.
import test from "node:test";
import assert from "node:assert/strict";
import {crc32, deflateSync, inflateSync} from "node:zlib";
import {preparePair, syntheticPair} from "../perception/images.mjs";
import "../renderer/snapshot.js";

const SIGNATURE = Buffer.from("89504e470d0a1a0a", "hex");
const SIDE = 10;
const SECRET = "PRIVATE_MARKER";

function chunk(type, body = Buffer.alloc(0)) {
  const tagged = Buffer.concat([Buffer.from(type), body]);
  const length = Buffer.alloc(4);
  const crc = Buffer.alloc(4);
  length.writeUInt32BE(body.length);
  crc.writeUInt32BE(crc32(tagged));
  return Buffer.concat([length, tagged, crc]);
}
const png = (...chunks) => Buffer.concat([SIGNATURE, ...chunks]);

function ihdr({width = SIDE, height = SIDE, depth = 8, color = 2, interlace = 0} = {}) {
  const body = Buffer.alloc(13);
  body.writeUInt32BE(width, 0);
  body.writeUInt32BE(height, 4);
  body.set([depth, color, 0, 0, interlace], 8);
  return chunk("IHDR", body);
}

// Full-range noise exercises byte wraparound. The low-range half makes Paeth ties occur.
function pixels(bpp) {
  let seed = 7;
  return Buffer.from(Array.from({length: SIDE * SIDE * bpp}, (_, i) => {
    seed = (seed * 1103515245 + 12345) % 2147483648;
    return bpp === 4 && i % 4 === 3 ? 255 : seed >> 16 & (i < SIDE * SIDE * bpp / 2 ? 255 : 7);
  }));
}

// Rows cycle through all five filters, including on the first row via the offset.
function filtered(data, bpp, offset = 0) {
  const stride = SIDE * bpp;
  const rows = [];
  for (let y = 0; y < SIDE; y++) {
    const filter = (y + offset) % 5;
    rows.push(filter);
    for (let i = 0; i < stride; i++) {
      const at = y * stride + i;
      const a = i >= bpp ? data[at - bpp] : 0;
      const b = y ? data[at - stride] : 0;
      const c = y && i >= bpp ? data[at - stride - bpp] : 0;
      const nearest = [a, b, c].reduce((best, v) =>
        Math.abs(a + b - c - v) < Math.abs(a + b - c - best) ? v : best);
      rows.push(data[at] - [0, a, b, Math.floor((a + b) / 2), nearest][filter] & 255);
    }
  }
  return Buffer.from(rows);
}

const idat = (bpp = 3, offset = 0) => chunk("IDAT", deflateSync(filtered(pixels(bpp), bpp, offset)));
const valid = () => png(ihdr(), idat(), chunk("IEND"));

function setup() {
  return {
    snapshot: {version: 4, world: "0", cycle: 3, width: 2, height: 2, cells: [], entities: []},
    alignment: {world: "0", cycle: 3, width: 2, height: 2, tilePx: 5, samePause: true, sameCrop: true}
  };
}
function prepare(native, simplified = valid()) {
  const {snapshot, alignment} = setup();
  return preparePair(snapshot, native, simplified, alignment);
}

// Parses only the promised output layout, so any extra chunk or byte fails.
function readOutput(output, width = SIDE, height = SIDE) {
  const length = output.readUInt32BE(33);
  const data = output.subarray(41, 41 + length);
  assert.deepEqual(output, png(ihdr({width, height}), chunk("IDAT", data), chunk("IEND")));
  const raw = inflateSync(data);
  assert.equal(raw.length, (width * 3 + 1) * height);
  return Buffer.concat(Array.from({length: height}, (_, y) => {
    const row = y * (width * 3 + 1);
    assert.equal(raw[row], 0);
    return raw.subarray(row + 1, row + 1 + width * 3);
  }));
}

test("decode every filter for RGB and opaque RGBA without changing pixels", () => {
  for (let offset = 0; offset < 5; offset++) {
    const rgb = png(ihdr(), idat(3, offset), chunk("IEND"));
    const rgba = png(ihdr({color: 6}), idat(4, offset), chunk("IEND"));
    const result = prepare(rgb, rgba);
    assert.deepEqual(readOutput(result.native), pixels(3));
    assert.deepEqual(readOutput(result.simplified), pixels(4).filter((_, i) => i % 4 !== 3));
  }
});

test("strip metadata, split data, compressed padding and trailing bytes without touching inputs", () => {
  const secret = Buffer.from(SECRET);
  const data = Buffer.concat([deflateSync(filtered(pixels(3), 3)), secret]);
  const dirty = png(ihdr(), chunk("tEXt", secret), chunk("PLTE", Buffer.alloc(3)),
    chunk("IDAT", data.subarray(0, 20)), chunk("IDAT", data.subarray(20)),
    chunk("eXIf", secret), chunk("IEND"), secret);
  const before = Buffer.from(dirty);
  const {native, simplified} = prepare(dirty);
  assert.deepEqual(native, simplified);
  assert.deepEqual(readOutput(native), pixels(3));
  assert.ok(!native.includes(secret));
  assert.deepEqual(dirty, before);
});

test("reject malformed, corrupt, transparent and unsupported files in either position", () => {
  const corrupt = at => {
    const bytes = valid();
    bytes.writeUInt8(bytes.at(at) ^ 1, at < 0 ? bytes.length + at : at);
    return bytes;
  };
  const raw = filtered(pixels(3), 3);
  const stream = deflateSync(raw);
  const badAdler = Buffer.from(stream);
  badAdler[badAdler.length - 1] ^= 1;
  const badFilter = Buffer.from(raw);
  badFilter[0] = 5;
  const clear = filtered(pixels(4), 4);
  clear[4] = 254; // the first row is unfiltered, so this is the first pixel's alpha
  const withData = (body, header = ihdr()) => png(header, chunk("IDAT", deflateSync(body)), chunk("IEND"));

  const cases = {
    "string": ["not a buffer", /Buffer/],
    "empty": [Buffer.alloc(0), /not a PNG/],
    "signature": [corrupt(0), /not a PNG/],
    "oversized file": [Buffer.alloc(32 * 1024 * 1024 + 1), /too large/],
    "header checksum": [corrupt(29), /checksum/],
    "data checksum": [corrupt(45), /checksum/],
    "end checksum": [corrupt(-1), /checksum/],
    "truncated": [valid().subarray(0, -1), /truncated/],
    "missing end": [png(ihdr(), idat()), /truncated/],
    "missing header": [png(idat(), chunk("IEND")), /IHDR/],
    "repeated header": [png(ihdr(), ihdr(), idat(), chunk("IEND")), /IHDR/],
    "missing data": [png(ihdr(), chunk("IEND")), /missing image data/],
    "split data": [png(ihdr(), idat(), chunk("tEXt"), idat(), chunk("IEND")), /consecutive/],
    "animation": [png(ihdr(), chunk("acTL", Buffer.alloc(8)), idat(), chunk("IEND")), /animated/],
    "critical chunk": [png(ihdr(), chunk("ABCD"), idat(), chunk("IEND")), /critical/],
    "tRNS": [png(ihdr(), chunk("tRNS", Buffer.alloc(6)), idat(), chunk("IEND")), /transparency/],
    "alpha": [withData(clear, ihdr({color: 6})), /transparency/],
    "16-bit": [withData(raw, ihdr({depth: 16})), /8-bit/],
    "palette": [withData(raw, ihdr({color: 3})), /RGB/],
    "interlaced": [withData(raw, ihdr({interlace: 1})), /noninterlaced/],
    "filter": [withData(badFilter), /filter/],
    "short data": [withData(raw.subarray(1)), /amount/],
    "extra data": [withData(Buffer.concat([raw, Buffer.alloc(1)])), /PNG/],
    "zlib checksum": [png(ihdr(), chunk("IDAT", badAdler), chunk("IEND")), /PNG/],
    "zlib truncated": [png(ihdr(), chunk("IDAT", stream.subarray(0, -8)), chunk("IEND")), /PNG/],
    "dimensions": [png(ihdr({width: 11}), idat(), chunk("IEND")), /dimensions/]
  };
  for (const [name, [bad, message]] of Object.entries(cases)) {
    assert.throws(() => prepare(bad), message, `native ${name}`);
    assert.throws(() => prepare(valid(), bad), message, `simplified ${name}`);
  }
});

test("reject mismatched, incomplete, unattested or oversized alignment", () => {
  const attempt = (patch, snapshotPatch = {}) => {
    const {snapshot, alignment} = setup();
    return () => preparePair({...snapshot, ...snapshotPatch}, valid(), valid(), {...alignment, ...patch});
  };
  assert.doesNotThrow(attempt({}));
  for (const patch of [{world: "1"}, {world: 0}, {cycle: 4}, {cycle: "3"}, {width: 1}, {height: 3},
                       {tilePx: 4}, {tilePx: 0}, {tilePx: -5}, {tilePx: 5.5}, {tilePx: "5"},
                       {samePause: false}, {samePause: 1}, {sameCrop: false}, {sameCrop: "true"}, {note: SECRET}]) {
    assert.throws(attempt(patch), undefined, JSON.stringify(patch));
  }
  assert.throws(attempt({}, {version: 3}), /v4/);
  assert.doesNotThrow(attempt({}, {version: 5}));
  assert.throws(attempt({tilePx: 2049}), /too large/);
  assert.throws(attempt({tilePx: 2048}), /too large/);
  for (const key of Object.keys(setup().alignment)) {
    const {snapshot, alignment} = setup();
    delete alignment[key];
    assert.throws(() => preparePair(snapshot, valid(), valid(), alignment), /fields/);
  }
  for (const missing of [undefined, null, []]) {
    assert.throws(() => preparePair(setup().snapshot, valid(), valid(), missing), /fields/);
  }
});

test("synthetic pair is a valid aligned v4 scene of three flat, distinct swatches", () => {
  const {snapshot, native, simplified, alignment} = syntheticPair();
  globalThis.OniSnapshot.validate(snapshot);
  assert.deepEqual(snapshot.cells.map(c => [c.x, c.y, c.element, c.phase]), [
    [0, 0, "Water", "liquid"], [1, 0, "DirtyWater", "liquid"], [2, 0, "Magma", "liquid"]]);
  const {tilePx} = alignment;
  const result = preparePair(snapshot, native, simplified, alignment);
  for (const output of [result.native, result.simplified]) {
    const rgb = readOutput(output, 3 * tilePx, tilePx);
    const colors = [0, 1, 2].map(cell => {
      const found = new Set();
      for (let y = 1; y < tilePx - 1; y++) {
        for (let x = cell * tilePx + 1; x < (cell + 1) * tilePx - 1; x++) {
          const at = (y * 3 * tilePx + x) * 3;
          found.add(rgb.subarray(at, at + 3).join());
        }
      }
      assert.equal(found.size, 1);
      return [...found][0].split(",").map(Number);
    });
    const [[wr, wg, wb], [pr, pg, pb], [mr, mg, mb]] = colors;
    assert.ok(wb > wg && wg > wr, "Water is blue");
    assert.ok(pg > pr && pr > pb, "DirtyWater is green");
    assert.ok(mr > mg && mg > mb, "Magma is orange");
  }
  assert.notDeepEqual(result.native, result.simplified);
});
