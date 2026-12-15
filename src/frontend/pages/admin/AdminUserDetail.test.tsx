import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Routes, Route } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AxiosError } from "axios";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AdminUserDetail } from "./AdminUserDetail";
import { AuthConfigContext, AuthProvider } from "@/hooks/useAuth";
import * as api from "@/lib/api";
import type {
  AdminUserDetailResponse,
  AdminScanListResponse,
} from "@/lib/structs";

vi.mock("@/lib/api", async (original) => ({
  ...(await original<typeof import("@/lib/api")>()),
  getAdminUser: vi.fn(),
  updateAdminUser: vi.fn(),
  deleteAdminUser: vi.fn(),
  listAdminScans: vi.fn(),
  updateAdminScan: vi.fn(),
  getMe: vi.fn(),
}));

const loggedInAdmin = {
  id: "admin-current-id",
  email: "current_admin@example.com",
  is_admin: true,
  is_invited: true,
  scanning_enabled: true,
  pushover_token: null,
};

const otherUser: AdminUserDetailResponse = {
  id: "other-user-id",
  email: "target_user@example.com",
  is_admin: false,
  is_invited: true,
  scanning_enabled: true,
  has_pushover_token: false,
  created_at: "2026-10-10T12:00:00Z",
  updated_at: "2026-10-10T12:00:00Z",
  total_scans: 0,
  active_scans: 0,
  must_change_password: false,
};

const emptyScans: AdminScanListResponse = {
  scans: [],
  total: 0,
};

describe("AdminUserDetail Permissions", () => {
  let queryClient: QueryClient;

  beforeEach(() => {
    vi.clearAllMocks();
    queryClient = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    vi.mocked(api.getMe).mockResolvedValue(loggedInAdmin);
    vi.mocked(api.getAdminUser).mockResolvedValue(otherUser);
    vi.mocked(api.listAdminScans).mockResolvedValue(emptyScans);
  });

  function setup(userId = otherUser.id) {
    render(
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={[`/admin/users/${userId}`]}>
          <AuthConfigContext.Provider
            value={{
              auth_mode: "session",
              auto_login: false,
              invite_only: false,
              signup_enabled: false,
              auth0_domain: null,
              auth0_client_id: null,
              auth0_audience: null,
            }}
          >
            <AuthProvider>
              <Routes>
                <Route
                  path="/admin/users/:userId"
                  element={<AdminUserDetail />}
                />
                <Route
                  path="/admin/users"
                  element={<div>Users List Page</div>}
                />
              </Routes>
            </AuthProvider>
          </AuthConfigContext.Provider>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    return userEvent.setup();
  }

  it("allows promoting a standard user to administrator", async () => {
    const user = setup();
    expect(
      await screen.findByRole("heading", { name: /target_user@example.com/i }),
    ).toBeInTheDocument();

    const adminSwitch = screen.getByRole("switch", {
      name: `Administrator privileges for ${otherUser.email}`,
    });
    expect(adminSwitch).not.toBeChecked();

    vi.mocked(api.updateAdminUser).mockResolvedValue({
      ...otherUser,
      is_admin: true,
    });

    await user.click(adminSwitch);

    await waitFor(() => {
      expect(api.updateAdminUser).toHaveBeenCalledWith(otherUser.id, {
        is_admin: true,
      });
    });

    expect(
      await screen.findByText(
        /Administrator privileges granted to target_user@example.com/i,
      ),
    ).toBeInTheDocument();
  });

  it("disables administrator switch when viewing one's own account", async () => {
    vi.mocked(api.getAdminUser).mockResolvedValue({
      ...otherUser,
      id: loggedInAdmin.id,
      email: loggedInAdmin.email,
      is_admin: true,
    });

    setup(loggedInAdmin.id);

    expect(
      await screen.findByRole("heading", {
        name: /current_admin@example.com/i,
      }),
    ).toBeInTheDocument();

    const adminSwitch = screen.getByRole("switch", {
      name: `Administrator privileges for ${loggedInAdmin.email}`,
    });
    expect(adminSwitch).toBeChecked();
    expect(adminSwitch).toBeDisabled();

    expect(
      screen.getByText("You cannot remove your own administrator privileges"),
    ).toBeInTheDocument();
  });

  it("displays error message if promotion fails", async () => {
    vi.mocked(api.updateAdminUser).mockRejectedValue(
      new Error("Failed to update role on server"),
    );

    const user = setup();
    const adminSwitch = await screen.findByRole("switch", {
      name: `Administrator privileges for ${otherUser.email}`,
    });

    await user.click(adminSwitch);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Failed to update role on server",
    );
  });

  it("allows an administrator to reset a user password, forcing rotation on next login", async () => {
    vi.mocked(api.updateAdminUser).mockResolvedValue({
      ...otherUser,
      must_change_password: true,
    });

    const user = setup();
    const resetBtn = await screen.findByRole("button", {
      name: /Reset Password/i,
    });
    await user.click(resetBtn);

    expect(
      screen.getByRole("heading", { name: "Reset Password" }),
    ).toBeInTheDocument();
    const scrollBody = screen
      .getByLabelText("New Temporary Password")
      .closest(".overflow-y-auto");
    expect(scrollBody).toBeInTheDocument();
    expect(scrollBody).not.toContainElement(
      screen.getByRole("button", { name: "Reset Password" }),
    );

    const input = screen.getByLabelText(/New Temporary Password/i);
    await user.type(input, "TemporaryPass456!");

    const submitBtn = screen.getByRole("button", { name: "Reset Password" });
    await user.click(submitBtn);

    await waitFor(() => {
      expect(api.updateAdminUser).toHaveBeenCalledWith(otherUser.id, {
        password: "TemporaryPass456!",
        must_change_password: true,
      });
    });

    expect(
      await screen.findByText(
        new RegExp(`Temporary password set for ${otherUser.email}`, "i"),
      ),
    ).toBeInTheDocument();
  });

  it("submits a generated temporary password and discards it after the reset", async () => {
    vi.mocked(api.updateAdminUser).mockResolvedValue({
      ...otherUser,
      must_change_password: true,
    });
    const user = setup();
    const resetButton = await screen.findByRole("button", {
      name: "Reset Password",
    });
    await user.click(resetButton);
    await user.click(screen.getByRole("button", { name: "Generate Password" }));
    const password = (
      screen.getByLabelText("New Temporary Password") as HTMLInputElement
    ).value;
    expect(api.updateAdminUser).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Reset Password" }));
    await waitFor(() =>
      expect(api.updateAdminUser).toHaveBeenCalledWith(otherUser.id, {
        password,
        must_change_password: true,
      }),
    );
    await screen.findByText(/Temporary password set/);
    expect(screen.queryByDisplayValue(password)).not.toBeInTheDocument();
    await user.click(resetButton);
    expect(screen.getByLabelText("New Temporary Password")).toHaveValue("");
    expect(
      screen.queryByRole("button", { name: "Copy password" }),
    ).not.toBeInTheDocument();
  });

  it("discards a generated password when cancelling a detail reset", async () => {
    const user = setup();
    const resetButton = await screen.findByRole("button", {
      name: "Reset Password",
    });
    await user.click(resetButton);
    await user.click(screen.getByRole("button", { name: "Generate Password" }));
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    await user.click(resetButton);
    expect(screen.getByLabelText("New Temporary Password")).toHaveValue("");
    expect(
      screen.queryByRole("button", { name: "Copy password" }),
    ).not.toBeInTheDocument();
  });

  it("displays error in dialog if password reset fails", async () => {
    vi.mocked(api.updateAdminUser).mockRejectedValue(
      new Error("Password does not meet complexity requirements"),
    );

    const user = setup();
    const resetBtn = await screen.findByRole("button", {
      name: /Reset Password/i,
    });
    await user.click(resetBtn);

    const input = screen.getByLabelText(/New Temporary Password/i);
    await user.type(input, "short");

    const submitBtn = screen.getByRole("button", { name: "Reset Password" });
    await user.click(submitBtn);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Password does not meet complexity requirements",
    );
    expect(
      screen.getByRole("heading", { name: "Reset Password" }),
    ).toBeInTheDocument();
  });

  it("toggles user invitation status and shows feedback", async () => {
    vi.mocked(api.updateAdminUser).mockResolvedValue({
      ...otherUser,
      is_invited: false,
    });

    const user = setup();
    const invitedSwitch = await screen.findByRole("switch", {
      name: `Invitation access for ${otherUser.email}`,
    });
    expect(invitedSwitch).toBeChecked();

    await user.click(invitedSwitch);

    await waitFor(() => {
      expect(api.updateAdminUser).toHaveBeenCalledWith(otherUser.id, {
        is_invited: false,
      });
    });
    expect(
      await screen.findByText(`Invitation revoked for ${otherUser.email}.`),
    ).toBeInTheDocument();
  });

  it("disables invitation revocation for the acting administrator", async () => {
    vi.mocked(api.getAdminUser).mockResolvedValue({
      ...otherUser,
      id: loggedInAdmin.id,
      email: loggedInAdmin.email,
      is_admin: true,
      is_invited: true,
    });

    setup(loggedInAdmin.id);

    const invitedSwitch = await screen.findByRole("switch", {
      name: `Invitation access for ${loggedInAdmin.email}`,
    });
    expect(invitedSwitch).toBeChecked();
    expect(invitedSwitch).toBeDisabled();
    expect(
      screen.getByText("You cannot revoke your own invitation"),
    ).toBeInTheDocument();
  });

  it("surfaces 400 errors when revoking invitation fails (e.g. bootstrap admin)", async () => {
    vi.mocked(api.updateAdminUser).mockRejectedValue(
      new AxiosError("Bad Request", "ERR_BAD_REQUEST", undefined, undefined, {
        status: 400,
        data: {
          detail:
            "You cannot revoke the invitation of your own or the bootstrap administrator account.",
        },
        statusText: "Bad Request",
        headers: {},
        config: {} as never,
      }),
    );

    const user = setup();
    const invitedSwitch = await screen.findByRole("switch", {
      name: `Invitation access for ${otherUser.email}`,
    });
    await user.click(invitedSwitch);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "You cannot revoke the invitation of your own or the bootstrap administrator account.",
    );
  });

  it("toggles user scanning access and individual scan active state, surfacing errors cleanly", async () => {
    vi.mocked(api.updateAdminUser)
      .mockResolvedValueOnce({ ...otherUser, scanning_enabled: false })
      .mockRejectedValueOnce(new Error("Scanning toggle failed"));
    vi.mocked(api.listAdminScans).mockResolvedValue({
      scans: [
        {
          id: "u-scan-1",
          user_id: otherUser.id,
          user_email: otherUser.email,
          target_id: "t-1",
          provider_id: 1,
          provider_name: "Recreation.gov",
          campground_id: "cg-1",
          campground_name: "Upper Pines",
          start_date: "2027-07-01",
          end_date: "2027-07-03",
          status: "active",
          is_active: true,
          is_eligible: true,
          user_scanning_enabled: true,
          last_checked_at: null,
          found_count: 1,
          created_at: "2026-10-01T00:00:00Z",
        },
      ],
      total: 1,
    });
    vi.mocked(api.updateAdminScan)
      .mockResolvedValueOnce({} as never)
      .mockRejectedValueOnce(new Error("Scan pause failed"));

    const user = setup();
    const scanningSwitch = await screen.findByRole("switch", {
      name: `Scanning access for ${otherUser.email}`,
    });
    await user.click(scanningSwitch);
    await waitFor(() => {
      expect(api.updateAdminUser).toHaveBeenCalledWith(otherUser.id, {
        scanning_enabled: false,
      });
    });
    expect(await screen.findByText(/Scanning suspended/i)).toBeInTheDocument();

    // Error on scanning toggle surfaces alert
    await user.click(scanningSwitch);
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Scanning toggle failed",
    );

    // Toggle individual scan from user detail page (success then error)
    const scanSwitch = screen.getByRole("switch", {
      name: /Upper Pines/i,
    });
    await user.click(scanSwitch);
    await waitFor(() => {
      expect(api.updateAdminScan).toHaveBeenCalledWith("u-scan-1", {
        is_active: false,
      });
    });
    expect(await screen.findByText("Scan paused.")).toBeInTheDocument();

    await user.click(scanSwitch);
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Scan pause failed",
    );
  });

  it("renders error fallback when the requested user cannot be loaded", async () => {
    const notFoundErr = new AxiosError(
      "Not Found",
      "ERR_BAD_REQUEST",
      undefined,
      undefined,
      {
        status: 404,
        data: { detail: "User not found" },
        statusText: "Not Found",
        headers: {},
        config: {} as never,
      },
    );
    vi.mocked(api.getAdminUser)
      .mockRejectedValueOnce(notFoundErr)
      .mockResolvedValueOnce(otherUser);
    const user = setup("missing-user");
    await waitFor(() => expect(api.getAdminUser).toHaveBeenCalledTimes(1));
    expect(
      await screen.findByText(/User not found or error loading user/i),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(
      await screen.findByRole("heading", { name: /target_user@example.com/i }),
    ).toBeInTheDocument();
  });

  it("handles revoking admin, enabling suspended user, toggling invite access, scan list errors, and resuming a scan", async () => {
    const scansErr = new AxiosError(
      "Bad Request",
      "ERR_BAD_REQUEST",
      undefined,
      undefined,
      {
        status: 400,
        data: { detail: "Scans query failed" },
        statusText: "Bad Request",
        headers: {},
        config: {} as never,
      },
    );
    const suspendedAdmin: AdminUserDetailResponse = {
      ...otherUser,
      is_admin: true,
      is_invited: false,
      scanning_enabled: false,
      has_pushover_token: true,
      must_change_password: true,
      total_scans: 1,
      active_scans: 0,
    };
    vi.mocked(api.getAdminUser).mockResolvedValue(suspendedAdmin);
    vi.mocked(api.updateAdminUser).mockResolvedValue({
      ...suspendedAdmin,
      is_admin: false,
      is_invited: true,
      scanning_enabled: true,
    });
    vi.mocked(api.updateAdminScan).mockResolvedValue({} as never);
    vi.mocked(api.listAdminScans)
      .mockRejectedValueOnce(scansErr)
      .mockResolvedValue({
        scans: [
          {
            id: "u-scan-paused",
            user_id: suspendedAdmin.id,
            user_email: suspendedAdmin.email,
            target_id: "t-2",
            provider_id: 2,
            provider_name: "ReserveCalifornia",
            destination_type: "recreation_area",
            coverage_mode: "all",
            campground_id: null,
            campground_name: null,
            destination_name: "Yosemite Area",
            start_date: "2027-07-01",
            end_date: "2027-07-03",
            status: "paused",
            is_active: false,
            is_eligible: false,
            user_scanning_enabled: false,
            last_checked_at: "2027-01-01T12:00:00Z",
            found_count: 0,
            created_at: "2026-10-01T00:00:00Z",
          },
        ],
        total: 1,
      });

    const user = setup(suspendedAdmin.id);
    expect(
      await screen.findByText(/Failed to load user scans/i),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("Yosemite Area")).toBeInTheDocument();

    // Paused scan switch is disabled while user's scanning access is suspended
    expect(
      screen.getByRole("switch", { name: /Yosemite Area/i }),
    ).toBeDisabled();

    // Revoke admin, grant invite access, and re-enable scanning
    await user.click(
      screen.getByRole("switch", {
        name: `Administrator privileges for ${suspendedAdmin.email}`,
      }),
    );
    expect(
      await screen.findByText(/Administrator privileges revoked/i),
    ).toBeInTheDocument();

    await user.click(
      screen.getByRole("switch", {
        name: `Invitation access for ${suspendedAdmin.email}`,
      }),
    );
    expect(
      await screen.findByText(/Invitation granted to/i),
    ).toBeInTheDocument();

    await user.click(
      screen.getByRole("switch", {
        name: `Scanning access for ${suspendedAdmin.email}`,
      }),
    );
    expect(await screen.findByText(/Scanning enabled/i)).toBeInTheDocument();
  });

  it("disables self-deletion in AdminUserDetail when viewing own account", async () => {
    vi.mocked(api.getAdminUser).mockResolvedValue({
      ...otherUser,
      id: loggedInAdmin.id,
      email: loggedInAdmin.email,
      is_admin: true,
    });
    setup(loggedInAdmin.id);
    expect(
      await screen.findByRole("heading", { name: loggedInAdmin.email }),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Use your Profile page to delete your own account\./i),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Delete user account" }),
    ).toBeDisabled();
  });

  it("confirms target email, handles API errors inline, and deletes another user then navigates back to /admin/users", async () => {
    const user = setup();
    expect(
      await screen.findByRole("heading", { name: otherUser.email }),
    ).toBeInTheDocument();

    await user.click(
      screen.getByRole("button", { name: "Delete user account" }),
    );
    const dialog = await screen.findByRole("dialog");
    const emailInput = within(dialog).getByLabelText(
      /Type target_user@example\.com/i,
    );
    const submitBtn = within(dialog).getByRole("button", {
      name: "Permanently delete user",
    });

    await user.type(emailInput, "wrong@example.com");
    await user.click(submitBtn);
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      /That email does not match this user's email\./i,
    );
    expect(api.deleteAdminUser).not.toHaveBeenCalled();

    // Backend rejection displays inline error inside dialog
    const protectedErr = new AxiosError(
      "Bad Request",
      "ERR_BAD_REQUEST",
      undefined,
      undefined,
      {
        status: 400,
        statusText: "Bad Request",
        headers: {},
        config: {} as never,
        data: {
          detail: {
            error: "ERR_LAST_ADMIN_PROTECTED",
            message:
              "You cannot delete the only administrator account. Promote another user to administrator first.",
          },
        },
      },
    );
    vi.mocked(api.deleteAdminUser).mockRejectedValueOnce(protectedErr);

    await user.clear(emailInput);
    await user.type(emailInput, otherUser.email);
    await user.click(submitBtn);
    expect(await within(dialog).findByRole("alert")).toHaveTextContent(
      /only administrator account/i,
    );

    // Succeeding deletion redirects to /admin/users
    vi.mocked(api.deleteAdminUser).mockResolvedValueOnce({
      status: "deleted",
      user_id: otherUser.id,
      auth0_identity_deleted: false,
    });
    await user.click(submitBtn);

    await waitFor(() => {
      expect(api.deleteAdminUser).toHaveBeenCalledTimes(2);
      expect(screen.getByText("Users List Page")).toBeInTheDocument();
    });
  });
});
