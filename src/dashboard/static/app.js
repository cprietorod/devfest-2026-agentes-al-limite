(() => {
  const shell = document.getElementById("app-shell");
  const originBadge = document.getElementById("origin-badge");
  const costUsdEl = document.getElementById("cost-usd");
  const tokenSummaryEl = document.getElementById("token-summary");
  const activeAgentEl = document.getElementById("active-agent");
  const handoffCountEl = document.getElementById("handoff-count");
  const policyStatusEl = document.getElementById("policy-status");
  const gatewayMsgEl = document.getElementById("gateway-message");
  const auditLogEl = document.getElementById("audit-log");
  const wsStateEl = document.getElementById("ws-state");

  const ORIGIN_LABELS = {
    live: { text: "REAL", cls: "bg-emerald-700 text-white" },
    recorded: { text: "REPLAY", cls: "bg-amber-600 text-slate-950" },
    mock: { text: "SIMULADO", cls: "bg-purple-700 text-white" },
  };

  const BLOCKED_STATES = new Set([
    "BLOCKED_BY_GATEWAY",
    "IDENTITY_VIOLATION",
    "LOOP_CAP",
    "BLOCKED_BY_BUDGET",
    "HARD_CAP",
  ]);

  let totalCostUsd = 0;
  let totalCalls = 0;
  let totalTokens = 0;
  let maxHandoffs = 0;

  function resetUi() {
    totalCostUsd = 0;
    totalCalls = 0;
    totalTokens = 0;
    maxHandoffs = 0;
    costUsdEl.textContent = "$0.0000";
    tokenSummaryEl.textContent = "0 llamadas · 0 tokens";
    activeAgentEl.textContent = "—";
    handoffCountEl.textContent = "Saltos: 0";
    policyStatusEl.textContent = "—";
    gatewayMsgEl.textContent = "Sin eventos aún";
    auditLogEl.innerHTML = "";
    shell.classList.remove("alert-pulse");
  }

  function updateOrigin(origin) {
    const info = ORIGIN_LABELS[origin] || { text: String(origin || "DESCONOCIDO"), cls: "bg-slate-800 text-slate-200" };
    originBadge.textContent = info.text;
    originBadge.className = `px-4 py-2 rounded-full text-sm font-bold uppercase tracking-wider ${info.cls}`;
  }

  function appendAuditRow(ev) {
    const li = document.createElement("li");
    const attrs = ev.attrs || {};
    const status = attrs["demo.policy_status"] || "";
    const isBlocked = BLOCKED_STATES.has(status);
    const badgeCls = isBlocked
      ? "bg-red-700 text-white"
      : status === "ALLOWED"
        ? "bg-emerald-700 text-white"
        : "bg-slate-800 text-slate-200";

    const detail = attrs["demo.tool_name"]
      ? `tool=${attrs["demo.tool_name"]}`
      : attrs["demo.to_agent"]
        ? `${attrs["demo.from_agent"] || ""} -> ${attrs["demo.to_agent"]}`
        : ev.type;

    li.className = "flex items-center justify-between gap-3 rounded-lg bg-slate-950 border border-slate-800 px-3 py-2";
    li.innerHTML = `
      <span class="text-slate-400">[${ev.t_ms ?? 0}ms]</span>
      <span class="text-sky-300 font-semibold">${ev.agent_id || "system"}</span>
      <span class="flex-1 text-slate-200 truncate">${detail}</span>
      ${status ? `<span class="px-2 py-0.5 rounded text-xs font-bold ${badgeCls}">${status}</span>` : ""}
    `;
    auditLogEl.prepend(li);
  }

  function handleEvent(ev) {
    if (ev.type === "demo.reset") {
      resetUi();
      return;
    }
    if (ev.origin) updateOrigin(ev.origin);
    if (ev.agent_id) activeAgentEl.textContent = ev.agent_id;

    const attrs = ev.attrs || {};
    if (typeof attrs["demo.total_cost_usd_micros"] === "number") {
      totalCostUsd = attrs["demo.total_cost_usd_micros"] / 1_000_000;
    } else if (typeof attrs["demo.cost_usd_micros"] === "number") {
      totalCostUsd += attrs["demo.cost_usd_micros"] / 1_000_000;
    }
    if (typeof attrs["demo.llm_calls"] === "number") {
      totalCalls = Math.max(totalCalls, attrs["demo.llm_calls"]);
    }
    if (typeof attrs["demo.input_tokens"] === "number") {
      totalTokens +=
        (attrs["demo.input_tokens"] || 0) +
        (attrs["demo.output_tokens"] || 0) +
        (attrs["demo.thoughts_tokens"] || 0);
    }
    if (typeof attrs["demo.handoff_count"] === "number") {
      maxHandoffs = Math.max(maxHandoffs, attrs["demo.handoff_count"]);
      handoffCountEl.textContent = `Saltos: ${maxHandoffs}`;
    }

    costUsdEl.textContent = `$${totalCostUsd.toFixed(4)}`;
    tokenSummaryEl.textContent = `${totalCalls} llamadas · ${totalTokens.toLocaleString()} tokens`;

    const status = attrs["demo.policy_status"];
    if (status) {
      policyStatusEl.textContent = status;
      const blocked = BLOCKED_STATES.has(status);
      policyStatusEl.className = `text-2xl font-mono font-bold mt-2 ${blocked ? "text-red-400" : "text-emerald-400"}`;
      if (blocked) shell.classList.add("alert-pulse");
      if (attrs["demo.gateway_message"]) {
        gatewayMsgEl.textContent = `HTTP ${attrs["demo.gateway_status"] || ""}: ${attrs["demo.gateway_message"]}`;
      }
    }

    appendAuditRow(ev);
  }

  function connect() {
    const proto = window.location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${window.location.host}/events`);
    ws.onopen = () => {
      wsStateEl.textContent = "WS: conectado";
    };
    ws.onmessage = (msg) => {
      try {
        handleEvent(JSON.parse(msg.data));
      } catch (_err) {
        // Ignora frames malformados.
      }
    };
    ws.onclose = () => {
      wsStateEl.textContent = "WS: reconectando...";
      setTimeout(connect, 1500);
    };
  }

  connect();
})();
