---
status: accepted
date: 2026-10-19
decision-makers: Shrish
---

# Use UUIDv7 keys and text statuses with CHECK constraints

## Context and problem statement

Schema v1 needs a rule for primary keys and for status columns. Keys must not be guessable, because guessable keys help an attacker read other users' rows. Inserts must stay fast as tables grow.

## Considered options

1. `bigint` identity keys
2. Random UUIDv4 keys
3. UUIDv7 keys from Postgres 18 `uuidv7()`
4. For statuses: Postgres enums, or `text` with `CHECK` constraints

## Decision outcome

Chosen options: "UUIDv7 keys" and "`text` with `CHECK`", because UUIDv7 is time-ordered (index-friendly) and not guessable, and a `CHECK` constraint changes in a plain migration.

### Consequences

- Good: keys sort by creation time.
- Good: adding a status value is one migration line.
- Bad: keys are 16 bytes, not 8.
- All times are `timestamptz`.

## More information

- `docs/reference/schema-v1.md`
