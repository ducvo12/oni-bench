// Pair preparation for the blind perception pilot. See CONTRACT.md.
// Input: noninterlaced 8-bit RGB, or RGBA with every alpha 255. Everything else is rejected.
// Output: fresh RGB PNGs (IHDR, IDAT, IEND) with identical sample values. Ancillary chunks and bytes after
// IEND are discarded, including color profiles, so views tagged with different profiles are not reconciled.
import {crc32, deflateSync, inflateSync} from "node:zlib"; // crc32 needs Node 22.2+

const SIGNATURE = Buffer.from("89504e470d0a1a0a", "hex");
const MAX_BYTES = 32 * 1024 * 1024;
const MAX_SIDE = 4096;
const MAX_PIXELS = 4096 * 2160;
const ALIGNMENT_KEYS = "cycle,height,sameCrop,samePause,tilePx,width,world";

function check(ok, message) {
  if (!ok) throw new Error(message);
}

function readChunks(png) {
  check(Buffer.isBuffer(png), "expected a Buffer");
  check(png.length <= MAX_BYTES, "file is too large");
  check(png.subarray(0, 8).equals(SIGNATURE), "not a PNG");
  let header;
  let previous;
  const data = [];
  const profiles = [];
  for (let at = 8; ;) {
    check(at + 12 <= png.length, "truncated file");
    const length = png.readUInt32BE(at);
    const end = at + 12 + length;
    check(end <= png.length, "truncated chunk");
    const type = png.toString("latin1", at + 4, at + 8);
    check(/^[A-Za-z]{4}$/.test(type), "invalid chunk type");
    check(crc32(png.subarray(at + 4, end - 4)) === png.readUInt32BE(end - 4), "bad chunk checksum");
    const body = png.subarray(at + 8, end - 4);
    check((type === "IHDR") === !header, "IHDR must come first and only once");
    if (type === "IHDR") {
      check(length === 13, "invalid IHDR");
      header = body;
    } else if (type === "IDAT") {
      check(!data.length || previous === "IDAT", "IDAT chunks must be consecutive");
      data.push(body);
    } else if (type === "IEND") {
      check(length === 0 && data.length, "invalid IEND or missing image data");
      return {header, data: Buffer.concat(data), profile: Buffer.concat(profiles.sort(Buffer.compare))};
    } else {
      check(!["acTL", "fcTL", "fdAT"].includes(type), "animated PNGs are not supported");
      check(type !== "tRNS", "transparency is not supported");
      check(type === "PLTE" || /^[a-z]/.test(type), "unknown critical chunk");
      if (["iCCP", "cICP", "sRGB", "gAMA", "cHRM"].includes(type)) profiles.push(png.subarray(at, end));
    }
    previous = type;
    at = end;
  }
}

function paeth(a, b, c) {
  const p = a + b - c;
  const pa = Math.abs(p - a), pb = Math.abs(p - b), pc = Math.abs(p - c);
  return pa <= pb && pa <= pc ? a : pb <= pc ? b : c;
}

function unfilter(raw, stride, bpp) {
  for (let row = 0; row < raw.length; row += stride + 1) {
    const filter = raw[row];
    check(filter <= 4, "invalid row filter");
    for (let i = row + 1; i <= row + stride; i++) {
      const left = i - bpp > row ? raw[i - bpp] : 0;
      const up = row ? raw[i - stride - 1] : 0;
      const corner = row && i - bpp > row ? raw[i - stride - 1 - bpp] : 0;
      if (filter === 1) raw[i] += left;
      else if (filter === 2) raw[i] += up;
      else if (filter === 3) raw[i] += (left + up) >> 1;
      else if (filter === 4) raw[i] += paeth(left, up, corner);
    }
  }
}

function decode({header, data}, width, height) {
  check(header.readUInt32BE(0) === width && header.readUInt32BE(4) === height,
    "image dimensions do not match the grid");
  const [depth, color, compression, filtering, interlace] = header.subarray(8);
  check(depth === 8 && (color === 2 || color === 6) && !compression && !filtering && !interlace,
    "only noninterlaced 8-bit RGB or RGBA is supported");
  const bpp = color === 2 ? 3 : 4;
  const stride = width * bpp;
  const size = (stride + 1) * height;
  const raw = inflateSync(data, {maxOutputLength: size});
  check(raw.length === size, "wrong amount of image data");
  unfilter(raw, stride, bpp);

  const rgb = Buffer.alloc(width * height * 3);
  let out = 0;
  for (let y = 0; y < height; y++) {
    for (let x = 0, at = y * (stride + 1) + 1; x < width; x++, at += bpp) {
      check(bpp === 3 || raw[at + 3] === 255, "transparency is not supported");
      rgb[out++] = raw[at];
      rgb[out++] = raw[at + 1];
      rgb[out++] = raw[at + 2];
    }
  }
  return rgb;
}

function chunk(type, body) {
  const result = Buffer.alloc(body.length + 12);
  result.writeUInt32BE(body.length, 0);
  result.write(type, 4, "latin1");
  body.copy(result, 8);
  result.writeUInt32BE(crc32(result.subarray(4, -4)), body.length + 8);
  return result;
}

export function encode(rgb, width, height) {
  const header = Buffer.alloc(13);
  header.writeUInt32BE(width, 0);
  header.writeUInt32BE(height, 4);
  header.set([8, 2], 8);
  const stride = width * 3;
  const rows = Buffer.alloc((stride + 1) * height);
  for (let y = 0; y < height; y++) rgb.copy(rows, y * (stride + 1) + 1, y * stride, (y + 1) * stride);
  return Buffer.concat([SIGNATURE, chunk("IHDR", header), chunk("IDAT", deflateSync(rows)),
    chunk("IEND", Buffer.alloc(0))]);
}

const fits = (width, height) => width <= MAX_SIDE && height <= MAX_SIDE && width * height <= MAX_PIXELS;

// Decode at the file's own dimensions. The embedded color profile is returned for comparison, never applied.
export function readImage(png) {
  const chunks = readChunks(png);
  const {header, profile} = chunks;
  const width = header.readUInt32BE(0);
  const height = header.readUInt32BE(4);
  check(width && height && fits(width, height), "image dimensions are zero or too large");
  return {width, height, profile, rgb: decode(chunks, width, height)};
}

export function preparePair(snapshot, nativePNG, simplifiedPNG, alignment) {
  check([4, 5].includes(snapshot?.version), "a validated v4 or v5 snapshot is required");
  check(alignment && Object.keys(alignment).sort().join() === ALIGNMENT_KEYS,
    "alignment must have exactly the documented fields");
  check(alignment.samePause === true && alignment.sameCrop === true,
    "samePause and sameCrop must be attested");
  for (const key of ["world", "cycle", "width", "height"]) {
    check(alignment[key] === snapshot[key], `alignment ${key} does not match the snapshot`);
  }
  const {tilePx} = alignment;
  check(Number.isInteger(tilePx) && tilePx > 0, "tilePx must be a positive integer");
  const width = snapshot.width * tilePx;
  const height = snapshot.height * tilePx;
  check(fits(width, height), "image is too large");

  const normalize = (name, png) => {
    try {
      return encode(decode(readChunks(png), width, height), width, height);
    } catch (error) {
      throw new Error(`${name} PNG: ${error.message}`, {cause: error});
    }
  };
  return {native: normalize("native", nativePNG), simplified: normalize("simplified", simplifiedPNG)};
}

// Test data only. Flat swatches, not game imagery.
export function syntheticPair() {
  const tilePx = 64;
  const snapshot = {
    version: 4, world: "synthetic", cycle: 0, width: 3, height: 1,
    cells: [["Water", 1000, 20], ["DirtyWater", 1000, 30], ["Magma", 1840, 1700]]
      .map(([element, massKg, temperatureC], x) =>
        ({x, y: 0, visible: true, element, phase: "liquid", massKg, temperatureC})),
    entities: []
  };
  const draw = colors => {
    const width = 3 * tilePx;
    const rgb = Buffer.alloc(width * tilePx * 3, 24);
    for (let y = 1; y < tilePx - 1; y++) {
      for (let x = 0; x < width; x++) {
        const inset = x % tilePx;
        if (inset > 0 && inset < tilePx - 1) rgb.set(colors[Math.floor(x / tilePx)], (y * width + x) * 3);
      }
    }
    return encode(rgb, width, tilePx);
  };
  return {
    snapshot,
    native: draw([[30, 80, 190], [90, 140, 50], [240, 130, 30]]),
    simplified: draw([[60, 120, 230], [120, 180, 80], [255, 165, 70]]),
    alignment: {world: "synthetic", cycle: 0, width: 3, height: 1, tilePx, samePause: true, sameCrop: true}
  };
}
