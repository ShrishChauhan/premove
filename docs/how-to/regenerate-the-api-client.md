# Regenerate the API client

Do this after any change to an API route, request model or response model. CI fails until the generated files match the API. See decision record 0007.

## Steps

1. Export the API schema:

   ```
   uv run python -m premove.openapi_export packages/api-client/openapi.json
   ```

2. Generate the TypeScript types:

   ```
   npm run generate -w @premove/api-client
   ```

3. Run `npm run typecheck -w @premove/web`. Fix every call that the change broke.
4. Commit `packages/api-client/openapi.json` and `packages/api-client/src/schema.d.ts` with the API change.

## Check

`git diff --exit-code -- packages/api-client` exits 0 after step 2 when nothing else changed. CI runs the same check in the `web` job.
