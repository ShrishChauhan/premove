# API client

## What it is
A typed TypeScript client for the Premove API. The types come from the API's OpenAPI schema.

## Entry points
- `src/index.ts`: `createApiClient`.
- `openapi.json` and `src/schema.d.ts`: generated files. Do not edit them by hand.

## How to run it
Import it from the web app: `import { createApiClient } from "@premove/api-client"`.

After an API route or model changes, regenerate both files from the repo root:

```
uv run python -m premove.openapi_export packages/api-client/openapi.json
npm run generate -w @premove/api-client
```

## How to test it
The web tests cover it. CI fails when the generated files differ from the API.

Lint the TSDoc comments with `npm run lint -w @premove/api-client`. The rules are in `packages/eslint.config.mjs`.

## Where to read more
- `docs/how-to/regenerate-the-api-client.md`
