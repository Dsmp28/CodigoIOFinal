from __future__ import annotations

from pathlib import Path
from typing import Dict, Iterable, List, Optional

import pandas as pd

from .analyzers import CPMAnalyzer, CPMResult, PERTAnalyzer, ProjectCrashingAnalyzer
from .models import Project


class ExcelExporter:
    """Create a rich Excel report covering CPM, PERT, cost, and visualization outputs."""

    def __init__(
        self,
        project: Project,
        cpm_analyzer: CPMAnalyzer,
        pert_analyzer: PERTAnalyzer,
        crashing_analyzer: Optional[ProjectCrashingAnalyzer] = None,
        network_image: Optional[Path] = None,
        gantt_image: Optional[Path] = None,
        resource_shifts: Optional[Dict[str, float]] = None,
        crashing_adjustments: Optional[List[Dict[str, float]]] = None,
        probability_stats: Optional[Dict[str, float]] = None,
    ):
        self.project = project
        self.cpm_analyzer = cpm_analyzer
        self.cpm_result: CPMResult = cpm_analyzer.result()
        self.schedule = self.cpm_result.schedule
        self.pert_analyzer = pert_analyzer
        self.crashing_analyzer = crashing_analyzer or ProjectCrashingAnalyzer(project)
        self.network_image = Path(network_image) if network_image else None
        self.gantt_image = Path(gantt_image) if gantt_image else None
        self.resource_shifts = resource_shifts or {}
        self.crashing_adjustments = crashing_adjustments or []
        self.probability_stats = probability_stats or {}

    def export(self, filename: Path) -> Path:
        filepath = Path(filename)
        filepath.parent.mkdir(parents=True, exist_ok=True)

        with pd.ExcelWriter(filepath, engine="xlsxwriter") as writer:
            workbook = writer.book
            header_fmt = workbook.add_format(
                {"bold": True, "bg_color": "#D9E1F2", "border": 1, "align": "center"}
            )
            currency_fmt = workbook.add_format({"num_format": "$#,##0.00", "border": 1})
            float_fmt = workbook.add_format({"num_format": "0.00", "border": 1})
            text_fmt = workbook.add_format({"border": 1})

            self._write_activity_data(writer, header_fmt, float_fmt, currency_fmt, text_fmt)
            self._write_cpm_analysis(writer, header_fmt, float_fmt)
            self._write_pert_analysis(writer, header_fmt, float_fmt)
            self._write_network_sheet(writer, header_fmt)
            self._write_gantt_sheet(writer)
            self._write_cost_analysis(writer, header_fmt, currency_fmt, float_fmt)
            self._write_summary_sheet(writer, header_fmt, float_fmt, currency_fmt)

        return filepath

    def _write_activity_data(
        self, writer: pd.ExcelWriter, header_fmt, float_fmt, currency_fmt, text_fmt
    ) -> None:
        sheet_name = "Activity Data"
        df = self.project.to_dataframe()
        df.to_excel(writer, sheet_name=sheet_name, index=False)
        worksheet = writer.sheets[sheet_name]

        worksheet.set_column("A:A", 12, text_fmt)
        worksheet.set_column("B:B", 10, float_fmt)
        worksheet.set_column("C:C", 24, text_fmt)
        worksheet.set_column("D:F", 12, float_fmt)
        worksheet.set_column("G:H", 14, float_fmt)
        worksheet.set_column("I:J", 16, currency_fmt)
        worksheet.set_column("K:K", 16, float_fmt)

        worksheet.write_row("A1", df.columns.tolist(), header_fmt)

    def _write_cpm_analysis(self, writer: pd.ExcelWriter, header_fmt, float_fmt) -> None:
        sheet_name = "CPM Analysis"
        df = self.cpm_analyzer.to_dataframe().reset_index()
        df["Critical Path"] = df["Critical"].map({True: "Yes", False: "No"})
        df = df.drop(columns=["Critical"])
        df.to_excel(writer, sheet_name=sheet_name, index=False)

        worksheet = writer.sheets[sheet_name]
        worksheet.write_row("A1", df.columns.tolist(), header_fmt)
        worksheet.set_column("A:A", 12)
        worksheet.set_column("B:G", 12, float_fmt)
        worksheet.set_column("H:H", 14)

    def _write_pert_analysis(self, writer: pd.ExcelWriter, header_fmt, float_fmt) -> None:
        sheet_name = "PERT Analysis"
        df = self.pert_analyzer.activity_statistics().reset_index()
        df.to_excel(writer, sheet_name=sheet_name, index=False)

        worksheet = writer.sheets[sheet_name]
        worksheet.write_row("A1", df.columns.tolist(), header_fmt)
        worksheet.set_column("A:A", 12)
        worksheet.set_column("B:E", 12, float_fmt)

        stats = self.pert_analyzer.project_statistics(self.probability_stats.get("target_duration"))
        summary_row = len(df) + 3
        worksheet.write(summary_row, 0, "Project Expected Duration")
        worksheet.write_number(summary_row, 1, stats["expected_duration"])
        worksheet.write(summary_row + 1, 0, "Project Variance")
        worksheet.write_number(summary_row + 1, 1, stats["variance"])
        worksheet.write(summary_row + 2, 0, "Project Std Dev")
        worksheet.write_number(summary_row + 2, 1, stats["std_dev"])

        if stats["completion_probability"] is not None:
            worksheet.write(summary_row + 3, 0, "Target Duration")
            worksheet.write_number(summary_row + 3, 1, stats["target_duration"])
            worksheet.write(summary_row + 4, 0, "Completion Probability")
            worksheet.write_number(summary_row + 4, 1, stats["completion_probability"])

    def _write_network_sheet(self, writer: pd.ExcelWriter, header_fmt) -> None:
        sheet_name = "Network Diagram"
        adjacency = self.project.adjacency_matrix()
        adjacency.to_excel(writer, sheet_name=sheet_name)

        worksheet = writer.sheets[sheet_name]
        worksheet.write_row("A1", [""] + adjacency.columns.tolist(), header_fmt)

        if self.network_image and self.network_image.exists():
            worksheet.insert_image("L2", str(self.network_image), {"x_scale": 0.8, "y_scale": 0.8})

    def _write_gantt_sheet(self, writer: pd.ExcelWriter) -> None:
        sheet_name = "Gantt Chart"
        data = []
        for act_id, metrics in self.schedule.items():
            data.append(
                {
                    "Activity": act_id,
                    "ES": metrics["ES"],
                    "EF": metrics["EF"],
                    "LS": metrics["LS"],
                    "LF": metrics["LF"],
                    "Duration": self.project.get_activity(act_id).duration,
                    "Float": metrics["TF"],
                    "Resource Shift": self.resource_shifts.get(act_id, 0.0),
                }
            )
        df = pd.DataFrame(data)
        df.to_excel(writer, sheet_name=sheet_name, index=False)

        worksheet = writer.sheets[sheet_name]
        worksheet.write_row("A1", df.columns.tolist(), writer.book.add_format({"bold": True}))
        worksheet.set_column("A:A", 12)
        worksheet.set_column("B:H", 12)

        if self.gantt_image and self.gantt_image.exists():
            worksheet.insert_image("J2", str(self.gantt_image), {"x_scale": 0.9, "y_scale": 0.9})

    def _write_cost_analysis(self, writer: pd.ExcelWriter, header_fmt, currency_fmt, float_fmt) -> None:
        sheet_name = "Cost Analysis"
        cost_df = self.crashing_analyzer.cost_table().reset_index()
        cost_df.to_excel(writer, sheet_name=sheet_name, index=False)

        worksheet = writer.sheets[sheet_name]
        worksheet.write_row("A1", cost_df.columns.tolist(), header_fmt)
        worksheet.set_column("A:A", 12)
        worksheet.set_column("B:C", 16, currency_fmt)
        worksheet.set_column("D:E", 16, float_fmt)
        worksheet.set_column("F:F", 14, currency_fmt)

        if self.crashing_adjustments:
            start_row = len(cost_df) + 3
            worksheet.write(start_row, 0, "Crashing Steps", header_fmt)
            for idx, adjustment in enumerate(self.crashing_adjustments, start=1):
                worksheet.write(start_row + idx, 0, adjustment["activity"])
                worksheet.write_number(start_row + idx, 1, adjustment["old_duration"])
                worksheet.write_number(start_row + idx, 2, adjustment["new_duration"])
                worksheet.write_number(start_row + idx, 3, adjustment.get("cost_slope", 0.0))

    def _write_summary_sheet(self, writer: pd.ExcelWriter, header_fmt, float_fmt, currency_fmt) -> None:
        sheet_name = "Summary"
        worksheet = writer.book.add_worksheet(sheet_name)

        worksheet.write("A1", "Metric", header_fmt)
        worksheet.write("B1", "Value", header_fmt)

        row = 1
        worksheet.write(row, 0, "Project Duration (CPM)")
        worksheet.write_number(row, 1, self.cpm_result.project_duration, float_fmt)
        row += 1

        worksheet.write(row, 0, "Critical Path(s)")
        worksheet.write(row, 1, "; ".join(" -> ".join(path) for path in self.cpm_result.critical_paths))
        row += 1

        if self.probability_stats:
            worksheet.write(row, 0, "Completion Probability")
            worksheet.write_number(row, 1, self.probability_stats.get("completion_probability", 0.0))
            row += 1

        worksheet.write(row, 0, "Target Duration")
        worksheet.write_number(row, 1, self.probability_stats.get("target_duration", 0.0))
        row += 1

        worksheet.write(row, 0, "Total Project Cost (Normal)")
        normal_cost = sum(
            activity.normal_cost or 0.0 for activity in self.project.activities.values()
        )
        worksheet.write_number(row, 1, normal_cost, currency_fmt)
        row += 1

        worksheet.write(row, 0, "Total Project Cost (Accelerated)")
        accelerated_cost = sum(
            activity.accelerated_cost or activity.normal_cost or 0.0
            for activity in self.project.activities.values()
        )
        worksheet.write_number(row, 1, accelerated_cost, currency_fmt)
        row += 1

        worksheet.write(row, 0, "Resource Leveling Adjustments Applied")
        worksheet.write(row, 1, "Yes" if self.resource_shifts else "No")
        row += 1

        worksheet.write(row, 0, "Crashing Steps Applied")
        worksheet.write(row, 1, len(self.crashing_adjustments))


