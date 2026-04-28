const targetInput = document.querySelector("#target");
const analyzeButton = document.querySelector("#analyze");
const summaryEl = document.querySelector("#summary");
const graphEl = document.querySelector("#graph");
const hotspotsEl = document.querySelector("#hotspots");
const findingsEl = document.querySelector("#findings");
const duplicatesEl = document.querySelector("#duplicates");
const reportEl = document.querySelector("#report");

targetInput.value = "fixtures/sample-risky";

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  })[ch]);
}

function metric(label, value) {
  return `<div class="metric"><span>${esc(label)}</span><strong>${esc(value)}</strong></div>`;
}

function renderGraph(report) {
  const nodes = report.hotspots.slice(0, 11);
  const width = 920;
  const height = 430;
  const cx = width / 2;
  const cy = height / 2;
  const radius = 158;
  const positions = {"(root)": {x: cx, y: 42, name: "root", score: 0}};
  nodes.forEach((node, index) => {
    const angle = (Math.PI * 2 * index / Math.max(nodes.length, 1)) - Math.PI / 2;
    positions[node.id] = {
      x: cx + Math.cos(angle) * radius,
      y: cy + Math.sin(angle) * radius,
      name: node.name,
      score: node.score,
      install: node.has_install_script
    };
  });
  const hotspotIds = new Set(nodes.map((n) => n.id));
  const edges = report.edges.filter((edge) => hotspotIds.has(edge.target) && (hotspotIds.has(edge.source) || edge.source === "(root)")).slice(0, 28);
  const edgeMarkup = edges.map((edge) => {
    const a = positions[edge.source] || positions["(root)"];
    const b = positions[edge.target];
    if (!a || !b) return "";
    return `<line class="edge" x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}" />`;
  }).join("");
  const nodeMarkup = Object.entries(positions).map(([id, node]) => `
    <g class="node ${node.score > 8 || node.install ? "hot" : ""}" transform="translate(${node.x},${node.y})">
      <circle r="${id === "(root)" ? 22 : Math.min(25, 12 + node.score / 2)}"></circle>
      <text text-anchor="middle" y="${id === "(root)" ? 39 : 42}">${esc(node.name).slice(0, 18)}</text>
    </g>
  `).join("");
  graphEl.innerHTML = edgeMarkup + nodeMarkup;
}

function render(report) {
  if (report.error) {
    summaryEl.innerHTML = metric("Error", report.error);
    graphEl.innerHTML = "";
    hotspotsEl.innerHTML = "";
    findingsEl.innerHTML = "";
    duplicatesEl.innerHTML = "";
    return;
  }
  summaryEl.innerHTML = [
    metric("Risk", `${report.risk_score}/100`),
    metric("Classification", report.classification),
    metric("Packages", report.node_count),
    metric("Edges", report.edge_count),
    metric("Findings", report.finding_count)
  ].join("");
  renderGraph(report);
  hotspotsEl.innerHTML = report.hotspots.slice(0, 8).map((item) => `
    <article class="hotspot">
      <span class="tag">score ${esc(item.score)}</span>
      <h3>${esc(item.name)}@${esc(item.version)}</h3>
      <p><code>${esc(item.id)}</code></p>
      <p>Fan-in ${esc(item.fan_in)} · descendants ${esc(item.descendants)} · depth ${esc(item.depth)}</p>
    </article>
  `).join("");
  findingsEl.innerHTML = report.findings.length ? report.findings.map((item) => `
    <article class="finding">
      <span class="tag ${esc(item.severity)}">${esc(item.severity)}</span>
      <h3>${esc(item.title)}</h3>
      <p><strong>Location:</strong> <code>${esc(item.location)}</code></p>
      <p><strong>Confidence:</strong> ${esc(item.confidence)}</p>
      <p>${esc(item.explanation)}</p>
      <p><strong>Fix:</strong> ${esc(item.recommended_fix)}</p>
    </article>
  `).join("") : "<p>No graph-level issues found by current rules.</p>";
  const duplicates = Object.entries(report.duplicate_groups || {});
  duplicatesEl.innerHTML = duplicates.length ? duplicates.map(([name, versions]) => `
    <article class="duplicate">
      <h3>${esc(name)}</h3>
      <p>${versions.map(esc).join(", ")}</p>
    </article>
  `).join("") : "<p>No duplicate package versions detected.</p>";
  reportEl.href = `/api/report.md?target=${encodeURIComponent(targetInput.value)}`;
}

async function analyze() {
  analyzeButton.disabled = true;
  analyzeButton.textContent = "Analyzing...";
  try {
    const response = await fetch(`/api/analyze?target=${encodeURIComponent(targetInput.value)}`);
    render(await response.json());
  } finally {
    analyzeButton.disabled = false;
    analyzeButton.textContent = "Analyze";
  }
}

analyzeButton.addEventListener("click", analyze);
targetInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter") analyze();
});
analyze();
