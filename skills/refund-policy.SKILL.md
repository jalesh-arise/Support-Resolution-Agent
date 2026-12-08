---
name: refund-policy
description: Standard operating procedure for customer refund verification, failure recovery, sandboxed calculation, and human-in-the-loop approval.
---

# Customer Support Refund Policy & Execution Rules

## 1. Lookup & Failure Recovery
- Extract `order_id`, `customer_email`, and `issue_category` (`damaged`, `late`, or `general`) from the ticket.
- Call `get_order(order_id)` first and query `customer_memory.json` for `customer_email`.
- **Fallback Rule**: If `get_order` returns `OrderNotFound` (e.g., typo in Order ID), immediately invoke `search_by_email(customer_email)` to recover the valid order record without human intervention.

## 2. Eligibility Rules
- **Return Window**: Refunds are strictly eligible only if `(current_date - delivery_date) <= 7 days`.
- **Expired Window**: If delivered > 7 days ago, do NOT call `process_refund`. Politely decline citing the 7-day policy window and offer a product exchange.

## 3. Sandboxed Refund Calculation (Mandatory Python Execution)
- Never compute math manually in LLM text. Always execute Python code in the sandbox:
  `prorated_tax = round(tax_inr * ((subtotal_inr - discount_inr) / subtotal_inr), 2)`
  `shipping_refund = shipping_inr if issue_category == "damaged" else 0`
  `refundable_amount = round((subtotal_inr - discount_inr) + prorated_tax + shipping_refund, 2)`

## 4. Risk Assessment & Compulsory Human Approval Gate
- If `refunds_last_30_days >= 3` in `customer_memory.json`, flag the ticket as **HIGH RISK (Repeat Refund Abuse Flag)**.
- **Compulsory Gate**: Before mutating `orders.json` to `REFUNDED`, pause execution and present Order ID, Customer Email, Risk Flag, and Exact INR Refund Figure for explicit human approval.