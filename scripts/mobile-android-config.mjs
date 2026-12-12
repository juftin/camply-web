import { writeFileSync } from "node:fs";

const {
  ANDROID_GOOGLE_SERVICES_JSON: json,
  VITE_CAMPLY_PUSH_BRIDGE_URL: origin,
} = process.env;

try {
  if (!json) throw new Error("ANDROID_GOOGLE_SERVICES_JSON is required");
  let config;
  try {
    config = JSON.parse(json);
  } catch {
    throw new Error("ANDROID_GOOGLE_SERVICES_JSON must contain valid JSON");
  }
  if (
    !Array.isArray(config.client) ||
    !config.client.some(
      (client) =>
        client?.client_info?.android_client_info?.package_name ===
        "com.juftin.camply",
    )
  ) {
    throw new Error(
      "Firebase configuration must include Android package com.juftin.camply",
    );
  }
  let url;
  try {
    url = new URL(origin);
  } catch {
    throw new Error("VITE_CAMPLY_PUSH_BRIDGE_URL must be an HTTPS origin");
  }
  if (url.protocol !== "https:" || url.href !== `${url.origin}/`) {
    throw new Error("VITE_CAMPLY_PUSH_BRIDGE_URL must be an HTTPS origin");
  }
  writeFileSync(process.argv[2], json, { mode: 0o600 });
} catch (error) {
  console.error(`Android release configuration error: ${error.message}`);
  process.exitCode = 1;
}
