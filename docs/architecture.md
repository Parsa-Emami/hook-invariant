# Architecture

The CLI parses one local JSON document and delegates to a deterministic project-specific evaluator. Findings are serialized as structured JSON on stdout. Exit status allows local scripts and CI to distinguish pass, findings and invalid input.

The repository uses synthetic fixtures at two boundaries. Unit tests call the evaluator, while process tests run the checked-in CLI. No product server or cloud service is required for these paths.

[R07](../ROADMAP.md) adds an in-process sample receiver for one synthetic order. Each delivery takes a SQLite writer transaction with `BEGIN IMMEDIATE` before reading state. The most recent committed effect determines the order state. The `effects` table has separate `UNIQUE` constraints on `event_id` and `target`. This works for an order that can be paid once and shipped once. Rejected attempts do not reserve an event ID.

The receiver appends an attempt in the same transaction as its effect. If that insert fails the effect rolls back. Journal sequence numbers preserve transaction order even when the caller sees threads finish in a different order. The four identical retries use a barrier, separate connections and five-second barrier and database lock timeouts.

A real adapter would need explicit business keys, a retry policy and evidence for external side effects. The planned stack includes Java, Spring Boot, PostgreSQL, Testcontainers and optional Apache Kafka. [ADR 0001](adr/0001-local-evidence.md) records the offline boundary for the proof of concept.
