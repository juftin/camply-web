import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import "./index.css";
import App from "./App.tsx";
import { ThemeProvider } from "@/components/theme-provider";
import { shouldRetryPublicQuery } from "@/lib/api";
import {
  initPwaInstallCapture,
  registerWebPushServiceWorker,
} from "@/lib/web-push";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: shouldRetryPublicQuery,
      refetchOnWindowFocus: false,
    },
  },
});

const root = createRoot(document.getElementById("root")!);

root.render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <ThemeProvider storageKey="camply-ui-theme">
        <App />
      </ThemeProvider>
    </QueryClientProvider>
  </StrictMode>,
);

initPwaInstallCapture();
void registerWebPushServiceWorker();
