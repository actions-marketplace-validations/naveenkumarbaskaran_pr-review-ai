# PR Review AI

**Multi-pass LLM-powered pull request analysis** — goes beyond line-level linting to understand architecture, detect breaking changes, suggest tests, and find security issues.

## Why This Exists

Most code review tools scan diffs for style issues. **PR Review AI** does what a senior engineer does:
- Reads the PR description and commit messages for context
- Understands how files relate to each other
- Spots architectural problems, not just syntax
- Detects breaking changes that slip through tests
- Suggests specific tests for uncovered code paths

## Quick Start

```yaml
name: PR Review
on: [pull_request]

jobs:
  review:
    runs-on: ubuntu-latest
    permissions:
      pull-requests: write
      contents: read
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0

      - uses: naveenkumarbaskaran/pr-review-ai@v0.1.0
        with:
          api_key: ${{ secrets.OPENAI_API_KEY }}
```

That's it. The action will post a PR review with inline comments and a summary.

## Analysis Passes

| Pass | What It Catches | Depth |
|------|----------------|-------|
| **Code Quality** | Bugs, performance, readability, duplication, error handling | quick+ |
| **Architecture** | Coupling, design patterns, API design, scalability | standard+ |
| **Security** | Injection, auth flaws, secrets, SSRF, CWE classification | standard+ |
| **Testing** | Missing tests, edge cases, weak assertions, coverage gaps | deep |
| **Breaking Changes** | Removed APIs, signature changes, behavioral changes, schema changes | deep |

### Review Depth

| Depth | Passes | Speed | Use Case |
|-------|--------|-------|----------|
| `quick` | Code quality only | ~15s | Draft PRs, quick feedback |
| `standard` | Quality + Architecture + Security | ~30s | **Default** — good balance |
| `deep` | All 5 passes | ~60s | Release PRs, critical paths |

## Inputs

| Input | Default | Description |
|-------|---------|-------------|
| `api_key` | — | **Required** — LLM provider API key |
| `model` | `gpt-4o-mini` | Any litellm model |
| `review_depth` | `standard` | `quick`, `standard`, or `deep` |
| `post_review` | `true` | Post as GitHub PR Review (inline comments) |
| `post_summary` | `true` | Post summary comment |
| `approve_on_clean` | `false` | Auto-approve if no critical/high findings |
| `fail_on` | `none` | Fail check at severity threshold |
| `extra_context` | — | Project-specific rules/context |
| `exclude_patterns` | `*.lock,...` | Glob patterns to skip |
| `max_files` | `30` | Max files to review |
| `language` | `en` | Response language |

## Outputs

| Output | Description |
|--------|-------------|
| `findings_count` | Total findings |
| `critical_count` | Critical severity |
| `high_count` | High severity |
| `score` | Quality score (0-100) |
| `breaking_changes` | Breaking changes detected |
| `review_json` | Full JSON results |

## Examples

### Auto-approve clean PRs
```yaml
- uses: naveenkumarbaskaran/pr-review-ai@v0.1.0
  with:
    api_key: ${{ secrets.OPENAI_API_KEY }}
    approve_on_clean: true
    review_depth: deep
```

### Use Anthropic Claude
```yaml
- uses: naveenkumarbaskaran/pr-review-ai@v0.1.0
  with:
    api_key: ${{ secrets.ANTHROPIC_API_KEY }}
    model: claude-sonnet-4-20250514
```

### Block on critical findings
```yaml
- uses: naveenkumarbaskaran/pr-review-ai@v0.1.0
  with:
    api_key: ${{ secrets.OPENAI_API_KEY }}
    fail_on: critical
```

### Custom rules for your project
```yaml
- uses: naveenkumarbaskaran/pr-review-ai@v0.1.0
  with:
    api_key: ${{ secrets.OPENAI_API_KEY }}
    extra_context: |
      This is a Django REST API. Pay attention to:
      - N+1 queries in serializers
      - Missing permission classes on views
      - Unvalidated user input in filters
```

## How It Works

```
PR opened/updated
    │
    ▼
┌─────────────────────┐
│  Fetch PR context    │  ← title, body, commits, files, patches
└─────────┬───────────┘
          │
    ┌─────┴──────┐
    │ Multi-pass  │
    │  Analysis   │
    ├─────────────┤
    │ Code Quality│──→ bugs, perf, readability
    │ Architecture│──→ coupling, API design
    │ Security    │──→ OWASP, CWE, secrets
    │ Testing     │──→ coverage gaps, suggestions
    │ Breaking    │──→ API compat, migrations
    └─────┬───────┘
          │
    ┌─────┴──────┐
    │ Post Results│
    ├─────────────┤
    │ PR Review   │──→ inline comments on diff
    │ Summary     │──→ collapsible report
    │ Job Summary │──→ Actions tab overview
    └─────────────┘
```

## LLM Providers

Any provider supported by [litellm](https://docs.litellm.ai/docs/providers):

- **OpenAI** — `gpt-4o`, `gpt-4o-mini`, `o1-mini`
- **Anthropic** — `claude-sonnet-4-20250514`, `claude-3-haiku`
- **Google** — `gemini/gemini-2.0-flash`
- **Ollama** — `ollama/llama3` (self-hosted)
- **Azure** — `azure/gpt-4o`
- **AWS Bedrock** — `bedrock/anthropic.claude-3`

## License

MIT
