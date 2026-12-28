# DSEL Invoice & Project Triage Assistant

A **Human-in-the-Loop (HITL)** Accounts Payable triage backend and React/TypeScript frontend built for **DSEL** (civil engineering & land development). It automates subcontractor invoice extraction while preventing math errors, duplicate payments, and prompt-injection attacks—all backed by an audit trail and an async **FastMCP** server.

## Architecture

```mermaid
flowchart LR
    A[DSEL AP Staff<br/>React + TypeScript UI] -->|JWT + Raw Invoice| B[FastAPI Backend<br/>POST /invoices/triage]
    M[MCP Client] --> S[FastMCP Server<br/>src/mcp_server/server.py]
    B --> C[Sanitizer<br/>Prompt-Injection Guardrails]
    C -->|Wrapped untrusted_invoice_document| D[Gemini 3.5 Flash-Lite<br/>Structured Outputs]
    D -->|ExtractedInvoiceData| E[Deterministic Validators<br/>Math Check & Idempotency Hash]
    E --> F[(Async PostgreSQL<br/>invoice_triage_records & audit_logs)]
    S --> F
    F --> G[Approval Queue<br/>Human Reviewer]
    G -->|Approve / Reject| F
```

## Quick Start

### 1. Clone the repository
```bash
git clone [https://github.com/UncBlaq/AiAutomation-InvoiceTriage.git](https://github.com/UncBlaq/AiAutomation-InvoiceTriage.git)
cd AiAutomation-InvoiceTriage
```

### 2. Configure environment variables
Copy the example environment file and fill in your credentials:
```bash
cp .env.example .env
```

Update `.env` with your local configuration:
```env
DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/dsel
GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-3.5-flash-lite
JWT_SECRET_KEY=your_secret_key
```

### 3. Install dependencies with `uv`
```bash
uv venv
uv add -r requirements.txt
```

### 4. Run the FastAPI backend
```bash
./.venv/bin/uvicorn main:app --reload
```

### 5. Run the MCP server (in a separate terminal)
```bash
cd src/mcp_server
uv run mcp dev server.py
```