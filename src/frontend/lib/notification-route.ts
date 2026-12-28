export function notificationRoute(value?: string): string | undefined {
  if (!value || value !== value.trim()) return undefined;
  return /^(?:\/notifications|\/dashboard(?:\/scans\/[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12}(?:\?(?:campsite_id|campground_id)=[^&#\s]+(?:&(?:campsite_id|campground_id)=[^&#\s]+)?)?(?:#results)?)?)$/i.test(
    value,
  )
    ? value
    : undefined;
}
