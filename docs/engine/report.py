"""Output formats: terminal table, JSON, SARIF 2.1.0, Markdown, CSV."""

from __future__ import annotations

import csv
import io
import json
import sys
from typing import Dict, List

from .engine import Finding
from .entropy import redact
from .rules import BY_ID, RULES, SEVERITY_ORDER

USE_COLOUR = sys.stdout.isatty() and sys.platform != "win32"

_COLOURS = {
    "critical": "\033[91m",
    "high": "\033[33m",
    "medium": "\033[36m",
    "low": "\033[37m",
    "reset": "\033[0m",
    "dim": "\033[2m",
    "bold": "\033[1m",
}


def _c(text: str, colour: str) -> str:
    if not USE_COLOUR:
        return text
    return f"{_COLOURS.get(colour, '')}{text}{_COLOURS['reset']}"


def table(findings: List[Finding], show_secrets: bool = False) -> str:
    if not findings:
        return "No findings."
    rows = []
    for f in findings:
        where = f"{f.path}:{f.line}" if f.line else f.path
        secret = f.secret if show_secrets else redact(f.secret)
        rows.append(
            (
                f.severity.upper(),
                f"{f.confidence:.2f}",
                f.rule_id,
                where,
                secret,
            )
        )
    headers = ("SEVERITY", "CONF", "RULE", "LOCATION", "VALUE")
    widths = [max(len(str(r[i])) for r in rows + [headers]) for i in range(len(headers))]
    widths[3] = min(widths[3], 60)
    widths[2] = min(widths[2], 30)

    def fmt(row) -> str:
        cells = []
        for i, cell in enumerate(row):
            cell = str(cell)
            if len(cell) > widths[i]:
                cell = cell[: widths[i] - 1] + "\u2026"
            cells.append(cell.ljust(widths[i]))
        return "  ".join(cells).rstrip()

    out = [fmt(headers), "  ".join("-" * w for w in widths)]
    for row in rows:
        line = fmt(row)
        out.append(_c(line, row[0].lower()) if row[0].lower() in _COLOURS else line)
    return "\n".join(out)


def summary(findings: List[Finding]) -> str:
    if not findings:
        return "0 findings."
    counts: Dict[str, int] = {}
    for f in findings:
        counts[f.severity] = counts.get(f.severity, 0) + 1
    parts = [f"{counts[s]} {s}" for s in sorted(counts, key=lambda s: -SEVERITY_ORDER[s])]
    files = len({f.path for f in findings})
    return f"{len(findings)} finding{'s' if len(findings) != 1 else ''} in {files} file{'s' if files != 1 else ''} ({', '.join(parts)})"


def to_json(findings: List[Finding], show_secrets: bool = False, coverage=None) -> str:
    payload = {
        "tool": "keyhawk",
        "version": _version(),
        "summary": {
            "findings": len(findings),
            "files": len({f.path for f in findings}),
            "by_severity": _by_severity(findings),
        },
        "findings": [f.to_dict(show_secrets) for f in findings],
    }
    if coverage is not None:
        payload["coverage"] = coverage.to_dict() if hasattr(coverage, "to_dict") else dict(coverage)
    return json.dumps(payload, indent=2)


def to_sarif(findings: List[Finding], coverage=None) -> str:
    """SARIF 2.1.0 so the results land in GitHub code scanning."""
    used_rules = {f.rule_id for f in findings}
    rule_index = {rid: i for i, rid in enumerate(sorted(used_rules))}
    sarif_rules = []
    for rid in sorted(used_rules):
        rule = BY_ID.get(rid)
        sarif_rules.append(
            {
                "id": rid,
                "name": (rule.name if rule else rid).replace(" ", ""),
                "shortDescription": {"text": rule.name if rule else rid},
                "fullDescription": {"text": (rule.note if rule and rule.note else rule.name if rule else rid)},
                "defaultConfiguration": {
                    "level": _sarif_level(rule.severity if rule else "medium")
                },
                "helpUri": "https://github.com/Samrudh2006/keyhawk#rules",
            }
        )
    results = []
    for f in findings:
        results.append(
            {
                "ruleId": f.rule_id,
                "ruleIndex": rule_index[f.rule_id],
                "level": _sarif_level(f.severity),
                "message": {
                    "text": (f"{f.rule_name}: {redact(f.secret)} (confidence {f.confidence:.2f})"
                             + (". " + f.note if f.note else ""))
                },
                "locations": [
                    {
                        "physicalLocation": {
                            "artifactLocation": {"uri": f.path},
                            "region": {
                                "startLine": max(1, f.line),
                                "startColumn": max(1, f.column),
                            },
                        }
                    }
                ],
                "properties": {
                    "confidence": round(f.confidence, 3),
                    "entropy": round(f.entropy, 2),
                    "note": f.note or "",
                },
            }
        )
    payload = {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "keyhawk",
                        "informationUri": "https://github.com/Samrudh2006/keyhawk",
                        "version": _version(),
                        "rules": sarif_rules,
                    }
                },
                "results": results,
                **({"properties": {"coverage": coverage.to_dict() if hasattr(coverage, "to_dict")
                                   else dict(coverage)}} if coverage is not None else {}),
            }
        ],
    }
    return json.dumps(payload, indent=2)


def _coverage_line(coverage) -> str:
    """The same sentence the table prints, for the formats that carry text."""
    if hasattr(coverage, "line"):
        return coverage.line()
    return str(coverage)


def to_markdown(findings: List[Finding], title: str = "keyhawk report", coverage=None) -> str:
    lines = [f"# {title}", "", summary(findings), ""]
    if findings:
        lines.append("| Severity | Confidence | Rule | Location | Value | Note |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        for f in findings:
            where = f"{f.path}:{f.line}" if f.line else f.path
            note = (f.note or "").replace("|", "\\|")
            lines.append(
                f"| {f.severity} | {f.confidence:.2f} | `{f.rule_id}` | `{where}` | `{redact(f.secret)}` | {note} |"
            )
    if coverage is not None:
        lines += ["", _coverage_line(coverage)]
    return "\n".join(lines) + "\n"


def to_csv(findings: List[Finding], show_secrets: bool = False, coverage=None) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["severity", "confidence", "rule_id", "rule_name", "path", "line", "column",
                     "entropy", "secret", "note"])
    for f in findings:
        writer.writerow(
            [
                f.severity,
                f"{f.confidence:.2f}",
                f.rule_id,
                f.rule_name,
                f.path,
                f.line,
                f.column,
                f"{f.entropy:.2f}",
                f.secret if show_secrets else redact(f.secret),
                f.note or "",
            ]
        )
    if coverage is not None:
        # A trailing comment row: the counts travel with the file without breaking
        # the header, and a reader who does not want it can drop the last line.
        writer.writerow(["# coverage", "", "", "", "", "", "", "", _coverage_line(coverage)])
    return buf.getvalue()


def _by_severity(findings: List[Finding]) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for f in findings:
        out[f.severity] = out.get(f.severity, 0) + 1
    return out


def _sarif_level(severity: str) -> str:
    return {"critical": "error", "high": "error", "medium": "warning", "low": "note"}.get(severity, "warning")


def _version() -> str:
    from . import __version__

    return __version__
