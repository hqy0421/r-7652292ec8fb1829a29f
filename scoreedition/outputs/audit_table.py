"""CSV representation of project audit findings."""

from .tables import csv_text
from ..model.audit import audit_summary


def audit_table(audit):
    columns = ("severity", "code", "message", "references")
    rows = ((item.severity, item.code, item.message, " ".join(item.references))
            for item in audit.findings)
    return csv_text(columns, rows)


def audit_summary_table(audit):
    summary = audit_summary(audit)
    columns = tuple(summary)
    return csv_text(columns, [tuple(summary.values())])
