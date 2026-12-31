import { createRoot } from "react-dom/client";
import { registerPlugin, type PluginListenerHandle } from "@capacitor/core";
import { ThemeProvider } from "@/components/theme-provider";
import { nativePushAvailable, nativeWebPush } from "@/lib/native-web-push";
import {
  handleHostedPush,
  selectHostedPushDeployment,
  type HostedPushRequest,
  type HostedPushStorage,
  type ReadHostedPush,
} from "./HostedPush";
import { ServerSettings } from "./ServerSettings";
import "../index.css";

const deployment = registerPlugin<
  HostedPushStorage & {
    open(options: { url: string; hostedPush: boolean }): Promise<void>;
    addListener(
      event: "hostedPushRequest",
      callback: (request: HostedPushRequest) => void,
    ): Promise<PluginListenerHandle>;
    addListener(
      event: "returnToDeployment",
      callback: () => void,
    ): Promise<PluginListenerHandle>;
    replyHostedPush(options: {
      id: string;
      result?: object;
      error?: string;
    }): Promise<void>;
    signalHostedPushTap(): Promise<void>;
    readHostedPush(options: {
      id: string;
      path: string;
    }): ReturnType<ReadHostedPush>;
  }
>("CamplyDeployment");

const hostedPush = nativePushAvailable();
if (hostedPush) {
  void deployment
    .addListener("hostedPushRequest", (request) => {
      void handleHostedPush(
        request,
        (path) => deployment.readHostedPush({ id: request.id, path }),
        deployment,
      )
        .then(
          (result) => deployment.replyHostedPush({ id: request.id, result }),
          (cause) =>
            deployment.replyHostedPush({
              id: request.id,
              error:
                cause instanceof Error
                  ? cause.message.slice(0, 160)
                  : undefined,
            }),
        )
        .catch(() => {});
    })
    .catch(() => {});
  void nativeWebPush()
    .addListener("notificationTap", () => {
      void deployment.signalHostedPushTap().catch(() => {});
    })
    .catch(() => {});
}

function subscribeReturnToDeployment(handler: () => void): () => void {
  let active = true;
  let handle: PluginListenerHandle | undefined;
  void deployment
    .addListener("returnToDeployment", () => {
      if (active) handler();
    })
    .then((listener) => {
      handle = listener;
      if (!active) void listener.remove();
    })
    .catch(() => {});
  return () => {
    active = false;
    void handle?.remove();
  };
}

createRoot(document.getElementById("root")!).render(
  <ThemeProvider storageKey="camply-ui-theme">
    <ServerSettings
      openDeployment={(url) => {
        if (hostedPush)
          void selectHostedPushDeployment(url, deployment).catch(() => {});
        return deployment.open({ url, hostedPush });
      }}
      subscribeReturnToDeployment={subscribeReturnToDeployment}
    />
  </ThemeProvider>,
);
