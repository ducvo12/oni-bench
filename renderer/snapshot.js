// Shared by the file:// viewer and the offline contract tests.
(() => {
  "use strict";
  const phases = new Set(["gas", "liquid", "solid", "vacuum", "unknown"]);
  const root = ["version", "world", "cycle", "width", "height", "cells", "entities"];
  const hidden = ["x", "y", "visible"];
  const revealed = [...hidden, "element", "phase", "massKg", "temperatureC"];
  const legacyKinds = ["building", "blueprint", "duplicant"];
  const v4Kinds = ["building", "blueprint", "plant", "resource", "egg", "critter", "duplicant"];
  const kinds = ["feature", ...v4Kinds];
  const singleCell = new Set(["duplicant", "critter", "resource", "egg"]);
  const footprint = ["kind", "id", "cells"];
  const v3Fields = [...footprint, "utility"];
  const networks = new Map();
  for (const [network, ids] of Object.entries({
    gas: ["GasConduit", "InsulatedGasConduit", "GasConduitRadiant"],
    liquid: ["LiquidConduit", "InsulatedLiquidConduit", "LiquidConduitRadiant"],
    wire: ["Wire", "WireRefined", "HighWattageWire", "WireHighWattage", "WireRefinedHighWattage"],
    rail: ["SolidConduit", "ConveyorRail"],
    automation: ["LogicWire", "LogicRibbon"],
  })) {
    for (const id of ids) networks.set(id, network);
  }
  const directions = {N: [0,-1,"S"], E: [1,0,"W"], S: [0,1,"N"], W: [-1,0,"E"]};
  const bridgeNetworks = new Map([
    ["LiquidConduitBridge", "liquid"], ["GasConduitBridge", "gas"],
    ["WireBridge", "wire"], ["WireRefinedBridge", "wire"], ["LogicWireBridge", "automation"],
  ]);
  const position = ["x", "y"];
  const marker = ["x", "y", "kind", "id"];

  const record = v => v !== null && typeof v === "object" && !Array.isArray(v);
  const only = (obj, fields) => Object.keys(obj).every(key => fields.includes(key));
  const label = s => typeof s === "string" && s.trim().length > 0;
  const integer = n => Number.isSafeInteger(n) && n >= 0;
  const reading = n => n === null || Number.isFinite(n);

  function supportsKind(version, kind) {
    if (version < 4) return legacyKinds.includes(kind);
    return (version === 4 ? v4Kinds : kinds).includes(kind);
  }

  function validateUtilities(entities, width, height) {
    // Keep coincident records independent. No edge may depend on input order.
    const keys = new Set();
    const links = [];
    for (const item of entities) {
      if (!("utility" in item)) continue;
      const u = item.utility;
      if (item.kind !== "building" || item.cells.length !== 1 || !record(u) ||
          !only(u, ["network", "connections"]) || !networks.has(item.id) ||
          networks.get(item.id) !== u.network) {
        throw Error("Expected utility data on a matching built single-cell segment.");
      }
      if (u.connections === null) continue;
      if (typeof u.connections !== "string" || !/^N?E?S?W?$/.test(u.connections)) {
        throw Error("Expected connections in NESW order or null.");
      }
      const {x, y} = item.cells[0];
      for (const dir of u.connections) {
        const [dx, dy, opposite] = directions[dir];
        const nx = x + dx, ny = y + dy;
        if (nx < 0 || nx >= width || ny < 0 || ny >= height) {
          throw Error("Utility connection leaves the capture.");
        }
        keys.add([u.network, x, y, dir].join());
        links.push([u.network, nx, ny, opposite].join());
      }
    }
    if (links.some(key => !keys.has(key))) {
      throw Error("Utility connection requires a visible reciprocal link on the same network.");
    }
  }

  function validate(data) {
    if (!record(data) || ![1, 2, 3, 4, 5].includes(data.version)) throw Error("Expected a snapshot version from 1 through 5.");
    if (!only(data, root) || !label(data.world) || !integer(data.cycle)) {
      throw Error("Invalid snapshot header. Check world, cycle and version fields.");
    }
    const {width, height, cells, entities} = data;
    if (!integer(width) || !width || !integer(height) || !height ||
        !Array.isArray(cells) || cells.length !== width * height) {
      throw Error("Expected a complete grid with positive integer dimensions.");
    }
    // Validate before allocating by dimensions. A mask prevents entities in fog
    // even when the exporter sends cells in arbitrary order.
    const mask = new Uint8Array(cells.length);
    function index(item) {
      if (!record(item) || !integer(item.x) || item.x >= width ||
          !integer(item.y) || item.y >= height) {
        throw Error("Coordinates must be integers inside the snapshot.");
      }
      return item.y * width + item.x;
    }
    for (const cell of cells) {
      const i = index(cell);
      if (mask[i]) throw Error("Duplicate cell coordinates.");
      if (cell.visible === false) {
        if (!only(cell, hidden)) throw Error("Hidden cells must contain only x, y and visible.");
        mask[i] = 1;
      } else {
        if (cell.visible !== true || !only(cell, revealed) || !label(cell.element) ||
            !phases.has(cell.phase) || !reading(cell.massKg) || cell.massKg < 0 ||
            !reading(cell.temperatureC)) {
          throw Error("Invalid visible cell. Check element, phase and measurements.");
        }
        mask[i] = 2;
      }
    }
    if (data.version === 1 && entities === undefined) return data;
    if (!Array.isArray(entities)) throw Error("Expected an entities array.");
    for (const item of entities) {
      if (data.version === 1) {
        if (mask[index(item)] !== 2 || !only(item, marker) || !label(item.kind) || !label(item.id)) {
          throw Error("Expected a visible entity with a kind and ID.");
        }
        continue;
      }
      if (!record(item) || !only(item, data.version >= 3 ? v3Fields : footprint) || !supportsKind(data.version, item.kind) ||
          !label(item.id) || !Array.isArray(item.cells) || !item.cells.length) {
        throw Error("Expected an entity with kind, ID and occupied cells.");
      }
      if (singleCell.has(item.kind) && item.cells.length !== 1) {
        throw Error("Each duplicant, critter, egg or loose stack must report one cell.");
      }
      const seen = new Set();
      for (const point of item.cells) {
        const i = index(point);
        if (mask[i] !== 2 || !only(point, position) || seen.has(i)) {
          throw Error("Each footprint requires distinct visible x, y positions.");
        }
        seen.add(i);
      }
    }
    if (data.version >= 3) validateUtilities(entities, width, height);
    return data;
  }

  // Keep raw records intact. Drawing order and the list target must be stable
  // even if the serializer enumerates objects or their cells in another order.
  function prepare(data) {
    validate(data);
    const index = p => p.y * data.width + p.x;
    const cells = new Array(data.cells.length);
    for (const cell of data.cells) cells[index(cell)] = cell;
    const entities = (data.entities || []).map(item => {
      const points = data.version === 1 ? [{x: item.x, y: item.y}] : item.cells.slice();
      points.sort((a, b) => index(a) - index(b));
      const entity = {kind: item.kind, id: item.id, cells: points};
      // A known segment without connection metadata supplies presence only.
      if (data.version >= 2 && item.kind === "building" && points.length === 1 && networks.has(item.id)) {
        entity.utility = item.utility ?? {network: networks.get(item.id), connections: null};
      }
      // A bridge is a building footprint. It adds no edges to the segment graph.
      if (item.kind === "building" && points.length === 3 && bridgeNetworks.has(item.id)) {
        const [a, b, c] = points;
        const horizontal = a.y === b.y && b.y === c.y && c.x === a.x + 2;
        const vertical = a.x === b.x && b.x === c.x && c.y === a.y + 2;
        if (horizontal || vertical) entity.bridge = bridgeNetworks.get(item.id);
      }
      return entity;
    });
    if (data.version >= 2) {
      entities.sort((a, b) => {
        const layer = kinds.indexOf(a.kind) - kinds.indexOf(b.kind);
        if (layer) return layer;
        for (let i = 0; i < Math.min(a.cells.length, b.cells.length); i++) {
          const delta = index(a.cells[i]) - index(b.cells[i]);
          if (delta) return delta;
        }
        return a.cells.length - b.cells.length || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0) ||
          String(a.utility?.connections).localeCompare(String(b.utility?.connections));
      });
    }
    const entitiesAt = new Map();
    for (const entity of entities) {
      for (const point of entity.cells) {
        const i = index(point);
        if (!entitiesAt.has(i)) entitiesAt.set(i, []);
        entitiesAt.get(i).push(entity);
      }
    }
    const utilities = new Map();
    for (const network of ["gas", "liquid", "wire", "rail", "automation"]) {
      utilities.set(network, entities.filter(e => e.utility?.network === network));
    }
    const bridges = entities.filter(e => e.bridge);
    return {data, cells, entities, entitiesAt, utilities, bridges};
  }

  // English Database lookup terms. Preserve IDs for rendering and round trips.
  const materials = new Map(Object.entries({
    OxyRock: "Oxylite", Cuprite: "Copper Ore", CopperOre: "Copper Ore",
    Carbon: "Coal", CarbonDioxide: "Carbon Dioxide", SandStone: "Sandstone",
    IgneousRock: "Igneous Rock", DirtyWater: "Polluted Water",
    ContaminatedOxygen: "Polluted Oxygen", PollutedOxygen: "Polluted Oxygen",
    ChlorineGas: "Chlorine", Methane: "Natural Gas",
  }));
  const buildings = new Map(Object.entries({
    ExteriorWall: "Drywall", CrownMoulding: "Crown Moulding", CornerMoulding: "Corner Moulding",
    GasConduit: "Gas Pipe", InsulatedGasConduit: "Insulated Gas Pipe", GasConduitRadiant: "Radiant Gas Pipe",
    LiquidConduit: "Liquid Pipe", InsulatedLiquidConduit: "Insulated Liquid Pipe", LiquidConduitRadiant: "Radiant Liquid Pipe",
    WireRefined: "Conductive Wire", HighWattageWire: "Heavi-Watt Wire",
    LogicWire: "Automation Wire", LogicRibbon: "Automation Ribbon",
    SolidConduit: "Conveyor Rail", GasConduitBridge: "Gas Bridge", LiquidConduitBridge: "Liquid Bridge",
    WireBridge: "Wire Bridge", WireRefinedBridge: "Conductive Wire Bridge", LogicWireBridge: "Automation Wire Bridge",
    Headquarters: "Printing Pod", PrintingPod: "Printing Pod",
    PetroleumGenerator: "Petroleum Generator", DiningTable: "Mess Table",
    EggIncubator: "Incubator", FarmTile: "Farm Tile", SolidVent: "Conveyor Chute",
    LogicGateBUFFER: "Buffer Gate", LogicGateFILTER: "Filter Gate", LogicGateNOT: "NOT Gate",
    RationBox: "Ration Box", FoodBox: "Ration Box", FirePole: "Fire Pole",
  }));
  const elementName = id => materials.get(id) ?? id;
  const life = new Map(Object.entries({
    DreckoPlastic: "Glossy Drecko", DreckoPlasticBaby: "Glossy Drecklet",
    DreckoPlasticEgg: "Glossy Drecko Egg", DreckoBaby: "Drecklet", SwampLily: "Swamp Lily",
    BasicSingleHarvestPlant: "Mealwood", PrickleFlower: "Bristle Blossom",
    HatchBaby: "Hatchling", HatchHardBaby: "Stone Hatchling", HatchHard: "Stone Hatch", HatchMetal: "Smooth Hatch",
    HatchVeggie: "Sage Hatch", HatchEgg: "Hatchling Egg", HatchHardEgg: "Stone Hatchling Egg",
  }));
  const features = new Map([["SetLocker", "Locker"], ["PropLight", "Light Fixture"],
                            ["GeyserGeneric_molten_gold", "Gold Volcano"]]);
  function entityName({kind, id}) {
    if (kind === "feature") return features.get(id) ?? id;
    if (kind === "building" || kind === "blueprint") return buildings.get(id) ?? id;
    if (kind === "resource") return elementName(id);
    if (kind === "critter" || kind === "plant" || kind === "egg") return life.get(id) ?? id;
    return id;
  }

  globalThis.OniSnapshot = {validate, prepare, elementName, entityName, directions, singleCell, supportsKind};
})();
