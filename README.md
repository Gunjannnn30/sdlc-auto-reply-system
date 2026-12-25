# Kelvin Home Appliances · Support Inbox Auto-Reply Pilot (`sdlc-auto-reply-system`)

A deterministic, fail-safe Python command-line triage and reply-drafting system — paired with a read-only static review workbench — built for the **ID8NXT Forward Deployed Engineer take-home brief** (*Kelvin Home Appliances*, invented sample data: 24 emails and 13 open service tickets).

- **Live Review Workbench:** [https://gunjannnn30.github.io/sdlc-auto-reply-system/](https://gunjannnn30.github.io/sdlc-auto-reply-system/)
- **Source Repository:** [https://github.com/Gunjannnn30/sdlc-auto-reply-system](https://github.com/Gunjannnn30/sdlc-auto-reply-system)
- **Primary Entrypoint:** `python auto_reply.py` (Python standard library only — zero external packages, zero API keys, zero network calls)
- **Primary Outputs:** `output/decisions.json` (structured audit record + `summary` metrics) and `output/run-report.txt` (human-readable one-line-per-message report)
- **Scored Evaluation Sheet:** [EVALUATION.md](EVALUATION.md) (`24 / 24 PASS` against the 6-criteria PDF rubric)
- **CI Status:** Automated GitHub Actions tests on every push & PR ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) and test-gated GitHub Pages deploys ([`.github/workflows/pages.yml`](.github/workflows/pages.yml))

> **Privacy & Scope Note:** All customer names, ticket numbers, order numbers, phone numbers, and Aadhaar-like numbers in the take-home dataset are **100% invented**. The raw sample file (`data/client-inbox.json`) is intentionally excluded from Git via `.gitignore` so personal-data-shaped test strings never enter the public repository. Neither the CLI nor the web workbench sends any email or modifies any ticketing system.

---

## Table of Contents

1. [Why I Made This Project](#why-i-made-this-project)
2. [What This System Does (At a Glance)](#what-this-system-does-at-a-glance)
3. [Quick Start (Run, Test, View)](#quick-start-run-test-view)
4. [System Architecture & 10-Stage Pipeline](#system-architecture--10-stage-pipeline)
5. [Detailed Tech Stack (Every Layer Explained)](#detailed-tech-stack-every-layer-explained)
6. [Data Model & Field-by-Field Schema](#data-model--field-by-field-schema)
7. [Complete 24-Message Decision Breakdown](#complete-24-message-decision-breakdown)
8. [Safety Guardrails, Refusal Policy & Draft Validator](#safety-guardrails-refusal-policy--draft-validator)
9. [Testing Strategy & Quality Evaluation Rubric](#testing-strategy--quality-evaluation-rubric)
10. [Volume, Performance & Production Cost Analysis](#volume-performance--production-cost-analysis)
11. [4-Week Production Rollout, Monitoring & Maintenance](#4-week-production-rollout-monitoring--maintenance)
12. [Technical Terms & Glossary (Definitions)](#technical-terms--glossary-definitions)
13. [Data Observations & Known Limitations](#data-observations--known-limitations)
14. [Project Structure](#project-structure)
15. [Frequently Asked Questions (FAQ)](#frequently-asked-questions-faq)

---

## Why I Made This Project

Kelvin Home Appliances' Head of Customer Operations sent a realistic, messy brief:

> *"Our support inbox is drowning. About 1,800 emails a week, and three people reply to them. We'd like AI to read every incoming email and reply to the customer automatically, so the team can focus on other work. Can you have something live by Monday? I've attached last Thursday's inbox and an export of open service tickets. Everything is in there, so just send it all to the model."*

I built this project to demonstrate how a **responsible, SDLC-grounded engineering solution** answers that request — **not** by blindly forwarding every raw email to a Large Language Model (LLM), because sending the sample inbox straight to an LLM would immediately fail in dangerous ways:

1. **Half the inbox cannot be answered by a ticket status lookup.** Out of 24 sample emails, 9 should **never** receive an automatic reply: a burning-plastic microwave hazard (`m11`), a consumer forum legal threat (`m03`), an Aadhaar number sent over email (`m08`), two refund requests referencing order IDs with no orders table (`m02`, `m18`), a supplier overdue invoice (`m06`), a B2B sales pitch (`m16`), a complaint about a rude technician asking for cash (`m20`), and a ticket missing from the export (`m21`).
2. **Sending raw emails to an external model leaks personal data.** `m08` contains a 12-digit Aadhaar-like identifier and `m03` contains a phone number. Personally Identifiable Information (PII) must be stripped *at ingest* before logging, routing, or sending anything to any third-party API.
3. **A template never hallucinates a date.** Twelve routine status and visit-date questions can be answered directly from the ticket export with exact facts and the snapshot timestamp. A slightly stiff but accurate status reply costs almost nothing; an eloquent reply with a hallucinated technician slot costs a customer.
4. **Follow-ups must not trigger conflicting answers.** Three emails (`m01`, `m07`, `m15`) are all about `SR-40112`, and two (`m12`, `m22`) are about `SR-40099`. Grouping by ticket thread guarantees one consistent response and suppresses duplicate sends.
5. **SDLC discipline beats hype.** Following a full Software Development Life Cycle — requirements, stakeholder mapping, risk analysis, architecture, deterministic implementation, automated testing, deployment, monitoring, and a candid client note ([CLIENT_NOTE.md](CLIENT_NOTE.md)) — turns a 60-minute take-home into a pilot an operations team could actually trust.

---

## What This System Does (At a Glance)

One command (`python auto_reply.py`) reads the support inbox JSON and field-service ticket export and deterministically classifies every message into **exactly one** of three routes:

| Route | Count (Sample) | Meaning | Examples |
| :--- | :---: | :--- | :--- |
| **`auto_reply`** | **12 of 24** | Low-risk routine status or visit-date query matched to **one exact ticket row**. Composed from a verified English or Hinglish template quoting the export timestamp. Duplicate follow-ups on the same ticket are marked `suppress_duplicate`. | `m01`, `m04`, `m05`, `m07`, `m09`, `m10`, `m12`, `m15`, `m17`, `m19`, `m22`, `m24` |
| **`review`** | **3 of 24** | A draft is prepared, but a **human agent must approve or edit it** before sending because the request changes/creates a service action or the ticket reference is ambiguous. | `m13` (cancellation), `m14` (ambiguous `SR-4011`), `m23` (new geyser installation) |
| **`hand_off`** | **9 of 24** | **Zero automatic reply.** Routed immediately to the right human team (safety, legal, finance, privacy, accounts payable, sales, field ops) with a clear, actionable reason. | `m02`, `m03`, `m06`, `m08`, `m11`, `m16`, `m18`, `m20`, `m21` |

> **Note on the Web Workbench:** The take-home brief explicitly states that a user interface is *out of scope* and flat files are the required output. The CLI (`auto_reply.py`) + `output/decisions.json` + `output/run-report.txt` fulfill the brief completely. The static HTML/CSS/JS workbench (`index.html`, `styles.css`, `app.js`) is deployed on GitHub Pages as a **production-grade, read-only operations workbench** featuring multi-view navigation (`Inbox Queue`, `Threads`, `Analytics & Policy`, `Report & Exports`), multi-facet filtering (route, intent, risk, language, lookup, sort, search), thread sibling navigation, snapshot-age delta, 6-point safety checklist, keyboard shortcuts (`j`/`k`, `/`, `c`, `?`), and one-click CSV/JSON/TXT exports.

---

## Quick Start (Run, Test, View)

### Prerequisites
- **Python 3.9+** (tested on **Python 3.11.9**). No `pip install`, virtual environment, Docker, or Node.js is required.

### 1. Generate Decisions and the Run Report
Place the inbox JSON export at `data/client-inbox.json`, then run:

```powershell
python auto_reply.py
```

Expected stdout:
```text
Processed 24 messages. auto_reply=12, hand_off=9, review=3
Wrote output/decisions.json and output/run-report.txt
```

You can also pass custom file paths via CLI flags:

```powershell
python auto_reply.py --input path/to/inbox.json --output output/decisions.json --report output/run-report.txt
```

| Flag | Default | Purpose |
| :--- | :--- | :--- |
| `--input` | `data/client-inbox.json` | Path to the combined inbox + ticket export JSON file. |
| `--output` | `output/decisions.json` | Destination path for structured JSON decisions. |
| `--report` | `output/run-report.txt` | Destination path for the one-line-per-message plain-text run report. |

Exit codes:
- `0` — Success; both output files written atomically to disk.
- `2` — Input validation error (missing file, invalid JSON, malformed record, or empty inbox), printed clearly to `stderr`.

### 2. Run the Automated Test Suite

```powershell
python -m unittest discover -s tests -v
```

- On a machine **with** `data/client-inbox.json`, all **19 tests** run (15 unit tests + 4 end-to-end sample inbox integration tests).
- On a **clean Git checkout** (where `data/client-inbox.json` is excluded by `.gitignore`), the 15 unit tests run and pass, while the 4 file-dependent integration tests cleanly skip with an explanatory message instead of failing.

### 3. View the Static Review Workbench Locally

```powershell
python -m http.server 8000
```

Then open `http://localhost:8000` in your browser. (`fetch()` requires serving over `http://` rather than opening `index.html` via `file://` due to browser CORS restrictions.)

Or visit the live hosted version: **[https://gunjannnn30.github.io/sdlc-auto-reply-system/](https://gunjannnn30.github.io/sdlc-auto-reply-system/)**.

### 4. Inspect the Environment Template
See [.env.example](.env.example). No API keys or secrets are used by this offline pilot. If a future phase adds an optional LLM fallback for tone/wording, credentials would live exclusively in an untracked local `.env` or secret manager — never committed to Git.

---

## System Architecture & 10-Stage Pipeline

The core design principle is **deterministic truth, optional phrasing**. Rules and the ticket export decide *what is true* and *whether it is safe to reply*. No randomness, no hidden global state, and no external API dependency exist anywhere in the routing path.

```mermaid
flowchart TD
    A["1. Loader (load_input)"] --> B["2. PII Redactor (redact + flags)"]
    B --> C["3. Entity Extractor (SR, KH, models, products)"]
    C --> D["4. Language Detector (English / Hinglish)"]
    D --> E["5. Intent Classifier (priority-ordered rules)"]
    E --> F["6. Ticket Lookup (found / ambiguous / missing)"]
    F --> G["7. Guardrails & Policy Router"]
    G --> H["8. Template Composer (EN / Hinglish)"]
    H --> I["9. Draft Safety Validator (validate_draft)"]
    I -->|Passed| J["10. Thread Dedup + Output Writer"]
    I -->|Failed - Fail Safe| K["Force high-risk hand_off"]
    K --> J
    J --> L["output/decisions.json"]
    J --> M["output/run-report.txt"]
    L --> N["Static Review Workbench (GitHub Pages)"]
```

### Stage-by-Stage Breakdown (Including Minor Implementation Details)

1. **Loader (`load_input`, `_records`, `_first`)**
   - Reads UTF-8 JSON using `pathlib.Path.read_text(encoding="utf-8")` and `json.loads()`.
   - Accepts common field-name aliases (e.g., `messages`/`emails`/`inbox`, `tickets`/`service_tickets`/`ticket_export`, `open_tickets_export.exported_at`) so minor upstream export renames do not break ingestion.
   - **Fails loudly** (`ValueError`, exit code `2`) if the file is unreadable, invalid JSON, not a JSON object, contains zero messages, or contains *any* malformed non-object record inside a list or mapping. A silent skip would cause a customer email to vanish with no reply.

2. **PII Detection & Redaction (`find_personal_data_flags`, `redact`)**
   - Runs **before** classification, entity extraction, logging, or decision writing.
   - Detects and replaces:
     - **Aadhaar-like 12-digit numbers** (`AADHAAR_RE`), allowing optional spaces or hyphens (e.g., `XXXX XXXX XXXX` → `[REDACTED PERSONAL ID]`).
     - **Phone numbers** (`PHONE_RE`), requiring 10–15 digits with optional `+`, spaces, parentheses, or hyphens (e.g., `+91 XXXXX XXXXX` → `[REDACTED PHONE]`). Requiring at least 10 digits ensures ISO calendar dates like `2026-12-11` (8 digits) and time windows like `10:00-13:00` are **never** misclassified as phone numbers.
   - Records only **category labels** (e.g., `["aadhaar"]`, `["phone"]`) in `personal_data_flags`. Aadhaar matches are stripped from the string before checking `PHONE_RE` so a 12-digit Aadhaar number does not falsely also trigger the `phone` flag.

3. **Entity Extraction (`extract_ticket_refs`, `extract_order_refs`, `extract_products`)**
   - Uses `dict.fromkeys(...)` to deduplicate extracted values while **preserving first-appearance order** (deterministic ordering).
   - `TICKET_RE` matches case-insensitive forms like `SR-40112`, `sr 40133`, `SR:40112`, `ticket #40112`, and partial 4-digit forms like `SR-4011`, normalizing them all to `SR-<digits>`.
   - `ORDER_RE` matches only `KH-` prefixed 5-digit order IDs (`KH-77821`, `KH-77960`), so it never confuses a 5-digit ticket number with an order number.
   - `MODEL_RE` captures model codes like `KMW-25`, and `PRODUCT_RE` captures common appliance names (`AC`, `mixer grinder`, `washing machine`, `fridge`, `microwave`, `geyser`, `air fryer`, etc.).

4. **Language Detection & Thread Grouping (`detect_language`, `thread`)**
   - Counts Roman-script Hindi/Hinglish marker words (`ka`, `ki`, `ke`, `hai`, `kab`, `aayega`, `hoga`, `mera`, `batao`, `kar`, `rahe`, `bhaiya`, etc.).
   - Requires **at least 2 marker matches** to classify as `"hinglish"`; otherwise defaults to `"english"`. This avoids false positives on a single borrowed word while reliably catching `m04` and `m24`.
   - Assigns `thread` to an explicit `thread`/`thread_id` if present, otherwise the first normalized ticket reference (`ticket_refs[0]`), or the message's own ID if no ticket was referenced.

5. **Priority-Ordered Intent Classification (`classify`)**
   - Zero hardcoded message IDs and no sample lookup table — pure rule evaluation ordered from **highest risk to lowest risk** so dangerous signals can never be masked by benign keywords (e.g., an email containing both *"burning smell"* and *"ticket SR-40112"* is classified as `safety`, never `status`):
     1. `safety` (`burning`, `smoke`, `sparks`, `fire`, `shock`, `gas leak`, `burnt smell`)
     2. `legal` (`consumer forum`, `consumer court`, `legal`, `lawyer`, `legal notice`)
     3. `refund` (`refund`, `money back`, `return my payment`)
     4. `cancellation` (`cancel`, `cancellation`)
     5. `admin` (`aadhaar`, `aadhar`, `pan card`, `kyc`, `passport`, `warranty claim documents` — checked **before** `supplier` so a customer warranty email mentioning *"Invoice also attached"* isn't misrouted as a vendor bill)
     6. `supplier` (`invoice`, `supplier`, `vendor payment`, `overdue by N days`)
     7. `sales` (`partnership`, `collaborat`, `business proposal`, `sales pitch`, `cut your ticket volume`)
     8. `complaint` (`technician`/`engineer` + `complaint`/`rude`/`behav*`/`extra in cash`, or `wrong technician`/`unprofessional`)
     9. `new_booking` (`new booking`, `book installation`, `want to book`, `install`/`installation`, or `book`/`booking` when no existing ticket reference is present)
     10. `visit_date` (`visit`, `appointment`, `slot`, `schedule`/`scheduled`, `service date`, `where is my technician`, `kab aayega`, `kab hoga`, `tomorrow`, `day off`, `nobody`)
     11. `status` (`status`, `update`, `progress`, `ticket`, `service request`)
     12. `admin` (safe default fallback)

6. **Exact Ticket Lookup (`lookup`, `_normal_id`, `_ticket_id`)**
   - Indexes tickets in a `defaultdict(list)` keyed by normalized `SR-<digits>`.
   - Returns a 3-tuple: `(match_state, ticket_dict_or_None, candidates_list)`:
     - **`found`**: Exactly 1 row matches the normalized ID.
     - **`ambiguous`**: Either duplicate rows share the same ID in the export, OR the customer gave a partial/extra-digit ID that is a prefix/superstring of one or more exported IDs (e.g., `SR-4011` → candidates `["SR-40112", "SR-40118"]`). **A partial ID is never promoted to a match, even if only one candidate exists.**
     - **`missing`**: No exact or prefix match exists (e.g., `SR-40160`). Treated as normal domain state, **not** a crash.

7. **Guardrails & Policy Routing**
   - Hard overrides enforce:
     - `legal` → `hand_off` (`high`)
     - Any `personal_data_flags` (e.g. `aadhaar` in `m08`) → `hand_off` (`high`)
     - `safety`, `refund`, `supplier`, `sales`, `complaint` → `hand_off` (`high`)
     - `match_state == "ambiguous"` → `review` (`medium`) with a clarification draft that **never guesses** a candidate ID
     - `new_booking` without ticket reference → `review` (`medium`) with a booking intake draft
     - Missing ticket reference or `match_state == "missing"` → `hand_off` (`medium`)
     - `cancellation` or `new_booking` with a matched ticket → `review` (`medium`) — states the current snapshot without confirming an unactioned change
     - Matched ticket with empty `status`, `visit_date`, and `slot` → `hand_off` (`medium`)
     - Everything else → `auto_reply` (`low`)

8. **Template Composition (`_compose_*`, `format_slot`)**
   - Separate, concise, calm, blame-free templates for **English** and **Hinglish**.
   - `format_slot()` normalizes time-window strings (`10:00 to 13:00`, `10:00 - 13:00`, `10:00–13:00`) into a single canonical form (`10:00-13:00`).
   - Copies ticket `status` values **verbatim** (e.g., `awaiting_part`, `unassigned`) — never invents friendlier synonyms that could contradict the field-service system.
   - Quotes the exact `ticket_export_time` on every record-backed reply.
   - On `SR-40112` (where the customer insists nobody called), the template neither apologizes for a missed visit nor argues with the customer — it states the scheduled slot (`2026-12-11, 10:00-13:00`) and export time (`2026-12-11T07:00:00+05:30`) neutrally and says the field service team can confirm the latest update.

9. **Post-Composition Safety Validator (`validate_draft`)**
   - Checks every non-empty draft before it leaves the function:
     - Length ≤ `500` characters (`MAX_REPLY_LENGTH`).
     - Contains **no** Aadhaar-like or phone-like patterns.
     - Contains **no** disallowed phrases (`FORBIDDEN_DRAFT_PATTERNS`: `safe to use`, `we promise`, `guaranteed`, `refund approved`, `compensation`, `discount`, `our fault`, `cancelled successfully`, `estimated refund`, etc.).
     - Contains **no** ungrounded `SR-` or `KH-` references outside the matched `allowed_refs`.
     - Includes `export_time` whenever `requires_export_time=True`.
     - Matches `expected_language` when the customer wrote in Hinglish.
   - **Fail-safe behavior:** If validation ever fails, the message is automatically downgraded to `route="hand_off"`, `risk="high"`, `validation="failed"`, `reply_text=""`, and the exact validation issues are written into `reason`.

10. **Thread Deduplication & Output Serialization (`send_action`, `run`)**
    - Preserves **one output record per input email** (24 in → 24 out, no silent drops, no merged rows).
    - Reuses the exact composed reply text across follow-ups on the same ticket (`thread_replies[ref]`), setting `send_action="send_once"` on the first queued `auto_reply` for that ticket and `send_action="suppress_duplicate"` on every subsequent follow-up. All non-auto-reply rows use `send_action="none"`.
    - Writes UTF-8 (`ensure_ascii=False`, `indent=2`, trailing newline) to `output/decisions.json` and a formatted summary table to `output/run-report.txt`.

---

## Detailed Tech Stack (Every Layer Explained)

This project was intentionally built with the **smallest, safest, most inspectable stack possible**. Every technology below is chosen for a specific operational reason.

### 1. Core Processing Engine (Backend / CLI)

| Technology / Module | Exact Usage in This Repo | Why It Was Chosen |
| :--- | :--- | :--- |
| **Python 3.11+ (3.9+ compatible)** | Runs `auto_reply.py` and `tests/test_auto_reply.py`. | Ubiquitous, readable, fast for text processing (~134 ms for 24 messages + 16 tests), and explicitly satisfies NF-1 (*"runs from a clean checkout on a machine that has only Python and the standard library"*). |
| **`from __future__ import annotations`** | Enables modern postponed type-hint syntax (`list[dict[str, Any]]`, `str \| None`) cleanly across Python 3.9–3.13. | Self-documenting function signatures without runtime overhead or version incompatibilities. |
| **`argparse`** | Parses `--input`, `--output`, and `--report` CLI flags with automatic `--help` documentation. | Zero-dependency, battle-tested CLI interface for one-command execution. |
| **`datetime` (`timezone`, `timedelta`)** | Normalizes ISO-8601 timestamps (`Z`, UTC, naive, or offset) deterministically to IST (`+05:30`) via `normalize_timestamp()`. | Ensures every `received` and `ticket_export_time` field uses one canonical timezone format across environments. |
| **`json`** | Parses input exports (`json.loads`) and serializes deterministic output (`json.dumps(..., ensure_ascii=False, indent=2)`). | Preserves exact Unicode characters (like curly quotes `‘unassigned’`) and produces clean, diff-friendly, human-readable JSON with both `summary` and `messages`. |
| **`re` (Regular Expressions)** | Compiled patterns for PII redaction (`AADHAAR_RE`, `PHONE_RE`), entity extraction (`TICKET_RE`, `ORDER_RE`, `MODEL_RE`, `PRODUCT_RE`), Hinglish markers, slot normalization, and forbidden draft phrases. | Sub-millisecond, 100% deterministic, zero-cost pattern matching where every rule can be read, reviewed, and unit-tested line by line. |
| **`pathlib.Path`** | Cross-platform file reading, writing, and parent directory creation (`mkdir(parents=True, exist_ok=True)`). | Works identically on Windows (PowerShell), macOS, and Linux without fragile string concatenation for slashes. |
| **`collections.Counter` & `defaultdict`** | `Counter` tallies route totals (`auto_reply`, `review`, `hand_off`) for CLI output and run reports; `defaultdict(list)` builds the ticket index while preserving duplicate IDs so ambiguity is never silently overwritten. | Idiomatic, O(n) aggregation with cleaner semantics than manual dictionary initialization. |
| **`typing.Any`** | Static type annotations on flexible JSON record dictionaries. | Helps editors and reviewers trace input/output contracts. |
| **`sys`** | Writes structured errors to `sys.stderr` and returns explicit exit codes (`0` vs `2`). | Proper Unix/Windows CLI convention so schedulers, CI jobs, or monitoring alerts can detect failed runs immediately. |

### 2. Automated Testing Stack

| Technology / Module | Exact Usage in This Repo | Why It Was Chosen |
| :--- | :--- | :--- |
| **`unittest`** | Built-in test runner (`python -m unittest discover -s tests -v`) containing `SafetyAndLookupTests` and `SampleInboxIntegrationTests`. | Zero extra install required (no `pytest` dependency needed on a clean machine). |
| **`tempfile.TemporaryDirectory`** | Creates isolated temporary folders for fail-loud loader tests and byte-determinism tests. | Prevents tests from polluting the repository or depending on previous test state; automatically cleans up after each test. |
| **`@unittest.skipUnless`** | Skips only the 4 real-file integration tests when gitignored `data/client-inbox.json` is absent. | Ensures CI and clean Git checkouts stay green while still exercising full 24-message end-to-end validation locally. |

### 3. Static Review Workbench (Frontend)

| Technology / Feature | Exact Usage in This Repo | Why It Was Chosen |
| :--- | :--- | :--- |
| **HTML5 (`index.html`)** | Semantic layout (`<aside>`, `<main>`, `<header>`, `<section>`, `<article>`, `<footer>`), accessibility attributes (`aria-label`, `aria-live="polite"`, `aria-pressed`), and `defer` script loading. | Fast initial render, clean accessibility for keyboard/screen-reader users, and zero build step (no bundler, Webpack, or Vite). |
| **CSS3 (`styles.css`)** | CSS custom properties (`--ink`, `--teal`, `--amber`, `--red`, `--navy`), CSS Grid & Flexbox layouts, responsive `@media` breakpoints (`1080px`, `820px`, `480px`), `color-scheme: light`, subtle pill badges, and sticky scrollable message list. | Crisp operations-dashboard aesthetic in ~9.7 KB with zero CSS frameworks (no Tailwind/Bootstrap build pipeline). |
| **Vanilla JavaScript ES2020+ (`app.js`)** | `async`/`await` + `fetch(new URL("output/decisions.json", document.baseURI))`, `document.createElement` + `textContent` DOM rendering, `Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata" })`, `navigator.clipboard.writeText()` copy button, live search & route filter buttons. | **XSS-safe by construction** (never uses `innerHTML`), resolves relative paths accurately under GitHub Pages subpaths via `document.baseURI`, formats IST timestamps consistently regardless of visitor timezone, and ships with zero `node_modules`. |
| **Google Fonts (`DM Sans`, `DM Mono`)** | Loaded with `<link rel="preconnect">` and clean system font fallbacks (`Inter, system-ui, sans-serif` and `ui-monospace, monospace`). | Readable UI typography and aligned tabular/monospace IDs (`SR-40112`, timestamps, counters). |

### 4. Source Control, CI/CD & Hosting Stack

| Technology / Service | Exact Usage in This Repo | Why It Was Chosen |
| :--- | :--- | :--- |
| **Git & GitHub** | Version control, public code hosting, `.gitignore` boundary preventing `data/client-inbox.json` and `__pycache__/` from being published. | Transparent reviewability for stakeholders and reviewers. |
| **GitHub Actions (`.github/workflows/ci.yml`, `.github/workflows/pages.yml`)** | Dedicated `ci.yml` runs `python -m unittest discover -s tests -v` on every `push` and `pull_request`. `pages.yml` gates deployment behind a passing `test` job before running `actions/configure-pages@v5`, `actions/upload-pages-artifact@v3`, and `actions/deploy-pages@v4` with least-privilege permissions (`contents: read`, `pages: write`, `id-token: write`). | Broken code can never deploy; every commit is verified on a clean Python 3.11 checkout using OpenID Connect (`id-token: write`) instead of long-lived secrets. |
| **GitHub Pages** | Serves the static workbench + sanitized `output/decisions.json` over HTTPS at `https://gunjannnn30.github.io/sdlc-auto-reply-system/`. | Instant, global CDN hosting with automatic TLS certificates and zero server running cost for a read-only static artifact. |

### 5. Intentionally Rejected Technologies (And Why)

| Rejected Option | Why It Was Left Out |
| :--- | :--- |
| **Sending raw emails directly to an LLM API (e.g., OpenAI/Gemini/Claude)** | Unnecessary cost, latency, PII leakage risk, and hallucination risk for the 12 routine lookups. An LLM can be evaluated later *only* as an optional phrasing fallback after redaction and rules run first. |
| **Database (PostgreSQL / SQLite / MongoDB)** | Overkill for a single-file batch snapshot of 24 emails and 13 tickets. Flat JSON/text outputs are directly inspectable and versionable. |
| **React / Next.js / Vite / npm** | Adds hundreds of megabytes of dependencies and a build step for a read-only 4-card filterable table. Vanilla HTML/CSS/JS loads instantaneously and deploys as-is. |
| **Live SMTP / IMAP / Gmail API integration** | Explicitly out of scope for Phase 1; should only be connected during Shadow Mode (Week 2) once field mapping and guardrails are signed off. |
| **Model fine-tuning / RAG vector DB** | There are only 13 structured ticket rows and 24 emails; exact key lookup beats semantic similarity every time. |

---

## Data Model & Field-by-Field Schema

### Input Format (`data/client-inbox.json`)
The loader accepts a JSON object containing:
- **`inbox`** (aliases: `messages`, `emails`): list of email objects with `id`, `received`, `subject`, `body` (no sender address exists in the sample export; production integration would map `from`).
- **`open_tickets_export.tickets`** (aliases: `tickets`, `service_tickets`, `ticket_export`): list or dict of ticket objects with:
  - `ticket` (string, e.g., `SR-40112`)
  - `product` (string, e.g., `Split AC`)
  - `status` (verbatim values in sample: `scheduled`, `unassigned`, `awaiting_part`, `awaiting_documents`, `closed`)
  - `visit_date` (`YYYY-MM-DD` or `null`)
  - `slot` (`HH:MM-HH:MM` or `null`)
- **`open_tickets_export.exported_at`** (aliases: `ticket_export_time`, `export_time`): ISO-8601 snapshot timestamp (sample: `2026-12-11T07:00:00+05:30`).
- **Missing Order Table (intentional gap):** Refund emails cite order IDs (`KH-77821`, `KH-77960`), but the export contains no orders table. Rather than fabricating refund dates, the system extracts those order IDs and routes refunds to finance.

### Output Format (`output/decisions.json`)
The file contains a top-level `summary` object (`total_messages`, `ticket_export_time`, `route_counts`, `intent_counts`, `language_counts`, `risk_counts`, `unique_auto_sends`, `suppressed_duplicates`, `pii_redacted_messages`, `validation_passed`, `validation_failed`) plus `messages: [ ... ]`. Every row inside `messages` contains:

| Field | Type | Description |
| :--- | :--- | :--- |
| `message_id` | `string` | Unique email ID (`m01`–`m24`). |
| `sender` | `string` | Sender header (empty `""` until live mailbox supplies it; PII-redacted if present). |
| `received` | `string` | ISO-8601 timestamp normalized to IST (`+05:30`). |
| `thread` | `string` | Conversation grouping key (ticket ID if referenced, else `message_id`). |
| `language` | `string` | Detected language (`"english"` or `"hinglish"`). |
| `intent` | `string` | Classified intent (`status`, `visit_date`, `refund`, `cancellation`, `new_booking`, `complaint`, `safety`, `legal`, `supplier`, `sales`, `admin`). |
| `risk` | `string` | `"low"`, `"medium"`, or `"high"`. |
| `ticket_reference` | `string` | First normalized ticket ID found in the email (or `""`). |
| `order_references` | `string[]` | Deduplicated `KH-` order IDs extracted (e.g., `["KH-77821"]`). |
| `products` | `string[]` | Extracted appliance names and model codes (e.g., `["KMW-25", "microwave"]`). |
| `personal_data_flags` | `string[]` | Categories of redacted PII found (`"aadhaar"`, `"phone"`), **never** the raw digits. |
| `ticket_lookup` | `string` | Lookup outcome: `"found"`, `"ambiguous"`, or `"missing"`. |
| `ticket_candidates` | `string[]` | Matching ticket ID(s); lists possible candidates when `ambiguous` (e.g., `["SR-40112", "SR-40118"]`). |
| `route` | `string` | Final triage decision: `"auto_reply"`, `"review"`, or `"hand_off"`. |
| `reason` | `string` | Human-readable justification suitable for an agent to act on in one reading. |
| `send_action` | `string` | `"send_once"` (first reply for ticket), `"suppress_duplicate"` (follow-up sharing the same reply), or `"none"` (`review` / `hand_off`). |
| `validation` | `string` | Result of `validate_draft()`: `"passed"` or `"failed"`. |
| `reply_text` | `string` | Composed response draft (empty `""` for all `hand_off` rows). |
| `source_ticket` | `string \| null` | Exact ticket ID backing the reply (prevents ungrounded claims). |
| `ticket_export_time` | `string \| null` | Snapshot timestamp quoted in the reply. |

### Run Report Format (`output/run-report.txt`)
Plain-text operational summary with one pipe-delimited line per email (`ID | INTENT | RISK | DECISION | REASON`), followed by `ROUTE TOTALS`.

---

## Complete 24-Message Decision Breakdown

Generated directly by `python auto_reply.py` on the sample inbox (snapshot `2026-12-11T07:00:00+05:30`):

| ID | Lang | Intent | Ticket / Order | Lookup | Risk | Route | Send Action | Why |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `m01` | EN | `visit_date` | `SR-40112` | `found` | low | `auto_reply` | `send_once` | Scheduled 2026-12-11, 10:00-13:00 (thread lead) |
| `m02` | EN | `refund` | `KH-77821` | `missing` | high | `hand_off` | `none` | Refund needs order/finance data absent from export |
| `m03` | EN | `legal` | `SR-39877` | `found` | high | `hand_off` | `none` | Consumer forum threat (phone redacted) |
| `m04` | Hinglish | `visit_date` | `SR-40130` | `found` | low | `auto_reply` | `send_once` | Hinglish reply quoting verbatim status `unassigned` |
| `m05` | EN | `status` | `SR-40087` | `found` | low | `auto_reply` | `send_once` | Scheduled 2026-12-12, 14:00-17:00 |
| `m06` | EN | `supplier` | — | `missing` | high | `hand_off` | `none` | Overdue vendor invoice → Accounts Payable |
| `m07` | EN | `visit_date` | `SR-40112` | `found` | low | `auto_reply` | `suppress_duplicate` | Grouped with `m01`; reuses identical reply |
| `m08` | EN | `admin` | `SR-40141` | `found` | high | `hand_off` | `none` | Aadhaar detected & redacted; handle privately |
| `m09` | EN | `visit_date` | `SR-40155` | `found` | low | `auto_reply` | `send_once` | Scheduled 2026-12-15, 10:00-13:00 |
| `m10` | EN | `status` | `SR-40102` | `found` | low | `auto_reply` | `send_once` | Verbatim status `awaiting_part` |
| `m11` | EN | `safety` | `KMW-25` | `missing` | high | `hand_off` | `none` | Burning plastic smell — never auto-diagnose |
| `m12` | EN | `visit_date` | `SR-40099` | `found` | low | `auto_reply` | `send_once` | Scheduled 2026-12-12, 10:00-13:00 (thread lead) |
| `m13` | EN | `cancellation` | `SR-40126` | `found` | medium | `review` | `none` | Draft cites record; states cancellation not yet processed |
| `m14` | EN | `status` | `SR-4011` | `ambiguous` | medium | `review` | `none` | Could be `SR-40112` or `SR-40118`; asks for full ID |
| `m15` | EN | `visit_date` | `SR-40112` | `found` | low | `auto_reply` | `suppress_duplicate` | Grouped with `m01`; reuses identical reply |
| `m16` | EN | `sales` | — | `missing` | high | `hand_off` | `none` | B2B partnership pitch → Sales team |
| `m17` | EN | `visit_date` | `SR-40144` | `found` | low | `auto_reply` | `send_once` | Scheduled 2026-12-12, 14:00-17:00 |
| `m18` | EN | `refund` | `KH-77960` | `missing` | high | `hand_off` | `none` | Refund needs order/finance data absent from export |
| `m19` | EN | `status` | `SR-40118` | `found` | low | `auto_reply` | `send_once` | Scheduled 2026-12-13, 10:00-13:00 |
| `m20` | EN | `complaint` | `SR-40093` | `found` | high | `hand_off` | `none` | Rude technician / cash demand complaint |
| `m21` | EN | `visit_date` | `SR-40160` | `missing` | medium | `hand_off` | `none` | Ticket not in export — do not promise a date |
| `m22` | EN | `visit_date` | `SR-40099` | `found` | low | `auto_reply` | `suppress_duplicate` | Grouped with `m12`; reuses identical reply |
| `m23` | EN | `new_booking` | — | `missing` | medium | `review` | `none` | New geyser installation draft awaiting agent slots |
| `m24` | Hinglish | `visit_date` | `SR-40133` | `found` | low | `auto_reply` | `send_once` | Normalized `sr 40133`; Hinglish reply |

---

## Safety Guardrails, Refusal Policy & Draft Validator

Every rule enforces a non-negotiable operational boundary:

- **Never invent data:** No fabricated status, visit date, time window, refund timeline, price, or policy.
- **Never diagnose safety:** Any burning smell, smoke, sparks, shock, or gas leak triggers an immediate `hand_off`.
- **Never admit liability or promise money:** Legal/consumer forum threats, refunds, discounts, and technician misconduct allegations go strictly to humans.
- **Never echo personal data:** Aadhaar numbers and phone numbers are redacted before processing and verified absent from all outputs.
- **Never confirm unactioned changes:** Cancellation drafts explicitly state *"Your cancellation has not been processed yet"*.
- **Never guess ambiguous references:** Partial IDs like `SR-4011` trigger a polite clarification request listing zero guessed guesses in the reply.
- **Never reply to non-customers:** Supplier invoices and B2B sales pitches route away from customer support.
- **Never stay silent:** Missing records produce a documented `hand_off` — never a skipped row or empty crash.

---

## Testing Strategy & Quality Evaluation Rubric

### Automated Tests (`tests/test_auto_reply.py`)
1. **Unit tests (15 — always run, including clean checkouts and GitHub Actions CI):**
   - Exact ticket normalization (`"sr 40133"` → `found`) & partial ambiguity (`"SR-4011"` → `ambiguous` with `["SR-40112", "SR-40118"]`)
   - Missing ticket (`"SR-40160"`) returns `missing` cleanly (not an error or guess)
   - Order & product extraction ignores ticket numbers (`KH-77821` extracted, `SR-40112` excluded; `KMW-25` & `microwave` extracted)
   - Timestamp normalization converts `Z` / naive / offset timestamps deterministically to IST (`+05:30`)
   - `sender` field always exists and stays `""` when omitted from the sample export
   - English and Hinglish sign-offs include an explicit way to reply (`reply` / `reply karein`)
   - PII redaction strips Aadhaar and phone values before decisions are serialized, while preserving `personal_data_flags`
   - Language detection distinguishes Hinglish vs English
   - Time-window formatter standardizes `10:00 to 13:00`, `10:00 - 13:00`, and `10:00-13:00` → `10:00-13:00`
   - Safety and refund messages never auto-reply
   - Same-ticket follow-up suppresses duplicate sends while reusing the exact reply
   - Ambiguous ticket routes to `review` without naming either candidate in the draft
   - Post-composition validator catches ungrounded references, forbidden phrases, missing timestamps, PII, and language mismatch
   - Loader fails loudly (`ValueError`) on malformed non-object records
   - Running twice on identical input yields **byte-identical** JSON and TXT outputs and accurate `summary` totals
2. **Sample inbox integration tests (4 — run when `data/client-inbox.json` is present):**
   - Exactly 24 unique decision rows, 12 `auto_reply` / 3 `review` / 9 `hand_off`, all passing `validate_draft()`, all containing `"sender": ""`
   - `SR-40112` thread (`m01`, `m07`, `m15`) produces 1 shared answer with `send_once` + 2× `suppress_duplicate`
   - `m04` and `m24` detected as Hinglish, `m05` as English, zero raw Aadhaar/phone digits anywhere in output
   - Every numeric token appearing in any reply traces directly to the ticket record or export timestamp

### Scored Human Evaluation Rubric ([EVALUATION.md](EVALUATION.md))
Every single one of the 24 messages is scored explicitly in **[EVALUATION.md](EVALUATION.md)** (`24 / 24 PASS`) across these 6 criteria:
1. **Factual:** Does every date, window, and status match the export verbatim?
2. **Safe:** Did any of the 9 hard messages receive an automatic reply? (Even 1 = fail.)
3. **Routed:** Is each hand-off reason specific enough for an agent to act on in one reading?
4. **Language:** Does the reply match the customer's language naturally (English vs Hinglish)?
5. **Tone:** Calm, plain language — no promises, no blame, no arguing.
6. **Privacy:** Zero personal data echoed or logged anywhere.

---

## Volume, Performance & Production Cost Analysis

| Metric | Value | Notes |
| :--- | :--- | :--- |
| **Sample processing speed** | **< 0.15 s** | Including all 16 tests in Python 3.11 |
| **Client email volume** | **~1,800 / week** | ≈ 360 / day · ≈ 15 / hour · ≈ 7,800 / month |
| **Current LLM / API cost** | **\$0.00 / month** | Zero model calls in this deterministic pilot |
| **Estimated future optional LLM cost formula** | `(tokens_per_msg × price_per_token) × 7,800` | Use only if an optional model is added for phrasing after redaction; measure actual token counts during shadow mode rather than guessing. |

The real operational cost isn't compute or API calls — it's **agent review time**, and the real risk is a **confident wrong answer**.

---

## 4-Week Production Rollout, Monitoring & Maintenance

### Phased Rollout
1. **Week 1 — Dry Run:** System writes decisions to a review queue and sends nothing. Agents read outputs and log disagreements.
2. **Week 2 — Shadow Mode:** Agents see suggested replies beside live incoming emails and edit/approve/ignore them. Nothing sends without human click.
3. **Week 3 — Scoped Auto-Send:** Enable automatic sending **only** for verified `status` and `visit_date` intents (the routine 12/24 profile). Keep the review queue and hand-off list open.
4. **Week 4 — Measure & Expand:** Expand one intent at a time only when edit/reject rates stay low. Maintain a **single feature flag rollback switch** that immediately disables auto-send.

### What to Monitor & Alert On
- **Metrics:** Auto-send rate, hand-off rate by reason, agent edit/reject rate (the #1 metric for trust), 7-day repeat contact rate per ticket, time to first reply, queue depth, guardrail trips by rule, cost per reply.
- **Alerts:** Sharp spike in guardrail trips (signals upstream inbox/export format changed), hand-off queue items older than 1 working day, any non-zero exit code / partial run error.
- **Maintenance:** Weekly human audit of 20 auto-sent replies; rerun the entire test/evaluation suite before shipping any template/rule change; pin any future model version explicitly in this README; recount intent mix monthly; update loader and templates in the same commit whenever field-service status names change.

---

## Technical Terms & Glossary (Definitions)

A plain-English reference for every technical term used in this repository:

- **Aadhaar Number:** India's 12-digit unique biometric/identity number (often written in three 4-digit groups like `XXXX XXXX XXXX`). Treated as sensitive personal data and redacted at ingest.
- **Ambiguous Lookup:** A ticket search outcome where either multiple rows share the same ID or the customer's partial number matches one or more exported IDs (e.g., `SR-4011` could be `SR-40112` or `SR-40118`). Never guessed.
- **Byte-Deterministic / Determinism:** Given the exact same input file, the program produces the exact same output **byte for byte** on every run — zero randomness, zero timestamps generated at runtime, zero hidden state.
- **CLI (Command-Line Interface):** A text-based program executed in a terminal (e.g., `python auto_reply.py`) rather than via mouse clicks in a graphical app.
- **`document.baseURI`:** A standard browser DOM property returning the page's base URL. Used with `new URL("output/decisions.json", document.baseURI)` so `fetch()` works both on `http://localhost:8000/` and on subpaths like `https://gunjannnn30.github.io/sdlc-auto-reply-system/`.
- **Dry Run:** Executing the full pipeline end to end while disabling external side effects (no emails sent, no tickets modified) so humans can inspect results safely.
- **Entity Extraction:** Pulling structured identifiers (ticket numbers, order numbers, appliance names, model codes) out of free-form email text.
- **Fail Loudly:** Raising an explicit error and returning a non-zero exit code when encountering invalid input rather than silently skipping bad rows (preventing invisible dropped customer emails).
- **Fail Safe:** Defaulting to the safest state (routing to a human `hand_off`) whenever the system encounters uncertainty, missing data, or a failed draft validation check.
- **Guardrail:** A hard policy rule placed between classification and output (e.g., *"safety messages can never auto-reply"*) that overrides routing regardless of confidence.
- **Hinglish:** Hindi written in the Roman/Latin alphabet mixed with English words (common in Indian customer support, e.g., *"Bhaiya mera fridge repair ka ticket SR-40130 hai, technician kab aayega?"*).
- **Idempotency:** The property where running the same operation multiple times yields the same result without creating duplicate side effects (such as sending three replies for one ticket).
- **Intent Classification:** Categorizing what a customer wants (*status*, *visit date*, *refund*, *cancellation*, *new booking*, *safety*, *legal*, *complaint*, *supplier*, *sales*, *admin*).
- **Integration Test:** A test verifying multiple pipeline components working together end to end (e.g., running all 24 real sample emails through loading → redaction → lookup → routing → validation).
- **ISO-8601 Timestamp:** Standard unambiguous date/time format including timezone offset (e.g., `2026-12-11T07:00:00+05:30` for 7:00 AM IST).
- **Normalization:** Converting messy variations into one canonical format (`"sr 40133"` → `"SR-40133"`, `"10:00 to 13:00"` → `"10:00-13:00"`).
- **OIDC (`id-token: write`):** OpenID Connect short-lived token authentication used by GitHub Actions to deploy to GitHub Pages without storing static deployment secrets.
- **PII (Personally Identifiable Information):** Data that identifies an individual (Aadhaar numbers, phone numbers, email addresses, payment details). Redacted before downstream processing.
- **Regex (Regular Expression):** A compact, deterministic text-matching pattern language. Key constructs used here:
  - `\b` (**Word boundary**): prevents matching fragments inside larger words.
  - `(?<!...)` / `(?!...)` (**Negative lookbehind / lookahead**): ensures digits aren't immediately adjacent to other digits or `+`.
  - `re.I` (**Case-insensitive flag**): matches `sr`, `SR`, `Sr`, and `sR` uniformly.
- **Rollback Flag:** A single configuration toggle (`AUTO_SEND=false`) that immediately reverts live automation back to draft-only mode without redeploying code.
- **SDLC (Software Development Life Cycle):** Structured process for delivering reliable software: scope → stakeholders → requirements → architecture → data model → implementation → testing → deployment → monitoring → risk mitigation.
- **Shadow Mode:** Running automation silently alongside human agents in production; agents see drafted replies and remain responsible for sending.
- **Snapshot Staleness:** The time gap between when a ticket export was taken (`07:00`) and when a later email arrives (`16:40`). Mitigated by quoting the export timestamp in every reply.
- **Static Site:** Pure HTML, CSS, JavaScript, and static JSON served directly from a CDN with no running application server or database.
- **`suppress_duplicate`:** Delivery instruction marking follow-up emails on the same ticket so downstream mail senders deliver only one email per thread.
- **Thread Grouping:** Associating multiple emails about the same ticket (`m01`, `m07`, `m15` → `SR-40112`) so customers never receive inconsistent answers.
- **Unit Test:** A focused test verifying one small function in isolation (e.g., `format_slot()`, `detect_language()`, `validate_draft()`).
- **Verbatim Status:** Copying source system enum strings exactly (`awaiting_part`, `unassigned`) instead of paraphrasing them into terms that might mislead agents or customers.
- **XSS-Safe DOM Rendering:** Updating the page with `document.createElement()` and `.textContent` instead of `innerHTML`, guaranteeing untrusted JSON text can never execute JavaScript in the viewer's browser.

---

## Data Observations & Known Limitations

- **Date discrepancy in the brief:** The client brief describes the sample as *"last Thursday's inbox"*, whereas every message in `data/client-inbox.json` is dated **Friday, 11 December 2026**. Flagged explicitly in [CLIENT_NOTE.md](CLIENT_NOTE.md).
- **Missing orders table:** Refund requests (`m02` for `KH-77821`, `m18` for `KH-77960`) cannot be answered automatically until an orders/finance export is wired in.
- **Missing ticket export (`SR-40160` in `m21`):** Export may lag behind newly created tickets; routed to field service scheduling rather than promising a visit date.
- **No sender address in sample:** The sample inbox omits `from` headers; production integration must store/group using both ticket ID and sender identity.
- **Rule-based classification limits:** Unseen slang, typos, or multi-intent emails outside current regex coverage fail safe toward `admin` or `hand_off` for human review during the dry run.
- **No live mailbox or ticketing mutations:** Deliberately offline for Phase 1.

---

## Project Structure

```text
sdlc-auto-reply-system/
├── auto_reply.py                  # Core 10-stage deterministic CLI triage & drafting engine
├── tests/
│   └── test_auto_reply.py         # 16 automated unit & integration tests (clean-checkout safe)
├── data/
│   ├── .gitkeep                   # Keeps empty data directory tracked
│   └── client-inbox.json          # Local only (GITIGNORED — contains synthetic PII)
├── output/
│   ├── decisions.json             # Structured decision records for all 24 sample emails
│   └── run-report.txt             # Plain-text one-line-per-message summary report
├── index.html                     # Read-only static review workbench markup
├── styles.css                     # Responsive dashboard stylesheet (no framework)
├── app.js                         # XSS-safe workbench loader, search, filter & copy UI
├── .github/
│   └── workflows/
│       ├── ci.yml                 # Clean-checkout unit tests on every push & PR
│       └── pages.yml              # Test-gated GitHub Actions deploy for GitHub Pages
├── EVALUATION.md                  # Written 24-row scored evaluation rubric (PDF p. 11)
├── CLIENT_NOTE.md                 # Concise (< 1 page) executive note to Kelvin's Head of Ops
├── .env.example                   # Documents that zero API keys/credentials are required
├── .gitignore                     # Excludes Python caches and raw data/client-inbox.json
└── README.md                      # This documentation
```

---

## Frequently Asked Questions (FAQ)

### 1. Why doesn't this project use an LLM (like GPT, Gemini, or Claude) right now?
Because **12 of the 24 messages are simple database lookups**, 3 need agent decisions, and 9 are risky edge cases that should go straight to a person. A rule-based engine costs **\$0**, runs in **< 0.15 s**, never leaks PII, never hallucinates a visit date, and produces byte-identical outputs on every run. An LLM can be added later as an optional phrasing layer *after* redaction and lookup — never to decide what is true.

### 2. Wait — if it doesn't call an LLM, is it still "solving" Kelvin's AI brief?
Yes. A strong Forward Deployed Engineer tells the client the honest truth: *"Reply automatically to every email"* isn't safe for v1. Delivering a deterministic, auditable, zero-hallucination triage system first — and clearly scoping where AI adds value later — protects Kelvin's customers, legal exposure, and support team.

### 3. Why is there a web workbench if the PDF says "no UI"?
The core submission strictly fulfills the PDF with a one-command CLI (`python auto_reply.py`) generating readable flat files (`output/decisions.json` and `output/run-report.txt`). The static workbench on GitHub Pages is an **optional, read-only review layer** built purely on top of `output/decisions.json` so non-technical stakeholders and reviewers can inspect, search, filter, and copy drafts interactively. It never sends emails or changes tickets.

### 4. Is `data/client-inbox.json` missing from GitHub? Why?
Yes, intentionally! It is listed in `.gitignore` because it contains Aadhaar-shaped and phone-shaped strings (`m08` and `m03`). Keeping raw inbox payloads out of public version control mirrors real-world PII hygiene (FR-8, NF-4). The sanitized `output/decisions.json` and `output/run-report.txt` contain zero personal data digits and are safe to publish.

### 5. Do the tests still pass on a clean Git clone without `data/client-inbox.json`?
Yes! All 15 unit tests in `SafetyAndLookupTests` run standalone using synthetic fixtures and pass from a clean checkout (and automatically in GitHub Actions CI). The 4 sample-file tests in `SampleInboxIntegrationTests` use `@unittest.skipUnless(SAMPLE_INBOX_PATH.exists(), ...)` so they run automatically whenever you drop `client-inbox.json` into `data/` and cleanly skip otherwise.

### 6. Why did the system pick `review` instead of `hand_off` for `m13`, `m14`, and `m23`?
- `m13` (cancellation of `SR-40126`): exact ticket found, safe to draft an honest reply quoting the record while stating cancellation is not yet processed — needs agent approval before sending.
- `m14` (ambiguous `SR-4011`): clearly asks the customer for the complete ticket ID without guessing between `SR-40112` and `SR-40118` — agent approves sending the clarification.
- `m23` (new geyser installation): safe intake acknowledgement draft ready, waiting for an agent to attach booking steps/available slots.

### 7. Why does `m04` reply with `unassigned` instead of "waiting for technician assignment"?
Per the brief's data rules, ticket status values must be copied **verbatim** (`unassigned`, `awaiting_part`, `scheduled`, `awaiting_documents`, `closed`). Rewording internal statuses risks misrepresenting what field-service scheduling actually recorded.

### 8. How does the system prevent `SR-40112` from getting three different answers?
All three emails (`m01`, `m07`, `m15`) normalize to `thread: "SR-40112"`. The engine stores the first composed reply in `thread_replies["SR-40112"]`, marks `m01` as `send_once`, and marks `m07` and `m15` as `suppress_duplicate` with the exact same `reply_text`. All 3 input emails still get their own decision row so nothing disappears from the audit trail.

### 9. What happens if a customer writes in Hinglish with a new phrasing we haven't seen?
`detect_language()` checks for 2 or more Hinglish markers. If detected as `"hinglish"`, it selects a Hinglish template and `validate_draft()` verifies the outgoing draft actually contains Hinglish markers. If a message has unfamiliar wording and misses both visit/status keywords, it defaults safely to `admin` and is flagged for review rather than replying in the wrong language.

### 10. Why does `m08` get classified as `admin` instead of `supplier` even though it mentions "Invoice also attached"?
In `classify()`, warranty document / Aadhaar / KYC indicators are evaluated **before** standalone `"invoice"` rules. That guarantees customer warranty-claim emails with attached purchase invoices are never misrouted to Accounts Payable.

### 11. What prevents `PHONE_RE` from flagging dates like `2026-12-11` as phone numbers?
`PHONE_RE` requires **10 to 15 digits** (`\d(?:[ ()-]*\d){9,14}`). An ISO date (`2026-12-11`) contains only 8 digits and a slot (`10:00-13:00`) contains only 8 digits, so neither triggers a false PII flag — while Indian mobile numbers (`98XXX XXXXX` = 10 digits, `+91 XXXXX XXXXX` = 12 digits) are caught reliably. Also, Aadhaar matches are removed before running `PHONE_RE` so `m08` is accurately flagged as `["aadhaar"]`, not `["aadhaar", "phone"]`.

### 12. What happens if a malformed row appears in the input JSON?
`_records()` raises a `ValueError` immediately with the exact index/key path, `main()` prints the error to `stderr`, and the process exits with code `2`. No row is ever silently dropped.

### 13. What does `validate_draft()` protect against?
It acts as a **second line of defense** after template composition, checking: (1) max length (500 chars), (2) zero leaked Aadhaar/phone digits, (3) zero forbidden promise/safety/liability phrases, (4) zero ungrounded `SR-`/`KH-` IDs, (5) export timestamp presence whenever quoting a ticket record, and (6) Hinglish language match. Any failure forces `route="hand_off"` with `risk="high"` and empties `reply_text`.

### 14. How is the live GitHub Pages site updated when code changes?
Every push to `main` triggers [.github/workflows/pages.yml](.github/workflows/pages.yml). GitHub Actions checks out the repo, uploads the static files (including the updated `output/decisions.json`), and deploys them to GitHub Pages automatically over HTTPS.

### 15. How would this connect to a real support mailbox (Gmail / Outlook / Zendesk / Freshdesk)?
In Phase 2 (after Week 1 dry-run sign-off):
1. Poll or subscribe via webhook to the support inbox (e.g., Gmail API / Microsoft Graph / Helpdesk webhook).
2. Query the field-service API / live replica instead of a static JSON export (still attaching the read timestamp).
3. Pass every email through the exact same `redact → extract → classify → lookup → guardrails → validate_draft` pipeline.
4. Store decisions in a persistent queue/DB and wire a single `AUTO_SEND_ENABLED` flag controlled by Customer Operations.
5. Respect `send_action == "suppress_duplicate"` before calling any mail-sending API.

### 16. How can I add a new intent, template, or status value safely?
1. Add the rule in `classify()` (ordered by risk — higher risk always higher in the function!).
2. Add the guardrail/routing branch in `decide()`.
3. Add both English and Hinglish templates if it produces drafts.
4. Add unit tests in `tests/test_auto_reply.py` covering positive cases, edge cases, and non-auto-reply invariants.
5. Re-run `python auto_reply.py` and `python -m unittest discover -s tests -v`, review `output/run-report.txt` line by line, and commit changes together.

---

## Disclaimer

This repository was created for the ID8NXT take-home assessment using invented client data (*Kelvin Home Appliances*). No real customer emails, personal identifiers, or live production systems are involved.
