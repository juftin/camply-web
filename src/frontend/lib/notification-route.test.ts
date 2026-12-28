import { expect, it } from "vitest";
import { notificationRoute } from "./notification-route";

it("accepts only validated scan and dashboard tap routes", () => {
  const route = "/dashboard/scans/d24622f4-fc5e-4a99-b3f7-521d06ee0834#results";
  expect(notificationRoute(route)).toBe(route);
  const campsiteRoute =
    "/dashboard/scans/d24622f4-fc5e-4a99-b3f7-521d06ee0834?campsite_id=site-42#results";
  expect(notificationRoute(campsiteRoute)).toBe(campsiteRoute);
  const encodedRoute =
    "/dashboard/scans/d24622f4-fc5e-4a99-b3f7-521d06ee0834?campground_id=cg%207&campsite_id=site%2042#results";
  expect(notificationRoute(encodedRoute)).toBe(encodedRoute);
  expect(notificationRoute("/dashboard")).toBe("/dashboard");
  expect(notificationRoute("/notifications")).toBe("/notifications");
  expect(notificationRoute("//evil.example.test")).toBeUndefined();
  expect(notificationRoute("/dashboard/../admin")).toBeUndefined();
  expect(notificationRoute("/dashboard\n")).toBeUndefined();
});
