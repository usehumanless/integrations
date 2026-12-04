/**
 * A deterministic stand-in for the LLM, plugged in through Stagehand v4's own ClientLLM hook
 * (`Stagehand.create({ model: { generate } })`). It reads the accessibility tree Stagehand sends, exactly like a model
 * would, and answers in Stagehand's structured-output format. Lets the live test exercise the real act()/extract()
 * code paths (including %variable% substitution) without an LLM key.
 */
type Json = any;

interface Node {
  id: string;
  role: string;
  name: string;
}

function textOf(req: Json): string {
  return (req.messages ?? [])
    .flatMap((m: Json) => (Array.isArray(m.content) ? m.content : [m.content]))
    .filter((c: Json) => c?.type === "text")
    .map((c: Json) => c.text as string)
    .join("\n");
}

function nodes(text: string): Node[] {
  const out: Node[] = [];
  for (const m of text.matchAll(/^\s*\[(\d+-\d+)\]\s+([^:\n]+?)(?::\s*(.*))?$/gm)) {
    out.push({ id: m[1], role: m[2].trim(), name: (m[3] ?? "").trim() });
  }
  return out;
}

function find(all: Node[], role: string, name: RegExp): Node {
  const n = all.find((x) => x.role === role && name.test(x.name));
  if (!n) throw new Error(`scripted LLM: no ${role} matching ${name} in the accessibility tree`);
  return n;
}

function act(text: string): Json {
  const instruction = /following action: (.*?)\.\s*\n/s.exec(text)?.[1] ?? "";
  const all = nodes(text);
  const typed = /^type (%\w+%) into the (.+?) field$/i.exec(instruction);
  if (typed) {
    const label = typed[2].toLowerCase();
    const target =
      label === "email" ? find(all, "textbox", /^email$/i)
      : label === "verification code" ? find(all, "textbox", /verification code/i)
      : find(all, "textbox", /authenticator code/i);
    return { action: { elementId: target.id, description: `${typed[2]} input`, method: "fill", arguments: [typed[1]] }, twoStep: false };
  }
  const click = /^click the '(.+?)' button$/i.exec(instruction);
  if (click) {
    const b = find(all, "button", new RegExp(`^${click[1].replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}$`, "i"));
    return { action: { elementId: b.id, description: `${click[1]} button`, method: "click", arguments: [] }, twoStep: false };
  }
  return { action: null, twoStep: false };
}

function extract(text: string, props: Record<string, unknown>): Json {
  const all = nodes(text);
  const out: Record<string, unknown> = {};
  for (const key of Object.keys(props)) {
    if (key === "otpauthUri") out[key] = all.find((n) => n.name.startsWith("otpauth://"))?.name ?? "";
    else if (key === "confirmation") {
      const heading = all.find((n) => n.role === "heading")?.name ?? "";
      const status = all.find((n) => n.role !== "heading" && /turned on|verified|created/i.test(n.name))?.name ?? "";
      out[key] = [heading, status].filter(Boolean).join(" - ");
    } else if (key === "completed") out[key] = true;
    else if (key === "progress") out[key] = "done";
    else out[key] = "";
  }
  return out;
}

export function scriptedLLM(log?: (req: Json) => void) {
  return {
    generate: async (req: Json): Promise<Json> => {
      log?.(req);
      const text = textOf(req);
      const schema = req.responseFormat?.schema ?? {};
      const result = req.responseFormat?.name === "Act" ? act(text) : extract(text, schema.properties ?? {});
      return {
        role: "assistant",
        content: [{ type: "text", text: JSON.stringify(result) }],
        outputFormat: "json_schema",
        structuredContent: result,
      };
    },
  };
}
