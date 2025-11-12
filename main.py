from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Dict, Iterable, List

from cpm_pert import (
    Activity,
    ActivityOnArcNetwork,
    CPMAnalyzer,
    ExcelExporter,
    GanttChartBuilder,
    NetworkVisualizer,
    PERTAnalyzer,
    Project,
    ProjectCrashingAnalyzer,
    ResourceLeveler,
)
from cpm_pert.examples import run_robot_redesign_analysis


def load_project_from_json(path: Path) -> Project:
    with Path(path).open("r", encoding="utf-8") as fp:
        payload = json.load(fp)
    activities: Iterable[Activity] = (Activity(**item) for item in payload["activities"])
    return Project(activities)


def main() -> None:
    parser = argparse.ArgumentParser(description="CPM & PERT analysis tool")
    parser.add_argument(
        "--input",
        type=Path,
        help="Path to JSON file describing project activities. Uses example dataset if omitted.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("outputs"),
        help="Base directory where results will be stored. "
        "A subfolder named after the input file (or example run) will be created.",
    )
    parser.add_argument(
        "--target-duration",
        type=float,
        default=None,
        help="Target completion duration (for PERT probability and crashing).",
    )
    parser.add_argument(
        "--use-example",
        action="store_true",
        help="Force running the bundled robot redesign example.",
    )
    args = parser.parse_args()

    if args.use_example or args.input is None:
        results = run_robot_redesign_analysis(
            output_root=args.output_dir,
            target_completion=args.target_duration or 18.0,
        )
        print(f"Example analysis exported to {results['excel']}")
        return

    def determine_output_directory() -> Path:
        folder_name = args.input.stem
        output_dir = args.output_dir / folder_name
        output_dir.mkdir(parents=True, exist_ok=True)
        return output_dir

    output_dir = determine_output_directory()

    project = load_project_from_json(args.input)

    cpm = CPMAnalyzer(project)
    schedule = cpm.analyze()
    pert = PERTAnalyzer(project, cpm)
    probability_stats = {}
    if args.target_duration is not None:
        probability_stats = pert.project_statistics(args.target_duration)

    network = ActivityOnArcNetwork(project, schedule)

    critical = {act for act, metrics in schedule.items() if metrics["TF"] == 0}
    network_image = NetworkVisualizer(
        network,
        schedule,
        critical_activities=critical,
    ).draw(filename=output_dir / "network.png")

    gantt_image = GanttChartBuilder(project, schedule).build(
        filename=output_dir / "gantt.png"
    )

    leveler = ResourceLeveler(project, cpm)
    resource_shifts = leveler.level()

    crashing = ProjectCrashingAnalyzer(project)
    adjustments_project, adjustments = (
        crashing.crash_to_target(args.target_duration)
        if args.target_duration is not None
        else (project, [])
    )

    exporter = ExcelExporter(
        project=project,
        cpm_analyzer=cpm,
        pert_analyzer=pert,
        crashing_analyzer=crashing,
        network_image=network_image,
        gantt_image=gantt_image,
        resource_shifts=resource_shifts,
        crashing_adjustments=adjustments,
        probability_stats=probability_stats,
    )
    excel_path = exporter.export(output_dir / "analysis.xlsx")

    print(f"Analysis exported to {excel_path}")


if __name__ == "__main__":
    main()


