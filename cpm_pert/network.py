from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional, Tuple

import networkx as nx

from .models import Activity, Project
from .analyzers import CPMAnalyzer


@dataclass
class ActivityArc:
    """Mapping between an activity and its start/end events in the AOA network."""

    activity: Optional[Activity]
    start_event: str
    end_event: str
    dummy: bool = False


class ActivityOnArcNetwork:
    """Builds an Activity-on-Arc network using CPM schedule data."""

    def __init__(self, project: Project, schedule: Optional[Dict[str, Dict[str, float]]] = None):
        self.project = project
        self.schedule = schedule or CPMAnalyzer(project).analyze()
        self.graph = nx.DiGraph()
        self.arc_map: Dict[str, ActivityArc] = {}
        self.dummy_count = 0
        self._build()

    def _event_label(self, time_value: float) -> str:
        # Use a stable identifier for event nodes based on time, but ensure uniqueness
        return f"E{time_value:.4f}"

    def _add_event(self, label: str, time_value: float) -> None:
        if label not in self.graph:
            self.graph.add_node(label, time=time_value)

    def _add_dummy(self, start_event: str, end_event: str) -> None:
        dummy_id = f"DUMMY_{self.dummy_count:03d}"
        self.dummy_count += 1
        self.graph.add_edge(start_event, end_event, activity=dummy_id, duration=0.0, dummy=True)
        self.arc_map[dummy_id] = ActivityArc(
            activity=None,
            start_event=start_event,
            end_event=end_event,
            dummy=True,
        )

    def _build(self) -> None:
        # First pass: create arcs for each activity
        for act_id, activity in self.project.activities.items():
            metrics = self.schedule[act_id]
            start_event_label = self._event_label(metrics["ES"])
            end_event_label = self._event_label(metrics["EF"])
            self._add_event(start_event_label, metrics["ES"])
            self._add_event(end_event_label, metrics["EF"])

            self.graph.add_edge(
                start_event_label,
                end_event_label,
                activity=act_id,
                duration=activity.duration,
                dummy=False,
                slack=metrics.get("TF"),
            )
            self.arc_map[act_id] = ActivityArc(
                activity=activity,
                start_event=start_event_label,
                end_event=end_event_label,
                dummy=False,
            )

        # Second pass: ensure all precedence relationships have connecting arcs
        for act_id, activity in self.project.activities.items():
            arc = self.arc_map[act_id]
            for pred_id in activity.predecessors:
                pred_arc = self.arc_map[pred_id]
                if pred_arc.end_event != arc.start_event:
                    self._add_dummy(pred_arc.end_event, arc.start_event)

    def critical_events(self) -> Tuple[str, ...]:
        return tuple(
            node
            for node in self.graph.nodes
            if any(
                not data.get("dummy") and self.schedule[data["activity"]]["TF"] == 0
                for _, _, data in self.graph.out_edges(node, data=True)
            )
        )

    def longest_path_duration(self) -> float:
        critical_edges = [
            (u, v, data["duration"])
            for u, v, data in self.graph.edges(data=True)
            if not data.get("dummy") and self.schedule[data["activity"]]["TF"] == 0
        ]
        if not critical_edges:
            return 0.0
        duration = 0.0
        for _, _, dur in critical_edges:
            duration += dur
        return duration


