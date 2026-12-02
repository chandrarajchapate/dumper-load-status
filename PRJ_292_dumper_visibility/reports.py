"""Generates a downloadable shift summary PDF for supervisors — the kind of
artifact a real mining ops team would pull at end of shift for reporting
and compliance records."""

import datetime
import io
from collections import defaultdict

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

import database


def _per_dumper_summary(readings):
    by_dumper = defaultdict(list)
    for r in readings:
        by_dumper[r["dumper_id"]].append(r)

    rows = []
    for dumper_id, rs in sorted(by_dumper.items()):
        fills = [r["fill_percent"] for r in rs]
        overload_count = sum(1 for r in rs if r["status"] == "OVERLOADED")
        avg_fill = sum(fills) / len(fills) if fills else 0
        rows.append(
            {
                "dumper_id": dumper_id,
                "readings": len(rs),
                "avg_fill": round(avg_fill, 1),
                "max_fill": round(max(fills), 1) if fills else 0,
                "overload_readings": overload_count,
            }
        )
    return rows


def generate_shift_report_pdf(window_hours=8, generated_by="operator"):
    start_ts = datetime.datetime.now().timestamp() - window_hours * 3600
    readings = database.all_readings_since(start_ts)
    alert_counts = database.alert_counts_since(start_ts)
    per_dumper = _per_dumper_summary(readings)

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter, topMargin=0.6 * inch)
    styles = getSampleStyleSheet()
    story = []

    story.append(Paragraph("PRJ_292 — Dumper Fleet Shift Report", styles["Title"]))
    story.append(
        Paragraph(
            f"Generated {datetime.datetime.now().strftime('%Y-%m-%d %H:%M')} "
            f"by {generated_by} · Window: last {window_hours}h",
            styles["Normal"],
        )
    )
    story.append(Spacer(1, 0.25 * inch))

    story.append(Paragraph("Alert Summary", styles["Heading2"]))
    alert_table_data = [["Level", "Count"]] + [
        [level.upper(), str(count)] for level, count in sorted(alert_counts.items())
    ] or [["No alerts recorded in this window", ""]]
    if not alert_counts:
        alert_table_data = [["Level", "Count"], ["No alerts recorded", "0"]]
    t1 = Table(alert_table_data, colWidths=[3 * inch, 1.5 * inch])
    t1.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E2227")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(t1)
    story.append(Spacer(1, 0.3 * inch))

    story.append(Paragraph("Per-Dumper Performance", styles["Heading2"]))
    dumper_table_data = [["Dumper", "Readings", "Avg Fill %", "Max Fill %", "Overload Readings"]]
    for row in per_dumper:
        dumper_table_data.append(
            [
                row["dumper_id"],
                str(row["readings"]),
                str(row["avg_fill"]),
                str(row["max_fill"]),
                str(row["overload_readings"]),
            ]
        )
    if len(dumper_table_data) == 1:
        dumper_table_data.append(["No data recorded in this window", "", "", "", ""])

    t2 = Table(dumper_table_data, colWidths=[1.3 * inch, 1 * inch, 1.1 * inch, 1.1 * inch, 1.4 * inch])
    t2.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E2227")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F2F2")]),
            ]
        )
    )
    story.append(t2)
    story.append(Spacer(1, 0.3 * inch))
    story.append(
        Paragraph(
            "Generated automatically by the PRJ_292 real-time load status "
            "monitoring system. Data source: on-board load-cell and "
            "fill-level sensors, classified by the AI load-status model.",
            styles["Italic"],
        )
    )

    doc.build(story)
    buffer.seek(0)
    return buffer
