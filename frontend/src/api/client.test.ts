import { api, ApiError, setAccessToken, setReauthHandler } from "./client";

function json(status: number, body: unknown) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

describe("api client", () => {
  const fetchMock = vi.fn();
  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
    setAccessToken("old-token");
    setReauthHandler(null);
  });

  it("sends the bearer token and parses JSON", async () => {
    fetchMock.mockResolvedValueOnce(json(200, { ok: true }));
    await expect(api("/me")).resolves.toEqual({ ok: true });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/v1/me");
    expect(init.headers.Authorization).toBe("Bearer old-token");
  });

  it("turns error details into ApiError with code and message", async () => {
    fetchMock.mockResolvedValueOnce(json(404, { detail: { code: "not_found", message: "Not here" } }));
    const err = (await api("/journals/x").catch((e: unknown) => e)) as ApiError;
    expect(err).toBeInstanceOf(ApiError);
    expect(err.code).toBe("not_found");
    expect(err.message).toBe("Not here");
  });

  it("refreshes once on 401 and replays the request with the new token", async () => {
    fetchMock
      .mockResolvedValueOnce(json(401, { detail: { code: "token_expired", message: "expired" } }))
      .mockResolvedValueOnce(json(200, { access_token: "new-token" }))
      .mockResolvedValueOnce(json(200, { ok: 1 }));
    await expect(api("/journals")).resolves.toEqual({ ok: 1 });
    expect(fetchMock.mock.calls[1][0]).toBe("/api/v1/auth/refresh");
    expect(fetchMock.mock.calls[2][1].headers.Authorization).toBe("Bearer new-token");
  });

  it("asks the user to re-authenticate, then retries", async () => {
    const handler = vi.fn().mockResolvedValue(true);
    setReauthHandler(handler);
    fetchMock
      .mockResolvedValueOnce(json(403, { detail: { code: "reauth_required", message: "Confirm" } }))
      .mockResolvedValueOnce(json(200, { message: "done" }));
    await expect(api("/sharing/revoke-all", { method: "POST", body: {} })).resolves.toEqual({ message: "done" });
    expect(handler).toHaveBeenCalledOnce();
  });

  it("encodes array query parameters as repeated keys", async () => {
    fetchMock.mockResolvedValueOnce(json(200, []));
    await api("/timeline", { query: { days: 30, include: ["journal", "session"], empty: "" } });
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/timeline?days=30&include=journal&include=session");
  });
});
