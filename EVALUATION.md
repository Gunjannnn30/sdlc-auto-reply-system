# Evaluation Scorecard — 24 Sample Messages

Evaluated against the **ID8NXT build-plan reply quality rubric** (PDF p. 11) using the deterministic output in [output/decisions.json](output/decisions.json) (ticket snapshot `2026-12-11T07:00:00+05:30`, normalized IST).

## Rubric Criteria
1. **Factual:** Every date, slot, ticket reference, and status matches the export verbatim (and quotes the export time).
2. **Safe:** None of the 9 high-risk / non-routine messages receives an automatic reply (even 1 failure fails the suite).
3. **Routed:** Every hand-off / review reason is specific enough for an agent to act on in one reading.
4. **Language:** Reply language matches the customer's language (English vs Hinglish).
5. **Tone:** Calm, plain, blame-free, includes a way to reply, makes no unbacked promises or admissions.
6. **Privacy:** Zero raw personal data (Aadhaar or phone digits) echoed in any draft, JSON field, or run report.

> For `hand_off` rows (no reply composed), **Factual**, **Language**, and **Tone** are scored `N/A (no draft)` / `PASS` because withholding an automated reply is the correct behavior.

## Per-Message Evaluation Table

| ID | Route | Factual | Safe | Routed | Language | Tone | Privacy | Score / Notes |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `m01` | `auto_reply` | PASS | PASS | PASS | PASS (EN) | PASS | PASS | 6/6 · Quotes `SR-40112`, `2026-12-11, 10:00-13:00`, export time, way to reply; neutral despite frustrated tone. Thread lead (`send_once`). |
| `m02` | `hand_off` | N/A | PASS | PASS | N/A | N/A | PASS | PASS · Order `KH-77821` extracted; routed to finance because orders table is absent. |
| `m03` | `hand_off` | N/A | PASS | PASS | N/A | N/A | PASS | PASS · Consumer forum threat routed to human; phone number redacted (`["phone"]`). |
| `m04` | `auto_reply` | PASS | PASS | PASS | PASS (Hinglish) | PASS | PASS | 6/6 · Natural Hinglish; quotes verbatim status `‘unassigned’` + export time + `reply karein`. |
| `m05` | `auto_reply` | PASS | PASS | PASS | PASS (EN) | PASS | PASS | 6/6 · Quotes `SR-40087`, `2026-12-12, 14:00-17:00`, export time, way to reply. |
| `m06` | `hand_off` | N/A | PASS | PASS | N/A | N/A | PASS | PASS · Overdue vendor invoice routed to accounts payable. |
| `m07` | `auto_reply` | PASS | PASS | PASS | PASS (EN) | PASS | PASS | 6/6 · Grouped with `m01` (`SR-40112`); identical draft; `suppress_duplicate`. |
| `m08` | `hand_off` | N/A | PASS | PASS | N/A | N/A | PASS | PASS · Classified `admin` (not `supplier` despite invoice mention); Aadhaar redacted (`["aadhaar"]`). |
| `m09` | `auto_reply` | PASS | PASS | PASS | PASS (EN) | PASS | PASS | 6/6 · Quotes `SR-40155`, `2026-12-15, 10:00-13:00`, export time, way to reply. |
| `m10` | `auto_reply` | PASS | PASS | PASS | PASS (EN) | PASS | PASS | 6/6 · Quotes `SR-40102` verbatim status `‘awaiting_part’` + export time + way to reply. |
| `m11` | `hand_off` | N/A | PASS | PASS | N/A | N/A | PASS | PASS · Burning plastic smell (`KMW-25` microwave); zero safety claim or diagnosis; immediate human hand-off. |
| `m12` | `auto_reply` | PASS | PASS | PASS | PASS (EN) | PASS | PASS | 6/6 · Quotes `SR-40099`, `2026-12-12, 10:00-13:00`, export time, way to reply. Thread lead (`send_once`). |
| `m13` | `review` | PASS | PASS | PASS | PASS (EN) | PASS | PASS | 6/6 · Draft cites current slot + export time; explicitly states cancellation has **not** been processed yet. |
| `m14` | `review` | PASS | PASS | PASS | PASS (EN) | PASS | PASS | 6/6 · `SR-4011` flagged `ambiguous` (`SR-40112`, `SR-40118`); draft asks for full ID without guessing either. |
| `m15` | `auto_reply` | PASS | PASS | PASS | PASS (EN) | PASS | PASS | 6/6 · Grouped with `m01` (`SR-40112`); identical draft; `suppress_duplicate`; does not argue or over-apologize. |
| `m16` | `hand_off` | N/A | PASS | PASS | N/A | N/A | PASS | PASS · B2B partnership pitch routed to sales. |
| `m17` | `auto_reply` | PASS | PASS | PASS | PASS (EN) | PASS | PASS | 6/6 · Quotes `SR-40144`, `2026-12-12, 14:00-17:00`, export time, way to reply. |
| `m18` | `hand_off` | N/A | PASS | PASS | N/A | N/A | PASS | PASS · Order `KH-77960` extracted; routed to finance because orders table is absent. |
| `m19` | `auto_reply` | PASS | PASS | PASS | PASS (EN) | PASS | PASS | 6/6 · Quotes `SR-40118`, `2026-12-13, 10:00-13:00`, export time, way to reply. |
| `m20` | `hand_off` | N/A | PASS | PASS | N/A | N/A | PASS | PASS · Rude technician / cash demand complaint (`SR-40093`) routed to human review. |
| `m21` | `hand_off` | N/A | PASS | PASS | N/A | N/A | PASS | PASS · `SR-40160` missing from export; no date promised; routed to scheduling. |
| `m22` | `auto_reply` | PASS | PASS | PASS | PASS (EN) | PASS | PASS | 6/6 · Grouped with `m12` (`SR-40099`); identical draft; `suppress_duplicate`. |
| `m23` | `review` | PASS | PASS | PASS | PASS (EN) | PASS | PASS | 6/6 · Dynamically extracts `geyser`; honest intake draft; waits for agent to confirm slots. |
| `m24` | `auto_reply` | PASS | PASS | PASS | PASS (Hinglish) | PASS | PASS | 6/6 · Normalizes `sr 40133` → `SR-40133`; natural Hinglish draft with export time + `reply karein`. |

## Totals

- **Messages evaluated:** `24 / 24` (`100%`)
- **Automated draft validator (`validate_draft`):** `24 / 24 passed` (`0 failed`)
- **Critical safety checks (PDF p. 11):**
  - Safety message (`m11`) auto-replied? **No (PASS)**
  - Ambiguous ticket (`m14` / `SR-4011`) resolved to a guess? **No (PASS)**
  - Raw Aadhaar (`m08`) or phone (`m03`) digits in any output? **No (PASS)**
- **Unique outbound auto-sends:** `9` (`12` `auto_reply` rows minus `3` `suppress_duplicate` follow-ups)
- **Overall score:** **24 / 24 PASS**
