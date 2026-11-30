# ADR-003: Measurement Boundaries and Missing EDI Timestamp Telemetry

## Status
Accepted

## Context
Causal attribution across three hops requires trustworthy timestamps at each handoff. In real logistics networks, EDI 214 carrier status scans and DC gate-in timestamps are frequently incomplete, delayed, or disputed.

## Decision
Explicitly document what this repository proves and where live telemetry boundaries begin:

### Claims that survive on live supply chain data
1. **Structural symmetry of dock OTIF:** A composite dock pass/fail flag cannot distinguish supplier dispatch lateness from carrier dwell or receiving backlog.
2. **Compound-blame ambiguity:** Even with perfect hop timestamps, multi-hop simultaneous breaches (`12.38%` here) require a negotiated commercial policy (`$663,865.58` disputed band).
3. **Masked supplier breaches:** Fast carriers hide real supplier dispatch failures (`1,811` POs here) under raw dock OTIF.

### Claims this repository deliberately cannot measure offline
1. **Missing or spoofed EDI 214 scans:** Real carriers sometimes batch-upload arrival scans hours late or omit trailer drop timestamps, turning observable single-hop breaches into unattributable gaps.
2. **Appointment scheduling conflicts:** A trailer arriving 15 minutes late to a DC may miss its dock slot and wait 24 hours for the next appointment; raw dock-wait hours exaggerate DC blame when the root trigger was a minor upstream slip.
3. **Force majeure weather exclusions:** Carrier contracts typically carve out named weather events, which require external NOAA/lane-closure feeds.

## Consequences
- All SLA grace windows and alert thresholds are externalized in `config/default_policy.yaml`.
- Reviewers can see immediately why EDI timestamp completeness must be audited before automating supplier chargebacks.
