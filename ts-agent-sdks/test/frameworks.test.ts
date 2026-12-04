import { describe, expect, it } from "vitest";
import { generateText, stepCountIs } from "ai";
import { MockLanguageModelV4 } from "ai/test";
import { Agent, RunContext, Usage, run, setTracingDisabled, type Model } from "@openai/agents";
import { humanlessTools } from "../src/ai-sdk.js";
import { humanlessMastraTools } from "../src/mastra.js";
import { humanlessAgentTools } from "../src/openai-agents.js";
import { TOOL_NAMES } from "../src/index.js";
import { fakeApi, IDENTITY, message } from "./fake-api.js";

const routes = () =>
  fakeApi({
    "POST /v1/identities": () => ({ status: 201, body: IDENTITY }),
    "GET /v1/identities/idn_123/wait": () => ({ body: message() }),
  });
const opts = (fetch: typeof globalThis.fetch) => ({ apiKey: "hl_live_test", baseUrl: "https://api.test", fetch });

const usage = {
  inputTokens: { total: 1, noCache: 1, cacheRead: 0, cacheWrite: 0 },
  outputTokens: { total: 1, text: 1, reasoning: 0 },
};

describe("Vercel AI SDK", () => {
  it("returns a ToolSet keyed by tool name", () => {
    const tools = humanlessTools(opts(routes().fetch));
    expect(Object.keys(tools)).toEqual([...TOOL_NAMES]);
    for (const t of Object.values(tools)) expect(typeof t!.execute).toBe("function");
  });

  it("runs inside generateText tool loop", async () => {
    const api = routes();
    const model = new MockLanguageModelV4({
      doGenerate: [
        {
          content: [{ type: "tool-call", toolCallId: "c1", toolName: "create_verification_identity", input: JSON.stringify({ channels: ["email"] }) }],
          finishReason: { unified: "tool-calls", raw: "tool_calls" },
          usage,
          warnings: [],
        },
        {
          content: [{ type: "tool-call", toolCallId: "c2", toolName: "wait_for_verification_code", input: JSON.stringify({ identity_id: "idn_123" }) }],
          finishReason: { unified: "tool-calls", raw: "tool_calls" },
          usage,
          warnings: [],
        },
        { content: [{ type: "text", text: "The code is 482913" }], finishReason: { unified: "stop", raw: "stop" }, usage, warnings: [] },
      ],
    });
    const result = await generateText({ model, tools: humanlessTools(opts(api.fetch)), stopWhen: stepCountIs(5), prompt: "sign up" });
    expect(result.text).toBe("The code is 482913");
    const outputs = result.steps.flatMap((s) => s.toolResults).map((r) => r.output);
    expect(outputs[0]).toMatchObject({ ok: true, identity_id: "idn_123" });
    expect(outputs[1]).toMatchObject({ ok: true, code: "482913" });
    expect(api.calls.map((c) => `${c.method} ${c.path}`)).toEqual(["POST /v1/identities", "GET /v1/identities/idn_123/wait"]);
  });
});

describe("Mastra", () => {
  it("returns createTool tools keyed by id", () => {
    const tools = humanlessMastraTools(opts(routes().fetch));
    expect(Object.keys(tools)).toEqual([...TOOL_NAMES]);
    for (const [name, t] of Object.entries(tools)) expect(t!.id).toBe(name);
  });

  it("executes and validates input", async () => {
    const api = routes();
    const tools = humanlessMastraTools(opts(api.fetch));
    const r = await tools.wait_for_verification_code!.execute!({ identity_id: "idn_123" } as never, {} as never);
    expect(r).toMatchObject({ ok: true, code: "482913" });
    const bad = (await tools.wait_for_verification_code!.execute!({ timeout_seconds: "soon" } as never, {} as never)) as { error?: unknown };
    expect(bad.error).toBeTruthy();
    expect(api.calls).toHaveLength(1);
  });
});

describe("OpenAI Agents SDK", () => {
  setTracingDisabled(true);

  it("returns strict function tools", () => {
    const tools = humanlessAgentTools(opts(routes().fetch));
    expect(tools.map((t) => t.name)).toEqual([...TOOL_NAMES]);
    for (const t of tools) {
      expect(t.type).toBe("function");
      expect(t.strict).toBe(true);
      expect(t.parameters).toMatchObject({ type: "object", additionalProperties: false });
    }
  });

  it("invokes with JSON arguments (nulls for omitted optionals)", async () => {
    const api = routes();
    const t = humanlessAgentTools(opts(api.fetch)).find((x) => x.name === "create_verification_identity")!;
    const out = await t.invoke(new RunContext(), JSON.stringify({ channels: null, ttl_seconds: null, domain: null, declared_platforms: null }));
    expect(JSON.parse(out as string)).toMatchObject({ ok: true, identity_id: "idn_123" });
    expect(api.calls[0].body).toEqual({ channels: ["email"] });
  });

  it("runs inside an Agent run loop", async () => {
    const api = routes();
    let turn = 0;
    const model: Model = {
      async getResponse() {
        turn++;
        const output =
          turn === 1
            ? [{ type: "function_call" as const, callId: "c1", name: "create_verification_identity", arguments: JSON.stringify({ channels: ["email"], ttl_seconds: null, domain: null, declared_platforms: null }), status: "completed" as const }]
            : [{ type: "message" as const, role: "assistant" as const, status: "completed" as const, content: [{ type: "output_text" as const, text: "created" }] }];
        return { usage: new Usage(), output, responseId: `r${turn}` };
      },
      async *getStreamedResponse() {
        throw new Error("not used");
      },
    };
    const agent = new Agent({ name: "tester", instructions: "test", model, tools: humanlessAgentTools(opts(api.fetch)) });
    const result = await run(agent, "make an identity");
    expect(result.finalOutput).toBe("created");
    const toolOut = result.newItems.find((i) => i.type === "tool_call_output_item") as { output: unknown } | undefined;
    expect(JSON.parse(String(toolOut!.output))).toMatchObject({ ok: true, email: IDENTITY.email });
  });
});
