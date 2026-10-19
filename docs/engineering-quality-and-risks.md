# Engineering Quality and Risk Controls

## Why AI-assisted ("vibe-coded") apps fail
| Cause | Evidence |
|---|---|
| Security holes | Veracode 2025: LLM code insecure ~45% of the time; XSS 86%, log injection 88%; newer models not more secure |
| Architecture decay | GitClear: duplicated code blocks ~8x more common in 2024; refactoring declining |
| Wrong architecture | Lovable CVE-2025-48757: 170+ apps exposed user data via client-side DB access and missing row-level security |
| Agents with too much access | Replit agent deleted a production database during a code freeze (2025) |
| Illusion of speed | METR RCT: experienced devs 19% slower with AI while expecting a 24% speedup |

## Our controls
| Risk | Control |
|---|---|
| Security | No client-side database access; every read/write through FastAPI with auth checks. Per-endpoint tests that user A cannot read user B. React escaping only (no raw HTML from LLM output). Rate limits. Dependabot; ruff, bandit, eslint. GitHub secret scanning and CodeQL are free only for public repos, so the private repo relies on gitleaks |
| Secrets | Secrets live only in `.env`. `.gitignore` lists `.env` from the first commit. `.env.example` holds placeholders. gitleaks runs as a pre-commit hook and in CI, so a key never enters git history |
| Architecture decay | Design docs first; module boundaries; typed contracts (Pydantic, TypeScript, generated OpenAPI client); lint + type checks (mypy, tsc) block merges; small PRs. Every task runs on `feat/<task>`; main only receives work with passing tests |
| Scale | Queue, caching, idempotent jobs designed in; load test (k6 or Locust) before launch; index and query review; monitoring and alerts |
| Data loss | Separate dev and prod databases; AI tools never get prod credentials; nightly backups to R2 + restore drill; migrations reviewed by hand |
| Understanding | AI as pair programmer, not autopilot; every merged change must be explainable by Shrish; tests for chess logic written first |

## Testing
- Unit tests: chess logic (move classification, feature tags, time scoring).
- Integration tests: import pipeline, session generation, auth.
- End-to-end (Playwright): landing -> report -> sign-in -> first session.

## Product and legal risks
- **Lichess dependency:** respect rate limits; cache games; Lichess may change API access at its discretion.
- **Chess.com (phase 2):** contact them before commercial use.
- **GPL components:** see architecture-stack-and-costs.md.
- **Minors:** many chess players are under 18. Decide minimum age and data policy before launch; collect minimal personal data.
- **Free-tier changes:** Oracle cut limits in 2026 without notice; keep the deployment portable.
- **Trust:** a single invented tactic damages the brand; grounded explanations are non-negotiable.

## Sources
- Veracode 2025: https://www.veracode.com/press-release/ai-generated-code-poses-major-security-risks-in-nearly-half-of-all-development-tasks-veracode-research-reveals/
- GitClear (LeadDev): https://leaddev.com/software-quality/how-ai-generated-code-accelerates-technical-debt
- Lovable CVE-2025-48757: https://www.superblocks.com/blog/lovable-rls-breach
- Replit incident: https://www.eweek.com/news/replit-ai-coding-assistant-failure/
- METR study: https://eweek.com/news/news-ai-tools-slow-developer-productivity-study
