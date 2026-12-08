import os
import json
import re
import requests
from dotenv import load_dotenv
from mcp_server import (
    load_skill,
    get_order,
    search_by_email,
    get_customer_memory,
    process_refund,
)

load_dotenv()

CURRENT_DATE_STR = "2026-12-08"


def _parse_ticket_with_llm(ticket_text: str) -> tuple[dict, str]:
    """Step 01: Uses xAI Grok or Groq API from .env to parse intent, with safe regex fallback."""
    api_key = os.getenv("GROK_API_KEY") or os.getenv("GROQ_API_KEY") or ""
    api_key = api_key.strip()

    if api_key and api_key != "your_api_key_here":
        # Automatically pick endpoint based on key prefix (gsk_ = Groq, otherwise xAI Grok)
        if api_key.startswith("gsk_"):
            endpoint = "https://api.groq.com/openai/v1/chat/completions"
            model_name = "llama-3.3-70b-versatile"
            provider_label = "Groq Llama-3.3-70B"
        else:
            endpoint = "https://api.x.ai/v1/chat/completions"
            model_name = "grok-3-mini"
            provider_label = "xAI Grok"

        try:
            response = requests.post(
                endpoint,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model_name,
                    "temperature": 0.0,
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "Return ONLY valid JSON with keys: "
                                "order_id (string, empty if missing), customer_email (string), "
                                "issue_category (one of: 'damaged', 'late', 'general'), "
                                "requested_action (string, e.g., 'refund'). No markdown fences."
                            ),
                        },
                        {"role": "user", "content": ticket_text},
                    ],
                },
                timeout=15,
            )
            response.raise_for_status()
            raw_content = response.json()["choices"][0]["message"]["content"].strip()
            raw_content = re.sub(r"^```json|```$", "", raw_content).strip()
            return json.loads(raw_content), provider_label
        except Exception:
            pass

    # Deterministic fallback parser so demo runs never break
    email_match = re.search(r"[\w\.-]+@[\w\.-]+\.\w+", ticket_text)
    order_match = re.search(r"(ORD-\d+|#\d+)", ticket_text, re.IGNORECASE)
    lower = ticket_text.lower()
    category = (
        "damaged"
        if any(w in lower for w in ["damaged", "broken", "cracked", "defective"])
        else ("late" if any(w in lower for w in ["late", "delay", "delayed"]) else "general")
    )
    return {
        "order_id": order_match.group(0).lstrip("#") if order_match else "",
        "customer_email": email_match.group(0) if email_match else "",
        "issue_category": category,
        "requested_action": "refund",
    }, "Local Deterministic Parser"


def _run_sandboxed_math(order: dict, issue_category: str) -> dict:
    """Step 04: Executes isolated Python script to validate 7-day window and compute exact INR refund."""
    sandbox_code = f"""
from datetime import datetime

delivery_dt = datetime.strptime("{order['delivery_date']}", "%Y-%m-%d")
current_dt = datetime.strptime("{CURRENT_DATE_STR}", "%Y-%m-%d")
days_elapsed = (current_dt - delivery_dt).days
eligible = days_elapsed <= 7

subtotal = {order['subtotal_inr']}
discount = {order['discount_inr']}
tax = {order['tax_inr']}
shipping = {order['shipping_inr']}
category = "{issue_category}"

net_item_value = subtotal - discount
prorated_tax = round(tax * (net_item_value / subtotal), 2)
shipping_refund = shipping if category == "damaged" else 0
total_refund_inr = round(net_item_value + prorated_tax + shipping_refund, 2) if eligible else 0.0
"""
    restricted_globals = {"__builtins__": {"round": round}}
    local_vars = {}
    exec(sandbox_code, restricted_globals, local_vars)

    return {
        "code": sandbox_code.strip(),
        "days_elapsed": local_vars["days_elapsed"],
        "eligible": local_vars["eligible"],
        "net_item_value": local_vars["net_item_value"],
        "prorated_tax": local_vars["prorated_tax"],
        "shipping_refund": local_vars["shipping_refund"],
        "total_refund_inr": local_vars["total_refund_inr"],
    }


def run_agent_until_gate(ticket_text: str) -> dict:
    """Runs Steps 01 through 05 and pauses before irreversible payout."""
    traces = []
    _ = load_skill()

    # STEP 01: Ingestion & Intent Parsing
    intent, provider_label = _parse_ticket_with_llm(ticket_text)
    traces.append({
        "step": "01",
        "title": f"Ticket Ingestion & Intent Parsing ({provider_label})",
        "status": "COMPLETED",
        "detail": f"Parsed Order ID: '{intent.get('order_id') or 'NONE'}' | Email: {intent.get('customer_email')} | Category: {intent.get('issue_category', 'general').upper()}"
    })

    # STEP 02: Primary Order & Memory Lookup
    memory_info = get_customer_memory(intent.get("customer_email", ""))
    primary_res = get_order(intent.get("order_id", ""))
    traces.append({
        "step": "02",
        "title": "Primary Order & Persistent Memory Lookup",
        "status": "COMPLETED" if primary_res["status"] == "FOUND" else "WARNING",
        "detail": f"get_order('{intent.get('order_id')}') -> {primary_res['status']} | 30d Refunds: {memory_info['refunds_last_30_days']} ({memory_info['risk_flag']})"
    })

    # STEP 03: Failure Simulation & Autonomous Recovery
    order_record = None
    recovered = False
    if primary_res["status"] == "FOUND":
        order_record = primary_res["order"]
        traces.append({
            "step": "03",
            "title": "Failure Drill & Lookup Verification",
            "status": "SKIPPED",
            "detail": "Primary Order ID verified directly in orders.json. Fallback unnecessary."
        })
    else:
        fallback_res = search_by_email(intent.get("customer_email", ""))
        if fallback_res["status"] == "RECOVERED":
            order_record = fallback_res["order"]
            recovered = True
            traces.append({
                "step": "03",
                "title": "Autonomous Failure Recovery (Email Fallback)",
                "status": "RECOVERED",
                "detail": f"Caught OrderNotFound -> Invoked search_by_email('{intent.get('customer_email')}') -> Recovered valid record {order_record['order_id']}."
            })
        else:
            traces.append({
                "step": "03",
                "title": "Autonomous Failure Recovery",
                "status": "FAILED",
                "detail": "Could not locate order by ID or Email. Escalating to manual support queue."
            })
            return {"state": "ESCALATED", "traces": traces}

    # STEP 04: Policy Check & Sandboxed Python Math
    sandbox_out = _run_sandboxed_math(order_record, intent.get("issue_category", "general"))
    traces.append({
        "step": "04",
        "title": "Policy Skill & Sandboxed Python Calculation",
        "status": "COMPLETED" if sandbox_out["eligible"] else "DENIED",
        "detail": f"Loaded refund-policy.SKILL.md | Elapsed: {sandbox_out['days_elapsed']} days (Max 7d) | Eligible: {sandbox_out['eligible']} | Computed Refund: ₹{sandbox_out['total_refund_inr']}"
    })

    if not sandbox_out["eligible"]:
        email_draft = (
            f"Dear {order_record['customer_name']},\n\n"
            f"Thank you for reaching out regarding Order {order_record['order_id']} ({order_record['item']}). "
            f"Per our 7-day return policy window, orders delivered more than 7 days ago (delivered {order_record['delivery_date']}, "
            f"{sandbox_out['days_elapsed']} days elapsed) are ineligible for an automatic monetary refund.\n\n"
            f"However, we would be glad to arrange a complimentary product replacement or store credit exchange. "
            f"Please reply to confirm if you would like us to initiate an exchange.\n\n"
            f"Warm regards,\nCustomer Resolution Desk"
        )
        traces.append({
            "step": "05",
            "title": "Human Approval Gate (Bypassed — Policy Ineligible)",
            "status": "SKIPPED",
            "detail": "process_refund() blocked by 7-day window rule in refund-policy.SKILL.md."
        })
        traces.append({
            "step": "06",
            "title": "Policy Denial & Exchange Offer Generated",
            "status": "COMPLETED",
            "detail": "Closed ticket with policy-cited explanation and exchange alternative."
        })
        return {
            "state": "POLICY_DENIED",
            "traces": traces,
            "order": order_record,
            "memory": memory_info,
            "sandbox": sandbox_out,
            "recovered": recovered,
            "report": {
                "decision": "DECLINED (7-Day Policy Window Exceeded)",
                "refund_issued_inr": 0.0,
                "email_draft": email_draft
            }
        }

    # STEP 05: Compulsory Human-in-the-Loop Approval Gate (Pause)
    traces.append({
        "step": "05",
        "title": "Human-in-the-Loop Approval Gate (PAUSED)",
        "status": "AWAITING_APPROVAL",
        "detail": f"Execution paused before mutating {order_record['order_id']} to REFUNDED. Awaiting human operator signature."
    })

    return {
        "state": "AWAITING_APPROVAL",
        "traces": traces,
        "intent": intent,
        "order": order_record,
        "memory": memory_info,
        "sandbox": sandbox_out,
        "recovered": recovered
    }


def complete_after_approval(payload: dict, approved: bool) -> dict:
    """Step 06: Resumes execution after operator clicks Approve or Reject."""
    order = payload["order"]
    sandbox = payload["sandbox"]
    memory = payload["memory"]
    traces = payload["traces"]

    traces[-1]["status"] = "APPROVED" if approved else "REJECTED"
    traces[-1]["title"] = f"Human-in-the-Loop Gate ({'APPROVED' if approved else 'REJECTED'})"

    if approved:
        exec_res = process_refund(
            order_id=order["order_id"],
            customer_email=order["customer_email"],
            refund_amount_inr=sandbox["total_refund_inr"]
        )
        traces.append({
            "step": "06",
            "title": "Execution, Persistent Memory Update & Executive Report",
            "status": "COMPLETED",
            "detail": f"orders.json updated to REFUNDED | ₹{sandbox['total_refund_inr']} authorized | 30d refund count now {exec_res['updated_30d_refund_count']}."
        })
        email_draft = (
            f"Dear {order['customer_name']},\n\n"
            f"Your refund request for Order {order['order_id']} ({order['item']}) has been approved and processed.\n\n"
            f"Refund Breakdown:\n"
            f"- Net Item Value: ₹{sandbox['net_item_value']}\n"
            f"- Prorated GST: ₹{sandbox['prorated_tax']}\n"
            f"- Shipping Refund: ₹{sandbox['shipping_refund']}\n"
            f"- Total Refund Disbursed: ₹{sandbox['total_refund_inr']}\n\n"
            f"The amount will reflect in your original payment method within 3-5 business days.\n\n"
            f"Warm regards,\nCustomer Resolution Desk"
        )
        decision = "APPROVED & DISBURSED"
        amount = sandbox["total_refund_inr"]
    else:
        traces.append({
            "step": "06",
            "title": "Execution Halted & Escalated to Compliance",
            "status": "REJECTED",
            "detail": f"Operator rejected refund for {order['order_id']} (Risk Flag: {memory['risk_flag']}). No funds disbursed."
        })
        email_draft = (
            f"Dear {order['customer_name']},\n\n"
            f"Thank you for contacting us regarding Order {order['order_id']}. Your claim has been routed to our "
            f"Senior Account Verification team for manual review due to account activity thresholds.\n\n"
            f"A specialist will update you within 24 hours.\n\n"
            f"Warm regards,\nCustomer Resolution Desk"
        )
        decision = "REJECTED BY OPERATOR (FLAGGED FOR AUDIT)"
        amount = 0.0

    return {
        "state": "COMPLETED",
        "traces": traces,
        "order": order,
        "memory": memory,
        "sandbox": sandbox,
        "report": {
            "decision": decision,
            "refund_issued_inr": amount,
            "email_draft": email_draft
        }
    }