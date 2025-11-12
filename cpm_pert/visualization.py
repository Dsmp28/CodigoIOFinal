from __future__ import annotations

from pathlib import Path
from typing import Dict, Iterable, Optional, Sequence, Tuple

import matplotlib.pyplot as plt
import networkx as nx
import numpy as np

from .models import Project
from .network import ActivityOnArcNetwork


class NetworkVisualizer:
    """Render CPM/PERT networks using matplotlib and networkx."""

    def __init__(
        self,
        network: ActivityOnArcNetwork,
        schedule: Dict[str, Dict[str, float]],
        critical_activities: Iterable[str],
    ):
        self.network = network
        self.schedule = schedule
        self.critical_activities = set(critical_activities)

    def draw(self, figsize: Tuple[int, int] = (14, 8), filename: Optional[Path] = None) -> Path:
        graph = self.network.graph
        pos = nx.spring_layout(graph, seed=42)
        plt.figure(figsize=figsize)

        critical_edges = [
            (u, v)
            for u, v, data in graph.edges(data=True)
            if data.get("activity") in self.critical_activities and not data.get("dummy")
        ]
        non_critical_edges = [
            (u, v)
            for u, v, data in graph.edges(data=True)
            if data.get("activity") not in self.critical_activities and not data.get("dummy")
        ]
        dummy_edges = [(u, v) for u, v, data in graph.edges(data=True) if data.get("dummy")]

        nx.draw_networkx_nodes(graph, pos, node_size=800, node_color="#f4f4f4", edgecolors="#333333")
        nx.draw_networkx_labels(
            graph,
            pos,
            labels={n: f"{n}\nT={graph.nodes[n]['time']:.1f}" for n in graph.nodes},
            font_size=9,
            font_weight="bold",
        )

        nx.draw_networkx_edges(graph, pos, edgelist=non_critical_edges, edge_color="#404E7C", width=2)
        nx.draw_networkx_edges(graph, pos, edgelist=critical_edges, edge_color="#D7263D", width=3)
        nx.draw_networkx_edges(
            graph,
            pos,
            edgelist=dummy_edges,
            edge_color="#999999",
            style="dashed",
            width=1,
        )

        edge_labels = {}
        for u, v, data in graph.edges(data=True):
            act_id = data.get("activity")
            if data.get("dummy"):
                edge_labels[(u, v)] = "dummy"
                continue
            metrics = self.schedule[act_id]
            edge_labels[(u, v)] = (
                f"{act_id}\n"
                f"ES/EF={metrics['ES']:.1f}/{metrics['EF']:.1f}\n"
                f"LS/LF={metrics['LS']:.1f}/{metrics['LF']:.1f}\n"
                f"TF={metrics['TF']:.1f}"
            )
        nx.draw_networkx_edge_labels(graph, pos, edge_labels=edge_labels, font_size=8)

        plt.title("Activity-on-Arc Network Diagram")
        plt.axis("off")

        output = Path(filename) if filename else Path("network_diagram.png")
        output.parent.mkdir(parents=True, exist_ok=True)
        plt.tight_layout()
        plt.savefig(output, dpi=300)
        plt.close()
        return output


class GanttChartBuilder:
    """Create matplotlib-based Gantt charts for project schedules."""

    def __init__(self, project: Project, schedule: Dict[str, Dict[str, float]]):
        self.project = project
        self.schedule = schedule

    def build(
        self,
        figsize: Tuple[int, int] = (16, 9),
        filename: Optional[Path] = None,
        title: str = "Project Gantt Chart",
    ) -> Path:
        activities = list(self.schedule.keys())
        y_positions = np.arange(len(activities))

        plt.figure(figsize=figsize)
        ax = plt.gca()

        for idx, act_id in enumerate(activities):
            metrics = self.schedule[act_id]
            activity = self.project.get_activity(act_id)
            start = metrics["ES"]
            duration = activity.duration
            finish = metrics["EF"]
            is_critical = np.isclose(metrics["TF"], 0.0)

            color = "#D7263D" if is_critical else "#407899"
            ax.barh(
                idx,
                duration,
                left=start,
                height=0.5,
                align="center",
                color=color,
                edgecolor="#1F1F1F",
            )

            # Draw float as a line beyond EF up to LF
            if metrics["TF"] > 0:
                ax.hlines(
                    idx,
                    finish,
                    metrics["LF"],
                    colors="#999999",
                    linewidth=2,
                    linestyles="dotted",
                )

            ax.text(
                start + duration / 2,
                idx,
                f"{act_id}\n{start:.1f}-{finish:.1f}",
                va="center",
                ha="center",
                color="#FAFAFA",
                fontsize=8,
                fontweight="bold",
            )

        ax.set_yticks(y_positions)
        ax.set_yticklabels(activities)
        ax.invert_yaxis()
        ax.set_xlabel("Time (days)")
        ax.set_title(title)

        critical_patch = plt.Line2D([0], [0], color="#D7263D", lw=4, label="Critical Activities")
        non_critical_patch = plt.Line2D(
            [0], [0], color="#407899", lw=4, label="Non-critical Activities"
        )
        float_patch = plt.Line2D([0], [0], color="#999999", lw=2, linestyle="dotted", label="Float")
        ax.legend(handles=[critical_patch, non_critical_patch, float_patch], loc="upper right")

        output = Path(filename) if filename else Path("gantt_chart.png")
        output.parent.mkdir(parents=True, exist_ok=True)
        plt.tight_layout()
        plt.savefig(output, dpi=300)
        plt.close()
        return output


