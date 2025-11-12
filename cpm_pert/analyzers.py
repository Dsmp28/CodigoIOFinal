from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional, Tuple

import networkx as nx
import numpy as np
import pandas as pd
from scipy.stats import norm

from .models import Activity, Project


@dataclass
class CPMResult:
    schedule: Dict[str, Dict[str, float]]
    critical_paths: List[List[str]]
    project_duration: float


class CPMAnalyzer:
    """Perform Critical Path Method analysis."""

    def __init__(self, project: Project):
        self.project = project
        self.project.validate()
        self.graph = self.project.precedence_graph
        self._result: Optional[CPMResult] = None

    def analyze(self) -> Dict[str, Dict[str, float]]:
        if self._result is None:
            self._result = self._run()
        return self._result.schedule

    def _run(self) -> CPMResult:
        order = self.project.topological_order()

        es: Dict[str, float] = {}
        ef: Dict[str, float] = {}

        for act_id in order:
            activity = self.project.get_activity(act_id)
            if not activity.predecessors:
                es_val = 0.0
            else:
                es_val = max(ef[pred] for pred in activity.predecessors)
            es[act_id] = es_val
            ef[act_id] = es_val + activity.duration

        project_duration = max(ef.values()) if ef else 0.0

        ls: Dict[str, float] = {}
        lf: Dict[str, float] = {}

        for act_id in reversed(order):
            activity = self.project.get_activity(act_id)
            successors = list(self.graph.successors(act_id))
            if not successors:
                lf_val = project_duration
            else:
                lf_val = min(ls[succ] for succ in successors)
            lf[act_id] = lf_val
            ls[act_id] = lf_val - activity.duration

        schedule: Dict[str, Dict[str, float]] = {}
        for act_id in order:
            activity = self.project.get_activity(act_id)
            tf = ls[act_id] - es[act_id]
            successors = list(self.graph.successors(act_id))
            if successors:
                ff = min(es[succ] for succ in successors) - ef[act_id]
            else:
                ff = tf
            ff = max(ff, 0.0)
            schedule[act_id] = {
                "ES": es[act_id],
                "EF": ef[act_id],
                "LS": ls[act_id],
                "LF": lf[act_id],
                "TF": tf,
                "FF": ff,
            }

        critical_paths = self._identify_critical_paths(schedule)
        return CPMResult(schedule=schedule, critical_paths=critical_paths, project_duration=project_duration)

    def _identify_critical_paths(self, schedule: Dict[str, Dict[str, float]]) -> List[List[str]]:
        zero_slack_nodes = [act for act, metrics in schedule.items() if np.isclose(metrics["TF"], 0.0)]
        subgraph = self.graph.subgraph(zero_slack_nodes).copy()
        start_nodes = [n for n in subgraph.nodes if subgraph.in_degree(n) == 0]
        end_nodes = [n for n in subgraph.nodes if subgraph.out_degree(n) == 0]

        paths: List[List[str]] = []
        for start in start_nodes:
            for end in end_nodes:
                for path in nx.all_simple_paths(subgraph, start, end):
                    paths.append(path)
        return paths

    def result(self) -> CPMResult:
        if self._result is None:
            self._result = self._run()
        return self._result

    def to_dataframe(self) -> pd.DataFrame:
        schedule = self.analyze()
        data = []
        for act_id, metrics in schedule.items():
            row = {"Activity": act_id}
            row.update(metrics)
            row["Critical"] = np.isclose(metrics["TF"], 0.0)
            data.append(row)
        return pd.DataFrame(data).set_index("Activity")

    def run_duration_scenario(self, updates: Dict[str, float]) -> CPMResult:
        new_project = self.project.clone_with_updates(
            {activity_id: {"duration": duration} for activity_id, duration in updates.items()}
        )
        return CPMAnalyzer(new_project).result()


class PERTAnalyzer:
    """Perform PERT calculations based on CPM results."""

    def __init__(self, project: Project, cpm_analyzer: Optional[CPMAnalyzer] = None):
        self.project = project
        self.cpm = cpm_analyzer or CPMAnalyzer(project)
        self._activity_stats: Optional[pd.DataFrame] = None

    def activity_statistics(self) -> pd.DataFrame:
        if self._activity_stats is None:
            rows = []
            for act in self.project.activities.values():
                rows.append(
                    {
                        "Activity": act.activity_id,
                        "To": act.optimistic,
                        "Tm": act.most_likely,
                        "Tp": act.pessimistic,
                        "Expected": act.expected_duration,
                        "Variance": act.variance,
                    }
                )
            self._activity_stats = pd.DataFrame(rows).set_index("Activity")
        return self._activity_stats

    def project_statistics(self, target_duration: Optional[float] = None) -> Dict[str, float]:
        stats = self.activity_statistics()
        result = self.cpm.result()

        critical_path = result.critical_paths[0] if result.critical_paths else []

        expected_duration = 0.0
        variance_sum = 0.0
        for act_id in critical_path:
            expected = stats.at[act_id, "Expected"]
            variance = stats.at[act_id, "Variance"]
            expected_duration += expected if pd.notna(expected) else self.project.get_activity(act_id).duration
            if pd.notna(variance):
                variance_sum += variance

        std_dev = np.sqrt(variance_sum) if variance_sum else 0.0
        probability = None
        if target_duration is not None and std_dev > 0:
            z = (target_duration - expected_duration) / std_dev
            probability = norm.cdf(z)

        return {
            "expected_duration": expected_duration,
            "variance": variance_sum,
            "std_dev": std_dev,
            "target_duration": target_duration,
            "completion_probability": probability,
            "critical_path": critical_path,
        }

    def probability_within(self, target_duration: float) -> float:
        return self.project_statistics(target_duration)["completion_probability"]


class ResourceLeveler:
    """Simple heuristic-based resource leveling leveraging activity floats."""

    def __init__(self, project: Project, cpm_analyzer: Optional[CPMAnalyzer] = None):
        self.project = project
        self.cpm = cpm_analyzer or CPMAnalyzer(project)
        self.schedule = self.cpm.analyze()

    def _resource_profile(self, shifts: Dict[str, float]) -> Dict[str, np.ndarray]:
        result = self.cpm.result()
        horizon = int(np.ceil(result.project_duration)) + 1
        resource_usage: Dict[str, np.ndarray] = {}

        for act_id, metrics in self.schedule.items():
            activity = self.project.get_activity(act_id)
            if not activity.resources:
                continue
            start = metrics["ES"] + shifts.get(act_id, 0.0)
            finish = start + activity.duration
            for resource, demand in activity.resources.items():
                profile = resource_usage.setdefault(resource, np.zeros(horizon))
                for day in range(int(np.floor(start)), int(np.ceil(finish))):
                    if 0 <= day < horizon:
                        profile[day] += demand
        return resource_usage

    def level(self) -> Dict[str, float]:
        shifts: Dict[str, float] = {act_id: 0.0 for act_id in self.schedule}
        non_critical = sorted(
            [aid for aid, metrics in self.schedule.items() if metrics["TF"] > 0],
            key=lambda aid: self.schedule[aid]["TF"],
            reverse=True,
        )

        for act_id in non_critical:
            metrics = self.schedule[act_id]
            float_range = np.arange(0, metrics["TF"] + 0.5, 1.0)
            if float_range.size == 0:
                continue

            best_shift = 0.0
            best_peak = np.inf
            for shift in float_range:
                candidate_shifts = dict(shifts)
                candidate_shifts[act_id] = shift
                profile = self._resource_profile(candidate_shifts)
                peak = max((profile[res].max() for res in profile), default=0.0)
                if peak < best_peak:
                    best_peak = peak
                    best_shift = shift
            shifts[act_id] = best_shift
        return shifts


class ProjectCrashingAnalyzer:
    """Determine optimal crashing strategy based on cost slopes."""

    def __init__(self, project: Project):
        self.project = project

    def crash_to_target(self, target_duration: float) -> Tuple[Project, List[Dict[str, float]]]:
        project = self.project
        cpm = CPMAnalyzer(project)
        result = cpm.result()
        adjustments: List[Dict[str, float]] = []

        while result.project_duration > target_duration:
            candidate_activities = []
            for act_id in result.critical_paths[0]:
                activity = project.get_activity(act_id)
                slope = activity.cost_slope
                if slope is not None and activity.accelerated_duration is not None:
                    candidate_activities.append((slope, activity))

            if not candidate_activities:
                break

            candidate_activities.sort(key=lambda item: item[0])
            _, selected_activity = candidate_activities[0]

            new_duration = max(
                selected_activity.accelerated_duration, selected_activity.duration - 1
            )
            adjustments.append(
                {
                    "activity": selected_activity.activity_id,
                    "old_duration": selected_activity.duration,
                    "new_duration": new_duration,
                    "cost_slope": selected_activity.cost_slope,
                }
            )
            project = project.clone_with_updates(
                {selected_activity.activity_id: {"duration": new_duration}}
            )
            result = CPMAnalyzer(project).result()

        return project, adjustments

    def cost_table(self) -> pd.DataFrame:
        rows = []
        for activity in self.project.activities.values():
            rows.append(
                {
                    "Activity": activity.activity_id,
                    "Normal Cost": activity.normal_cost,
                    "Accelerated Cost": activity.accelerated_cost,
                    "Duration": activity.duration,
                    "Accelerated Duration": activity.accelerated_duration,
                    "Cost Slope": activity.cost_slope,
                }
            )
        return pd.DataFrame(rows).set_index("Activity")


