# Session 6a: web skeleton

- Status: in progress
- Session: 6a (Phase B, row 6 split into 6a and 6b)
- Task: Next.js 16 app in `web/` with TS strict, Tailwind, shadcn, eslint, prettier, Vitest and a CI `web` job
- Branch: feat/web-skeleton
- Date: 2026-10-20

## Context
- PR #7 (schema 5c) is merged. `main` is clean at 6767a0e.
- Row 6 of docs/phase-b-decisions.md is too large for one session. Estimate: about 800 hand-written lines.
- CLAUDE.md says to split work over about 400 lines. Sessions 5a to 5c set the same pattern.
- 6a builds the app shell and its checks. 6b adds the API client, the `/healthz` page, Playwright, the drift check and the web container.
- `web/` holds only a stub `package.json`. `packages/api-client/` stays a stub until 6b.

## Goal
- `npm run build -w @premove/web` passes on a static home page.
- CI gains a `web` job: eslint, prettier check, `tsc`, Vitest, build. All five jobs are green.

## Steps (in order, with file paths)
1. Create `feat/web-skeleton` from `main`. The first commit holds Cowork's edit to docs/issues-log.md and this plan.
2. Delete the stub `web/package.json`. create-next-app refuses a folder that holds one.
3. Scaffold, with no install, no git, no agent files and no React Compiler:
   `npx create-next-app@16.4.2 web --ts --tailwind --eslint --app --no-src-dir --import-alias "@/*" --empty --no-react-compiler --no-agents-md --no-agent-feedback --use-npm --skip-install --disable-git --yes`
4. Trim the scaffold. Delete `web/README.md`, `web/.gitignore` (root `.gitignore` covers it) and any `public/` sample files.
   Add `next-env.d.ts` to the root `.gitignore`. `next typegen` writes it.
5. Edit `web/package.json`: name `@premove/web`. Keep the TypeScript major that create-next-app pins.
   Scripts: `dev` (`next dev -H 127.0.0.1`, localhost only), `build`, `start`, `lint` (`eslint .`), `typecheck` (`next typegen && tsc --noEmit`), `format`, `format:check`, `test` (`vitest run`).
6. Check `web/tsconfig.json` has `"strict": true`. Add `"noUncheckedIndexedAccess": true`.
7. shadcn init with defaults (Base UI, CSS variables), no components yet:
   `npx shadcn@4.22.1 init --defaults --cwd web --no-monorepo`
   This writes `web/components.json` and `web/lib/utils.ts`, and edits `web/app/globals.css`.
8. Prettier: add `web/.prettierrc.json` (defaults plus `printWidth: 100`) and `web/.prettierignore` (`.next`, `next-env.d.ts`).
   Add `eslint-config-prettier` as the last entry in `web/eslint.config.mjs`.
9. Home page `web/app/page.tsx`: a server component with one `<h1>` ("Premove") and one line of text. `web/app/layout.tsx` sets title and `lang="en"`.
10. Vitest: add `web/vitest.config.mts` (plugin-react, jsdom, `@` alias to `web/`).
    Write test `web/app/page.test.tsx` first. It renders `Page` and finds the "Premove" heading.
11. Install from the repo root: `npm install`. Only the root `package-lock.json` changes.
12. Run `npm run format -w @premove/web`, then every check in "Done means".
13. CI: add job `web` to `.github/workflows/ci.yml` on `ubuntu-24.04`.
    Steps: checkout, `actions/setup-node` with `node-version-file: .nvmrc` and npm cache, `npm ci`, lint, format:check, typecheck, test, build.
    Set `NEXT_TELEMETRY_DISABLED: 1` on the job.
14. Docs: split row 6 into 6a and 6b in docs/phase-b-decisions.md. Add a Session 6a line to docs/design-notes.md. Add issues to docs/issues-log.md if any.
15. Commit, push `feat/web-skeleton`, open the PR, confirm CI is green, run /handoff.

## Files to create or change
- Create: `web/app/page.tsx`, `web/app/layout.tsx`, `web/app/globals.css`, `web/app/page.test.tsx`
- Create: `web/next.config.ts`, `web/tsconfig.json`, `web/eslint.config.mjs`, `web/postcss.config.mjs`
- Create: `web/components.json`, `web/lib/utils.ts`, `web/vitest.config.mts`, `web/.prettierrc.json`, `web/.prettierignore`
- Change: `web/package.json`, `package-lock.json`, `.gitignore`, `.github/workflows/ci.yml`
- Change: docs/phase-b-decisions.md, docs/design-notes.md, docs/issues-log.md, docs/session-log.md, HANDOFF.md
- Hand-written lines, lockfile excluded: about 350. `globals.css` from shadcn is about 120 of them.

## Tests (written first for chess logic)
- No chess logic this session.
- `web/app/page.test.tsx`: the home page renders a heading named "Premove". It proves the Vitest, jsdom and alias setup works.

## Done means (each check has a command and its expected result)
- `npm ci` at the repo root: exit 0.
- `npm run lint -w @premove/web`: exit 0, no warnings.
- `npm run format:check -w @premove/web`: "All matched files use Prettier code style!"
- `npm run typecheck -w @premove/web`: exit 0.
- `npm test -w @premove/web`: 1 passed.
- `npm run build -w @premove/web`: "Compiled successfully", route `/` listed as static.
- `uvx pre-commit run --all-files`: all hooks pass (gitleaks included).
- `git diff --stat main -- . ":!package-lock.json"`: about 400 lines or fewer.
- CI on the PR: `secrets`, `lint`, `python`, `docker`, `web` all green.

## Decisions for Shrish (plain language: options, recommendation, why)
1. Split row 6 into 6a and 6b.
   Recommendation: yes. One session would be about 800 lines, twice the limit.
   6b (`feat/web-api-client`): OpenAPI export, `packages/api-client` (openapi-typescript + openapi-fetch), CI drift check, `/healthz` page, one Playwright test, web Dockerfile, `web` in the `full` profile.
2. shadcn component base: Base UI or Radix.
   Recommendation: Base UI, the shadcn 4 default (`--defaults`). It is MIT and actively developed. No component is added until a page needs one.
3. Where prettier and eslint run.
   Recommendation: npm scripts and the CI `web` job only, not pre-commit. A node hook in pre-commit would need Node in the `lint` job too.
4. TypeScript version.
   Recommendation: keep the major create-next-app pins (5.x). TypeScript 7.0 is out, but eslint tooling may lag. Revisit in Phase C.

## Risks and things out of scope
- Risk: `package-lock.json` may pass 500 KB. CI runs `check-added-large-files` with `--all-files`, so it would fail.
  Fix if it happens: exclude `^package-lock\.json$` from that hook, with a comment. Not before.
- Risk: create-next-app or shadcn flags may change files beyond the list. Review `git status` after steps 3 and 7. Delete extras.
- Risk: Vitest cannot render async server components. The 6a home page is sync. The `/healthz` page in 6b gets a Playwright test instead.
- Out of scope (6b): API client, `/healthz` page, Playwright, drift check, web Dockerfile, compose `web` service.
- Out of scope (Session 7): CI path filters, Dependabot, README run steps.
- Out of scope (later): OpenNext and Cloudflare deploy, Motion, ViewTransition, PWA manifest.

## New dependencies, services or top-level folders (each with reason, license, why existing tools are not enough)
All are already named in docs/architecture-stack-and-costs.md or docs/phase-b-decisions.md. No new service or top-level folder.
- `next` 16.4.2, `react`, `react-dom` 19 (MIT): the fixed web framework.
- `typescript`, `@types/react`, `@types/react-dom`, `@types/node` (Apache-2.0, MIT): TS strict.
- `tailwindcss` 4, `@tailwindcss/postcss` (MIT): styling, fixed in the stack.
- `eslint`, `eslint-config-next` (MIT): linting, fixed in the tooling table.
- `prettier`, `eslint-config-prettier` (MIT): formatting. The config turns off eslint rules that fight prettier.
- shadcn init adds `class-variance-authority` (Apache-2.0), `clsx`, `tailwind-merge`, `tw-animate-css` (MIT). They back `cn()` and the shadcn theme. `tw-animate-css` is the chosen UI motion layer.
- `vitest`, `@vitejs/plugin-react`, `jsdom`, `@testing-library/react`, `@testing-library/dom` (MIT): the chosen unit test stack. jsdom and Testing Library render components in Node.
- If shadcn init adds any other package (for example an icon library), the build step stops and asks first.

## Review (Cowork, 2026-10-20)
- Verdict: approve with changes
- Checklist: scope is a clean half of row 6, every package is already named in the stack docs, licenses MIT or Apache-2.0, a test comes first, about 350 hand-written lines. The 6a and 6b split is right.

Required changes:
1. Dev server on localhost only. `next dev` listens on every network interface by default, so anyone on the same Wi-Fi could open it. Make the `dev` script `next dev -H 127.0.0.1`, the same rule as the Postgres, Valkey and api ports.
2. Commit Cowork's uncommitted edit to docs/issues-log.md in the first commit on the branch.

Notes (no change needed):
- Accept all four Decisions as recommended.
- In `web/next.config.ts` set `poweredByHeader: false`. It hides the framework name from response headers. One line.
- If the scaffold adds a Google font through `next/font/google`, the build fetches it from the internet. That works in CI. Keep it unless it fails.
- If `create-next-app` rejects a flag such as `--no-agents-md`, drop that flag, then delete any extra files it creates. Log it in docs/issues-log.md.
- The Cloudflare 3 MiB Worker limit is not checked yet. It matters at deploy time. Keep pages lean until then.
