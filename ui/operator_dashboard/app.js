const roleSelect = document.getElementById("roleSelect");
const ackButton = document.getElementById("ackButton");
const ackHint = document.getElementById("ackHint");

function setAckEnabled() {
  const role = roleSelect.value;
  ackButton.disabled = role !== "operator";
  ackHint.textContent =
    role === "operator"
      ? "Operator mode: acknowledgements allowed."
      : "Read-only mode: acknowledgements disabled.";
}

roleSelect.addEventListener("change", setAckEnabled);
setAckEnabled();

async function fetchJson(url) {
  const res = await fetch(url);
  if (!res.ok) {
    return {};
  }
  return await res.json();
}

function renderOverview(data) {
  const modules = (data.system_overview || []).map((m) => m.name).join(", ");
  return [
    `Modules: ${modules || "unknown"}`,
    `Labels: ${(data.labels || []).join(", ")}`,
  ].join("\n");
}

function renderRelease(data) {
  if (!data.release) return "Release status unavailable.";
  return JSON.stringify(data.release, null, 2);
}

function renderHealth(data) {
  if (!data.health) return "Health report unavailable.";
  return JSON.stringify(data.health, null, 2);
}

function renderAdvisory(data) {
  return JSON.stringify(data.advisory_summary || {}, null, 2);
}

function renderRobot(data) {
  return JSON.stringify(data, null, 2);
}

function renderFleet(data) {
  return JSON.stringify(data, null, 2);
}

function renderGovernance(data) {
  return JSON.stringify(data, null, 2);
}

function renderDocumentation(data) {
  return JSON.stringify(data, null, 2);
}

async function refresh() {
  const overview = await fetchJson("/api/overview");
  document.getElementById("overviewContent").textContent = renderOverview(overview);
  document.getElementById("releaseContent").textContent = renderRelease(overview);
  document.getElementById("healthContent").textContent = renderHealth(overview);
  document.getElementById("advisoryContent").textContent = renderAdvisory(overview);

  const robot = await fetchJson("/api/robot");
  document.getElementById("robotContent").textContent = renderRobot(robot);

  const fleet = await fetchJson("/api/fleet");
  document.getElementById("fleetContent").textContent = renderFleet(fleet);

  const gov = await fetchJson("/api/governance");
  document.getElementById("governanceContent").textContent = renderGovernance(gov);

  const docs = await fetchJson("/api/documentation");
  document.getElementById("documentationContent").textContent = renderDocumentation(docs);
}

async function submitAck() {
  const actionType = document.getElementById("ackAction").value.trim();
  const note = document.getElementById("ackNote").value.trim();
  if (!actionType) {
    ackHint.textContent = "Action type required.";
    return;
  }
  const res = await fetch("/api/acknowledge", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action_type: actionType, note: note || null }),
  });
  const data = await res.json();
  ackHint.textContent = res.ok ? "Acknowledgement submitted." : JSON.stringify(data);
}

ackButton.addEventListener("click", submitAck);
refresh();
setInterval(refresh, 10000);
