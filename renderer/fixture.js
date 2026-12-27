// A hand-authored inspection example, unrelated to any game save or export.
(() => {
  "use strict";

  function entity(id, x, y, w = 1, h = 1, kind = "building") {
    return {kind, id, cells: Array.from({length: w*h}, (_, i) =>
      ({x: x + i % w, y: y + Math.floor(i / w)}))};
  }

  function example() {
    const width = 26, height = 14;
    const cells = [];
    for (let y = 0; y < height; y++) {
      for (let x = 0; x < width; x++) {
        if (x + y < 3 || x - y > 22 || x + y > 35) {
          cells.push({x, y, visible: false});
          continue;
        }
        const add = (element, phase, massKg, temperatureC) =>
          cells.push({x, y, visible: true, element, phase, massKg, temperatureC});
        const heat = Math.max(0, 15 - 2 * Math.abs(x - 9) - 3 * Math.abs(y - 8));
        const temp = 22 + heat + y / 10;
        const floor = y >= 10 && (x < 18 || x > 22);
        if (floor || y >= 13 || y <= 1 || x < 2 || x > 23) {
          let rock = "SandStone";
          if (x + y < 7 || x + y >= 32) rock = "Granite";
          else if (x < 7 && y >= 11) rock = "Carbon";
          else if (x < 10 && y >= 10) rock = "IgneousRock";
          else if (x > 16 && y < 4) rock = "CopperOre";
          else if (x > 20 || y === 12) rock = "Dirt";
          add(rock, "solid", 800 + (x * 53 + y * 37) % 300, temp);
        } else if (y >= 11) {
          add("Water", "liquid", y === 11 ? 615 : 1000, 19.5);
        } else if (x === 23 && y === 2) {
          add("Unknown", "unknown", null, null);
        } else if (x === 22 && y === 2) {
          add("Vacuum", "vacuum", 0, null);
        } else if (y >= 9 || (y === 8 && x < 13)) {
          add("CarbonDioxide", "gas", 0.85 + x / 100, temp);
        } else if (x >= 18 && y >= 6 - (x % 2)) {
          add("ContaminatedOxygen", "gas", 1.1, temp);
        } else if (y === 2 && x <= 7) {
          add("Hydrogen", "gas", 0.45, temp);
        } else {
          add("Oxygen", "gas", 1.2 + y / 100, temp);
        }
      }
    }
    const entities = [
      entity("Headquarters", 7, 6, 4, 4),
      entity("RationBox", 11, 9, 2), entity("Door", 17, 8, 1, 2),
      entity("CoalGenerator", 2, 7, 3, 3), entity("Battery", 15, 8, 1, 2),
      entity("GasPump", 19, 5, 2, 2, "blueprint"),
      entity("Tile", 18, 10, 1, 1, "blueprint"),
      entity("Gossmann", 8, 9, 1, 1, "duplicant"),
      entity("Ren", 5, 6, 1, 1, "duplicant"),
      entity("Camille", 5, 6, 1, 1, "duplicant"),
    ];
    for (let y = 3; y <= 9; y++) {
      entities.push(entity("Ladder", 5, y), entity("FirePole", 14, y));
    }
    for (let x = 2; x <= 17; x++) entities.push(entity("Tile", x, 10));
    return {version: 2, world: "Generator room", cycle: 42, width, height, cells, entities};
  }
  function utilityExample() {
    const data = example();
    data.version = 3;
    data.world = "Utility workshop";
    const prefab = {liquid: "LiquidConduit", gas: "GasConduit", wire: "Wire",
      rail: "SolidConduit", automation: "LogicWire"};
    function segment(network, x, y, connections) {
      data.entities.push({kind: "building", id: prefab[network], cells: [{x,y}],
        utility: {network, connections}});
    }
    // Two parallel runs with one explicit junction. The crossing at x=8
    // belongs to different networks and has no north/south liquid links.
    for (let x = 3; x <= 21; x++) {
      const links = x === 3 ? "E" : x === 21 ? "W" : "EW";
      segment("liquid", x, 3, x === 10 ? "ESW" : links);
      segment("liquid", x, 4, x === 10 ? "NESW" : links);
      segment("gas", x, 6, x === 8 ? "NEW" : links);
      if (x !== 18) segment("wire", x, 6, x === 17 ? "W" : x === 19 ? "E" : links);
      segment("rail", x, 7, links);
      segment("automation", x, 7, links);
    }
    // A power line crosses another without an electrical junction.
    for (let y = 3; y <= 9; y++) segment("wire", 18, y, y === 3 ? "S" : y === 9 ? "N" : "NS");
    data.entities.push({kind: "building", id: "WireBridge", cells: [17,18,19].map(x => ({x,y:6}))});
    for (let y = 2; y <= 5; y++) segment("gas", 8, y, y === 2 ? "S" : "NS");
    for (let y = 5; y <= 11; y++) segment("liquid", 10, y, y === 11 ? "N" : "NS");
    // A vertical run behind a fire pole, separate from the pipe above.
    for (let y = 5; y <= 9; y++) segment("liquid", 14, y, y === 5 ? "S" : y === 9 ? "N" : "NS");
    segment("gas", 22, 3, null);
    segment("gas", 22, 4, "");
    for (let x = 6; x < 14; x++) {
      for (let y = 2; y <= 9; y++) {
        data.entities.push({kind: "building", id: "ExteriorWall", cells: [{x,y}]});
      }
    }
    return data;
  }
  function ranchExample() {
    const data = example();
    data.version = 4;
    data.world = "Ranch and greenhouse";
    data.entities = data.entities.filter(e => ["Tile", "Door", "Ladder", "FirePole"].includes(e.id));
    function add(kind, id, x, y, width = 1, height = 1) {
      data.entities.push(entity(id, x, y, width, height, kind));
    }
    for (let x = 6; x <= 16; x++) {
      add("building", "Tile", x, 5);
      if (x !== 14) add("plant", "BasicSingleHarvestPlant", x, 3, 1, 2);
    }
    add("building", "PetroleumGenerator", 2, 6, 3, 4);
    add("critter", "HatchHard", 3, 9);
    add("critter", "Hatch", 6, 9);
    add("critter", "HatchHard", 7, 9);
    add("egg", "HatchEgg", 8, 9);
    add("resource", "Cuprite", 9, 9);
    add("resource", "Carbon", 10, 9);
    add("critter", "Hatch", 11, 9);
    add("critter", "HatchHard", 11, 9);
    add("egg", "HatchHardEgg", 11, 9);
    add("resource", "SandStone", 11, 9);
    add("critter", "Hatch", 9, 4);
    add("duplicant", "Ada", 12, 9);
    add("resource", "Cuprite", 12, 9);
    add("building", "RationBox", 15, 9, 2);
    for (let x = 2; x <= 17; x++) {
      data.entities.push({kind: "building", id: "Wire", cells: [{x, y:8}],
        utility: {network:"wire", connections:x === 2 ? "E" : x === 17 ? "W" : "EW"}});
    }
    return data;
  }
  globalThis.OniSnapshot.ranchExample = ranchExample;
  globalThis.OniSnapshot.example = example;
  globalThis.OniSnapshot.utilityExample = utilityExample;
})();
