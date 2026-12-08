# The Support Resolution Ledger — Autonomous Customer Support Agent

**Code Relay 5.0 (IIT Bhubaneswar) • TrueFoundry Web2 Agentic AI Track**  
**Submission Tier:** Working Prototype (+10 Bonus Rubric Points) • **Harness:** TrueForge-Compatible Agentic Architecture[cite: 1]

---

## 1. Overview
Customer support teams spend significant time manually reading refund tickets, verifying order databases, checking 7-day return windows, computing prorated GST/shipping deductions, and guarding against repeat refund abuse[cite: 1]. 

**The Support Resolution Ledger** automates this entire pipeline across **6 deterministic steps** using local JSON MCP tools, a codified policy skill (`refund-policy.SKILL.md`), sandboxed Python arithmetic, cross-run customer memory, and a **compulsory Human-in-the-Loop approval gate** before any irreversible database mutation or payout occurs[cite: 1, 2].

---

## 2. Four Core TrueForge Pillars Implemented

| Pillar | Implementation in Prototype | Failure Mode Prevented |
| :--- | :--- | :--- |
| **01. Compulsory Tool Approval** | Execution pauses at **Step 05** before `process_refund()` mutates `orders.json` to `REFUNDED`[cite: 2, 3]. | Prevents unauthorized or hallucinated financial payouts[cite: 3]. |
| **02. MCP Tools & `SKILL.md`** | `mcp_server.py` exposes `get_order`, `search_by_email`, `get_customer_memory`, and `process_refund`, governed by `skills/refund-policy.SKILL.md`[cite: 2, 3]. | Eliminates policy guessing and unstructured data access[cite: 3]. |
| **03. Sandboxed Code Execution** | `agent_engine.py` executes isolated Python math to check `(current_date - delivery_date) <= 7` and compute prorated tax/shipping refunds[cite: 3]. | Eliminates LLM date-subtraction and arithmetic errors[cite: 3]. |
| **04. Persistent Memory** | `data/customer_memory.json` tracks 30-day refund frequency and flags users with `>= 3` refunds as **HIGH RISK**[cite: 2, 3]. | Prevents repeat refund abusers from appearing as first-time claimants[cite: 3]. |

---

## 3. End-to-End 6-Step Workflow

1. **Ticket Ingestion & Intent Parsing:** Extracts `order_id`, `customer_email`, and `issue_category` (`damaged` / `late` / `general`) using Groq (`llama-3.3-70b-versatile`) or xAI Grok with a deterministic fallback parser[cite: 1, 2].
2. **Primary Order & Memory Lookup:** Queries `get_order(order_id)` and checks 30-day refund history in `customer_memory.json`[cite: 2].
3. **Autonomous Failure Recovery:** Catches `OrderNotFound` (e.g., typo `#ORD-1099`) and automatically recovers the valid record via `search_by_email(customer_email)`[cite: 2, 3].
4. **Policy Check & Sandboxed Python Math:** Validates the 7-day return window from `refund-policy.SKILL.md` and computes the exact INR refund figure[cite: 2, 3].
5. **Human-in-the-Loop Approval Gate:** Pauses execution and presents order facts, risk flag, and Python math receipt for explicit operator approval or rejection[cite: 2, 3].
6. **Execution, Memory Update & Report:** Upon approval, marks order as `REFUNDED`, increments 30-day refund count, drafts customer email, and generates an audit-ready resolution report[cite: 2].

---

## 4. Local Setup & Run Instructions

```bash
# 1. Clone the repository
git clone [https://github.com/jalesh-arise/Support-Resolution-Agent.git](https://github.com/jalesh-arise/Support-Resolution-Agent.git)
cd Support-Resolution-Agent

# 2. Install dependencies
pip install -r requirements.txt

# 3. Configure environment variables
cp .env.example .env
# Add your free Groq (gsk_...) or xAI Grok API key inside .env

# 4. Launch the server
python -m uvicorn app:app --reload