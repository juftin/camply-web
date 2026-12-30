import { beforeEach, describe, expect, it, vi } from "vitest";
import { AxiosError } from "axios";
import {
  confirmWebPushReplacement,
  deleteWebPushSubscription,
  getWebPushConfig,
  registerWebPushSubscription,
  stageWebPushReplacement,
} from "@/lib/api";
import { requestHostedPush } from "@/lib/hosted-native";
import {
  enableHostedPush,
  reconcileHostedPush,
  removeHostedPush,
} from "@/lib/hosted-web-push";

vi.mock("@/lib/api", () => ({
  confirmWebPushReplacement: vi.fn(),
  deleteWebPushSubscription: vi.fn(),
  getWebPushConfig: vi.fn(),
  registerWebPushSubscription: vi.fn(),
  stageWebPushReplacement: vi.fn(),
}));
vi.mock("@/lib/hosted-native", () => ({ requestHostedPush: vi.fn() }));

const account = "account-1";
const prepared = {
  enrollmentId: "enrollment-1",
  endpoint: "https://relay.example.test/api/push/v1/push/" + "a".repeat(32),
  p256dh: "synthetic-public-key",
  auth: "synthetic-subscription-auth",
  deviceLabel: "Camply on Android",
};
const saved = {
  id: "subscription-1",
  endpoint: prepared.endpoint,
  device_label: prepared.deviceLabel,
  client_type: "mobile_app" as const,
  created_at: "2026-12-01T12:00:00Z",
};

beforeEach(() => {
  vi.resetAllMocks();
  vi.mocked(getWebPushConfig).mockResolvedValue({
    vapid_public_key: "vapid-key",
  });
  vi.mocked(registerWebPushSubscription).mockResolvedValue(saved);
  vi.mocked(stageWebPushReplacement).mockResolvedValue({
    ...saved,
    expired_at: saved.created_at,
  });
  vi.mocked(confirmWebPushReplacement).mockResolvedValue(saved);
  vi.mocked(deleteWebPushSubscription).mockResolvedValue();
});

describe("hosted native push enrollment", () => {
  it("retires the prior relay only after the staged replacement is confirmed", async () => {
    const prior = "prior-subscription";
    vi.mocked(requestHostedPush)
      .mockResolvedValueOnce({ ...prepared, replaceSubscriptionId: prior })
      .mockResolvedValueOnce({ ok: true })
      .mockImplementationOnce(async () => {
        expect(confirmWebPushReplacement).toHaveBeenCalledExactlyOnceWith(
          saved.id,
          account,
        );
        return { ok: true };
      });

    await expect(enableHostedPush(account)).resolves.toEqual(saved);
    expect(stageWebPushReplacement).toHaveBeenCalledWith(
      expect.objectContaining({ replace_subscription_id: prior }),
      account,
    );
    expect(registerWebPushSubscription).not.toHaveBeenCalled();
    expect(deleteWebPushSubscription).not.toHaveBeenCalled();
    expect(requestHostedPush).toHaveBeenLastCalledWith("removePush", {
      accountId: account,
      subscriptionId: prior,
    });
  });

  it("cleans up a prepared subscription ID when the initial POST response is lost", async () => {
    const preparedId = "00000000-0000-0000-0000-000000000099";
    vi.mocked(registerWebPushSubscription).mockRejectedValueOnce(
      new Error("Response timed out after commit"),
    );
    vi.mocked(requestHostedPush)
      .mockResolvedValueOnce({
        ...prepared,
        preparedSubscriptionId: preparedId,
      })
      .mockResolvedValueOnce({ ok: true });

    await expect(enableHostedPush(account)).rejects.toThrow("timed out");
    expect(deleteWebPushSubscription).toHaveBeenCalledExactlyOnceWith(
      preparedId,
      account,
    );
  });

  it("cleans up an aborted replacement without deleting the prior registration", async () => {
    vi.mocked(requestHostedPush)
      .mockResolvedValueOnce({
        ...prepared,
        replaceSubscriptionId: "prior-subscription",
      })
      .mockRejectedValueOnce(new Error("Native commit failed"))
      .mockResolvedValueOnce({ ok: true });
    await expect(enableHostedPush(account)).rejects.toThrow(
      "Native commit failed",
    );
    expect(confirmWebPushReplacement).not.toHaveBeenCalled();
    expect(deleteWebPushSubscription).toHaveBeenCalledExactlyOnceWith(
      saved.id,
      account,
    );
  });

  it.each([undefined, 404])(
    "leaves ambiguous confirmation alone and cleans up definite removal (%s)",
    async (status) => {
      vi.mocked(requestHostedPush)
        .mockResolvedValueOnce({
          ...prepared,
          replaceSubscriptionId: "prior-subscription",
        })
        .mockResolvedValueOnce({ ok: true })
        .mockResolvedValueOnce({ ok: true });
      const failure = new AxiosError("Confirmation failed");
      if (status) Object.assign(failure, { response: { status } });
      vi.mocked(confirmWebPushReplacement).mockRejectedValueOnce(failure);
      await expect(enableHostedPush(account)).rejects.toBe(failure);
      if (status) {
        expect(deleteWebPushSubscription).toHaveBeenCalledExactlyOnceWith(
          saved.id,
          account,
        );
        expect(requestHostedPush).toHaveBeenLastCalledWith("removePush", {
          accountId: account,
          subscriptionId: saved.id,
        });
      } else {
        expect(deleteWebPushSubscription).not.toHaveBeenCalled();
        expect(requestHostedPush).toHaveBeenCalledTimes(2);
      }
    },
  );

  it("uses the authenticated subscription API between prepare and commit", async () => {
    const preparedSubscriptionId = "00000000-0000-0000-0000-000000000002";
    vi.mocked(requestHostedPush)
      .mockResolvedValueOnce({ ...prepared, preparedSubscriptionId })
      .mockResolvedValueOnce({ ok: true });
    await expect(enableHostedPush(account)).resolves.toEqual(saved);
    expect(requestHostedPush).toHaveBeenNthCalledWith(1, "preparePush", {
      accountId: account,
      vapidKey: "vapid-key",
    });
    expect(registerWebPushSubscription).toHaveBeenCalledExactlyOnceWith(
      {
        endpoint: prepared.endpoint,
        p256dh: prepared.p256dh,
        auth: prepared.auth,
        device_label: prepared.deviceLabel,
        client_type: "mobile_app",
        subscription_id: preparedSubscriptionId,
      },
      account,
    );
    expect(requestHostedPush).toHaveBeenNthCalledWith(2, "commitPush", {
      enrollmentId: prepared.enrollmentId,
      accountId: account,
      subscriptionId: saved.id,
    });
  });

  it("aborts when the authenticated server write fails", async () => {
    vi.mocked(requestHostedPush)
      .mockResolvedValueOnce(prepared)
      .mockResolvedValueOnce({ ok: true });
    vi.mocked(registerWebPushSubscription).mockRejectedValueOnce(
      new Error("The signed-in account changed"),
    );
    await expect(enableHostedPush(account)).rejects.toThrow(
      "The signed-in account changed",
    );
    expect(requestHostedPush).toHaveBeenLastCalledWith("abortPush", {
      enrollmentId: prepared.enrollmentId,
      accountId: account,
    });
    expect(deleteWebPushSubscription).not.toHaveBeenCalled();
  });

  it.each([true, false])(
    "cleans up a failed commit only when the abort is confirmed (%s)",
    async (aborted) => {
      vi.mocked(requestHostedPush)
        .mockResolvedValueOnce(prepared)
        .mockRejectedValueOnce(new Error("No reply"))
        .mockResolvedValueOnce({ ok: aborted });
      await expect(enableHostedPush(account)).rejects.toThrow("No reply");
      if (aborted)
        expect(deleteWebPushSubscription).toHaveBeenCalledExactlyOnceWith(
          saved.id,
          account,
        );
      else expect(deleteWebPushSubscription).not.toHaveBeenCalled();
    },
  );

  it("rejects malformed enrollment data before a server write", async () => {
    vi.mocked(requestHostedPush)
      .mockResolvedValueOnce({
        ...prepared,
        endpoint: "http://relay.example.test",
      })
      .mockResolvedValueOnce({ ok: true });
    await expect(enableHostedPush(account)).rejects.toThrow(
      "invalid registration",
    );
    expect(registerWebPushSubscription).not.toHaveBeenCalled();
    expect(requestHostedPush).toHaveBeenLastCalledWith("abortPush", {
      enrollmentId: prepared.enrollmentId,
      accountId: account,
    });
  });

  it("reconciles and removes the current account's registration", async () => {
    vi.mocked(requestHostedPush)
      .mockResolvedValueOnce({ subscriptionId: saved.id })
      .mockResolvedValueOnce({ ok: true });
    await expect(reconcileHostedPush(account)).resolves.toBe(saved.id);
    await removeHostedPush(account, saved.id);
    expect(deleteWebPushSubscription).toHaveBeenCalledExactlyOnceWith(
      saved.id,
      account,
    );
    expect(requestHostedPush).toHaveBeenLastCalledWith("removePush", {
      accountId: account,
      subscriptionId: saved.id,
    });
  });

  it("coalesces automatic renewal and only stages a replacement", async () => {
    const prior = "prior-subscription";
    vi.mocked(requestHostedPush)
      .mockResolvedValueOnce({
        subscriptionId: prior,
        renewSubscriptionId: prior,
      })
      .mockResolvedValueOnce({ ...prepared, replaceSubscriptionId: prior })
      .mockResolvedValueOnce({ ok: true })
      .mockResolvedValueOnce({ ok: true });

    await expect(
      Promise.all([reconcileHostedPush(account), reconcileHostedPush(account)]),
    ).resolves.toEqual([saved.id, saved.id]);
    expect(requestHostedPush).toHaveBeenNthCalledWith(2, "preparePush", {
      accountId: account,
      vapidKey: "vapid-key",
      renewSubscriptionId: prior,
    });
    expect(stageWebPushReplacement).toHaveBeenCalledOnce();
    expect(registerWebPushSubscription).not.toHaveBeenCalled();
  });

  it("aborts a renewal if the shell can no longer replace the expected registration", async () => {
    const prior = "prior-subscription";
    vi.mocked(requestHostedPush)
      .mockResolvedValueOnce({
        subscriptionId: null,
        renewSubscriptionId: prior,
      })
      .mockResolvedValueOnce(prepared)
      .mockResolvedValueOnce({ ok: true });

    await expect(reconcileHostedPush(account)).resolves.toBeNull();
    expect(registerWebPushSubscription).not.toHaveBeenCalled();
    expect(stageWebPushReplacement).not.toHaveBeenCalled();
    expect(requestHostedPush).toHaveBeenLastCalledWith("abortPush", {
      accountId: account,
      enrollmentId: prepared.enrollmentId,
    });
  });

  it("confirms a staged replacement after a lost reply before retiring the prior relay", async () => {
    vi.mocked(requestHostedPush)
      .mockResolvedValueOnce({
        subscriptionId: "prior",
        pendingSubscriptionId: saved.id,
      })
      .mockImplementationOnce(async () => {
        expect(confirmWebPushReplacement).toHaveBeenCalledWith(
          saved.id,
          account,
        );
        return { ok: true };
      });
    await expect(reconcileHostedPush(account)).resolves.toBe(saved.id);
    expect(requestHostedPush).toHaveBeenLastCalledWith("removePush", {
      accountId: account,
      subscriptionId: "prior",
    });
  });

  it("reports the replacement even if retiring the old relay fails", async () => {
    vi.mocked(requestHostedPush)
      .mockResolvedValueOnce({
        subscriptionId: "prior",
        pendingSubscriptionId: saved.id,
      })
      .mockRejectedValueOnce(new Error("Bridge timeout"));

    await expect(reconcileHostedPush(account)).resolves.toBe(saved.id);
  });
});
