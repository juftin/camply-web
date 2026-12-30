import { CapacitorHttp, type HttpResponse } from "@capacitor/core";
import { beforeEach, expect, it, vi } from "vitest";
import {
  handleHostedPush,
  retryHostedPushRevocations,
  selectHostedPushDeployment,
  type HostedPushRequest,
  type HostedPushStorage,
  type ReadHostedPush,
} from "./HostedPush";

vi.mock("@capacitor/core", () => ({
  Capacitor: { getPlatform: () => "android" },
  CapacitorHttp: { post: vi.fn(), request: vi.fn() },
}));
const { consumeRoute, registration } = vi.hoisted(() => ({
  consumeRoute: vi.fn(),
  registration: vi.fn(),
}));

vi.mock("@/lib/native-web-push", async (original) => ({
  ...(await original<typeof import("@/lib/native-web-push")>()),
  nativePushAvailable: () => true,
  nativeWebPush: () => ({
    consumeRoute,
    registration,
    getKeys: async () => ({
      p256dh: "synthetic-key",
      auth: "synthetic-secret",
    }),
  }),
}));

const accountId = "00000000-0000-0000-0000-000000000001";
const subscriptionId = "00000000-0000-0000-0000-000000000002";
const endpoint =
  "https://relay.example.test/api/push/v1/push/" + "a".repeat(32);
const request: HostedPushRequest = {
  id: "request",
  deployment: "https://camply.example.test/prefix/",
  documentId: "current",
  operation: "preparePush",
  payload: { accountId, vapidKey: "vapid" },
};

function relayResponse(status: number, data: unknown = {}): HttpResponse {
  return { status, data, url: endpoint, headers: {} };
}

function fakeDeployment() {
  let row: Awaited<ReturnType<ReadHostedPush>> = { status: 404 };
  const read = vi.fn<ReadHostedPush>(async (path) => {
    if (path === "api/me") return { status: 200, data: { id: accountId } };
    if (path === "api/me/web-push/config") {
      return { status: 200, data: { vapid_public_key: "vapid" } };
    }
    expect(path).toBe(
      `api/me/web-push/subscriptions/${subscriptionId}?expected_account_id=${accountId}`,
    );
    return row;
  });
  return {
    read,
    setRow: (value: typeof row) => {
      row = value;
    },
  };
}

const storage = {
  loadHostedPushState: vi.fn<HostedPushStorage["loadHostedPushState"]>(),
  saveHostedPushState: vi.fn<HostedPushStorage["saveHostedPushState"]>(),
};

function run(request: HostedPushRequest, read: ReadHostedPush) {
  return handleHostedPush(request, read, storage);
}

beforeEach(() => {
  vi.resetAllMocks();
  vi.stubEnv("VITE_CAMPLY_PUSH_BRIDGE_URL", "https://relay.example.test");
  registration.mockResolvedValue({
    fcm_token: "synthetic-fcm",
    attest_token: "synthetic-attestation",
  });
  let saved = "[]";
  storage.loadHostedPushState.mockImplementation(async () => ({
    value: saved,
  }));
  storage.saveHostedPushState.mockImplementation(async ({ value }) => {
    saved = value;
  });
  vi.mocked(CapacitorHttp.post).mockResolvedValue(
    relayResponse(200, { endpoint, revoke_token: "synthetic-revoke" }),
  );
});

it("releases a tap once only for the current deployment, account, and active registration", async () => {
  const { read, setRow } = fakeDeployment();
  const prepared = (await run(request, read)) as { enrollmentId: string };
  const row = { endpoint, client_type: "mobile_app", expired_at: null };
  setRow({ status: 200, data: row });
  await run(
    {
      ...request,
      operation: "commitPush",
      payload: {
        accountId,
        enrollmentId: prepared.enrollmentId,
        subscriptionId,
      },
    },
    read,
  );
  const url = "/dashboard/scans/00000000-0000-0000-0000-000000000003#results";
  const alert = { url, subscriptionId, registrationId: "a".repeat(32) };
  const tap = { ...request, operation: "consumePushTap" };
  consumeRoute.mockResolvedValueOnce(alert).mockResolvedValue({});
  await expect(run(tap, read)).resolves.toEqual({ route: url });
  await expect(run(tap, read)).resolves.toEqual({});

  consumeRoute.mockResolvedValueOnce({
    ...alert,
    registrationId: "b".repeat(32),
  });
  await expect(run(tap, read)).resolves.toEqual({});
  consumeRoute.mockResolvedValueOnce({
    ...alert,
    url: "https://other.example.test/",
  });
  await expect(run(tap, read)).resolves.toEqual({});
  consumeRoute.mockResolvedValueOnce(alert);
  setRow({ status: 200, data: { ...row, expired_at: "2026-12-25T00:00:00Z" } });
  await expect(run(tap, read)).resolves.toEqual({});

  const another = "00000000-0000-0000-0000-000000000009";
  consumeRoute.mockResolvedValueOnce(alert);
  await expect(
    run({ ...tap, payload: { accountId: another } }, async () => ({
      status: 200,
      data: { id: another },
    })),
  ).resolves.toEqual({});
});

it("keeps relay credentials local and commits only the owned endpoint for this document", async () => {
  const { read, setRow } = fakeDeployment();
  const prepared = await run(request, read);
  expect(prepared).toEqual({
    endpoint,
    p256dh: "synthetic-key",
    auth: "synthetic-secret",
    deviceLabel: "Camply on Android",
    enrollmentId: expect.any(String),
    preparedSubscriptionId: expect.any(String),
  });
  const { enrollmentId } = prepared as { enrollmentId: string };
  const commit = {
    ...request,
    operation: "commitPush",
    payload: { accountId, subscriptionId, enrollmentId },
  };
  setRow({
    status: 200,
    data: { endpoint: endpoint.replace(/a$/, "b"), client_type: "mobile_app" },
  });
  await expect(run(commit, read)).resolves.toEqual({ ok: false });
  setRow({
    status: 200,
    data: { endpoint, client_type: "mobile_app", expired_at: null },
  });
  await expect(run({ ...commit, documentId: "other" }, read)).resolves.toEqual({
    ok: false,
  });
  await expect(run(commit, read)).resolves.toEqual({ ok: true });
  await expect(
    run({ ...request, operation: "reconcilePush" }, read),
  ).resolves.toEqual({ subscriptionId });
  expect(CapacitorHttp.request).not.toHaveBeenCalled();
});

it("recovers an expired preparation whose subscription was saved before restart", async () => {
  const { read } = fakeDeployment();
  const { enrollmentId } = (await run(request, read)) as {
    enrollmentId: string;
  };
  const reconcile = {
    ...request,
    operation: "reconcilePush",
    documentId: "reloaded",
  };
  read.mockImplementationOnce(async () => ({
    status: 200,
    data: { id: accountId },
  }));
  read.mockImplementationOnce(async (path) => {
    expect(path).toBe(
      `api/me/web-push/subscriptions/${enrollmentId}?expected_account_id=${accountId}`,
    );
    return {
      status: 200,
      data: { endpoint, client_type: "mobile_app", expired_at: null },
    };
  });
  const now = vi.spyOn(Date, "now").mockReturnValue(Date.now() + 180_000);
  try {
    await expect(run(reconcile, read)).resolves.toEqual({
      subscriptionId: enrollmentId,
    });
    expect(CapacitorHttp.request).not.toHaveBeenCalled();
  } finally {
    now.mockRestore();
  }
});

it.each([
  { age: 149, expired: false, due: false },
  { age: 150, expired: false, due: true },
  { age: 1, expired: true, due: true },
])(
  "checks renewal eligibility for a $age-day-old registration (expired: $expired)",
  async ({ age, expired, due }) => {
    const { read, setRow } = fakeDeployment();
    const { enrollmentId } = (await run(request, read)) as {
      enrollmentId: string;
    };
    setRow({
      status: 200,
      data: {
        endpoint,
        client_type: "mobile_app",
        created_at: new Date(Date.now() - age * 86_400_000).toISOString(),
        expired_at: expired ? new Date().toISOString() : null,
      },
    });
    await run(
      {
        ...request,
        operation: "commitPush",
        payload: { accountId, enrollmentId, subscriptionId },
      },
      read,
    );
    await expect(
      run({ ...request, operation: "reconcilePush" }, read),
    ).resolves.toEqual({
      subscriptionId: expired ? null : subscriptionId,
      ...(due && { renewSubscriptionId: subscriptionId }),
    });

    setRow({ status: 404 });
    await expect(
      run(
        {
          ...request,
          payload: { ...request.payload, renewSubscriptionId: subscriptionId },
        },
        read,
      ),
    ).rejects.toThrow("Registration is no longer eligible for renewal");
    expect(CapacitorHttp.post).toHaveBeenCalledOnce();
  },
);

it("silently renews an activated replacement that later expired", async () => {
  const { read, setRow } = fakeDeployment();
  await storage.saveHostedPushState({
    value: JSON.stringify([
      {
        enrollmentId: subscriptionId,
        deployment: request.deployment,
        accountId,
        endpoint,
        revokeToken: "synthetic-revoke",
        documentId: request.documentId,
        expiresAt: Date.now(),
        subscriptionId,
        previousSubscriptionId: "00000000-0000-0000-0000-000000000003",
      },
    ]),
  });
  setRow({
    status: 200,
    data: {
      endpoint,
      client_type: "mobile_app",
      expired_at: new Date().toISOString(),
      pending_replacement: false,
    },
  });
  await expect(
    run({ ...request, operation: "reconcilePush" }, read),
  ).resolves.toEqual({
    subscriptionId: null,
    renewSubscriptionId: subscriptionId,
  });
  const renew = {
    ...request,
    payload: { ...request.payload, renewSubscriptionId: subscriptionId },
  };
  registration.mockRejectedValueOnce(new Error("Permission denied"));
  await expect(run(renew, read)).rejects.toThrow("Permission denied");
  expect(CapacitorHttp.post).not.toHaveBeenCalled();
  await expect(run(renew, read)).resolves.toMatchObject({
    replaceSubscriptionId: subscriptionId,
  });
  expect(registration).toHaveBeenLastCalledWith({ silent: true });
});

it("keeps a working predecessor when recovering a staged write without a commit", async () => {
  const priorEndpoint = endpoint.replace(/a$/, "b");
  const priorId = "00000000-0000-0000-0000-000000000003";
  const read: ReadHostedPush = async (path) => {
    if (path === "api/me") return { status: 200, data: { id: accountId } };
    if (path === "api/me/web-push/config")
      return { status: 200, data: { vapid_public_key: "vapid" } };
    const isPrior = path.includes(priorId);
    return {
      status: 200,
      data: {
        endpoint: isPrior ? priorEndpoint : endpoint,
        client_type: "mobile_app",
        expired_at: isPrior ? null : "2026-12-01T00:00:00Z",
      },
    };
  };
  await storage.saveHostedPushState({
    value: JSON.stringify([
      {
        enrollmentId: priorId,
        deployment: request.deployment,
        accountId,
        endpoint: priorEndpoint,
        revokeToken: "synthetic-prior",
        documentId: request.documentId,
        expiresAt: Date.now(),
        subscriptionId: priorId,
      },
    ]),
  });
  const prepared = await run(request, read);
  expect(prepared).toMatchObject({ replaceSubscriptionId: priorId });
  await expect(
    run(
      { ...request, operation: "reconcilePush", documentId: "reloaded" },
      read,
    ),
  ).resolves.toEqual({
    subscriptionId: priorId,
    pendingSubscriptionId: (prepared as { enrollmentId: string }).enrollmentId,
  });
  expect(CapacitorHttp.request).not.toHaveBeenCalled();
});

it("persists a failed revocation and retries it without an authenticated document", async () => {
  const { read } = fakeDeployment();
  const { enrollmentId } = (await run(request, read)) as {
    enrollmentId: string;
  };
  vi.mocked(CapacitorHttp.request)
    .mockRejectedValueOnce(new Error("offline"))
    .mockResolvedValueOnce(relayResponse(204));
  const abort = {
    ...request,
    operation: "abortPush",
    payload: { accountId, enrollmentId },
  };
  await expect(run(abort, read)).resolves.toEqual({ ok: true });
  await retryHostedPushRevocations(storage);
  expect(CapacitorHttp.request).toHaveBeenCalledTimes(2);
  expect(CapacitorHttp.request).toHaveBeenLastCalledWith(
    expect.objectContaining({
      method: "DELETE",
      url: endpoint,
      headers: { Authorization: "Bearer synthetic-revoke" },
      disableRedirects: true,
    }),
  );
  expect(storage.saveHostedPushState).toHaveBeenLastCalledWith(
    expect.objectContaining({ value: "[]" }),
  );
});

it("denies an account mismatch before requesting device credentials or touching saved state", async () => {
  const read: ReadHostedPush = async () => ({
    status: 200,
    data: { id: "other-account" },
  });
  await expect(run(request, read)).rejects.toThrow(
    "The active account changed",
  );
  expect(CapacitorHttp.post).not.toHaveBeenCalled();
  expect(storage.loadHostedPushState).not.toHaveBeenCalled();
});

it("queues the prior deployment's relay before network and retries after an offline switch", async () => {
  const { read } = fakeDeployment();
  await selectHostedPushDeployment(request.deployment, storage);
  try {
    await run(request, read);
    vi.mocked(CapacitorHttp.request)
      .mockImplementationOnce(async () => {
        const { value } = await storage.loadHostedPushState();
        expect(JSON.parse(value)).toEqual([
          expect.objectContaining({ endpoint, revoking: true }),
        ]);
        throw new Error("offline");
      })
      .mockResolvedValueOnce(relayResponse(204));
    await selectHostedPushDeployment(
      "https://camply.example.test/another-prefix/",
      storage,
    );
    await expect(run(request, read)).rejects.toThrow(
      "Selected deployment changed",
    );
    await retryHostedPushRevocations(storage);
    expect(CapacitorHttp.request).toHaveBeenCalledTimes(2);
    expect((await storage.loadHostedPushState()).value).toBe("[]");
  } finally {
    await selectHostedPushDeployment(request.deployment, storage);
  }
});

it("retires old account enrollments only after verifying the new account", async () => {
  const { read } = fakeDeployment();
  await run(request, read);
  const nextAccount = "00000000-0000-0000-0000-000000000009";
  const next = {
    ...request,
    operation: "syncPushAccount",
    payload: { accountId: nextAccount },
  };
  await expect(run(next, read)).rejects.toThrow("The active account changed");
  expect(CapacitorHttp.request).not.toHaveBeenCalled();
  vi.mocked(CapacitorHttp.request).mockResolvedValue(relayResponse(204));
  await expect(
    run(next, async () => ({ status: 200, data: { id: nextAccount } })),
  ).resolves.toEqual({ ok: true });
  await retryHostedPushRevocations(storage);
  expect((await storage.loadHostedPushState()).value).toBe("[]");
});

it("retires a preparation that finishes after the deployment switches", async () => {
  const { read } = fakeDeployment();
  await selectHostedPushDeployment(request.deployment, storage);
  let completeRelay!: (response: HttpResponse) => void;
  const relay = new Promise<HttpResponse>((resolve) => {
    completeRelay = resolve;
  });
  vi.mocked(CapacitorHttp.post).mockReturnValueOnce(relay);
  vi.mocked(CapacitorHttp.request).mockResolvedValue(relayResponse(204));
  try {
    const late = expect(run(request, read)).rejects.toThrow(
      "Selected deployment changed",
    );
    await vi.waitFor(() => expect(CapacitorHttp.post).toHaveBeenCalledOnce());
    const switched = selectHostedPushDeployment(
      "https://other.example.test/",
      storage,
    );
    completeRelay(
      relayResponse(200, { endpoint, revoke_token: "synthetic-revoke" }),
    );
    await late;
    await switched;
    expect(CapacitorHttp.request).toHaveBeenCalledOnce();
    expect((await storage.loadHostedPushState()).value).toBe("[]");
  } finally {
    await selectHostedPushDeployment(request.deployment, storage);
  }
});

it("records retirement before an in-flight relay registration finishes", async () => {
  const { read, setRow } = fakeDeployment();
  const prior = (await run(request, read)) as { enrollmentId: string };
  setRow({ status: 200, data: { endpoint, client_type: "mobile_app" } });
  await run(
    {
      ...request,
      operation: "commitPush",
      payload: { accountId, subscriptionId, enrollmentId: prior.enrollmentId },
    },
    read,
  );
  vi.mocked(CapacitorHttp.post).mockClear();
  let completeRelay!: (response: HttpResponse) => void;
  vi.mocked(CapacitorHttp.post).mockReturnValueOnce(
    new Promise((resolve) => {
      completeRelay = resolve;
    }),
  );
  vi.mocked(CapacitorHttp.request).mockRejectedValue(new Error("offline"));
  const enrollment = run(request, read);
  void enrollment.catch(() => {});
  await vi.waitFor(() => expect(CapacitorHttp.post).toHaveBeenCalledOnce());

  const retirement = await run(
    { ...request, operation: "retirePushAccount" },
    read,
  );
  expect(retirement).toEqual({ ok: true });
  expect(JSON.parse((await storage.loadHostedPushState()).value)).toEqual([
    expect.objectContaining({ endpoint, subscriptionId, revoking: true }),
  ]);
  await expect(enrollment).rejects.toThrow("Push account retired");
  const lateEndpoint = endpoint.replace(/a$/, "b");
  completeRelay(
    relayResponse(200, {
      endpoint: lateEndpoint,
      revoke_token: "synthetic-revoke",
    }),
  );
  await vi.waitFor(async () => {
    const { value } = await storage.loadHostedPushState();
    expect(JSON.parse(value)).toEqual([
      expect.objectContaining({ endpoint, subscriptionId, revoking: true }),
      expect.objectContaining({ endpoint: lateEndpoint, revoking: true }),
    ]);
  });
});

it("checks and retires an expired orphan at active-account sync", async () => {
  const { read } = fakeDeployment();
  const { enrollmentId } = (await run(request, read)) as {
    enrollmentId: string;
  };
  await expect(
    run(request, async (path) => {
      if (path.includes(enrollmentId)) return { status: 404 };
      return read(path);
    }),
  ).rejects.toThrow("already in progress");
  const now = vi.spyOn(Date, "now").mockReturnValue(Date.now() + 180_000);
  try {
    vi.mocked(CapacitorHttp.request).mockResolvedValue(relayResponse(204));
    const verify: ReadHostedPush = async (path) => {
      if (path === "api/me") return { status: 200, data: { id: accountId } };
      expect(path).toBe(
        `api/me/web-push/subscriptions/${enrollmentId}?expected_account_id=${accountId}`,
      );
      return { status: 404 };
    };
    await run(
      { ...request, operation: "syncPushAccount", documentId: "restarted" },
      verify,
    );
    await retryHostedPushRevocations(storage);
    expect((await storage.loadHostedPushState()).value).toBe("[]");
    expect(CapacitorHttp.request).toHaveBeenCalledOnce();
    expect(CapacitorHttp.post).toHaveBeenCalledOnce();
  } finally {
    now.mockRestore();
  }
});
