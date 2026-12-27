import assert from "node:assert/strict";
import {existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync} from "node:fs";
import {tmpdir} from "node:os";
import {join} from "node:path";
import test from "node:test";
import {main} from "../perception/pilot.mjs";
import {syntheticPair} from "../perception/images.mjs";

function setup(t) {
  const dir = mkdtempSync(join(tmpdir(), "oni-private-"));
  t.after(() => rmSync(dir, {recursive:true, force:true}));
  const input = join(dir, "SECRET-source");
  const run = join(dir, "run");
  mkdirSync(input);
  const pair = syntheticPair();
  pair.snapshot.world = pair.alignment.world = "SECRET-world";
  const review = {
    alignment: pair.alignment, cleanViews:true,
    questions:[{x:0,y:0,kind:"liquid",expected:"water",checkedBoth:true}]
  };
  function pack() {
    writeFileSync(join(input, "native.png"), pair.native);
    writeFileSync(join(input, "simplified.png"), pair.simplified);
    writeFileSync(join(input, "snapshot.json"), JSON.stringify(pair.snapshot));
    writeFileSync(join(input, "review.json"), JSON.stringify(review));
    main(["pack", input, run]);
  }
  return {pair,review,run,pack};
}

test("dry run is labelled, re-scores identically, and refuses to overwrite", t => {
  const {run} = setup(t);
  const result = JSON.parse(main(["demo", run]));
  assert.equal(result.synthetic, true);
  assert.deepEqual(result.native, {correct:1,wrong:1,unknown:1,total:3});
  assert.equal(result.deltaCorrect, 1);
  assert.throws(() => main(["demo", run]), /EEXIST/);
  assert.deepEqual(JSON.parse(main(["score",run])), result);
});

test("one anonymous image, byte-identical prompts, no private text, and a reversible private mapping", t => {
  const {run,review,pair,pack} = setup(t);
  pair.snapshot.cells.reverse();
  review.questions.push({x:2,y:0,kind:"liquid",expected:"magma",checkedBoth:true});
  review.questions[0].note = "SECRET-comment";
  pair.native = Buffer.concat([pair.native,Buffer.from("SECRET-trailer")]);
  pack();
  const privateDir = join(run, "private");
  const {key,synthetic} = JSON.parse(readFileSync(join(privateDir, "key.json")));
  assert.equal(synthetic, false);
  const ids = readdirSync(join(run, "packets"));
  assert.deepEqual(ids, key.packets.map(p => p.id).sort());
  assert.throws(() => main(["score",run]), /participant/);
  const prompts = [];
  for (const {id,condition} of key.packets) {
    assert.match(id,/^[a-f0-9]{32}$/);
    const dir = join(run,"packets",id);
    assert.deepEqual(readdirSync(dir).sort(),["questions.txt","view.png"]);
    const bytes = readFileSync(join(dir,"view.png"));
    assert.deepEqual(bytes,syntheticPair()[condition]);
    const prompt = readFileSync(join(dir,"questions.txt"),"utf8");
    assert.doesNotMatch(prompt,/SECRET|native|simplified|private|\.json|cycle|world|answer key|[a-f0-9]{32}/i);
    assert.ok(!prompt.includes(run));
    assert.match(prompt,/q2 +Cell \(2,0\), center pixel \(160,32\)/);
    prompts.push(prompt);
    const path = join(privateDir,id+".txt");
    const reply = condition === "native" ? "q2 unknown\nq1 water" : "q1 magma\nq2 magma";
    writeFileSync(path, readFileSync(path,"utf8").trimEnd() + " p-" + id + "\n" + reply);
  }
  assert.equal(prompts[0],prompts[1]);
  const result = JSON.parse(main(["score",run]));
  assert.equal(result.synthetic,false);
  assert.equal(result.nativeOnly,1);
  assert.equal(result.simplifiedOnly,1);
  const path = join(privateDir,ids[0]+".txt");
  const original = readFileSync(path,"utf8");
  writeFileSync(path,original+"\nq1 water");
  assert.throws(() => main(["score",run]),/unique/);
  writeFileSync(path,original.replace(ids[0],ids[1]));
  assert.throws(() => main(["score",run]),/header/);
});

test("only unambiguous positive ladder evidence can produce a built or planned key", t => {
  const {run,pair,review,pack} = setup(t);
  const kinds = ["blueprint","building"];
  pair.snapshot.entities = kinds.map((kind,x)=>({kind,id:"Ladder",cells:[{x,y:0}]}));
  review.questions = ["planned","built"].map((expected,x)=>({x,y:0,kind:"ladder",expected,checkedBoth:true}));
  pack();
  const {key} = JSON.parse(readFileSync(join(run,"private","key.json")));
  assert.deepEqual(key.questions.map(q=>q.answer),["planned","built"]);
  const prompt=readFileSync(join(run,"packets",key.packets[0].id,"questions.txt"),"utf8");
  assert.equal(prompt.match(/built \/ planned \/ unknown/g).length,2);
});

test("validation failures never write a participant packet", t => {
  const bad = [
    ({review}) => { review.cleanViews = false; },
    ({review}) => { review.alignment.samePause = false; },
    ({review}) => { review.alignment.sameCrop = false; },
    ({review}) => { review.alignment.cycle++; },
    ({review}) => { review.alignment.tilePx++; },
    ({review}) => { review.questions[0].checkedBoth = "true"; },
    ({review}) => { review.questions[0].expected = "magma"; },
    ({review}) => { review.questions[0].x = 3; },
    ({review}) => { review.questions.push(review.questions[0]); },
    ({review}) => { review.questions = []; },
    ({review}) => { Object.assign(review.questions[0],{kind:"ladder",expected:"planned"}); },
    ({pair}) => { pair.snapshot.version = 3; },
    ({pair}) => { pair.simplified = pair.native; },
    ({pair}) => { pair.snapshot.cells[0] = {x:0,y:0,visible:false}; },
    ({pair}) => { pair.snapshot.cells[1].visible = false; }, // hidden measurements elsewhere
    ({pair}) => { pair.snapshot.cells[0].massKg = null; },
    ({pair}) => { pair.snapshot.cells[0].element = "ModdedLiquid"; },
    ({pair}) => { pair.snapshot.entities.push({id:"Tile",kind:"building",cells:[{x:0,y:0}]}); },
    ({pair,review}) => {
      Object.assign(review.questions[0],{kind:"ladder",expected:"built"});
      pair.snapshot.entities = ["building","blueprint"].map(kind=>({kind,id:"Ladder",cells:[{x:0,y:0}]}));
    }
  ];
  for (const change of bad) {
    const testCase = setup(t);
    change(testCase);
    assert.throws(testCase.pack, undefined, String(change));
    assert.ok(!existsSync(testCase.run));
  }
});
