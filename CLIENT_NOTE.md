# Kelvin Home Appliances · First inbox pilot

**To:** Head of Customer Operations  
**Subject:** A safe first pass for the support inbox

I built a local, one-command pilot that reads the inbox and ticket export, redacts personal data at ingest, looks up ticket references, and writes a reviewable decision file and run report for every message. Routine status and visit answers come strictly from matching ticket rows and always quote the snapshot export time. Follow-ups on one ticket share one answer so the customer never receives conflicting replies. Messages needing human judgment are handed off with a specific reason; cancellation, ambiguous-ticket, and new-booking drafts wait for an agent before anything is sent.

I would change one part of the request before launch: “reply automatically to every email” is not a safe first release. Refunds depend on order and finance data that are missing from the ticket export, ticket references can be incomplete or absent, and safety, legal, personal-data, supplier, sales, and complaint emails require human handling. The honest first version auto-replies to 12 routine messages, drafts 3 for agent review, and hands 9 to a person.

Next, confirm the production ticket export fields and snapshot cadence, and have the three support agents review the dry-run outputs. Then connect the live mailbox in shadow mode (agents approve or edit every draft), measure edits, rejects, and repeat contacts, and enable auto-send only for routine status and visit-date replies with a single rollback switch. This pilot sends no email and modifies no tickets.

**Data note:** the client brief calls the inbox “last Thursday,” while every sample message is dated Friday, 11 December 2026. Please confirm the intended service date before relying on any visit schedule. Order records for refund inquiries (`KH-77821`, `KH-77960`) are also absent from the ticket export.

**Run result:** all 24 sample messages processed cleanly (12 routine reply rows with 3 duplicate follow-ups suppressed, 3 agent-review drafts, 9 hand-offs). All 19 automated unit and integration tests pass (plus CI checks on push), covering fail-loud parsing, IST timestamp normalization, empty `sender` schema, partial/missing tickets, PII redaction, draft validation, reply sign-offs, safety routing, Hinglish detection, and byte-identical output. Full per-message rubric scores are recorded in `EVALUATION.md`.
