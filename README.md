# CPM & PERT Analysis Toolkit

This project provides a comprehensive Python application for performing Critical Path Method (CPM) and Program Evaluation and Review Technique (PERT) analysis with professional reporting outputs.

## Features

- Activity-on-Arc network construction with automatic dummy activities where required.
- Forward/backward pass calculations for ES, EF, LS, LF, total float, and free float.
- Support for multiple critical paths and scenario-based duration updates.
- PERT expected durations, variance, project standard deviation, and completion probability.
- Resource leveling heuristic leveraging activity slack.
- Project crashing analysis with cost slope prioritisation.
- Network and Gantt visualisations using `networkx` and `matplotlib`.
- Rich Excel export with seven formatted sheets, embedded charts, and summary metrics.
- Bundled example (robot redesign project) demonstrating end-to-end analysis.
- Container-friendly setup via Docker for easy sharing and execution.

## Getting Started

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py --use-example
```

The example run outputs:

- `outputs/robot_redesign_example/analysis.xlsx`
- `outputs/robot_redesign_example/network.png`
- `outputs/robot_redesign_example/gantt.png`

## Custom Projects

Prepare a JSON file containing an `activities` array. Each activity supports:

- `activity_id` (string)
- `duration` (number)
- `predecessors` (list of activity IDs)
- `optimistic`, `most_likely`, `pessimistic` (numbers, optional)
- `normal_cost`, `accelerated_cost`, `accelerated_duration` (numbers, optional)
- `resources` (mapping of resource type to demand, optional)

Example:

```json
{
  "activities": [
    {
      "activity_id": "A",
      "duration": 5,
      "predecessors": [],
      "optimistic": 4,
      "most_likely": 5,
      "pessimistic": 7,
      "normal_cost": 10000,
      "accelerated_cost": 12000,
      "accelerated_duration": 4,
      "resources": {"Engineers": 3}
    }
  ]
}
```

Run the analysis (results will be written to `outputs/my_project/`):

```bash
python main.py --input my_project.json --target-duration 40 --output-dir outputs
```

## Docker Usage

Build the image:

```bash
docker build -t cpm-pert-tool .
```

Run with the bundled example, mounting a local directory for results:

```bash
docker run --rm -v "$(pwd)/outputs:/app/outputs" cpm-pert-tool
```

Run against a custom JSON file:

```bash
docker run --rm -v "$(pwd)/inputs:/app/inputs" -v "$(pwd)/outputs:/app/outputs" \
  cpm-pert-tool --input inputs/my_project.json --target-duration 40 --output-dir outputs
```

### Docker Compose

Build and run the container via Docker Compose (automatically builds the image if needed):

```bash
docker compose up
```

To supply a custom project file, override the command:

```bash
docker compose run --rm cpm-pert \
  --input inputs/my_project.json --target-duration 40 --output-dir outputs
```

## Modules Overview

- `cpm_pert.models` – Activity and Project data models with validation utilities.
- `cpm_pert.analyzers` – CPM, PERT, resource leveling, and crashing logic.
- `cpm_pert.network` – Activity-on-Arc network builder.
- `cpm_pert.visualization` – Network and Gantt chart rendering.
- `cpm_pert.excel_exporter` – Formatted Excel report generation.
- `cpm_pert.examples` – Bundled robot redesign example and helper utilities.


