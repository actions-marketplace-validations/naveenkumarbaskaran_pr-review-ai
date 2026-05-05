"""PR Review AI — Deep LLM-powered pull request analysis.

Analyzes PR diff with full context: architecture impact, breaking changes,
security, test coverage gaps, and code quality. Uses multi-pass analysis
for thorough reviews.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import fnmatch
from pathlib import Path

# ── Configuration ────────────────────────────────────────────────

MODEL = os.environ.get("LLM_MODEL", "gpt-4o-mini")
API_KEY = os.environ.get("LLM_API_KEY", "")
DEPTH = os.environ.get("REVIEW_DEPTH", "standard")
EXTRA_CONTEXT = os.environ.get("EXTRA_CONTEXT", "")
EXCLUDE_PATTERNS = [p.strip() for p in os.environ.get("EXCLUDE_PATTERNS", "").split(",") if p.strip()]
MAX_FILES = int(os.environ.get("MAX_FILES", "30"))
LANGUAGE = os.environ.get("LANGUAGE", "en")

LANGUAGE_INSTRUCTION = "" if LANGUAGE == "en" else f"\nRespond in {LANGUAGE} language."

# ── Depth Presets ────────────────────────────────────────────────

DEPTH_CONFIG = {
    "quick": {
        "passes": ["code_quality"],
        "max_diff_chars": 30_000,
        "temperature": 0.1,
    },
    "standard": {
        "passes": ["code_quality", "architecture", "security"],
        "max_diff_chars": 60_000,
        "temperature": 0.1,
    },
    "deep": {
        "passes": ["code_quality", "architecture", "security", "testing", "breaking_changes"],
        "max_diff_chars": 100_000,
        "temperature": 0.2,
    },
}

# ── Prompts ──────────────────────────────────────────────────────

SYSTEM_PROMPTS = {
    "code_quality": """You are an expert code reviewer. Analyze the PR diff for:
1. **Bugs & Logic Errors** — off-by-one, null derefs, race conditions, incorrect control flow
2. **Performance** — N+1 queries, unnecessary allocations, missing caching opportunities
3. **Readability** — unclear naming, overly complex logic, missing comments on tricky code
4. **Best Practices** — language idioms, error handling, resource cleanup, API design
5. **Duplication** — copy-paste code that should be abstracted

For each finding, provide:
- file: the file path
- line: the line number in the NEW file (from the @@ hunk headers)
- severity: critical | high | medium | low | info
- category: bug | performance | readability | best-practice | duplication | error-handling
- title: short summary (max 80 chars)
- description: detailed explanation
- suggestion: specific code fix or improvement (if applicable)
- code_snippet: the problematic code (if short)

{extra_context}
{language_instruction}

Return JSON: {"findings": [...], "summary": "...", "score": 0-100}""",

    "architecture": """You are a senior software architect reviewing a PR. Analyze for:
1. **Design Patterns** — are patterns used correctly? Missing patterns that would help?
2. **Coupling** — does this PR increase coupling between modules?
3. **Separation of Concerns** — is business logic mixed with infrastructure?
4. **API Design** — are new APIs intuitive, consistent with existing patterns?
5. **Scalability** — will this code scale? Any bottlenecks introduced?
6. **Backwards Compatibility** — any breaking changes to public APIs?

Focus on STRUCTURAL issues, not line-level code style.

{extra_context}
{language_instruction}

Return JSON: {"findings": [...], "architecture_notes": "...", "breaking_changes": [...]}

Each finding: file, line, severity, category (architecture|coupling|api-design|scalability|breaking-change), title, description, suggestion""",

    "security": """You are a security engineer reviewing a PR. Check for:
1. **Injection** — SQL, command, LDAP, XPath injection
2. **Authentication/Authorization** — missing auth checks, privilege escalation
3. **Secrets** — hardcoded credentials, API keys, tokens
4. **Input Validation** — missing sanitization, type confusion
5. **Cryptography** — weak algorithms, improper key management
6. **Data Exposure** — logging sensitive data, overly broad error messages
7. **Dependencies** — known vulnerable patterns
8. **SSRF/CSRF** — server-side request forgery, cross-site request forgery

Rate each finding with CVSS-like severity.

{extra_context}
{language_instruction}

Return JSON: {"findings": [...], "risk_assessment": "..."}

Each finding: file, line, severity, category (injection|auth|secrets|input-validation|crypto|data-exposure|dependency|ssrf), title, description, cwe (e.g. CWE-89), recommendation""",

    "testing": """You are a QA engineer reviewing a PR. Analyze for:
1. **Missing Tests** — new code paths without test coverage
2. **Edge Cases** — boundary values, empty inputs, error paths not tested
3. **Test Quality** — assertions that are too weak, tests that can't fail
4. **Regression Risk** — changes to existing code that existing tests might not cover
5. **Test Suggestions** — specific test cases that should be added

{extra_context}
{language_instruction}

Return JSON: {"findings": [...], "test_suggestions": [...], "coverage_gaps": [...]}

Each finding: file, line, severity, category (missing-test|edge-case|test-quality|regression-risk), title, description, suggestion
Each test_suggestion: target_file, test_name, test_description, test_code_outline""",

    "breaking_changes": """You are an API compatibility expert. Analyze this PR for breaking changes:
1. **Removed/Renamed APIs** — functions, methods, endpoints, fields removed or renamed
2. **Signature Changes** — parameter type changes, removed parameters, changed return types
3. **Behavioral Changes** — same API but different behavior (silent breaking)
4. **Configuration Changes** — env vars, config keys renamed/removed
5. **Database Schema** — migrations that break existing data
6. **Protocol Changes** — request/response format changes

{extra_context}
{language_instruction}

Return JSON: {"breaking_changes": [...], "migration_notes": "..."}

Each breaking_change: file, line, severity, type (removed-api|signature-change|behavior-change|config-change|schema-change|protocol-change), title, description, migration_path""",
}

USER_PROMPT_TEMPLATE = """## Pull Request: {pr_title}

**Author:** {pr_author}
**Branch:** {head_branch} → {base_branch}
**Description:**
{pr_body}

**Commit Messages:**
{commit_messages}

---

## Changed Files ({file_count} files, +{additions}/-{deletions} lines)

{file_list}

---

## Diffs

{diffs}
"""

# ── LLM Call ─────────────────────────────────────────────────────

def llm_call(system: str, user: str, temperature: float = 0.1) -> dict:
    """Call LLM and parse JSON response."""
    import litellm
    litellm.drop_params = True

    response = litellm.completion(
        model=MODEL,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        api_key=API_KEY,
        temperature=temperature,
        response_format={"type": "json_object"},
        timeout=60,
    )

    text = response.choices[0].message.content or "{}"
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # Try to extract JSON from response
        start = text.find("{")
        end = text.rfind("}") + 1
        if start >= 0 and end > start:
            return json.loads(text[start:end])
        return {}


# ── File Filtering ───────────────────────────────────────────────

def should_exclude(filename: str) -> bool:
    """Check if file matches exclude patterns."""
    for pattern in EXCLUDE_PATTERNS:
        if fnmatch.fnmatch(filename, pattern):
            return True
    return False


def detect_language(filename: str) -> str:
    """Detect programming language from file extension."""
    ext_map = {
        ".py": "python", ".js": "javascript", ".ts": "typescript",
        ".jsx": "jsx", ".tsx": "tsx", ".java": "java", ".go": "go",
        ".rs": "rust", ".rb": "ruby", ".php": "php", ".cs": "csharp",
        ".cpp": "cpp", ".c": "c", ".swift": "swift", ".kt": "kotlin",
        ".scala": "scala", ".sh": "bash", ".yaml": "yaml", ".yml": "yaml",
        ".json": "json", ".sql": "sql", ".html": "html", ".css": "css",
        ".md": "markdown", ".tf": "terraform", ".dockerfile": "dockerfile",
    }
    ext = Path(filename).suffix.lower()
    if Path(filename).name.lower() == "dockerfile":
        return "dockerfile"
    return ext_map.get(ext, "text")


# ── Main Analysis ────────────────────────────────────────────────

def analyze_pr(pr_json: str, files_json: str, commits_json: str, output: str):
    """Run multi-pass PR analysis."""
    pr = json.load(open(pr_json))
    files = json.load(open(files_json))
    commits = json.load(open(commits_json))

    config = DEPTH_CONFIG.get(DEPTH, DEPTH_CONFIG["standard"])

    # Filter files
    filtered_files = []
    for f in files:
        name = f.get("filename", "")
        if should_exclude(name):
            continue
        if f.get("status") == "removed":
            continue  # Skip deleted files for review
        filtered_files.append(f)

    if MAX_FILES > 0:
        filtered_files = filtered_files[:MAX_FILES]

    # Build context
    commit_messages = "\n".join(
        f"- {c['commit']['message'].split(chr(10))[0]}" for c in commits
    )

    additions = sum(f.get("additions", 0) for f in filtered_files)
    deletions = sum(f.get("deletions", 0) for f in filtered_files)

    file_list = "\n".join(
        f"- `{f['filename']}` (+{f.get('additions', 0)}/-{f.get('deletions', 0)}) [{detect_language(f['filename'])}]"
        for f in filtered_files
    )

    # Build diffs (truncated per config)
    diffs = []
    total_chars = 0
    for f in filtered_files:
        patch = f.get("patch", "")
        if not patch:
            continue
        header = f"### {f['filename']} ({f.get('status', 'modified')})\n```diff\n{patch}\n```\n"
        if total_chars + len(header) > config["max_diff_chars"]:
            diffs.append(f"\n... ({len(filtered_files) - len(diffs)} more files truncated for token limits)")
            break
        diffs.append(header)
        total_chars += len(header)

    user_prompt = USER_PROMPT_TEMPLATE.format(
        pr_title=pr.get("title", ""),
        pr_author=pr.get("user", {}).get("login", ""),
        head_branch=pr.get("head", {}).get("ref", ""),
        base_branch=pr.get("base", {}).get("ref", ""),
        pr_body=(pr.get("body") or "(no description)")[:2000],
        commit_messages=commit_messages,
        file_count=len(filtered_files),
        additions=additions,
        deletions=deletions,
        file_list=file_list,
        diffs="\n".join(diffs),
    )

    # Run analysis passes
    all_findings = []
    architecture_notes = ""
    breaking_changes = []
    test_suggestions = []
    risk_assessment = ""
    score = 100

    for pass_name in config["passes"]:
        print(f"Running {pass_name} analysis...")
        system = SYSTEM_PROMPTS[pass_name].format(
            extra_context=f"Additional context: {EXTRA_CONTEXT}" if EXTRA_CONTEXT else "",
            language_instruction=LANGUAGE_INSTRUCTION,
        )

        try:
            result = llm_call(system, user_prompt, config["temperature"])
        except Exception as e:
            print(f"  Warning: {pass_name} pass failed: {e}")
            continue

        # Collect findings
        for f in result.get("findings", []):
            f["pass"] = pass_name
            all_findings.append(f)

        # Collect pass-specific data
        if pass_name == "code_quality":
            score = result.get("score", score)
        if pass_name == "architecture":
            architecture_notes = result.get("architecture_notes", "")
            breaking_changes.extend(result.get("breaking_changes", []))
        if pass_name == "security":
            risk_assessment = result.get("risk_assessment", "")
        if pass_name == "testing":
            test_suggestions = result.get("test_suggestions", [])
        if pass_name == "breaking_changes":
            for bc in result.get("breaking_changes", []):
                bc["severity"] = bc.get("severity", "high")
                bc["category"] = bc.get("type", "breaking-change")
                breaking_changes.append(bc)

    # Deduplicate findings (same file + line + similar title)
    seen = set()
    unique_findings = []
    for f in all_findings:
        key = (f.get("file", ""), f.get("line", 0), f.get("title", "")[:40])
        if key not in seen:
            seen.add(key)
            unique_findings.append(f)

    # Sort by severity
    severity_order = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
    unique_findings.sort(key=lambda f: severity_order.get(f.get("severity", "info"), 5))

    # Count severities
    counts = {"critical": 0, "high": 0, "medium": 0, "low": 0, "info": 0}
    for f in unique_findings:
        sev = f.get("severity", "info")
        counts[sev] = counts.get(sev, 0) + 1

    # Build result
    result = {
        "findings": unique_findings,
        "score": score,
        "counts": counts,
        "breaking_changes": breaking_changes,
        "architecture_notes": architecture_notes,
        "risk_assessment": risk_assessment,
        "test_suggestions": test_suggestions,
        "pr_title": pr.get("title", ""),
        "pr_author": pr.get("user", {}).get("login", ""),
        "files_reviewed": len(filtered_files),
        "total_additions": additions,
        "total_deletions": deletions,
        "review_depth": DEPTH,
        "model": MODEL,
    }

    with open(output, "w") as f:
        json.dump(result, f, indent=2)

    # Set outputs
    with open(os.environ.get("GITHUB_OUTPUT", "/dev/null"), "a") as out:
        out.write(f"findings_count={len(unique_findings)}\n")
        out.write(f"critical_count={counts['critical']}\n")
        out.write(f"high_count={counts['high']}\n")
        out.write(f"score={score}\n")
        out.write(f"breaking_changes={len(breaking_changes)}\n")
        out.write(f"review_json={json.dumps(result)}\n")

    print(f"Analysis complete: {len(unique_findings)} findings, score={score}, breaking={len(breaking_changes)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--pr-json", required=True)
    parser.add_argument("--files-json", required=True)
    parser.add_argument("--commits-json", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    analyze_pr(args.pr_json, args.files_json, args.commits_json, args.output)
