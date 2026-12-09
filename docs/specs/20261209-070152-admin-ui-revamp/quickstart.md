# Quickstart Validation Guide: Admin UI Revamp

**Feature**: [spec.md](spec.md)
**Contracts**: [admin-api.md](contracts/admin-api.md) · [admin-ui.md](contracts/admin-ui.md)
**Date**: 2026-12-09

Use this guide to validate the Admin UI Revamp end-to-end once implementation is complete.

---

## 1. Prerequisites & Schema Sync

Ensure dependencies are installed and regenerate the frontend TypeScript client after updating backend Pydantic schemas:

```bash
task install
task api:generate
```

---

## 2. Automated Quality Gates

Run the full backend and frontend verification suites through `go-task`:

```bash
# Static boundaries, linting, and type checking
task backend:imports
task lint
task check

# Full test suites (Python backend/worker + React/Vitest frontend)
task backend:test
task frontend:test
```

### Targeted Verification Suites

- **Backend Admin, Trends, Operations & Standalone**:
  ```bash
  uv run pytest tests/server/routers/test_admin.py \
    tests/server/routers/test_trends.py \
    tests/server/routers/test_operations.py \
    tests/server/test_standalone_admin.py
  ```
- **Frontend Admin Shell, Charts & Pages**:
  ```bash
  pnpm exec vitest run --config src/frontend/vite.config.ts \
    src/frontend/components/AdminNav.test.tsx \
    src/frontend/components/admin/ \
    src/frontend/pages/admin/
  ```

---

## 3. Visual Regression & Responsive Validation

Verify desktop (`1280px+`), tablet (`768px`), and mobile (`375px–390px`) layouts in both light and dark themes (including zero horizontal overflow and dark-mode chart tooltip contrast):

```bash
# Refresh snapshots after intentional visual changes and review diffs
pnpm run snapshot:update
pnpm run snapshot:check
```

Key visual states to verify in captured PNGs:

- Admin Overview Pulse (desktop light/dark, mobile light) — health strip, attention queue, deduplication KPI, compact timing footer.
- Admin Metrics & Trends (`usage`, `worker`, `api`, `provider` domains + expanded Focus modal + per-chart table view + high-cardinality legend + dark-mode hover tooltip).
- Admin Operations (live queue/workers + Recent Task Results immediately visible with dynamic provider filter; partial/stale degraded state).
- Admin Scans (unified search + filter toolbar with real provider names, active filter chips) and Admin Audit Log (filters + mobile card layout).
- Standalone mode degradation on Overview, Operations, and Metrics & Trends.

---

## 4. Live Local Stack Walkthrough

Start the local development stack (`task dev` for distributed mode, or `uv run camply serve` for standalone mode) and confirm:

1. **Navigation & Attention Badges**: Sidebar groups routes under Monitor / Manage / Governance, collapses cleanly on desktop, switches to a focus-trapped drawer on mobile, displays live badges for pending invitations and overdue targets, and renders clickable breadcrumbs on User, Scan, and Target detail pages.
2. **Overview Pulse**: Health strip accurately reflects live queue/workers/providers; clicking overdue targets or pending invitations lands on pre-filtered management views.
3. **Metrics & Trends**: Switching domains and ranges (`24h` / `7d` / `30d`) persists in the URL; hovering one chart synchronizes the cursor across sibling charts; toggling/isolating legend series works without compressing chart height; expanding a chart displays full-width detail + per-series stats; Secondary Diagnostics collapses cleanly and flags active error anomalies.
4. **Live Operations**: Recent Task Results lists all configured/observed providers dynamically, distinguishes application outcomes from worker completion, and links cleanly to Workers trends.
5. **Authorization**: Accessing any `/api/admin/*` endpoint or `/admin/*` route as a non-admin user returns `403` / redirects cleanly.
