"""Write GitHub Actions Job Summary."""

from __future__ import annotations

import argparse
import json
import os


def write_summary(result_path: str):
    data = json.load(open(result_path))
    findings = data.get("findings", [])
    score = data.get("score", 100)
    counts = data.get("counts", {})
    breaking = data.get("breaking_changes", [])
    test_suggestions = data.get("test_suggestions", [])
    files_reviewed = data.get("files_reviewed", 0)

    emoji = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🔵", "info": "⚪"}

    lines = []
    lines.append("## 🔍 PR Review AI\n")

    lines.append("| Metric | Value |")
    lines.append("|--------|-------|")
    lines.append(f"| Quality Score | **{score}**/100 |")
    lines.append(f"| Findings | {len(findings)} |")
    lines.append(f"| Breaking Changes | {len(breaking)} |")
    lines.append(f"| Test Suggestions | {len(test_suggestions)} |")
    lines.append(f"| Files Reviewed | {files_reviewed} |")
    lines.append("")

    if findings:
        lines.append("### Findings\n")
        lines.append("| Sev | File | Line | Category | Issue |")
        lines.append("|-----|------|------|----------|-------|")
        for f in findings[:30]:
            sev = f.get("severity", "info")
            e = emoji.get(sev, "⚪")
            lines.append(
                f"| {e} {sev} | `{f.get('file', '')}` | {f.get('line', '—')} "
                f"| {f.get('category', '')} | {f.get('title', '')} |"
            )
        lines.append("")

    if not findings:
        lines.append("### ✅ No issues found\n")

    lines.append("---")
    lines.append("*[PR Review AI](https://github.com/naveenkumarbaskaran/pr-review-ai)*")

    summary = "\n".join(lines)
    summary_file = os.environ.get("GITHUB_STEP_SUMMARY", "")
    if summary_file:
        with open(summary_file, "a") as f:
            f.write(summary)
    else:
        print(summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--result", required=True)
    args = parser.parse_args()
    write_summary(args.result)
