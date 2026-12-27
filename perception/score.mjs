const CONDITIONS = ["native", "simplified"];
const PACKET_ID = /^[0-9a-f]{32}$/;
const TOKEN = /^[a-z0-9]+(?:[_-][a-z0-9]+)*$/;

// Messages name the failed rule only, so private values never reach logs.
function check(ok, rule) {
  if (!ok) throw new Error(`Invalid comparison: ${rule}`);
}

function hasExactKeys(value, keys) {
  if (value === null || typeof value !== "object" || Array.isArray(value)) return false;
  const prototype = Object.getPrototypeOf(value);
  return (prototype === Object.prototype || prototype === null)
    && Reflect.ownKeys(value).length === keys.length
    && keys.every((key) => Object.hasOwn(value, key));
}

function checkKey(key) {
  check(hasExactKeys(key, ["version", "packets", "questions"]) && key.version === 1, "key fields");

  check(Array.isArray(key.packets) && key.packets.length === 2, "key needs two packets");
  for (const packet of key.packets) {
    check(hasExactKeys(packet, ["id", "condition"]), "key packet fields");
    check(typeof packet.id === "string" && PACKET_ID.test(packet.id), "key packet ID format");
  }
  check(key.packets[0].id !== key.packets[1].id, "key packet IDs must differ");
  check(CONDITIONS.every((condition) => key.packets.some((packet) => packet.condition === condition)),
    "key needs one packet per condition");

  check(Array.isArray(key.questions) && key.questions.length > 0, "key needs questions");
  for (const [index, question] of key.questions.entries()) {
    check(hasExactKeys(question, ["id", "choices", "answer"]), "question fields");
    check(question.id === `q${index + 1}`, "question IDs must be q1, q2, ... in order");
    const { choices } = question;
    check(Array.isArray(choices) && new Set(choices).size === choices.length, "choices must be distinct");
    for (const choice of choices) {
      check(typeof choice === "string" && TOKEN.test(choice) && choice !== "unknown", "choice format");
    }
    check(choices.includes(question.answer), "answer must be one of the choices");
  }
}

function checkSubmissions(key, submissions) {
  check(Array.isArray(submissions) && submissions.length === 2, "two submissions required");
  const questionIds = key.questions.map((question) => question.id);
  for (const submission of submissions) {
    check(hasExactKeys(submission, ["packet", "participant", "answers"]), "submission fields");
    check(typeof submission.participant === "string" && submission.participant.trim() !== "",
      "participant must be a nonblank string");
    check(hasExactKeys(submission.answers, questionIds), "answers must cover exactly the key's questions");
    for (const { id, choices } of key.questions) {
      const answer = submission.answers[id];
      check(answer === "unknown" || choices.includes(answer), "answer must be a listed choice or unknown");
    }
  }
  check(submissions[0].participant.trim() !== submissions[1].participant.trim(), "participants must differ");
  check(key.packets.every(({ id }) => submissions.some(({ packet }) => packet === id)),
    "submissions must match both key packets");
}

function outcome(given, answer) {
  if (given === "unknown") return "unknown";
  return given === answer ? "correct" : "wrong";
}

export function compare(key, submissions) {
  checkKey(key);
  checkSubmissions(key, submissions);

  const answersFor = (condition) => {
    const { id } = key.packets.find((packet) => packet.condition === condition);
    return submissions.find(({ packet }) => packet === id).answers;
  };
  const native = answersFor("native");
  const simplified = answersFor("simplified");
  const items = key.questions.map(({ id, answer }) => ({
    id,
    native: outcome(native[id], answer),
    simplified: outcome(simplified[id], answer),
  }));

  const count = (matches) => items.filter(matches).length;
  const totals = (condition) => ({
    correct: count((item) => item[condition] === "correct"),
    wrong: count((item) => item[condition] === "wrong"),
    unknown: count((item) => item[condition] === "unknown"),
    total: items.length,
  });
  const paired = (nativeCorrect, simplifiedCorrect) => count((item) =>
    (item.native === "correct") === nativeCorrect && (item.simplified === "correct") === simplifiedCorrect);

  const result = {
    native: totals("native"),
    simplified: totals("simplified"),
    bothCorrect: paired(true, true),
    nativeOnly: paired(true, false),
    simplifiedOnly: paired(false, true),
    neitherCorrect: paired(false, false),
  };
  return { ...result, deltaCorrect: result.simplified.correct - result.native.correct, items };
}
