from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Dict, Iterable, List, Optional, Set, Tuple

import networkx as nx
import numpy as np
import pandas as pd


class ProjectValidationError(Exception):
    """Raised when the project definition is not valid (e.g., cycles)."""


@dataclass(slots=True)
class Activity:
    """Represents a single project activity."""

    activity_id: str
    duration: float
    predecessors: List[str] = field(default_factory=list)
    optimistic: Optional[float] = None
    most_likely: Optional[float] = None
    pessimistic: Optional[float] = None
    normal_cost: Optional[float] = None
    accelerated_cost: Optional[float] = None
    accelerated_duration: Optional[float] = None
    resources: Dict[str, float] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.activity_id = str(self.activity_id).strip()
        self.predecessors = [str(pred).strip() for pred in self.predecessors if str(pred).strip()]
        if self.duration <= 0:
            raise ValueError(f"Activity '{self.activity_id}' must have positive duration.")
        if self.accelerated_duration is not None and self.accelerated_duration <= 0:
            raise ValueError(f"Activity '{self.activity_id}' accelerated duration must be positive.")
        if self.accelerated_duration is not None and self.accelerated_duration > self.duration:
            raise ValueError(
                f"Activity '{self.activity_id}' accelerated duration must be <= normal duration."
            )

    @property
    def expected_duration(self) -> Optional[float]:
        """PERT expected time."""
        if None in (self.optimistic, self.most_likely, self.pessimistic):
            return None
        return (self.optimistic + 4 * self.most_likely + self.pessimistic) / 6

    @property
    def variance(self) -> Optional[float]:
        if None in (self.optimistic, self.pessimistic):
            return None
        return ((self.pessimistic - self.optimistic) / 6) ** 2

    @property
    def cost_slope(self) -> Optional[float]:
        """Cost slope for crashing analysis."""
        if (
            self.normal_cost is None
            or self.accelerated_cost is None
            or self.accelerated_duration is None
            or self.accelerated_duration == self.duration
        ):
            return None
        duration_diff = self.duration - self.accelerated_duration
        if duration_diff <= 0:
            return None
        return (self.accelerated_cost - self.normal_cost) / duration_diff

    def with_duration(self, new_duration: float) -> "Activity":
        return replace(self, duration=new_duration)


class Project:
    """Container for project activities and helper utilities."""

    def __init__(self, activities: Iterable[Activity]):
        self._activities: Dict[str, Activity] = {}
        for activity in activities:
            self.add_activity(activity)
        self._graph_cache: Optional[nx.DiGraph] = None

    @property
    def activities(self) -> Dict[str, Activity]:
        return dict(self._activities)

    def add_activity(self, activity: Activity) -> None:
        if activity.activity_id in self._activities:
            raise ValueError(f"Activity '{activity.activity_id}' already exists.")
        self._activities[activity.activity_id] = activity
        self._graph_cache = None

    def remove_activity(self, activity_id: str) -> None:
        self._activities.pop(activity_id, None)
        for act in self._activities.values():
            if activity_id in act.predecessors:
                act.predecessors.remove(activity_id)
        self._graph_cache = None

    def update_activity(self, activity_id: str, **updates) -> None:
        if activity_id not in self._activities:
            raise KeyError(f"Activity '{activity_id}' not found")
        updated = replace(self._activities[activity_id], **updates)
        self._activities[activity_id] = updated
        self._graph_cache = None

    def get_activity(self, activity_id: str) -> Activity:
        return self._activities[activity_id]

    def _build_graph(self) -> nx.DiGraph:
        graph = nx.DiGraph()
        for act in self._activities.values():
            graph.add_node(act.activity_id)
            for pred in act.predecessors:
                graph.add_edge(pred, act.activity_id)
        return graph

    @property
    def precedence_graph(self) -> nx.DiGraph:
        if self._graph_cache is None:
            self.validate(strict=False)
            self._graph_cache = self._build_graph()
        return self._graph_cache

    def validate(self, strict: bool = True) -> None:
        missing: Set[str] = set()
        for act in self._activities.values():
            for pred in act.predecessors:
                if pred not in self._activities:
                    missing.add(pred)
        if missing:
            message = f"Missing predecessor activities: {', '.join(sorted(missing))}"
            if strict:
                raise ProjectValidationError(message)
        graph = self._build_graph()
        try:
            cycle = nx.find_cycle(graph, orientation="original")
            formatted = " -> ".join(edge[0] for edge in cycle) + f" -> {cycle[0][0]}"
            raise ProjectValidationError(f"Circular dependency detected: {formatted}")
        except nx.NetworkXNoCycle:
            pass

    def adjacency_matrix(self) -> pd.DataFrame:
        order = list(self._activities.keys())
        matrix = np.zeros((len(order), len(order)), dtype=int)
        index = {act_id: i for i, act_id in enumerate(order)}
        for act in self._activities.values():
            j = index[act.activity_id]
            for pred in act.predecessors:
                if pred in index:
                    i = index[pred]
                    matrix[i, j] = 1
        return pd.DataFrame(matrix, index=order, columns=order)

    def topological_order(self) -> List[str]:
        return list(nx.topological_sort(self.precedence_graph))

    def clone_with_updates(self, updates: Dict[str, Dict[str, float]]) -> "Project":
        """Return a new Project applying duration updates (what-if)."""
        new_activities = []
        for act_id, activity in self._activities.items():
            if act_id in updates:
                new_activities.append(replace(activity, **updates[act_id]))
            else:
                new_activities.append(activity)
        return Project(new_activities)

    def critical_activities(self, critical_path: Iterable[str]) -> Set[str]:
        return set(critical_path)

    def to_dataframe(self) -> pd.DataFrame:
        data: List[Dict[str, object]] = []
        for act in self._activities.values():
            data.append(
                {
                    "Activity": act.activity_id,
                    "Duration": act.duration,
                    "Predecessors": ", ".join(act.predecessors),
                    "To": act.optimistic,
                    "Tm": act.most_likely,
                    "Tp": act.pessimistic,
                    "Expected": act.expected_duration,
                    "Variance": act.variance,
                    "Normal Cost": act.normal_cost,
                    "Accelerated Cost": act.accelerated_cost,
                    "Accelerated Duration": act.accelerated_duration,
                }
            )
        return pd.DataFrame(data)


