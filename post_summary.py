"""Post a rich summary comment on the PR."""

from __future__ import annotations

import argparse
import json
import subprocess


def post_summary(result_path: str, repo: str, pr: str):
    """Post a detailed summary comment on the PR."""
    data = json.load(open(result_path))
    findings = data.get("findings", [])
    score = data.get("score", 100)
    counts = data.get("counts", {})
    breaking = data.get("breaking_changes", [])
    arch_notes = data.get("architecture_notes", "")
    risk = data.get("risk_assessment", "")
    test_suggestions = data.get("test_suggestions", [])
    depth = data.get("review_depth", "standard")
    files_reviewed = data.get("files_reviewed", 0)
    additions = data.get("total_additions", 0)
    deletions = data.get("total_deletions", 0)

    emoji = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🔵", "info": "⚪"}

    lines = []
    lines.append("## 🔍 PR Review AI — Analysis Report\n")

    # Score badge
    if score >= 90:
        score_badge = f"🟢 **{score}**/100"
    elif score >= 70:
        score_badge = f"🟡 **{score}**/100"
    elif score >= 50:
        score_badge = f"🟠 **{score}**/100"
    else:
        score_badge = f"🔴 **{score}**/100"

    # Overview
    lines.append("| Metric | Value |")
    lines.append("|--------|-------|")
    lines.append(f"| Quality Score | {score_badge} |")
    lines.append(f"| Total Findings | **{len(findings)}** |")
    lines.append(f"| Breaking Changes | **{len(breaking)}** |")
    lines.append(f"| Files Reviewed | {files_reviewed} (+{additions}/-{deletions}) |")
    lines.append(f"| Review Depth | {depth} |")
    lines.append("")

    # Severity breakdown
    if findings:
        badges = " ".join(
            f"{emoji.get(k, '⚪')} {v} {k}" for k, v in
            sorted(counts.items(), key=lambda x: ["critical", "high", "medium", "low", "info"].index(x[0]))
            if v > 0
        )
        lines.append(f"**Severity:** {badges}\n")

    # Breaking changes (always visible if present)
    if breaking:
        lines.append("### ⚠️ Breaking Changes\n")
        for bc in breaking:
            title = bc.get("title", "")
            desc = bc.get("description", "")
            migration = bc.get("migration_path", "")
            lines.append(f"- **{title}**")
            lines.append(f"  {desc}")
            if migration:
                lines.append(f"  📋 Migration: {migration}")
            lines.append("")

    # Findings by category
    if findings:
        categories = {}
        for f in findings:
            cat = f.get("category", "other")
            if cat not in categories:
                categories[cat] = []
            categories[cat].append(f)

        lines.append("<details><summary>📋 Findings by Category</summary>\n")
        for cat, cat_findings in sorted(categories.items()):
            lines.append(f"#### {cat.replace('-', ' ').title()} ({len(cat_findings)})\n")
            for f in cat_findings[:10]:
                sev = f.get("severity", "info")
                e = emoji.get(sev, "⚪")
                path = f.get("file", "")
                line_num = f.get("line", "")
                title = f.get("title", "")
                loc = f"`{path}:{line_num}`" if line_num else f"`{path}`"
                lines.append(f"- {e} **{title}** — {loc}")
            lines.append("")
        lines.append("</details>\n")

    # Architecture notes
    if arch_notes:
        lines.append("<details><summary>🏗️ Architecture Notes</summary>\n")
        lines.append(arch_notes)
        lines.append("\n</details>\n")

    # Security assessment
    if risk:
        lines.append("<details><summary>🔒 Security Assessment</summary>\n")
        lines.append(risk)
        lines.append("\n</details>\n")

    # Test suggestions
    if test_suggestions:
        lines.append("<details><summary>🧪 Suggested Tests</summary>\n")
        for ts in test_suggestions[:8]:
            target = ts.get("target_file", "")
            name = ts.get("test_name", "")
            desc = ts.get("test_description", "")
            outline = ts.get("test_code_outline", "")
            lines.append(f"**{name}** — `{target}`")
            lines.append(f"{desc}")
            if outline:
                lines.append(f"```\n{outline}\n```")
            lines.append("")
        lines.append("</details>\n")

    # Clean PR
    if not findings and not breaking:
        lines.append("### ✅ Excellent! No issues found.\n")
        lines.append("This PR looks clean across all analysis dimensions.\n")

    lines.append("---")
    lines.append("<sub>🤖 <a href='https://github.com/naveenkumarbaskaran/pr-review-ai'>PR Review AI</a> — multi-pass LLM analysis</sub>")

    body = "\n".join(lines)

    with open("/tmp/pr_summary.md", "w") as f:
        f.write(body)

    result = subprocess.run(
        ["gh", "pr", "comment", pr, "--repo", repo, "--body-file", "/tmp/pr_summary.md"],
        capture_output=True, text=True
    )

    if result.returncode == 0:
        print("Posted summary comment")
    else:
        print(f"Failed to post summary: {result.stderr}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--result", required=True)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--pr", required=True)
    args = parser.parse_args()
    post_summary(args.result, args.repo, args.pr)
