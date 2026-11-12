# Decision records

Each file records one lasting technical choice: the problem, the options, the choice and its consequences. The format is MADR. Rules: `docs/reference/documentation-style.md`, section 6.

| # | Decision | Status |
|---|---|---|
| 0001 | [Record lasting decisions as MADR files](0001-record-decisions-as-madr.md) | Accepted |
| 0002 | [Use a modular monolith: Next.js, FastAPI, Postgres, Valkey](0002-modular-monolith-stack.md) | Accepted |
| 0003 | [Use Taskiq with a Redis stream broker on Valkey for jobs](0003-taskiq-stream-broker.md) | Accepted |
| 0004 | [Run chess engines in the browser](0004-engines-run-in-the-browser.md) | Accepted |
| 0005 | [Deny every API route by default](0005-deny-by-default-auth.md) | Accepted |
| 0006 | [Use UUIDv7 keys and text statuses with CHECK constraints](0006-schema-conventions.md) | Accepted |
| 0007 | [Generate the TypeScript API client and commit it](0007-generated-api-client.md) | Accepted |
| 0008 | [Run only Postgres and Valkey in Docker for daily work](0008-local-dev-native-apps.md) | Accepted |
| 0009 | [Run CI jobs by changed paths, with a project script](0009-ci-path-rules.md) | Accepted |
| 0010 | [Use Diátaxis, STE-lite and Vale for documentation](0010-documentation-system.md) | Accepted |
| 0011 | [Use the Stockfish lite single-threaded build with a 50,000 node limit](0011-stockfish-lite-single-engine.md) | Accepted |
| 0012 | [Analyze in two passes: 10,000 nodes, then 50,000 on flagged moves](0012-two-pass-engine-analysis.md) | Accepted |
| 0013 | [Keep ML work in an `ml/` uv workspace member, with data outside git](0013-ml-workspace-member.md) | Accepted |
| 0014 | [Run the ML models in the worker with ONNX Runtime, rules as the theme fallback](0014-ml-models-run-on-the-server.md) | Accepted |

To add a record, copy `0000-template.md` to the next number.
