import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import { AdminNav } from "./AdminNav";
import {
  getAdminNavBadge,
  isMetricsEnabled,
  isOperationsDegraded,
} from "./admin/adminNavConfig";
import type { AdminOverviewResponse } from "@/lib/structs";

function makeOverview(
  overrides: Partial<AdminOverviewResponse> = {},
): AdminOverviewResponse {
  return {
    total_users: 10,
    scanning_enabled_users: 9,
    suspended_users: 1,
    total_scans: 20,
    saved_active_scans: 15,
    eligible_scans: 14,
    total_targets: 6,
    eligible_targets: 5,
    dormant_targets: 1,
    overdue_targets: 0,
    pending_access_requests: 0,
    deduplication_ratio: 2.8,
    heartbeat_interval_seconds: 300,
    target_cooldown_seconds: 55,
    overdue_threshold_seconds: 655,
    version: "2.0.0",
    health: {
      runtime_mode: "distributed",
      queue_status: "connected",
      scheduler_status: null,
      responding_workers: 2,
      operations_stale: false,
      historical_trends_enabled: true,
      monitoring_available: true,
      degraded_providers: 0,
      overall_status: "healthy",
      error_message: null,
    },
    activity_highlights: null,
    ...overrides,
  };
}

describe("AdminNav", () => {
  it("renders Monitor, Manage, and Governance groups and highlights active targets under Scans", () => {
    render(
      <MemoryRouter initialEntries={["/admin/targets/target-1"]}>
        <AdminNav overview={makeOverview()} />
      </MemoryRouter>,
    );

    expect(screen.getByText("Monitor")).toBeInTheDocument();
    expect(screen.getByText("Manage")).toBeInTheDocument();
    expect(screen.getByText("Governance")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Messages" })).toHaveAttribute(
      "href",
      "/admin/messages",
    );
    expect(
      screen.getByRole("link", { name: "Scans", current: "page" }),
    ).toBeInTheDocument();
  });

  it("only flags Operations degraded for queue, worker, or scheduler failures (not overdue targets alone)", () => {
    const overdueOnly = makeOverview({
      overdue_targets: 3,
      health: {
        runtime_mode: "distributed",
        queue_status: "connected",
        scheduler_status: null,
        responding_workers: 2,
        operations_stale: false,
        historical_trends_enabled: true,
        monitoring_available: true,
        degraded_providers: 0,
        overall_status: "degraded",
        error_message: null,
      },
    });
    expect(isOperationsDegraded(overdueOnly)).toBe(false);
    expect(getAdminNavBadge("/admin/operations", overdueOnly)).toBeNull();
    expect(getAdminNavBadge("/admin/scans", overdueOnly)).toEqual({
      kind: "count",
      count: 3,
      tone: "warning",
      label: "3 overdue targets",
    });

    const brokerDown = makeOverview({
      health: {
        runtime_mode: "distributed",
        queue_status: "disconnected",
        scheduler_status: null,
        responding_workers: 2,
        operations_stale: false,
        historical_trends_enabled: true,
        monitoring_available: true,
        degraded_providers: 0,
        overall_status: "offline",
        error_message: null,
      },
    });
    expect(isOperationsDegraded(brokerDown)).toBe(true);
    expect(getAdminNavBadge("/admin/operations", brokerDown)).toEqual({
      kind: "dot",
      tone: "danger",
      label: "Operations degraded",
    });
  });

  it("omits attention badges when counts are zero and hides Metrics & Trends in standalone mode", () => {
    const standalone = makeOverview({
      health: {
        runtime_mode: "standalone",
        queue_status: "standalone",
        scheduler_status: "running",
        responding_workers: 1,
        operations_stale: false,
        historical_trends_enabled: false,
        monitoring_available: null,
        degraded_providers: 0,
        overall_status: "healthy",
        error_message: null,
      },
    });
    expect(getAdminNavBadge("/admin/invitations", standalone)).toBeNull();
    expect(getAdminNavBadge("/admin/scans", standalone)).toBeNull();
    expect(isMetricsEnabled(standalone)).toBe(false);

    render(
      <MemoryRouter initialEntries={["/admin"]}>
        <AdminNav overview={standalone} />
      </MemoryRouter>,
    );
    expect(
      screen.queryByRole("link", { name: /Metrics & Trends/i }),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: /Operations/i }),
    ).toBeInTheDocument();
  });
});
