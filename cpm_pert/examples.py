from __future__ import annotations

from pathlib import Path
from typing import Dict, Iterable

from .analyzers import CPMAnalyzer, PERTAnalyzer, ProjectCrashingAnalyzer, ResourceLeveler
from .excel_exporter import ExcelExporter
from .models import Activity, Project
from .network import ActivityOnArcNetwork
from .visualization import GanttChartBuilder, NetworkVisualizer


def robot_redesign_project() -> Project:
    """Robot redesign example project with nine activities."""
    activity_data = [
        dict(
            activity_id="a",
            duration=4,
            predecessors=[],
            optimistic=3,
            most_likely=4,
            pessimistic=5,
            normal_cost=4500,
            accelerated_cost=5200,
            accelerated_duration=3,
            resources={"Engineers": 3},
        ),
        dict(
            activity_id="b",
            duration=6,
            predecessors=["a"],
            optimistic=5,
            most_likely=6,
            pessimistic=8,
            normal_cost=6200,
            accelerated_cost=7000,
            accelerated_duration=5,
            resources={"Engineers": 4},
        ),
        dict(
            activity_id="c",
            duration=5,
            predecessors=["a"],
            optimistic=4,
            most_likely=5,
            pessimistic=8,
            normal_cost=5400,
            accelerated_cost=6100,
            accelerated_duration=4,
            resources={"Designers": 2},
        ),
        dict(
            activity_id="d",
            duration=4,
            predecessors=["b"],
            optimistic=3,
            most_likely=4,
            pessimistic=6,
            normal_cost=5800,
            accelerated_cost=6400,
            accelerated_duration=3,
            resources={"Engineers": 2, "QA": 1},
        ),
        dict(
            activity_id="e",
            duration=5,
            predecessors=["b"],
            optimistic=4,
            most_likely=5,
            pessimistic=7,
            normal_cost=4900,
            accelerated_cost=5600,
            accelerated_duration=4,
            resources={"Engineers": 3},
        ),
        dict(
            activity_id="f",
            duration=3,
            predecessors=["c"],
            optimistic=2,
            most_likely=3,
            pessimistic=4,
            normal_cost=4200,
            accelerated_cost=4800,
            accelerated_duration=2,
            resources={"Designers": 1, "QA": 1},
        ),
        dict(
            activity_id="g",
            duration=2,
            predecessors=["c"],
            optimistic=1,
            most_likely=2,
            pessimistic=3,
            normal_cost=3100,
            accelerated_cost=3600,
            accelerated_duration=1,
            resources={"Designers": 1},
        ),
        dict(
            activity_id="h",
            duration=4,
            predecessors=["d", "f"],
            optimistic=3,
            most_likely=4,
            pessimistic=6,
            normal_cost=6100,
            accelerated_cost=6800,
            accelerated_duration=3,
            resources={"Engineers": 2, "QA": 2},
        ),
        dict(
            activity_id="i",
            duration=3,
            predecessors=["e", "g", "h"],
            optimistic=2,
            most_likely=3,
            pessimistic=5,
            normal_cost=5300,
            accelerated_cost=6000,
            accelerated_duration=2,
            resources={"QA": 2},
        ),
    ]
    return Project(Activity(**data) for data in activity_data)


def run_robot_redesign_analysis(
    output_root: Path = Path("outputs"),
    target_completion: float = 18.0,
) -> Dict[str, object]:
    project = robot_redesign_project()

    output_dir = Path(output_root) / "robot_redesign_example"
    output_dir.mkdir(parents=True, exist_ok=True)

    cpm = CPMAnalyzer(project)
    schedule = cpm.analyze()
    pert = PERTAnalyzer(project, cpm)
    prob_stats = pert.project_statistics(target_completion)

    network = ActivityOnArcNetwork(project, schedule)
    critical_activities = {act for act, metrics in schedule.items() if metrics["TF"] == 0}
    network_image = NetworkVisualizer(
        network, schedule, critical_activities
    ).draw(filename=output_dir / "network.png")

    gantt_image = GanttChartBuilder(project, schedule).build(filename=output_dir / "gantt.png")

    leveler = ResourceLeveler(project, cpm)
    resource_shifts = leveler.level()

    crashing = ProjectCrashingAnalyzer(project)
    crashed_project, adjustments = crashing.crash_to_target(target_completion)

    exporter = ExcelExporter(
        project=project,
        cpm_analyzer=cpm,
        pert_analyzer=pert,
        crashing_analyzer=crashing,
        network_image=network_image,
        gantt_image=gantt_image,
        resource_shifts=resource_shifts,
        crashing_adjustments=adjustments,
        probability_stats=prob_stats,
    )
    excel_path = exporter.export(output_dir / "analysis.xlsx")

    return {
        "project": project,
        "cpm_schedule": schedule,
        "critical_paths": cpm.result().critical_paths,
        "pert_stats": prob_stats,
        "network_image": network_image,
        "gantt_image": gantt_image,
        "resource_shifts": resource_shifts,
        "crashing_adjustments": adjustments,
        "excel": excel_path,
        "crashed_project": crashed_project,
        "output_dir": output_dir,
    }


if __name__ == "__main__":
    run_robot_redesign_analysis()


