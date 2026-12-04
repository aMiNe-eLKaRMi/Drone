import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const store = new Map<string, string>();
const events: string[] = [];
beforeEach(() => {
  store.clear(); events.length = 0;
  vi.stubGlobal("sessionStorage", {
    getItem: (k: string) => store.get(k) ?? null,
    setItem: (k: string, v: string) => void store.set(k, v),
    removeItem: (k: string) => void store.delete(k),
  });
  vi.stubGlobal("window", { dispatchEvent: (e: Event) => { events.push(e.type); return true; } });
});
afterEach(() => vi.unstubAllGlobals());

const reply = (status: number, body: unknown) =>
  vi.fn(async (_url: string, _init?: RequestInit) => new Response(body === undefined ? null : JSON.stringify(body), { status }));

describe("api client", () => {
  it("sends the bearer token and JSON body", async () => {
    const { api, post, setToken } = await import("../api");
    setToken("jeton");
    const fetch = reply(200, { ok: 1 }); vi.stubGlobal("fetch", fetch);
    expect(await post("/inspections", { a: 1 })).toEqual({ ok: 1 });
    const [url, init] = fetch.mock.calls[0];
    const headers = new Headers(init!.headers);
    expect(url).toBe("/api/inspections");
    expect(headers.get("Authorization")).toBe("Bearer jeton");
    expect(headers.get("Content-Type")).toBe("application/json");
    expect(init!.body).toBe('{"a":1}');
    vi.stubGlobal("fetch", reply(204, undefined));
    expect(await api("/x", { method: "DELETE" })).toBeUndefined();
  });

  it("drops an expired session on 401 and surfaces the server message", async () => {
    const { api, getToken, setToken } = await import("../api");
    setToken("périmé");
    vi.stubGlobal("fetch", reply(401, { detail: "Session expirée." }));
    await expect(api("/me")).rejects.toThrow("Session expirée.");
    expect(getToken()).toBeNull();
    expect(events).toEqual(["residia-session-expired"]);
  });

  it("gives a generic message for non-string details and network failures", async () => {
    const { api } = await import("../api");
    vi.stubGlobal("fetch", reply(422, { detail: [{ loc: ["body"], msg: "x" }] }));
    await expect(api("/x")).rejects.toThrow("La requête a échoué (422).");
    expect(events).toEqual([]);                       // no token: no session event
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("Failed to fetch"); }));
    await expect(api("/x")).rejects.toThrow("Le serveur est indisponible");
  });
  it("keeps structured error details for confirmations", async () => {
    const { api, ApiError } = await import("../api");
    vi.stubGlobal("fetch", reply(409, { detail: { code: "confirmation_required", photos: 30, message: "Confirmez." } }));
    const error = await api("/ai/jobs").catch((e) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect(error.message).toBe("Confirmez.");
    expect(error.status).toBe(409);
    expect(error.detail.photos).toBe(30);
  });
});
