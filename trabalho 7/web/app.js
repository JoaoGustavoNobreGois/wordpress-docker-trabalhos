const byId = id => document.getElementById(id);

const ui = {
  form: byId("search-form"),
  settings: byId("settings"),
  topology: byId("topology"),
  origin: byId("origin"),
  resource: byId("resource"),
  algorithm: byId("algorithm"),
  ttl: byId("ttl"),
  seed: byId("seed"),
  feedback: byId("feedback"),
  canvas: byId("graph"),
  timeline: byId("timeline"),
  play: byId("play"),
  previous: byId("previous"),
  next: byId("next"),
  speed: byId("speed"),
  route: byId("route"),
  events: byId("events"),
};

const algorithmHints = {
  flooding: "A consulta se espalha pelos vizinhos.",
  informed_flooding: "A consulta se espalha depois de verificar o cache.",
  random_walk: "Cada nó sorteia um vizinho para continuar.",
  informed_random_walk: "Cada nó verifica o cache antes de sortear um vizinho.",
};
const paint = {
  wire: "#49645a",
  node: "#203e34",
  text: "#ebf5ee",
  request: "#82e0a8",
  reply: "#ffc276",
  origin: "#a6c5ff",
};
const context = ui.canvas.getContext("2d");
const sessions = new Map();
let networks;
let result;
let index = 0;
let motion = 0;
let playing = false;
let frame;
let previousTime;

function feedback(message, error = false) {
  ui.feedback.textContent = message;
  ui.feedback.toggleAttribute("data-error", error);
}

function sessionFor(topology) {
  if (!sessions.has(topology)) {
    sessions.set(topology, crypto.randomUUID());
  }
  return sessions.get(topology);
}

function updateAlgorithm() {
  const algorithm = ui.algorithm.value;
  const randomWalk = algorithm.endsWith("random_walk");
  byId("algorithm-hint").textContent = algorithmHints[algorithm];
  byId("seed-field").hidden = !randomWalk;
  byId("seed-hint").hidden = !randomWalk;
  ui.seed.disabled = !randomWalk;
}

function changeNetwork() {
  const network = networks[ui.topology.value];
  const selectedOrigin = ui.origin.value;
  const nodes = Object.keys(network.resources);
  ui.origin.replaceChildren(...nodes.map(node => new Option(node, node)));
  if (nodes.includes(selectedOrigin)) ui.origin.value = selectedOrigin;
  const resources = new Set(Object.values(network.resources).flat());
  byId("resources").replaceChildren(...Array.from(resources, resource => new Option(resource)));
  byId("graph-title").textContent = network.name;
  byId("network-info").textContent = nodes.length + " nós · " + network.edges.length + " ligações";
  clearPlayback();
}

function point(topology, index, count, width, height) {
  if (topology === "anel") {
    const angle = 2 * Math.PI * index / count - Math.PI / 2;
    return [width * (0.5 + 0.32 * Math.cos(angle)), height * (0.47 + 0.34 * Math.sin(angle))];
  }
  if (topology === "grade") {
    return [width * (0.15 + 0.233 * (index % 4)), height * (0.18 + 0.29 * Math.floor(index / 4))];
  }
  const cluster = Math.floor(index / 4);
  const [offsetX, offsetY] = [[-1, 0], [0, -1], [0, 1], [1, 0]][index % 4];
  return [
    width * (0.17 + 0.33 * cluster) + offsetX * Math.min(width * 0.10, 72),
    height * (0.46 + 0.22 * offsetY),
  ];
}

function edgeKey(a, b) {
  return a < b ? a + "/" + b : b + "/" + a;
}

function line(from, to, color, width) {
  context.beginPath();
  context.moveTo(...from);
  context.lineTo(...to);
  context.lineWidth = width;
  context.strokeStyle = color;
  context.stroke();
}

function circle(x, y, radius, fill, outline) {
  context.beginPath();
  context.arc(x, y, radius, 0, 2 * Math.PI);
  context.fillStyle = fill;
  context.fill();
  if (outline) {
    context.strokeStyle = outline;
    context.lineWidth = 2;
    context.stroke();
  }
}

function draw() {
  const topology = ui.topology.value;
  const network = networks?.[topology];
  if (!network) return;

  const { clientWidth: width, clientHeight: height } = ui.canvas;
  const scale = window.devicePixelRatio || 1;
  const pixelWidth = Math.round(width * scale);
  const pixelHeight = Math.round(height * scale);
  if (ui.canvas.width !== pixelWidth || ui.canvas.height !== pixelHeight) {
    ui.canvas.width = pixelWidth;
    ui.canvas.height = pixelHeight;
  }
  context.setTransform(scale, 0, 0, scale, 0, 0);
  context.clearRect(0, 0, width, height);

  const nodes = Object.keys(network.resources).sort();
  const points = new Map(nodes.map((node, index) => [node, point(topology, index, nodes.length, width, height)]));
  const trails = new Map();
  const reached = new Set();
  const events = result?.steps ?? [];
  const inTransit = playing || motion > 0;
  const active = inTransit ? events[index] : events[index - 1];
  const complete = result && index === events.length;
  for (const event of events.slice(0, index)) {
    trails.set(edgeKey(event.sender, event.recipient), event.kind);
    reached.add(event.sender);
    reached.add(event.recipient);
  }

  for (const [from, to] of network.edges) {
    const trail = trails.get(edgeKey(from, to));
    line(points.get(from), points.get(to), trail ? paint[trail] : paint.wire, trail ? 2.3 : 1.3);
  }
  if (active && inTransit) {
    line(points.get(active.sender), points.get(active.recipient), paint[active.kind], 3);
  }

  const radius = width < 480 ? 15 : 20;
  context.textAlign = "center";
  context.textBaseline = "middle";
  for (const node of nodes) {
    const [x, y] = points.get(node);
    let outline = paint.wire;
    if (reached.has(node)) outline = paint.request;
    if (complete && result.owner === node) outline = paint.reply;
    if (node === ui.origin.value) outline = paint.origin;
    circle(x, y, radius, paint.node, outline);
    context.font = (width < 480 ? "600 10px" : "600 12px") + " monospace";
    context.fillStyle = paint.text;
    context.fillText(node, x, y);
    context.font = (width < 480 ? "9px" : "11px") + " monospace";
    context.fillStyle = "#aec6b8";
    context.fillText(network.resources[node].join(", "), x, y + radius + 10);
  }

  if (active) {
    const [fromX, fromY] = points.get(active.sender);
    const [toX, toY] = points.get(active.recipient);
    const distance = Math.hypot(toX - fromX, toY - fromY);
    const inset = Math.min((radius + 5) / distance, 1 / 3);
    const progress = inTransit ? motion : 1;
    const position = inset + progress * (1 - 2 * inset);
    const x = fromX + (toX - fromX) * position;
    const y = fromY + (toY - fromY) * position;
    circle(x, y, 5, paint[active.kind], paint.node);
  }
}

function stop() {
  cancelAnimationFrame(frame);
  playing = false;
  previousTime = undefined;
}

function setPosition(nextIndex) {
  stop();
  index = nextIndex;
  motion = 0;
  renderPosition();
}

function clearPlayback() {
  result = undefined;
  feedback("");
  setPosition(0);
}

function status(message, outcome = "") {
  const element = byId("result-status");
  if (element.textContent !== message) element.textContent = message;
  element.dataset.outcome = outcome;
}

function renderPosition() {
  const events = result?.steps ?? [];
  const activeLabel = result?.events[playing || motion > 0 ? index : index - 1];
  ui.timeline.max = events.length;
  ui.timeline.value = index;
  ui.timeline.disabled = events.length === 0;
  ui.previous.disabled = index === 0;
  ui.next.disabled = index >= events.length;
  ui.play.disabled = events.length === 0;
  ui.play.textContent = playing ? "Pausar" : index === events.length && events.length ? "Repetir" : "Reproduzir";
  byId("position").textContent = index + " / " + events.length;
  const emptyCaption = result && !events.length ? "Busca concluída sem mensagens" : "Aguardando o primeiro envio";
  byId("current-step").textContent = activeLabel ?? (result ? emptyCaption : "Aguardando uma busca");

  const spent = events.slice(0, index);
  const requestCount = spent.filter(event => event.kind === "request").length;
  const nodes = new Set(result ? [ui.origin.value] : []);
  for (const event of spent) {
    nodes.add(event.sender);
    nodes.add(event.recipient);
  }
  byId("requests").textContent = requestCount;
  byId("replies").textContent = spent.length - requestCount;
  byId("involved").textContent = nodes.size;

  ui.events.replaceChildren(...spent.map((event, eventIndex) => {
    const li = document.createElement("li");
    li.dataset.kind = event.kind;
    li.textContent = result.events[eventIndex];
    return li;
  }));
  ui.events.scrollTop = ui.events.scrollHeight;
  byId("empty-history").hidden = spent.length > 0;
  byId("empty-history").textContent = result && !events.length
    ? "Esta busca terminou sem enviar mensagens."
    : "Cada envio vai aparecer aqui durante a simulação.";

  ui.route.hidden = true;
  if (!result) {
    status("Aguardando uma busca.");
  } else if (index < events.length) {
    status("Simulação em andamento.");
  } else if (result.owner) {
    status("Encontrado em " + result.owner + (result.cache_hit ? " pelo cache." : "."), "success");
    ui.route.hidden = false;
    ui.route.textContent = "Caminho até quem respondeu · " + result.route.join(" → ");
  } else {
    status("Recurso não encontrado.", "missing");
  }
  draw();
}

function tick(time) {
  const duration = 680 / Number(ui.speed.value);
  motion += Math.min(time - (previousTime ?? time), 80) / duration;
  previousTime = time;
  if (motion >= 1) {
    index++;
    motion = 0;
    if (index === result.steps.length) stop();
    renderPosition();
  } else {
    draw();
  }
  if (playing) frame = requestAnimationFrame(tick);
}

function play() {
  if (index === result.steps.length) {
    index = 0;
    motion = 0;
  }
  playing = true;
  renderPosition();
  frame = requestAnimationFrame(tick);
}

ui.play.addEventListener("click", () => {
  if (playing) {
    stop();
    renderPosition();
  } else {
    play();
  }
});
ui.previous.addEventListener("click", () => setPosition(index - 1));
ui.next.addEventListener("click", () => setPosition(index + 1));
ui.timeline.addEventListener("input", () => setPosition(Number(ui.timeline.value)));
ui.topology.addEventListener("change", changeNetwork);
ui.origin.addEventListener("change", clearPlayback);
ui.resource.addEventListener("input", clearPlayback);
ui.algorithm.addEventListener("change", () => {
  updateAlgorithm();
  clearPlayback();
});
ui.ttl.addEventListener("input", clearPlayback);
ui.seed.addEventListener("input", clearPlayback);
byId("clear-cache").addEventListener("click", () => {
  sessions.delete(ui.topology.value);
  clearPlayback();
  feedback("Cache desta rede limpo.");
});

ui.form.addEventListener("submit", async event => {
  event.preventDefault();
  const resource = ui.resource.value.trim();
  if (!resource) {
    feedback("Digite o identificador de um recurso.", true);
    ui.resource.focus();
    return;
  }
  const seed = ui.seed.disabled ? null : ui.seed.valueAsNumber;
  if (!Number.isNaN(seed) && seed !== null && !Number.isSafeInteger(seed)) {
    feedback("Escolha uma semente inteira dentro do intervalo aceito pelo navegador.", true);
    ui.seed.focus();
    return;
  }
  const topology = ui.topology.value;
  ui.settings.disabled = true;
  clearPlayback();
  feedback("Executando a busca…");
  try {
    const response = await fetch("api/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        topology,
        session: sessionFor(topology),
        origin: ui.origin.value,
        resource,
        algorithm: ui.algorithm.value,
        ttl: ui.ttl.valueAsNumber,
        seed: Number.isNaN(seed) ? null : seed,
      }),
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error);
    result = data;
    feedback("");
    if (result.steps.length && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
      play();
    } else {
      renderPosition();
    }
  } catch (error) {
    feedback("Falha na busca. " + error.message, true);
  } finally {
    ui.settings.disabled = false;
  }
});

new ResizeObserver(draw).observe(ui.canvas);
updateAlgorithm();

try {
  const response = await fetch("api/networks");
  if (!response.ok) throw new Error("Falha ao carregar a rede.");
  networks = await response.json();
  ui.topology.replaceChildren(...Object.entries(networks).map(([key, network]) => new Option(network.name, key)));
  changeNetwork();
  ui.settings.disabled = false;
} catch {
  byId("network-info").textContent = "Topologias indisponíveis.";
  feedback("Inicie o servidor com python3 web.py e recarregue a página.", true);
}
