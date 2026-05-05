"""Post findings as a GitHub Pull Request Review with inline comments."""

from __future__ import annotations

import argparse
import json
import os
import subprocess


def post_review(result_path: str, repo: str, pr: str, commit: str):
    """Post a GitHub PR review with inline comments."""
    data = json.load(open(result_path))
    findings = data.get("findings", [])
    score = data.get("score", 100)
    counts = data.get("counts", {})
    approve = os.environ.get("APPROVE_ON_CLEAN", "false") == "true"

    # Build review comments (inline on diff)
    comments = []
    for f in findings:
        filepath = f.get("file", "")
        line = f.get("line")
        if not filepath or not line:
            continue

        severity_emoji = {
            "critical": "🔴", "high": "🟠", "medium": "🟡",
            "low": "🔵", "info": "⚪"
        }
        sev = f.get("severity", "info")
        emoji = severity_emoji.get(sev, "⚪")
        category = f.get("category", "")
        title = f.get("title", "")
        desc = f.get("description", "")
        suggestion = f.get("suggestion", "")
        cwe = f.get("cwe", "")

        body = f"{emoji} **{sev.upper()}** | {category}\n\n**{title}**\n\n{desc}"
        if suggestion:
            body += f"\n\n💡 **Suggestion:** {suggestion}"
        if cwe:
            body += f"\n\n🔒 {cwe}"

        comments.append({
            "path": filepath,
            "line": line,
            "body": body,
        })

    # Determine review event
    has_critical = counts.get("critical", 0) > 0
    has_high = counts.get("high", 0) > 0

    if has_critical or has_high:
        event = "REQUEST_CHANGES"
        review_body = f"## ⚠️ Changes Requested\n\n"
        review_body += f"Found **{counts.get('critical', 0)} critical** and **{counts.get('high', 0)} high** severity issues.\n"
        review_body += f"Quality Score: **{score}**/100\n\n"
        review_body += f"Please address the critical/high findings before merging."
    elif approve and not has_critical and not has_high:
        event = "APPROVE"
        if findings:
            review_body = f"## ✅ Approved with Notes\n\n"
            review_body += f"Quality Score: **{score}**/100\n"
            review_body += f"Found {len(findings)} minor finding(s) — nothing blocking.\n"
        else:
            review_body = f"## ✅ Approved\n\nLooks good! Quality Score: **{score}**/100"
    else:
        event = "COMMENT"
        review_body = f"## 📝 Review Complete\n\n"
        review_body += f"Quality Score: **{score}**/100 | "
        review_body += f"{len(findings)} finding(s)\n"

    # Post via GitHub API
    review_payload = {
        "commit_id": commit,
        "body": review_body,
        "event": event,
        "comments": comments[:50],  # GitHub limits to 50 inline comments
    }

    payload_file = "/tmp/review_payload.json"
    with open(payload_file, "w") as f:
        json.dump(review_payload, f)

    result = subprocess.run(
        ["gh", "api", f"repos/{repo}/pulls/{pr}/reviews",
         "--method", "POST", "--input", payload_file],
        capture_output=True, text=True
    )

    if result.returncode == 0:
        print(f"Posted PR review: {event} with {len(comments)} inline comments")
    else:
        print(f"Failed to post review: {result.stderr}")
        # Fallback: post as regular comment
        print("Falling back to regular comment...")
        fallback = review_body + "\n\n---\n"
        for c in comments[:20]:
            fallback += f"\n**{c['path']}:{c['line']}**\n{c['body']}\n"

        with open("/tmp/fallback_comment.md", "w") as f:
            f.write(fallback)

        subprocess.run(
            ["gh", "pr", "comment", pr, "--repo", repo,
             "--body-file", "/tmp/fallback_comment.md"],
            check=False
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--result", required=True)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--pr", required=True)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    post_review(args.result, args.repo, args.pr, args.commit)
