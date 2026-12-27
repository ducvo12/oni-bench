// Run with node --test tests/snapshot.test.js. No game, browser or packages needed.
const test = require("node:test");
const assert = require("node:assert/strict");
require("../renderer/snapshot.js");
require("../renderer/fixture.js");
require("../renderer/entities.js");
const {validate, prepare, example} = globalThis.OniSnapshot;

// Exact synthetic sample from Windows serializer test stdout.
const windowsSample = require("./windows-sample-v1.json");
const pair = () => structuredClone(windowsSample);

test("crowded tiles show eggs and resources before duplicate critters, with exact overflow", () => {
  const entries = [
    {kind: "resource", id: "Polypropylene"},
    ...Array.from({length: 3}, () => ({kind: "egg", id: "DreckoPlasticEgg"})),
    ...Array.from({length: 4}, () => ({kind: "critter", id: "DreckoPlastic"})),
    {kind: "critter", id: "DreckoPlasticBaby"}
  ];
  const icons = new Map(entries.map(({id}) => [id, {id, width: 1, height: 1}]));
  const drawn = [];
  const context = {
    save() {}, restore() {}, translate() {}, fillRect() {},
    drawImage(icon) { drawn.push(icon.id); }, fillText(text) { drawn.push(text); }
  };
  OniLayers.occupants(context, {left: 0, top: 0, w: 80, h: 80}, entries, false, icons);
  assert.deepEqual(drawn, ["DreckoPlasticBaby", "DreckoPlasticEgg", "Polypropylene", "+6"]);
  drawn.length = 0;
  OniLayers.occupants(context, {left: 0, top: 0, w: 80, h: 80}, entries, false, new Map());
  assert.deepEqual(drawn, ["C", "E", "R", "+6"]);
  assert.equal(entries.length, 9);
});

test("accept the cross-platform pair and arbitrary order without rewriting data", () => {
  const data = pair();
  assert.equal(validate(data), data);
  data.cells.reverse();
  delete data.entities;
  const before = JSON.stringify(data);
  assert.equal(JSON.stringify(validate(data)), before);
});

test("distinguish zero, null, unknown phase, and raw future element IDs", () => {
  const data = pair();
  Object.assign(data.cells[0], {phase: "unknown", element: "ModdedGas", massKg: 0, temperatureC: null});
  assert.equal(validate(data).cells[0].temperatureC, null);
  Object.assign(data.cells[0], {massKg: null, temperatureC: -88.75});
  assert.equal(validate(data).cells[0].massKg, null);
});

test("reject malformed roots, dimensions, partial grids, duplicates and out-of-bounds coordinates", () => {
  for (const bad of [null, [], {}, false, 1, "snapshot"]) assert.throws(() => validate(bad));
  for (const patch of [{version: 6}, {world: 1}, {cycle: 1.5}, {width: 0},
                       {height: -1}, {width: 1.5}, {width: 2**53}, {height: 2},
                       {cells: null}, {cells: [pair().cells[0]]}, {entities: null}, {debug: {}}]) {
    assert.throws(() => validate({...pair(), ...patch}));
  }
  for (const patch of [{x: 0}, {x: 2}, {x: -1}, {y: 1}, {x: 0.5}, {y: "0"}, {x: false}]) {
    const data = pair();
    Object.assign(data.cells[1], patch);
    assert.throws(() => validate(data));
  }
});

test("reject missing or invalid readings, non-boolean visibility and extra fields", () => {
  for (const patch of [{massKg: NaN}, {massKg: -1}, {massKg: "0"}, {temperatureC: Infinity},
                       {temperatureC: false}, {element: ""}, {phase: "steam"}, {visible: 1},
                       {debug: 1}]) {
    const data = pair();
    Object.assign(data.cells[0], patch);
    assert.throws(() => validate(data));
  }
  for (const key of Object.keys(pair().cells[0])) {
    const data = pair();
    delete data.cells[0][key];
    assert.throws(() => validate(data));
  }
});

test("fog cannot carry readings or markers and validation errors never echo their payloads", () => {
  const entity = {x: 0, y: 0, kind: "building", id: "Ladder"};
  assert.doesNotThrow(() => validate({...pair(), entities: [entity]}));
  const secret = "PRIVATE_MARKER";
  for (const field of ["element", "phase", "massKg", "temperatureC", "debug"]) {
    const data = pair();
    data.cells[1][field] = secret;
    assert.throws(() => validate(data), e => !e.message.includes(secret));
  }
  for (const patch of [{x: 1, id: secret}, {y: 1}, {kind: null}, {id: ""}, {private: secret}]) {
    assert.throws(() => validate({...pair(), entities: [{...entity, ...patch}]}),
      e => !e.message.includes(secret));
  }
});

test("asymmetric illustrative room has a top gas pocket, bottom pool and distinct fog", () => {
  const data = validate(example());
  const at = (x, y) => data.cells.find(c => c.x === x && c.y === y);
  assert.deepEqual(at(0, 0), {x: 0, y: 0, visible: false});
  assert.equal(at(3, 2).element, "Hydrogen");
  assert.equal(at(20, 12).element, "Water");
  assert.equal(at(23, 2).phase, "unknown");
  assert.equal(at(22, 2).massKg, 0);
  assert.equal(at(9, 9).element, "CarbonDioxide");
  assert.equal(at(9, 10).phase, "solid");
  assert.deepEqual(example(), data);
});

function v2(entities = []) {
  const data = pair();
  const cells = [0,1,2].map(x => ({...data.cells[0], x}));
  cells.push({x: 3, y: 0, visible: false});
  return {...data, version: 2, width: 4, cells, entities};
}
const first = {x: 0, y: 0}, second = {x: 1, y: 0};
const box = {kind: "building", id: "RationBox", cells: [first, second]};
const dupe = {kind: "duplicant", id: "Ari", cells: [second]};

test("v2 requires its own exact entity shape, including a single foot per dupe", () => {
  const noEntities = v2();
  delete noEntities.entities;
  assert.throws(() => validate(noEntities));
  assert.doesNotThrow(() => validate(v2([])));
  for (const bad of [null, {}, {...box, kind: "plan"}, {...box, id: "  "},
      {...box, x: 0}, {...box, cells: []}, {...box, cells: [first,first]},
      {...box, cells: [null]}, {...box, cells: [{...second, z: 0}]},
      {...dupe, cells: [first,second]}, {kind: "building", id: "A", ...first}]) {
    assert.throws(() => validate(v2([bad])));
  }
  assert.throws(() => validate({...pair(), entities: [box]}));
  assert.equal(prepare({...pair(), entities: [{...first, kind:"plan", id:"X"}]}).entitiesAt.get(0)[0].kind, "plan");
});

test("one hidden, invalid or offscreen coordinate rejects the entire entity regardless of order", () => {
  for (const p of [{x: 3,y: 0}, {x: 4,y: 0}, {x: -1,y: 0}, {x: 0,y: 1}, {x: 0.5,y: 0}]) {
    for (const kind of ["building","blueprint","duplicant"]) {
      const cells = kind === "duplicant" ? [p] : [first,p];
      for (const points of [cells,cells.slice().reverse()]) {
        assert.throws(() => prepare(v2([box,{kind,id:"DO_NOT_ECHO",cells:points}])),
          e => !e.message.includes("DO_NOT_ECHO"));
      }
    }
  }
});

test("all overlapping records survive at every occupied cell without implied head or bounding box", () => {
  const data = v2([dupe, {...box, kind:"blueprint"}, box, dupe, {...box, cells:[first,{x:2,y:0}]}]);
  const source = structuredClone(data);
  const world = prepare(data);
  assert.deepEqual(data, source);
  assert.deepEqual(world.entitiesAt.get(1).map(e => e.kind),["building","blueprint","duplicant","duplicant"]);
  assert.equal(world.entitiesAt.get(0).length,3);
  assert.equal(world.entitiesAt.get(2).length,1);
  assert.equal(world.entitiesAt.has(3),false);
  assert.equal(world.cells[1].massKg,1.2);
  data.cells.reverse();
  data.entities.reverse();
  for (const e of data.entities) e.cells.reverse();
  assert.deepEqual(prepare(data).entitiesAt, world.entitiesAt);
});

test("Windows v2 serializer preserves both Ada records on a ladder and the same terrain as v1", () => {
  const world = prepare(require("./windows-sample-v2.json"));
  assert.deepEqual(world.cells, windowsSample.cells);
  assert.deepEqual(world.entitiesAt.get(0).map(e => [e.kind, e.id]), [
    ["building", "Ladder"], ["duplicant", "Ada"], ["duplicant", "Ada"],
  ]);
  assert.equal(world.entitiesAt.has(1), false);
});

test("room indexes non-anchor positions, without spreading a duplicant into the cell above", () => {
  const {entitiesAt, data} = prepare(example());
  const ids = (x, y) => entitiesAt.get(y * data.width + x).map(e => e.id);
  assert.deepEqual(ids(5, 6), ["Ladder", "Camille", "Ren"]);
  assert.deepEqual(ids(5, 5), ["Ladder"]);
  assert.deepEqual(ids(8, 9), ["Headquarters", "Gossmann"]);
  assert.deepEqual(ids(10, 6), ["Headquarters"]);
  assert.equal(entitiesAt.get(6 * data.width + 20)[0].kind, "blueprint");
});

test("Database names preserve raw IDs, unfamiliar materials and duplicant names", () => {
  const {elementName, entityName} = OniSnapshot;
  const cell = pair().cells[0];
  for (const [id, name] of [["OxyRock", "Oxylite"], ["Cuprite", "Copper Ore"],
      ["Carbon", "Coal"], ["CarbonDioxide", "Carbon Dioxide"], ["ModdedOre", "ModdedOre"]]) {
    cell.element = id;
    assert.equal(elementName(cell.element), name);
    assert.equal(cell.element, id);
  }
  assert.equal(entityName({kind: "building", id: "Headquarters"}), "Printing Pod");
  assert.equal(entityName({kind: "duplicant", id: "Headquarters"}), "Headquarters");
});

const pipe = (x, connections) => ({
  kind: "building", id: "LiquidConduit", cells: [{x, y: 0}],
  utility: {network: "liquid", connections},
});
const v3 = entities => ({...v2(entities), version: 3});

test("v3 validates built single-cell segments with exact utility fields", () => {
  const item = pipe(0, null);
  assert.throws(() => validate(v2([item])));
  for (const patch of [{kind:"duplicant"}, {kind:"blueprint"}, {id:"Ladder"},
      {id:"LiquidConduitBridge"}, {cells:[first,second]}, {utility:null},
      {utility:{network:"liquid"}}, {utility:{connections:null}},
      {utility:{...item.utility, network:"gas"}}, {utility:{...item.utility, network:"steam"}},
      {utility:{...item.utility, debug:true}}]) {
    assert.throws(() => validate(v3([{...item, ...patch}])));
  }
  for (const invalid of [1, [], false, "e", "EW ", "NESWW", "WE", "EE", "N\n"]) {
    assert.throws(() => validate(v3([pipe(1, invalid)])), /NESW/);
  }
  assert.doesNotThrow(() => validate(v3([box, dupe, item, pipe(1,"")])));
});

test("reciprocity rejects fog, row wrapping, non-segments and wrong networks", () => {
  const wire = {...pipe(1, "W"), id:"Wire", utility:{network:"wire", connections:"W"}};
  const absent = pipe(1, "W");
  delete absent.utility;
  for (const other of [pipe(1,""), pipe(1,null), absent, wire, box]) {
    assert.throws(() => validate(v3([pipe(0,"E"),other])), /reciprocal/);
  }
  for (const [x,dir] of [[0,"W"],[0,"N"],[1,"S"],[2,"E"]]) {
    assert.throws(() => validate(v3([pipe(x,dir)])));
  }
  const wrap = v3([pipe(1,"E"), {...pipe(0,"W"),cells:[{x:0,y:1}]}]);
  wrap.width = wrap.height = 2;
  wrap.cells[2] = {...wrap.cells[2],x:0,y:1};
  wrap.cells[3] = {x:1,y:1,visible:false};
  assert.throws(() => validate(wrap), /leaves/);
  assert.doesNotThrow(() => validate(v3([pipe(1,"W"),pipe(0,"E")])));
});

test("v2 and omitted utility metadata give unjoined presence without rewriting IDs", () => {
  const raw = [pipe(0,"E"),pipe(1,"W")];
  for (const entity of raw) delete entity.utility;
  for (const input of [v2(raw),v3(raw)]) {
    const before = structuredClone(input);
    const world = prepare(input);
    assert.deepEqual(world.utilities.get("liquid").map(e=>e.utility.connections), [null,null]);
    assert.deepEqual(input,before);
  }
  const segments = prepare(v3([pipe(1,null),pipe(0,"")])).utilities.get("liquid");
  assert.deepEqual(segments.map(e=>e.utility.connections), ["",null]);
});

test("parallel pipes have one explicit junction and independent crossings", () => {
  const input = OniSnapshot.utilityExample();
  const world = prepare(input);
  const links = (x,y) => world.entitiesAt.get(y * input.width + x)
    .filter(e => e.utility).map(e => e.utility);
  assert.deepEqual(links(8,3), [{network:"gas",connections:"NS"},{network:"liquid",connections:"EW"}]);
  assert.deepEqual(links(8,4), links(8,3));
  assert.deepEqual(links(10,3), [{network:"liquid",connections:"ESW"}]);
  assert.deepEqual(links(10,4), [{network:"liquid",connections:"NESW"}]);
  assert.deepEqual(links(10,10), [{network:"liquid",connections:"NS"}]);
  assert.equal(links(22,3)[0].connections, null);
  assert.equal(links(22,4)[0].connections, "");
  input.cells.reverse();
  input.entities.reverse();
  assert.deepEqual(prepare(input).utilities,world.utilities);
});

test("a wire bridge spans a crossing without changing the three underlying segments", () => {
  const input = OniSnapshot.utilityExample();
  const world = prepare(input);
  const [bridge] = world.bridges;
  assert.equal(bridge.bridge, "wire");
  assert.deepEqual(bridge.cells.map(({x, y}) => {
    const records = world.entitiesAt.get(y * input.width + x);
    assert.ok(records.includes(bridge));
    return records.find(e => e.utility?.network === "wire").utility.connections;
  }), ["W", "NS", "E"]);
});

test("only completed straight bridge footprints get an arc, in either axis and cell order", () => {
  const cells = [{x:2,y:0},first,second];
  const bridge = {kind:"building",id:"LiquidConduitBridge",cells};
  const input = v2([bridge,{...bridge,kind:"blueprint"},{...bridge,cells:[first,cells[0]]}]);
  assert.deepEqual(prepare(input).bridges.map(e => e.bridge),["liquid"]);
  const room = example();
  const vertical = [5,3,4].map(y => ({x:6,y}));
  room.entities = [{...bridge,id:"GasConduitBridge",cells:vertical},
    {...bridge,cells:[vertical[0],vertical[2],{x:7,y:4}]}];
  const world = prepare(room);
  assert.deepEqual(world.bridges.map(e => e.bridge),["gas"]);
  assert.deepEqual(world.bridges[0].cells.map(p=>p.y),[3,4,5]);
  assert.equal(world.utilities.get("gas").length,0);
});

test("Windows v3 serializer keeps both halves of a wire beside fog", () => {
  const world = prepare(require("./windows-sample-v3.json"));
  assert.deepEqual(world.utilities.get("wire").map(e=>e.utility.connections), ["E","W"]);
  assert.equal(world.cells[0].massKg,0);
  assert.equal(world.cells[0].temperatureC,null);
  assert.equal(world.cells[2].visible,false);
  assert(!world.entitiesAt.has(2));
});

const v4 = entities => ({...v2(entities), version: 4});

test("v5 features preserve overlaps and require an entirely visible footprint", () => {
  const feature = {kind:"feature", id:"SetLocker", cells:[first,second]};
  const v5 = item => ({...v4([dupe,box,item]), version:5});
  const world = prepare(v5(feature));
  assert.deepEqual(world.entitiesAt.get(0), [feature,box]);
  assert.deepEqual(world.entitiesAt.get(1), [feature,box,dupe]);
  assert.equal(OniSnapshot.entityName(feature), "Locker");
  assert.equal(OniSnapshot.entityName({...feature,id:"Geyser"}), "Geyser");
  assert.throws(() => validate(v4([feature])));
  for (const patch of [{cells:[]}, {cells:[first,first]}, {cells:[first,{x:3,y:0}]},
                       {cells:[first,{x:4,y:0}]}, {contents:"private"}, {id:" "},
                       {cells:[first],id:"Wire",utility:{network:"wire",connections:""}}]) {
    assert.throws(() => validate(v5({...feature,...patch})));
  }
});

test("live HighWattageWire records are power segments and still require reciprocal wire edges", () => {
  const wire = (x, connections) => ({...pipe(x, connections), id:"HighWattageWire",
    utility:{network:"wire", connections}});
  const pair = [wire(0,"E"),wire(1,"W")];
  assert.deepEqual(prepare(v4(pair)).utilities.get("wire").map(e=>e.utility.connections), ["E","W"]);
  assert.throws(() => validate(v4([wire(0,"E"),wire(1,"")])), /reciprocal/);
  assert.throws(() => validate(v4([{...pipe(0,""),id:"HighWattageWire"}])), /matching/);
});

test("Windows v4 preserves distinct loose stacks, a baby morph, an egg and both plant cells", () => {
  const sample = require("./windows-sample-v4.json");
  const before = structuredClone(sample);
  const {entitiesAt, cells} = prepare(sample);
  assert.deepEqual(entitiesAt.get(3).map(e=>e.id),["Ladder","Sand","Sand","HatchHardEgg","HatchHardBaby"]);
  assert.equal(entitiesAt.get(1)[0], entitiesAt.get(4)[0]);
  assert.equal(entitiesAt.get(1)[0].id,"PrickleFlower");
  for (const i of [2,5]) {
    assert.equal(cells[i].visible,false);
    assert(!entitiesAt.has(i));
  }
  assert.deepEqual(sample,before);
});

test("v4 protects fog, bounds and exact fields for every new kind", () => {
  for (const kind of ["plant","critter","egg","resource"]) {
    const item = {kind, id:"PRIVATE_ID", cells:[first]};
    for (const legacy of [v2,v3]) assert.throws(() => validate(legacy([item])));
    assert.doesNotThrow(() => validate(v4([item])));
    for (const patch of [{id:" "},{cells:[]},{cells:[{x:3,y:0}]},{cells:[{x:4,y:0}]},
      {cells:[first,first]},{cells:[first,{x:3,y:0}]},{cells:[first,{x:4,y:0}]},
      {image:"file:///untrusted"},{count:1},{...pipe(0,null),kind}]) {
      assert.throws(() => validate(v4([{...item,...patch}])), e => !e.message.includes("PRIVATE_ID"));
    }
    if (kind !== "plant") assert.throws(() => validate(v4([{...item,cells:[first,second]}])));
  }
  assert.throws(() => validate(v4([pipe(0,"E")])), /reciprocal/);
  assert.throws(() => validate(v4([{...box,kind:"animal"}])));
});

test("v4 preserves repeated IDs, multi-cell plants and coincident records in stable order", () => {
  const hatch = {kind:"critter",id:"HatchHard",cells:[second]};
  const data = v4([hatch,dupe,{...box,kind:"plant",id:"BasicSingleHarvestPlant"},hatch,
    {...dupe,kind:"egg",id:"HatchEgg"}, {...dupe,kind:"resource",id:"Cuprite"},pipe(1,"")]);
  const world = prepare(data);
  assert.deepEqual(world.entitiesAt.get(1).map(OniSnapshot.entityName),
    ["Liquid Pipe","Mealwood","Copper Ore","Hatchling Egg","Stone Hatch","Stone Hatch","Ari"]);
  assert.equal(world.entitiesAt.get(0)[0].kind, "plant");
  assert.equal(OniSnapshot.entityName({...dupe,id:"HatchHard"}),"HatchHard");
  data.entities.reverse();
  for (const e of data.entities) e.cells.reverse();
  assert.deepEqual(prepare(data).entitiesAt, world.entitiesAt);
});

test("ranch demo keeps separate morphs and preserves the wire behind the generator", () => {
  const room = prepare(OniSnapshot.ranchExample());
  const at = (x,y) => room.entitiesAt.get(y*room.data.width+x);
  assert.deepEqual(at(11,9).map(e=>e.id),["SandStone","HatchHardEgg","Hatch","HatchHard"]);
  assert.deepEqual(at(9,4).map(e=>e.kind),["plant","critter"]);
  assert.deepEqual(at(3,8).map(e=>e.id),["PetroleumGenerator","Wire"]);
});
