import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CopyButton } from "@/components/CopyButton";
import { WebPushSettings } from "@/components/WebPushSettings";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

import {
  deleteMyDevice,
  getApiErrorMessage,
  listMyDevices,
  listWebPushSubscriptions,
  registerMyDevice,
  sendTestNotification,
  shouldRetryProtectedQuery,
  updateMe,
} from "@/lib/api";
import {
  getMobilePushPlatform,
  requestAndRegisterMobilePush,
} from "@/lib/mobile-push";
import type {
  MeResponse,
  MeUpdateRequest,
  NotificationProvider,
} from "@/lib/structs";

export const NotificationSettings = ({
  user,
  refresh,
}: {
  user: MeResponse;
  refresh: () => Promise<void>;
}) => {
  const queryClient = useQueryClient();
  const [provider, setProvider] = useState<NotificationProvider>(
    user.notification_provider ?? "pushover",
  );
  const [pushoverKey, setPushoverKey] = useState(user.pushover_token ?? "");
  const [topic, setTopic] = useState(
    user.ntfy_topic || `camply-${user.id.slice(0, 7)}`,
  );
  const publicServer = "https://ntfy.sh";
  const savedServer = user.ntfy_server_url?.replace(/\/+$/, "");
  const [serverChoice, setServerChoice] = useState<
    "default" | "ntfy.sh" | "custom"
  >(
    savedServer
      ? savedServer === publicServer
        ? "ntfy.sh"
        : "custom"
      : user.ntfy_default_subscription_url
        ? "default"
        : "ntfy.sh",
  );
  const [server, setServer] = useState(
    savedServer && savedServer !== publicServer ? savedServer : "",
  );
  const subscriptionServer =
    serverChoice === "default"
      ? user.ntfy_default_subscription_url || publicServer
      : serverChoice === "ntfy.sh"
        ? publicServer
        : server.trim();
  const [token, setToken] = useState(user.ntfy_access_token ?? "");
  const [deviceStatus, setDeviceStatus] = useState<string | null>(null);
  const [deviceError, setDeviceError] = useState<string | null>(null);

  const nativePlatform = getMobilePushPlatform();
  const configuredPlatforms = user.mobile_push_platforms ?? [];
  const devicesQuery = useQuery({
    queryKey: ["me", "devices"],
    queryFn: listMyDevices,
    enabled: provider === "mobile",
    retry: shouldRetryProtectedQuery,
  });
  const devices = devicesQuery.data?.items ?? [];

  const registerDeviceMutation = useMutation({
    mutationFn: async () => {
      const registration = await requestAndRegisterMobilePush();
      return registerMyDevice({
        platform: registration.platform,
        push_token: registration.pushToken,
        device_name: registration.deviceName,
      });
    },
    onMutate: () => {
      setDeviceStatus(null);
      setDeviceError(null);
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["me", "devices"] });
      setDeviceStatus("This device is registered for Camply push alerts.");
    },
    onError: (error: unknown) => {
      setDeviceError(getApiErrorMessage(error));
    },
  });

  const removeDeviceMutation = useMutation({
    mutationFn: (deviceId: string) => deleteMyDevice(deviceId),
    onMutate: () => {
      setDeviceStatus(null);
      setDeviceError(null);
    },
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["me", "devices"] });
      setDeviceStatus("Device removed.");
    },
    onError: (error: unknown) => {
      setDeviceError(getApiErrorMessage(error));
    },
  });

  const webPushQuery = useQuery({
    queryKey: ["me", "web-push", "subscriptions"],
    queryFn: listWebPushSubscriptions,
    enabled: provider === "web_push",
    retry: shouldRetryProtectedQuery,
  });
  const webPushSubscriptions = webPushQuery.data?.items ?? [];

  const settings: MeUpdateRequest =
    provider === "ntfy"
      ? {
          notification_provider: "ntfy",
          ntfy_topic: topic.trim(),
          ntfy_server_url:
            serverChoice === "default"
              ? null
              : serverChoice === "ntfy.sh"
                ? publicServer
                : server.trim(),
          ntfy_access_token: token.trim() || null,
        }
      : provider === "mobile"
        ? { notification_provider: "mobile" }
        : provider === "web_push"
          ? { notification_provider: "web_push" }
          : {
              notification_provider: "pushover",
              pushover_token: pushoverKey.trim() || null,
            };
  const mutation = useMutation({
    mutationFn: (payload: MeUpdateRequest) => updateMe(payload),
    onSuccess: refresh,
  });
  const testMutation = useMutation({
    mutationFn: (payload: MeUpdateRequest) => sendTestNotification(payload),
  });
  const currentTest =
    JSON.stringify(testMutation.variables) === JSON.stringify(settings);
  const currentSave =
    JSON.stringify(mutation.variables) === JSON.stringify(settings);
  const invalidNtfy =
    provider === "ntfy" &&
    (!topic.trim() || (serverChoice === "custom" && !server.trim()));
  const hasConfiguredMobileDevice = devices.some((device) =>
    configuredPlatforms.includes(device.platform),
  );
  const mobileTestDisabled =
    provider === "mobile" &&
    (devices.length === 0 ||
      configuredPlatforms.length === 0 ||
      !hasConfiguredMobileDevice);
  const missingWebPushDevice =
    provider === "web_push" && webPushSubscriptions.length === 0;

  return (
    <div className="min-w-0 space-y-2 break-words">
      <Label htmlFor="notification-provider">Notification provider</Label>
      <select
        id="notification-provider"
        className="w-full rounded-md border border-input bg-background min-h-11 px-3 py-2 text-base sm:min-h-0 sm:text-sm"
        value={provider}
        onChange={(event) =>
          setProvider(event.target.value as NotificationProvider)
        }
      >
        <option value="pushover">Pushover</option>
        <option value="ntfy">ntfy</option>
        <option value="mobile">Mobile app</option>
        <option value="web_push">Browser / PWA notifications</option>
      </select>
      <p className="text-xs text-muted-foreground">
        Alerts are sent through your selected provider.
      </p>
      {provider === "pushover" && (
        <>
          <Label htmlFor="pushover-key">Pushover User Key</Label>
          <Input
            id="pushover-key"
            type="password"
            value={pushoverKey}
            onChange={(event) => setPushoverKey(event.target.value)}
            placeholder="Enter your Pushover user key"
          />
          <p className="text-xs text-muted-foreground">
            Find your user key in the Pushover app or at{" "}
            <a
              href="https://pushover.net"
              target="_blank"
              rel="noopener noreferrer"
              className="text-primary-ink hover:underline"
            >
              pushover.net
            </a>
            .
          </p>
        </>
      )}
      {provider === "ntfy" && (
        <>
          <Label htmlFor="ntfy-server-choice">ntfy server</Label>
          <div className="flex min-w-0 items-center gap-2 [&>button]:min-h-11 [&>button]:min-w-11 sm:[&>button]:min-h-0 sm:[&>button]:min-w-0">
            <select
              id="ntfy-server-choice"
              className="min-w-0 flex-1 rounded-md border border-input bg-background min-h-11 px-3 py-2 text-base sm:min-h-0 sm:text-sm"
              value={serverChoice}
              onChange={(event) => {
                setToken("");
                setServerChoice(
                  event.target.value as "default" | "ntfy.sh" | "custom",
                );
              }}
            >
              {user.ntfy_default_subscription_url && (
                <option value="default">
                  Configured server ({user.ntfy_default_subscription_url})
                </option>
              )}
              <option value="ntfy.sh">ntfy.sh</option>
              <option value="custom">Enter your own server</option>
            </select>
            {serverChoice !== "custom" && (
              <CopyButton
                label="Copy ntfy server URL"
                value={subscriptionServer.replace(/\/+$/, "")}
              />
            )}
          </div>
          {serverChoice === "custom" && (
            <>
              <Label htmlFor="ntfy-server">Your ntfy server URL</Label>
              <div className="flex min-w-0 items-center gap-2 [&>button]:min-h-11 [&>button]:min-w-11 sm:[&>button]:min-h-0 sm:[&>button]:min-w-0">
                <Input
                  id="ntfy-server"
                  className="min-w-0 flex-1"
                  type="url"
                  value={server}
                  onChange={(event) => {
                    setToken("");
                    setServer(event.target.value);
                  }}
                  placeholder="https://ntfy.example.com"
                />
                <CopyButton
                  label="Copy ntfy server URL"
                  value={subscriptionServer.replace(/\/+$/, "")}
                />
              </div>
            </>
          )}
          <Label htmlFor="ntfy-topic">Your ntfy topic</Label>
          <div className="flex min-w-0 items-center gap-2 [&>button]:min-h-11 [&>button]:min-w-11 sm:[&>button]:min-h-0 sm:[&>button]:min-w-0">
            <Input
              id="ntfy-topic"
              className="min-w-0 flex-1"
              value={topic}
              onChange={(event) => setTopic(event.target.value)}
              maxLength={64}
            />
            <CopyButton label="Copy ntfy topic" value={topic.trim()} />
          </div>
          <p className="text-xs text-muted-foreground">
            Defaults to camply- followed by the first seven characters of your
            user ID, with a suffix if already taken. You can change it.
          </p>
          <p className="text-xs text-muted-foreground">
            In the ntfy app, subscribe using this server and topic, then send a
            test.
          </p>
          <Label htmlFor="ntfy-token">Access token (optional)</Label>
          <Input
            id="ntfy-token"
            type="password"
            autoComplete="off"
            value={token}
            onChange={(event) => setToken(event.target.value)}
          />
          <p className="text-xs text-muted-foreground">
            Use a token with publish permission for your selected server.
            Changing servers clears the token.
          </p>
        </>
      )}
      {provider === "mobile" && (
        <div className="space-y-3 rounded-md border border-border p-3">
          {configuredPlatforms.length === 0 ? (
            <p role="status" className="text-xs text-muted-foreground">
              Mobile push notifications are not configured on this server.
            </p>
          ) : (
            nativePlatform &&
            !configuredPlatforms.includes(nativePlatform) && (
              <p role="status" className="text-xs text-muted-foreground">
                This server is not configured for{" "}
                {nativePlatform === "ios" ? "iOS (APNs)" : "Android (FCM)"} push
                delivery.
              </p>
            )
          )}
          {nativePlatform ? (
            <div className="space-y-2">
              <Button
                type="button"
                size="sm"
                variant="secondary"
                disabled={registerDeviceMutation.isPending}
                onClick={() => registerDeviceMutation.mutate()}
              >
                {registerDeviceMutation.isPending
                  ? "Enabling notifications…"
                  : "Enable notifications on this device"}
              </Button>
              <p className="text-xs text-muted-foreground">
                Grants push permission on this device and links it to your
                Camply account.
              </p>
            </div>
          ) : (
            <p className="text-xs text-muted-foreground">
              Open Camply in the Android or iOS app to register a device for
              native push alerts.
            </p>
          )}
          {deviceStatus && (
            <p role="status" className="text-xs text-muted-foreground">
              {deviceStatus}
            </p>
          )}
          {deviceError && (
            <p role="alert" className="text-xs text-destructive">
              {deviceError}
            </p>
          )}
          <div className="space-y-1.5">
            <p className="text-xs font-medium">Registered devices</p>
            {devicesQuery.isLoading ? (
              <p className="text-xs text-muted-foreground">Loading devices…</p>
            ) : devicesQuery.isError ? (
              <p role="alert" className="text-xs text-destructive">
                Could not load registered mobile devices.
              </p>
            ) : devices.length === 0 ? (
              <p className="text-xs text-muted-foreground">
                No mobile devices registered yet.
              </p>
            ) : (
              <ul className="space-y-1.5">
                {devices.map((device) => (
                  <li
                    key={device.id}
                    className="flex items-center justify-between gap-2 rounded border border-border px-2.5 py-1.5 text-xs"
                  >
                    <div className="min-w-0">
                      <span className="font-medium">
                        {device.device_name ||
                          (device.platform === "ios"
                            ? "iOS device"
                            : "Android device")}
                      </span>{" "}
                      <span className="text-muted-foreground">
                        ({device.platform === "ios" ? "iOS" : "Android"})
                      </span>
                    </div>
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      disabled={removeDeviceMutation.isPending}
                      onClick={() => removeDeviceMutation.mutate(device.id)}
                    >
                      Remove
                    </Button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      )}
      {provider === "web_push" && (
        <WebPushSettings
          subscriptions={webPushSubscriptions}
          isLoading={webPushQuery.isLoading}
          loadError={webPushQuery.error}
          savedProvider={user.notification_provider ?? "pushover"}
        />
      )}
      <div className="flex flex-wrap gap-2 [&>button]:min-h-11 [&>button]:whitespace-normal sm:[&>button]:min-h-0">
        <Button
          size="sm"
          disabled={mutation.isPending || testMutation.isPending || invalidNtfy}
          onClick={() => mutation.mutate(settings)}
        >
          Save notification settings
        </Button>
        <Button
          type="button"
          variant="outline"
          size="sm"
          disabled={
            mutation.isPending ||
            testMutation.isPending ||
            invalidNtfy ||
            missingWebPushDevice ||
            mobileTestDisabled ||
            (provider === "pushover" && !pushoverKey.trim())
          }
          onClick={() => testMutation.mutate(settings)}
        >
          {testMutation.isPending ? "Sending test…" : "Send test notification"}
        </Button>
      </div>
      <p className="text-xs text-muted-foreground">
        Send a test using the settings above without saving them.
      </p>
      {currentTest && testMutation.isSuccess && (
        <p role="status">Test notification sent. Check your device.</p>
      )}
      {currentTest && testMutation.isError && (
        <p role="alert">{testMutation.error.message}</p>
      )}
      {currentSave && mutation.isSuccess && (
        <p role="status">Notification settings updated.</p>
      )}
      {currentSave && mutation.isError && (
        <p role="alert">
          Could not save notification settings. Check your settings and choose
          an unused topic.
        </p>
      )}
    </div>
  );
};
