import userEvent from "@testing-library/user-event";
import { render, screen, within, act } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi, beforeEach } from "vitest";
import { Layout } from "./Layout";
import { Browser } from "@capacitor/browser";
import { getMobileServer } from "@/lib/mobile-server";
import {
  ACCOUNT_DELETED_STORAGE_KEY,
  storeAccountDeletedNotice,
} from "@/lib/account-deletion-notice";

const mockAuth = {
  user: null as Record<string, unknown> | null,
  signupEnabled: true,
  autoLogin: false,
  inviteOnly: false,
  isInvited: true,
};
vi.mock("@/hooks/useAuth", () => ({
  useAuth: () => mockAuth,
}));
vi.mock("@/components/theme-toggle", () => ({ ThemeToggle: () => null }));
vi.stubGlobal("scrollTo", vi.fn());
const matchMedia = vi.fn((query: string) => ({
  matches: false,
  media: query,
  addEventListener: vi.fn(),
  removeEventListener: vi.fn(),
}));
vi.stubGlobal("matchMedia", matchMedia);
vi.mock("@/components/CamplyLogo", () => ({
  CamplyLogo: () => <span>camply</span>,
}));
vi.mock("@capacitor/browser", () => ({ Browser: { open: vi.fn() } }));
vi.mock("@/lib/mobile-server", () => ({ getMobileServer: vi.fn(() => null) }));

describe("Layout", () => {
  beforeEach(() => {
    sessionStorage.clear();
    vi.mocked(getMobileServer).mockReturnValue(null);
  });

  it("links the footer to the bundled docs with full browser navigation", () => {
    render(
      <MemoryRouter>
        <Layout>Content</Layout>
      </MemoryRouter>,
    );
    const link = within(screen.getByRole("contentinfo")).getByRole("link", {
      name: "Docs",
    });
    expect(link).toHaveAttribute("href", `${import.meta.env.BASE_URL}docs/`);
    expect(link).not.toHaveAttribute("data-discover");
  });

  it("opens docs in the native browser sheet on mobile", async () => {
    vi.mocked(getMobileServer).mockReturnValue({
      url: "https://example.com/",
      auth0ClientId: "",
    });
    vi.mocked(Browser.open).mockResolvedValueOnce();
    render(
      <MemoryRouter>
        <Layout>Content</Layout>
      </MemoryRouter>,
    );
    await userEvent.click(screen.getByRole("link", { name: "Docs" }));
    expect(Browser.open).toHaveBeenCalledWith({
      url: "https://example.com/docs/",
    });
  });

  it("renders, consumes once, and dismisses the session deletion confirmation notice", async () => {
    const user = userEvent.setup();
    sessionStorage.setItem(
      ACCOUNT_DELETED_STORAGE_KEY,
      JSON.stringify({ authMode: "session", auth0IdentityDeleted: false }),
    );
    render(
      <MemoryRouter>
        <Layout>Content</Layout>
      </MemoryRouter>,
    );

    const status = screen.getByRole("status");
    expect(status).toHaveTextContent(/Camply deleted your account and data\./i);
    expect(sessionStorage.getItem(ACCOUNT_DELETED_STORAGE_KEY)).toBeNull();

    await user.click(screen.getByRole("button", { name: "Dismiss notice" }));
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("renders login-retained notice on event when external login stays active", () => {
    render(
      <MemoryRouter>
        <Layout>Content</Layout>
      </MemoryRouter>,
    );
    expect(screen.queryByRole("status")).not.toBeInTheDocument();

    act(() => {
      storeAccountDeletedNotice({
        authMode: "auth0",
        auth0IdentityDeleted: false,
      });
    });

    const status = screen.getByRole("status");
    expect(status).toHaveTextContent(
      /Camply deleted your account and data\. Your login stays active\. Signing in again creates a new empty account\./i,
    );
    expect(sessionStorage.getItem(ACCOUNT_DELETED_STORAGE_KEY)).toBeNull();

    act(() => {
      storeAccountDeletedNotice({
        authMode: "auth0",
        auth0IdentityDeleted: true,
      });
    });
    expect(screen.getByRole("status")).toHaveTextContent(
      /Camply deleted your account, data, and login\./i,
    );
  });

  it("shows and dismisses the unconfigured notifications reminder banner", async () => {
    const user = userEvent.setup();
    mockAuth.user = {
      id: "camper-unconf",
      email: "camper@example.test",
      is_invited: true,
      is_admin: false,
      scanning_enabled: true,
      pushover_token: null,
      notification_providers: [],
      notifications_configured: false,
    };
    try {
      render(
        <MemoryRouter initialEntries={["/dashboard"]}>
          <Layout>Content</Layout>
        </MemoryRouter>,
      );
      expect(
        screen.getByRole("region", { name: "Notification setup reminder" }),
      ).toBeInTheDocument();
      await user.click(
        screen.getByRole("button", { name: "Dismiss notifications reminder" }),
      );
      expect(
        screen.queryByRole("region", { name: "Notification setup reminder" }),
      ).not.toBeInTheDocument();
    } finally {
      mockAuth.user = null;
    }
  });
});

it("opens the mobile navigation and closes it after following a link", async () => {
  const user = userEvent.setup();
  render(
    <MemoryRouter>
      <Layout>Content</Layout>
    </MemoryRouter>,
  );

  const trigger = screen.getByRole("button", { name: "Toggle mobile menu" });
  await user.click(trigger);
  const drawer = screen.getByRole("dialog", { name: "Navigation" });
  await user.click(within(drawer).getByRole("link", { name: "Providers" }));
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(trigger).toHaveAttribute("aria-expanded", "false");
});

it("navigates without smooth scrolling when reduced motion is preferred", async () => {
  const user = userEvent.setup();
  matchMedia.mockImplementation((query) => ({
    matches: query === "(prefers-reduced-motion: reduce)",
    media: query,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
  }));
  try {
    render(
      <MemoryRouter>
        <Layout>Content</Layout>
      </MemoryRouter>,
    );
    await user.click(screen.getByRole("link", { name: "Contact" }));
    expect(window.scrollTo).toHaveBeenLastCalledWith({
      top: 0,
      behavior: "instant",
    });
  } finally {
    matchMedia.mockImplementation((query) => ({
      matches: false,
      media: query,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    }));
  }
});
