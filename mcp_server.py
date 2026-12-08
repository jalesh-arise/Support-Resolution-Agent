import json
from pathlib import Path
from typing import Dict, Any

BASE_DIR = Path(__file__).parent
ORDERS_FILE = BASE_DIR / "data" / "orders.json"
MEMORY_FILE = BASE_DIR / "data" / "customer_memory.json"
SKILL_FILE = BASE_DIR / "skills" / "refund-policy.SKILL.md"


def load_skill() -> str:
    return SKILL_FILE.read_text(encoding="utf-8")


def _read_orders() -> list:
    return json.loads(ORDERS_FILE.read_text(encoding="utf-8"))


def _write_orders(orders: list) -> None:
    ORDERS_FILE.write_text(json.dumps(orders, indent=2), encoding="utf-8")


def _read_memory() -> dict:
    return json.loads(MEMORY_FILE.read_text(encoding="utf-8"))


def _write_memory(memory: dict) -> None:
    MEMORY_FILE.write_text(json.dumps(memory, indent=2), encoding="utf-8")


def get_order(order_id: str) -> Dict[str, Any]:
    """MCP Tool: Primary lookup in orders.json by Order ID."""
    orders = _read_orders()
    clean_id = order_id.strip().upper().lstrip("#")
    for order in orders:
        if order["order_id"].upper() == clean_id:
            return {"status": "FOUND", "order": order}
    return {"status": "OrderNotFound", "error": f"No record found for Order ID '{order_id}'."}


def search_by_email(customer_email: str) -> Dict[str, Any]:
    """MCP Tool: Fallback recovery lookup by customer email."""
    orders = _read_orders()
    matches = [o for o in orders if o["customer_email"].lower() == customer_email.strip().lower()]
    if not matches:
        return {"status": "EmailNotFound", "error": f"No orders associated with {customer_email}"}
    return {"status": "RECOVERED", "order": matches[-1]}


def get_customer_memory(customer_email: str) -> Dict[str, Any]:
    """Persistent Memory Tool: Check 30-day refund history and fraud risk."""
    memory = _read_memory()
    record = memory.get(customer_email.strip().lower(), {
        "refunds_last_30_days": 0,
        "risk_level": "LOW",
        "history": []
    })
    risk_flag = "HIGH RISK" if record["refunds_last_30_days"] >= 3 else "LOW RISK"
    return {
        "customer_email": customer_email,
        "refunds_last_30_days": record["refunds_last_30_days"],
        "risk_flag": risk_flag,
        "history": record["history"]
    }


def process_refund(order_id: str, customer_email: str, refund_amount_inr: float) -> Dict[str, Any]:
    """Compulsory Gated MCP Tool: Mutates orders.json to REFUNDED and updates customer_memory.json."""
    orders = _read_orders()
    updated_order = None
    for order in orders:
        if order["order_id"].upper() == order_id.upper():
            order["status"] = "REFUNDED"
            order["refunded_amount_inr"] = refund_amount_inr
            updated_order = order
            break
    if not updated_order:
        return {"status": "ERROR", "message": "Order not found during execution."}

    _write_orders(orders)

    memory = _read_memory()
    email_key = customer_email.strip().lower()
    if email_key not in memory:
        memory[email_key] = {"refunds_last_30_days": 0, "risk_level": "LOW", "history": []}
    memory[email_key]["refunds_last_30_days"] += 1
    memory[email_key]["history"].append(order_id)
    memory[email_key]["risk_level"] = "HIGH" if memory[email_key]["refunds_last_30_days"] >= 3 else "LOW"
    _write_memory(memory)

    return {
        "status": "REFUNDED",
        "order_id": order_id,
        "refunded_amount_inr": refund_amount_inr,
        "updated_30d_refund_count": memory[email_key]["refunds_last_30_days"]
    }