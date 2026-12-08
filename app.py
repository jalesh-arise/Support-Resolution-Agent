from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import Dict, Any
from agent_engine import run_agent_until_gate, complete_after_approval
from mcp_server import _read_orders, _read_memory

app = FastAPI(title="Support Resolution Agent — TrueForge Prototype")


class TicketRequest(BaseModel):
    ticket_text: str


class ApprovalRequest(BaseModel):
    session_payload: Dict[str, Any]
    approved: bool


@app.post("/api/run-ticket")
def api_run_ticket(req: TicketRequest):
    return run_agent_until_gate(req.ticket_text)


@app.post("/api/resolve-gate")
def api_resolve_gate(req: ApprovalRequest):
    return complete_after_approval(req.session_payload, req.approved)


@app.get("/api/state")
def api_state():
    return {
        "orders": _read_orders(),
        "memory": _read_memory()
    }


@app.get("/")
def serve_ui():
    return FileResponse("static/index.html")


# Serve static files at root so relative paths (./style.css, ./app.js) work on both FastAPI and Netlify
app.mount("/", StaticFiles(directory="static"), name="static")