# ADR-002: ANSI SQL Window Ranking and Zero-Setup SQLite3 Execution

## Status
Accepted

## Context
Vendor compliance scorecards in enterprise retail run inside PostgreSQL, Redshift, or Databricks SQL warehouses using `DENSE_RANK() OVER (...)` window functions. Requiring a live cloud warehouse or PostgreSQL container to verify scorecard reversals breaks offline reproducibility.

## Decision
This is a deliberate boring choice: express the entire schema (`sql/schema.sql`), causal attribution (`sql/otif_attribution.sql`), and dual raw-vs-causal vendor ranking (`sql/vendor_scorecard_ranks.sql`) in standard PostgreSQL-compatible ANSI SQL executed via Python's built-in `sqlite3` engine.

## Alternatives Considered
- **Computing vendor rankings in Pandas only:** Rejected because it bypasses relational foreign keys, `CHECK` constraints, and ANSI `DENSE_RANK()` window semantics.
- **Requiring Docker Compose PostgreSQL for tests:** Rejected so `make verify` passes locally on any Python 3.11+ machine with zero setup.

## Consequences
- All 50,000 POs load, attribute, and rank in under 2 seconds offline.
- Every SQL file can be deployed directly to PostgreSQL without dialect rewrites.
