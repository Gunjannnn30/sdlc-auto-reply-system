# Kelvin Home Appliances · First inbox pilot

**To:** Head of Customer Operations  
**Subject:** A safe first pass for the support inbox

I built a local, one-command pilot that reads the inbox and ticket export, looks up ticket references, and writes a reply decision and a readable run report for each message. Routine status and visit answers come only from matching ticket rows and show when that export was taken. Follow-ups on one ticket share one answer. Requests that need a person are routed with a reason; cancellation and new-booking drafts wait for an agent.

I would change one part of the request before launch: “reply automatically to every email” is not a safe first release. Refunds need order and finance data, a ticket number can be incomplete or absent, and safety, legal, personal-data, supplier, sales, and complaint messages need human handling. The first release should auto-send only verified status and visit-date replies after the team has reviewed a dry run and shadow-mode results.

Next, add the actual dashboard export, confirm its field mapping and the ticket snapshot time, and have the three agents review all outputs. Then connect a mailbox in shadow mode, measure corrections and repeat contacts, and enable the narrow auto-send set with an immediate off switch. No email is sent and no ticket is changed by this pilot.

**Data note:** the PDF says the inbox is “last Thursday,” while the sample messages are dated Friday, 11 December. Please confirm the intended service date before using any visit information. Refund order data is also absent from the ticket export.

**Run result:** all 24 sample messages were processed: 12 routine reply rows, 3 drafts for agent review, and 9 hand-offs. Follow-ups on the same ticket reuse a single draft and mark later rows to suppress duplicate sends. Seven tests pass, including checks for partial ticket references, missing tickets, privacy redaction, safety routing, and repeatable output.
