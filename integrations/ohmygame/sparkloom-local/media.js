// Adaptador de OhMyGame para Sparkloom: traduce sus peticiones a `sparkloom servir` (127.0.0.1:8765), que genera con los
// modelos locales del usuario. Sin claves ni red externa: todo queda en el PC.
const BASE = "http://127.0.0.1:8765";

async function submit(kind, input, host) {
  const body = {
    kind,
    model: input.model,
    prompt: input.prompt || "",
    references: input.references || [],
    operation: input.operation,
    targetPolycount: input.targetPolycount,
    durationSeconds: input.durationSeconds,
    loop: input.loop,
    transparentBackground: input.transparentBackground,
  };
  let r;
  try {
    r = await host.fetch(`${BASE}/v1/jobs`, { method: "POST", json: body });
  } catch (e) {
    return { error: "No encuentro Sparkloom en 127.0.0.1:8765: abre una terminal y ejecuta `sparkloom servir`." };
  }
  const data = await r.json();
  if (!r.ok) return { error: data.error || `Sparkloom respondió ${r.status}` };
  return { task: { id: data.id } };
}

async function check(task, host) {
  const r = await host.fetch(`${BASE}/v1/jobs/${task.id}`, { method: "GET" });
  if (r.status === 404) return { error: "Sparkloom ya no tiene este trabajo (¿se reinició `sparkloom servir`?)" };
  const s = await r.json();
  if (s.status === "done") return { outputs: s.outputs.map((path) => ({ url: BASE + path })) };
  if (s.status === "error") return { error: `Sparkloom: ${s.error || "falló la generación"}` };
  return { retryAfter: 5 };
}

export default {
  image: { start: (input, host) => submit("image", input, host), check },
  audio: { start: (input, host) => submit("audio", input, host), check },
  "3d": { start: (input, host) => submit("3d", input, host), check },
};
