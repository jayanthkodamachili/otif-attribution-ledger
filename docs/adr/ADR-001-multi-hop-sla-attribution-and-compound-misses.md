# ADR-001: Multi-Hop SLA Attribution and Compound-Blame Allocation

## Status
Accepted

## Context
An On-Time In-Full (OTIF) pass/fail flag recorded at a distribution center receiving dock collapses three sequential operational hops (supplier dispatch, carrier transit, and DC receiving backlog) into one binary boolean. Billing suppliers for every dock OTIF miss penalizes reliable vendors routed onto congested carriers or backed-up hubs.

## Decision
Partition every dock OTIF miss in `sql/otif_attribution.sql` into four mutually exclusive categories using per-hop SLA grace windows from `config/default_policy.yaml`:
1. `supplier_only`: Only the supplier breached dispatch or short-ship SLA.
2. `carrier_only`: Supplier met SLA; carrier delayed transit or damaged freight.
3. `dock_backlog_only`: Supplier and carrier met SLA; DC receiving backlog caused the miss.
4. `compound_multi_cause`: Two or more hops breached SLA on the same PO.

Expose three contract-level allocation policies for `compound_multi_cause` misses (`exclude`, `proportional`, `strict_supplier`), because no SQL query can resolve shared blame without a declared commercial rule. For zero-delay In-Full compound misses (short-ship plus transit damage delivered on time), `proportional` splits responsibility 50/50 rather than dividing by zero delay hours.

## Alternatives Considered
- **Assigning all compound misses to the supplier (`strict_supplier`):** Evaluated in Experiment 3. Over-bills suppliers by `$663,865.58` relative to `exclude` across the 1,378 compound POs.
- **Dropping compound misses silently:** Rejected because hiding 12.38% of misses makes the scorecard look cleaner than reality.

## Consequences
- Wrongful supplier-only penalties (`$2,949,354.42` across 54.12% of misses) are cleanly separated from legitimate supplier failures.
- The `$663,865.58` disputed compound band is surfaced explicitly for procurement negotiation.
