Your Everyday Commands (from dsel/)
Install a package: uv add <package-name>

Sync all dependencies: uv sync

Run FastAPI: uv run uvicorn main:app --reload

Run MCP Server: uv run mcp dev server.py

Run any Python script: uv run python script.py

Test tools UI



Hours 1–3 (Core Backend + MCP): Set up FastAPI + SQLite/PostgreSQL with 3 tables (projects, invoices, audit_logs). Wrap the DB actions in a simple Python MCP server.

Hours 3–5 (LLM Agent + Guardrails): Add the extraction agent (Anthropic or OpenAI API with structured JSON output) + Python validation layer (math check, duplicate hash check, prompt-injection delimiter isolation).

Hours 5–7 (TypeScript UI): Build a single-page TypeScript UI with two views: Inbox/Upload (triggers extraction) and Approval Queue (shows proposed record, warnings, Approve/Reject buttons, and Audit Log).

Hours 7–9 (Eval Suite): Write 15–20 JSON/text test cases (including 3 prompt-injection attacks and 3 duplicate invoices) and a script that prints a clean Markdown scorecard.

Hours 9–10 (Polish & Demo): Write a crisp README.md with an architecture diagram, run instructions, and a 90-second Loom/screen recording walking through a normal invoice, a duplicate catch, and a blocked prompt injection.






How the system helps DSEL
Cuts manual data entry: Instead of project coordinators or AP clerks manually typing vendor names, line items, quantities, and totals from messy subcontractor emails and PDFs, Gemini extracts them into structured records in seconds.

Catches billing errors before payment: On land development projects (like Maple Ridge Estates - Phase 2), invoices frequently contain unit-rate math mistakes (e.g., wrong totals for borehole counts, trenching meters, or gravel tonnage). Your automated math validation flags these immediately.

Stops duplicate payments: Subcontractors often resend an invoice as a reminder. Idempotency checks catch duplicate invoice numbers before DSEL accidentally pays the same bill twice.

Protects against AI manipulation & blind trust: Prompt-injection checks catch malicious or manipulated invoice text trying to trick the AI into auto-approving it, and the Human-in-the-Loop queue ensures no money leaves the company without a real reviewer signing off.

Keeps an audit trail: Every upload, approval, and rejection is tied to a specific authenticated reviewer (AuditLog) and assigned to the right project.


Why this is critical for DSEL's operations
In civil engineering and subdivision development, cash flow and project cost tracking are tight:

Protecting project margins: A single unspotted duplicate invoice or miscalculated excavation bill for $5,000–$15,000 eats straight into a phase's profit margin and distorts project budget reporting.

Preventing payment delays with subcontractors: If invoices sit in an inbox waiting to be manually keyed in, DSEL risks missing Net 30 terms—which can strain relationships with geotechnical, surveying, and trenching crews and delay critical site work.

Audit & compliance readiness: Engineering firms deal with strict financial audits and client billing transparency (especially when passing subcontractor costs through or tracking phase-by-phase budgets). Having a verified, timestamped approval log tied to a JWT-authenticated reviewer makes audits painless.

In short, it lets DSEL move faster on Accounts Payable without giving up financial control, accuracy, or accountability.