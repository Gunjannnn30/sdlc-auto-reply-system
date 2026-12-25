# Kelvin Home Appliances · Inbox Reply Pilot

A small, deterministic Python tool that turns a support inbox JSON export and its ticket export into a reviewable decision file and a one-line-per-message run report. It uses only the Python standard library. No model, network call, mailbox connection, or credentials are required.

The repository also includes a static review workbench (`index.html`) that presents the sample decisions with search, route filters, record traceability, and copyable drafts. It is a review surface only; it never sends email.

## Run

Put the dashboard download at `data/client-inbox.json`, then run:

```powershell
python auto_reply.py
```

The command writes `output/decisions.json` and `output/run-report.txt`. To use another file or paths:

```powershell
python auto_reply.py --input path/to/client-inbox.json --output output/decisions.json --report output/run-report.txt
```

To view the workbench locally, start a static server from the project root:

```powershell
python -m http.server 8000
```

Then open `http://localhost:8000`. The dashboard loads the generated decision file from `output/decisions.json`.

Run the safety checks with:

```powershell
python -m unittest discover -s tests -v
```

## Input shape

The runner accepts a JSON object with message rows under `messages` (or `emails` / `inbox`) and ticket rows under `tickets` (or `service_tickets` / `ticket_export`). The export timestamp may be given as `ticket_export_time` or `export_time`. Each message can use `id`, `received`, `subject`, and `body`; each ticket can use `ticket`, `status`, `visit_date`, and `slot`. Common alternate field names are accepted in the loader. The actual dashboard export is the source of truth; the runner does not seed, infer, or manufacture ticket facts.

## Decisions and safety

- Exact ticket matches can support status and visit replies. Replies quote the export timestamp.
- Partial references remain ambiguous, and absent references remain missing. Neither is guessed.
- Safety, legal, refunds, personal data, supplier requests, sales pitches, and complaints go to a person.
- Cancellation and new booking requests are drafts for agent review.
- Follow-ups on the same ticket reuse one answer; later rows are marked `suppress_duplicate` so the sending layer can avoid sending it again.
- Phone numbers and Aadhaar-like identifiers are redacted before text is used for classification and never copied to the output.
- This pilot writes drafts and decisions only. It does not send email or mutate ticket records.

The rule-based approach is intentional: the data is small, replies must be traceable to a ticket row, and uncertainty should create work for a person rather than a confident guess. A model can be evaluated later for language quality, but it should not decide what is true.

## Volume and cost

The sample processes locally in well under a second. At 1,800 emails per week, model API usage remains zero because this pilot makes no model calls. That excludes ordinary hosting, mailbox integration, and the agents' review time; measure those during shadow mode before estimating a production budget.

## Rollout recommendation

Start with a dry run and agent review. Measure edits, rejects, repeat contacts, queue age, hand-off reasons, and guardrail trips. Move to shadow mode only after the data mapping is confirmed. Enable automatic sending only for status and visit-date replies after the team has validated the outputs and mailbox integration, with a single switch to disable sending.

## Known limits

The real mailbox export is not included in this repository. The sample file must be added locally from the hiring dashboard before the full 24-message run can be generated. The system is deliberately offline and has no live inbox integration. Classification is rule-based; messages outside the covered wording fail toward a human route or an administrative classification, and should be reviewed during the dry run.
