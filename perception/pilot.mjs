// One independent pair per run. Only the contents of one packet go to a participant.
import {randomBytes, randomInt} from "node:crypto";
import {mkdirSync, readFileSync, readdirSync, writeFileSync} from "node:fs";
import {join} from "node:path";
import {pathToFileURL} from "node:url";
import "../renderer/snapshot.js";
import {preparePair, syntheticPair} from "./images.mjs";
import {compare} from "./score.mjs";

const liquids = new Map([["Water", "water"], ["DirtyWater", "polluted_water"], ["Magma", "magma"]]);
const ladders = new Map([["building", "built"], ["blueprint", "planned"]]);

function fact(cell, occupants, kind) {
  if (kind === "liquid" && !occupants.length && cell.phase === "liquid" && cell.massKg > 0) {
    return liquids.get(cell.element);
  }
  if (kind === "ladder" && occupants.length === 1) {
    const [ladder] = occupants;
    if (ladder.id === "Ladder" && ladder.cells.length === 1) return ladders.get(ladder.kind);
  }
}

function questionsFor(world, review) {
  if (review?.cleanViews !== true || !Array.isArray(review.questions) || !review.questions.length) {
    throw Error("Confirm clean views and supply at least one reviewed question.");
  }
  const seen = new Set();
  const {width, height} = world.data;
  const lines = [
    "Use only view.png. Each question is independent. Choices may repeat.",
    `Grid: ${width} columns by ${height} rows. Top left is (0,0). x increases right, y down.`,
    "Reply with one question ID and one listed token per line, separated by a space.",
    "Use unknown when unsure. Include every question exactly once.", ""
  ];
  const questions = review.questions.map((q, index) => {
    const id = "q" + (index + 1);
    const {x, y, kind, checkedBoth, expected} = q ?? {};
    if (![x,y].every(Number.isSafeInteger) || x < 0 || x >= width || y < 0 || y >= height) {
      throw Error(`${id} has invalid coordinates.`);
    }
    const i = y * width + x;
    if (seen.has(i)) throw Error(`${id} repeats a cell.`);
    seen.add(i);
    const cell = world.cells[i];
    if (!cell.visible || checkedBoth !== true) throw Error(`${id} requires a visible cell vetted in both views.`);
    const answer = fact(cell, world.entitiesAt.get(i) ?? [], kind);
    if (!answer || answer !== expected) throw Error(`${id} is unsupported, ambiguous or disagrees with the reviewed answer.`);
    const choices = [...(kind === "liquid" ? liquids : ladders).values()];
    const prompt = kind === "liquid" ? "Which liquid is here?" : "Is the ladder built or planned?";
    const px = Math.floor((x + 0.5) * review.alignment.tilePx);
    const py = Math.floor((y + 0.5) * review.alignment.tilePx);
    lines.push(`${id}  Cell (${x},${y}), center pixel (${px},${py}). ${prompt} ${choices.join(" / ")} / unknown`);
    return {id, choices, answer};
  });
  return {questions, text: lines.join("\n") + "\n"};
}

function readJSON(path) {
  const text = readFileSync(path, "utf8").replace(/^\uFEFF/, "");
  try { return JSON.parse(text); }
  catch { throw Error("Invalid JSON in " + path); }
}

function pack(run, input) {
  const synthetic = input === undefined;
  const {snapshot, native, simplified, alignment} = synthetic ? syntheticPair() : {
    snapshot: readJSON(join(input, "snapshot.json")),
    native: readFileSync(join(input, "native.png")),
    simplified: readFileSync(join(input, "simplified.png"))
  };
  const review = synthetic ? {
    alignment, cleanViews: true,
    questions: ["water", "polluted_water", "magma"].map((expected, x) =>
      ({x, y: 0, kind: "liquid", expected, checkedBoth: true}))
  } : readJSON(join(input, "review.json"));
  const world = globalThis.OniSnapshot.prepare(snapshot);
  const pair = preparePair(snapshot, native, simplified, review.alignment);
  if (pair.native.equals(pair.simplified)) throw Error("Both views contain identical pixels.");
  const {questions, text} = questionsFor(world, review);

  const conditions = ["native", "simplified"];
  if (randomInt(2)) conditions.reverse();
  const packets = conditions.map(condition => ({id: randomBytes(16).toString("hex"), condition}));
  // Never merge a packet with a previous run or with operator-supplied files.
  mkdirSync(run, {mode: 0o700});
  mkdirSync(join(run, "private"));
  mkdirSync(join(run, "packets"));
  for (const {id, condition} of packets) {
    const dir = join(run, "packets", id);
    mkdirSync(dir);
    writeFileSync(join(dir, "view.png"), pair[condition]);
    writeFileSync(join(dir, "questions.txt"), text);
    const template = [`packet ${id}`, "participant "];
    if (synthetic) {
      template[1] += "mock-" + id;
      template.push(...(condition === "native"
        ? ["q1 water", "q2 magma", "q3 unknown"]
        : ["q1 water", "q2 unknown", "q3 magma"]));
    }
    writeFileSync(join(run, "private", id + ".txt"), template.join("\n") + "\n");
  }
  writeFileSync(join(run, "private", "key.json"),
    JSON.stringify({synthetic, key: {version: 1, packets, questions}}, null, 2) + "\n");
}

function readSubmission(dir, file) {
  const [header, participant, ...rows] = readFileSync(join(dir, file), "utf8").trim().split(/\r?\n/);
  const packet = file.slice(0, -4);
  if (header !== "packet " + packet || !/^participant [a-z0-9_-]+$/.test(participant ?? "")) {
    throw Error("Keep the original packet header and supply a lowercase participant code.");
  }
  const answers = Object.create(null);
  for (const row of rows) {
    const match = /^(q[1-9]\d*)\s+(\S+)$/.exec(row.trim());
    if (!match || Object.hasOwn(answers, match[1])) throw Error("Expected one unique question ID and token per line.");
    answers[match[1]] = match[2];
  }
  return {packet, participant: participant.slice("participant ".length), answers};
}

function score(run) {
  const dir = join(run, "private");
  const {synthetic, key} = readJSON(join(dir, "key.json"));
  if (typeof synthetic !== "boolean") throw Error("Missing run provenance.");
  const replies = readdirSync(dir).filter(file => file.endsWith(".txt")).map(file => readSubmission(dir, file));
  return {synthetic, ...compare(key, replies)};
}

export function main(args) {
  const [command, path, output] = args;
  if (command === "pack" && args.length === 3) {
    pack(output, path);
    return "Prepared two packets. Give each fresh participant only the two files inside one packet.";
  }
  if (args.length === 2 && (command === "demo" || command === "score")) {
    if (command === "demo") pack(path);
    return JSON.stringify(score(path), null, 2);
  }
  throw Error("Usage: node perception/pilot.mjs demo RUN | pack INPUT RUN | score RUN");
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try { console.log(main(process.argv.slice(2))); }
  catch (error) { console.error(error.message); process.exitCode = 1; }
}
