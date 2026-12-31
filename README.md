> **Can an AI agent keep a colony alive long enough to launch a rocket in 100 in-game cycles?**

# ONI Bench

ONI Bench is a benchmark in development for measuring how effectively AI agents **plan and execute long-term goals under resource and compute constraints**. In *Oxygen Not Included*, an agent must balance immediate needs like food and oxygen against investments in research and rocketry, all within a limited budget for reasoning and analysis.

The agent reads the colony as text, gives orders to the colonists, and decides how long to let the simulation run. The game handles the work, from hauling materials to constructing buildings.

**First live result** — In one headless Windows trial, an agent directed the colony to build **five cots in 135 simulated seconds**. That trial used the original six-tool interface. The expanded 44-tool interface has passed offline checks and still needs its first live trial.

## How it works

```text
AI agent  ←→  Python MCP server  ←→  Windows runner  ←→  C# mods inside ONI
```

- **[MCP server](docs/mcp/README.md)** — The Model Context Protocol server turns game state into aligned text maps and structured records. Agents can inspect a tile, place a blueprint, or write Python scripts to analyze a colony without sending every observation back to the model.
- **[Headless runner](docs/headless/README.md)** — The runner launches the game without a graphics window, loads a copy of a colony, and pauses while the agent thinks. It can resume the simulation until an order finishes, an emergency interrupts play, or a time limit is reached.

## What the agent sees

Three layers of the same room, simplified for illustration. Each character represents one tile.

```text
Structures     Fluids         Entities
....L...       oooooooo       ........
....L...       oooooooo       ........
....L...       ccoooooo       ....M...
TTTTTTTT       ........       ........
```

Meep (`M`) is on the ladder (`L`), breathing oxygen (`o`). Carbon dioxide (`c`) has collected above the floor tiles (`T`) on the left. The agent can locate Meep and check the gas at that position without interpreting a screenshot. [See a worked tool sequence](docs/mcp/README.md#placing-a-cot).

## Benchmark milestones

| Task | Success criterion | Status |
| --- | --- | --- |
| Construction pilot | Complete five cots | Demonstrated once with the original interface |
| First Night | Build a Barracks with at least three completed Cots within 599 simulated seconds and keep all three original colonists alive | Planned evaluation |
| Rocket launch | Launch a rocket within 100 cycles | Current benchmark target |
| Temporal Tear | Measure whether an agent can reach the Temporal Tear and how many cycles it takes | Long-term goal |

The next step is to run the expanded interface on the same five-cot task. That keeps the objective fixed while testing the new observation and control tools.

## Explore the project

- **Getting started** — Follow the [Windows setup guide](windows/SETUP.md). You need a separate installation of *Oxygen Not Included*. The repository excludes game files, saves and private session logs.
- **Design and research** — Read the [MCP design record](research/mcp-design.md), [earlier experiments](research/README.md) and [source credits](windows/ATTRIBUTION.md).

Independent project, unaffiliated with Klei Entertainment or Valve.
