import assert from "node:assert/strict";
import test from "node:test";
import { compare } from "../perception/score.mjs";

const NATIVE = "a".repeat(32);
const SIMPLIFIED = "b".repeat(32);

function fixture() {
  const choices = ["water", "dirtywater", "magma"];
  return {
    key: {
      version: 1,
      packets: [{ id: SIMPLIFIED, condition: "simplified" }, { id: NATIVE, condition: "native" }],
      questions: ["water", "dirtywater", "magma", "water", "magma"]
        .map((answer, index) => ({ id: `q${index + 1}`, choices: [...choices], answer })),
    },
    submissions: [
      { packet: NATIVE, participant: "private-one",
        answers: { q1: "water", q2: "dirtywater", q3: "water", q4: "unknown", q5: "unknown" } },
      { packet: SIMPLIFIED, participant: "private-two",
        answers: { q1: "water", q2: "unknown", q3: "magma", q4: "water", q5: "water" } },
    ],
  };
}

test("scores outcomes and pairs, regardless of submission order, without private data", () => {
  const { key, submissions } = fixture();
  const result = compare(key, submissions);
  // The exact shape also proves that IDs, participants and answers are absent.
  assert.deepEqual(result, {
    native: { correct: 2, wrong: 1, unknown: 2, total: 5 },
    simplified: { correct: 3, wrong: 1, unknown: 1, total: 5 },
    bothCorrect: 1, nativeOnly: 1, simplifiedOnly: 2, neitherCorrect: 1,
    deltaCorrect: 1,
    items: [
      { id: "q1", native: "correct", simplified: "correct" },
      { id: "q2", native: "correct", simplified: "unknown" },
      { id: "q3", native: "wrong", simplified: "correct" },
      { id: "q4", native: "unknown", simplified: "correct" },
      { id: "q5", native: "unknown", simplified: "wrong" },
    ],
  });
  assert.deepEqual(compare(key, submissions.toReversed()), result);
  key.packets.reverse();
  assert.deepEqual(compare(key, submissions), result);
});

const invalid = {
  "null key": (f) => { f.key = null; },
  "wrong key version": (f) => { f.key.version = 2; },
  "extra key field": (f) => { f.key.extra = 1; },
  "malformed packet ID": (f) => { f.key.packets[0].id = "SECRET"; },
  "repeated packet ID": (f) => { f.key.packets[0].id = NATIVE; },
  "repeated condition": (f) => { f.key.packets[0].condition = "native"; },
  "no questions": (f) => { f.key.questions = []; },
  "question out of order": (f) => { f.key.questions.reverse(); },
  "repeated choice": (f) => { f.key.questions[0].choices.push("water"); },
  "unknown as a choice": (f) => { f.key.questions[0].choices.push("unknown"); },
  "uppercase choice": (f) => { f.key.questions[0].choices.push("SECRET"); },
  "key answer outside choices": (f) => { f.key.questions[0].answer = "SECRET"; },
  "missing submission": (f) => { f.submissions.pop(); },
  "extra submission": (f) => { f.submissions.push(f.submissions[0]); },
  "null submission": (f) => { f.submissions[0] = null; },
  "duplicate submission": (f) => { f.submissions[1] = structuredClone(f.submissions[0]); },
  "same packet, new participant": (f) => { f.submissions[1].packet = NATIVE; },
  "packet from another pair": (f) => { f.submissions[1].packet = "c".repeat(32); },
  "same participant": (f) => { f.submissions[1].participant = " private-one "; },
  "blank participant": (f) => { f.submissions[0].participant = " "; },
  "extra submission field": (f) => { f.submissions[0].condition = "native"; },
  "array answers": (f) => { f.submissions[0].answers = ["water"]; },
  "missing answer": (f) => { delete f.submissions[0].answers.q5; },
  "extra answer": (f) => { f.submissions[0].answers.q6 = "water"; },
  "unlisted answer": (f) => { f.submissions[0].answers.q1 = "SECRET"; },
  "answer with wrong case": (f) => { f.submissions[0].answers.q1 = "Water"; },
};

for (const [name, mutate] of Object.entries(invalid)) {
  test(`rejects ${name} without echoing input`, () => {
    const input = fixture();
    mutate(input);
    assert.throws(() => compare(input.key, input.submissions), ({ message }) => {
      assert.match(message, /^Invalid comparison: /);
      assert.doesNotMatch(message, /SECRET|private-|[abc]{32}|water|magma/i);
      return true;
    });
  });
}
