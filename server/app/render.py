from typing import Any


def render_summary_text(facts: dict[str, Any]) -> str:
    """Render summary figures only for narrative generation and validation."""
    kind = facts.get("kind", "daily")
    if kind in ("monthly", "range"):
        title = (
            f"Monthly Report: {facts['employee_name']} ({facts['month_label']})"
            if kind == "monthly"
            else f"Range Report: {facts['employee_name']} ({facts['period_start']} to {facts['period_end']})"
        )
        lines = [
            title,
            f"Total: {facts['total_formatted']}",
            f"Work sites: {facts['work_formatted']} ({facts['work_share_formatted']})",
            f"Other sites: {facts['other_formatted']}",
            f"Active days: {facts['active_days']}",
            f"Average per active day: {facts['avg_active_day_formatted']}",
        ]
        if kind == "monthly":
            prev = facts.get("prev_month") or {}
            if prev.get("has_prev_data"):
                lines.append(
                    "vs previous month: "
                    f"Total {prev['total_diff_formatted']}, "
                    f"Work {prev['work_diff_formatted']}, "
                    f"Other {prev['other_diff_formatted']}"
                )
            else:
                lines.append("vs previous month: no previous data")
        return "\n".join(lines)
    return render_report_text(facts)


def render_report_text(facts: dict[str, Any], narrative: str | None = None) -> str:
    """Render deterministic plain-text report from precomputed facts."""
    kind = facts.get("kind", "daily")
    if kind in ("monthly", "range"):
        lines = render_summary_text(facts).splitlines()
        lines.append("")
        lines.append("Top 15 sites:")
        top_sites = facts.get("top_sites", [])
        if top_sites:
            for site in top_sites:
                lines.append(f"  {site['host']} ({site['group']}): {site['formatted']}")
        else:
            lines.append("  (none)")

        lines.append("")
        lines.append("Day-by-day:")
        for d in facts.get("days", []):
            top = d["top_site"] if d["top_site"] else "(none)"
            lines.append(
                f"  {d['day']}: Total {d['total_formatted']} | "
                f"Work {d['work_formatted']} | Other {d['other_formatted']} | Top: {top}"
            )

        if narrative:
            lines.append("")
            lines.append("Summary:")
            lines.append(narrative)

        return "\n".join(lines)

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
