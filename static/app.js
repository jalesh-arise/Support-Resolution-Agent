const PRESETS = {
  happy: `Hi Support,\nMy Wireless Headphones (Order ORD-1042) arrived with a damaged earcup hinge. Please process a full refund to my account (aarav.sharma@example.com).`,
  typo: `Hello team,\nI ordered a Brass Fountain Pen under #ORD-1099 and want to return it for a refund. My email is meera.nair@example.com.`,
  abuse: `Hi,\nThe USB-C Multiport Hub (ORD-1088) isn't what I expected. Need an immediate refund. Email: rohan.das@example.com`,
  expired: `Hello,\nI want a refund for my Mechanical Keyboard (ORD-1055) ordered last month. Email: priya.verma@example.com`
};

let currentSessionPayload = null;

const ticketInput = document.getElementById('ticketInput');
const runAgentBtn = document.getElementById('runAgentBtn');
const emptyState = document.getElementById('emptyState');
const traceList = document.getElementById('traceList');
const sandboxCard = document.getElementById('sandboxCard');
const sandboxCode = document.getElementById('sandboxCode');
const approvalGateCard = document.getElementById('approvalGateCard');
const riskBadge = document.getElementById('riskBadge');
const gateSummaryGrid = document.getElementById('gateSummaryGrid');
const reportCard = document.getElementById('reportCard');
const finalDecisionStamp = document.getElementById('finalDecisionStamp');
const reportMetrics = document.getElementById('reportMetrics');
const draftEmailText = document.getElementById('draftEmailText');

document.querySelectorAll('.preset-btn').forEach(btn => {
  btn.addEventListener('click', () => {
    ticketInput.value = PRESETS[btn.dataset.preset];
  });
});

// Load Happy Path by default
ticketInput.value = PRESETS.happy;

function renderTraces(traces) {
  traceList.classList.remove('hidden');
  traceList.innerHTML = traces.map(t => `
    <div class="trace-item status-${t.status}">
      <div class="trace-top">
        <span>STEP ${t.step} // ${t.title}</span>
        <span>[${t.status}]</span>
      </div>
      <div class="trace-detail">${t.detail}</div>
    </div>
  `).join('');
}

function renderReport(data) {
  reportCard.classList.remove('hidden');
  const isRejected = data.report.decision.includes('DECLINED') || data.report.decision.includes('REJECTED');
  finalDecisionStamp.textContent = data.report.decision;
  finalDecisionStamp.className = isRejected ? 'decision-stamp rejected' : 'decision-stamp';
  reportMetrics.innerHTML = `
    <div><strong>Order ID:</strong> ${data.order.order_id} (${data.order.item})</div>
    <div><strong>Authorized Disbursement:</strong> ₹${data.report.refund_issued_inr}</div>
  `;
  draftEmailText.textContent = data.report.email_draft;
}

runAgentBtn.addEventListener('click', async () => {
  const text = ticketInput.value.trim();
  if (!text) return;

  runAgentBtn.disabled = true;
  runAgentBtn.textContent = 'Running 6-Step Audit...';
  emptyState.classList.add('hidden');
  approvalGateCard.classList.add('hidden');
  reportCard.classList.add('hidden');
  sandboxCard.classList.add('hidden');

  try {
    const res = await fetch('/api/run-ticket', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ ticket_text: text })
    });
    const data = await res.json();
    currentSessionPayload = data;

    renderTraces(data.traces);

    if (data.sandbox) {
      sandboxCard.classList.remove('hidden');
      sandboxCode.textContent = data.sandbox.code + `\n\n# OUTPUT -> eligible: ${data.sandbox.eligible} | total_refund_inr: ₹${data.sandbox.total_refund_inr}`;
    }

    if (data.state === 'AWAITING_APPROVAL') {
      approvalGateCard.classList.remove('hidden');
      const isHighRisk = data.memory.risk_flag === 'HIGH RISK';
      riskBadge.textContent = `${data.memory.risk_flag} (${data.memory.refunds_last_30_days} prior refunds)`;
      riskBadge.className = isHighRisk ? 'risk-badge high' : 'risk-badge';

      gateSummaryGrid.innerHTML = `
        <div><strong>Order ID:</strong> ${data.order.order_id} ${data.recovered ? '(Recovered)' : ''}</div>
        <div><strong>Customer:</strong> ${data.order.customer_name}</div>
        <div><strong>Item:</strong> ${data.order.item}</div>
        <div><strong>Delivery Date:</strong> ${data.order.delivery_date} (${data.sandbox.days_elapsed}d ago)</div>
        <div><strong>Net + Tax:</strong> ₹${data.sandbox.net_item_value} + ₹${data.sandbox.prorated_tax}</div>
        <div><strong>Exact Refund:</strong> ₹${data.sandbox.total_refund_inr}</div>
      `;
    } else if (data.state === 'POLICY_DENIED') {
      renderReport(data);
    }
  } finally {
    runAgentBtn.disabled = false;
    runAgentBtn.textContent = 'Initiate 6-Step Agent Audit →';
  }
});

async function handleGateDecision(approved) {
  if (!currentSessionPayload) return;
  document.getElementById('approveBtn').disabled = true;
  document.getElementById('rejectBtn').disabled = true;

  try {
    const res = await fetch('/api/resolve-gate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        session_payload: currentSessionPayload,
        approved: approved
      })
    });
    const finalData = await res.json();
    approvalGateCard.classList.add('hidden');
    renderTraces(finalData.traces);
    renderReport(finalData);
  } finally {
    document.getElementById('approveBtn').disabled = false;
    document.getElementById('rejectBtn').disabled = false;
  }
}

document.getElementById('approveBtn').addEventListener('click', () => handleGateDecision(true));
document.getElementById('rejectBtn').addEventListener('click', () => handleGateDecision(false));