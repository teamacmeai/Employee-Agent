from typing import Any


def render_report_text(facts: dict[str, Any], narrative: str | None = None) -> str:
    """Render deterministic plain-text report from precomputed facts."""
    lines = [
        f"Daily Report: {facts['employee_name']} ({facts['day']})",
        f"Total: {facts['total_formatted']}",
        f"Work sites: {facts['work_formatted']} ({facts['work_share_formatted']})",
        f"Other sites: {facts['other_formatted']}",
        "",
        "Work sites:",
    ]
    work_sites = [s for s in facts["sites"] if s["group"] == "Work"]
    if work_sites:
        for site in work_sites:
            lines.append(f"  {site['host']}: {site['formatted']}")
    else:
        lines.append("  (none)")

    lines.append("")
    lines.append("Other sites:")
    other_sites = [s for s in facts["sites"] if s["group"] == "Other"]
    if other_sites:
        for site in other_sites:
            lines.append(f"  {site['host']}: {site['formatted']}")
    else:
        lines.append("  (none)")

    if narrative:
        lines.append("")
        lines.append("Summary:")
        lines.append(narrative)

    return "\n".join(lines)
