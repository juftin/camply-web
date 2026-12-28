interface LocationContext {
  request: Request & {
    cf?: {
      latitude?: string | number;
      longitude?: string | number;
    };
  };
}

function parseCoordinate(
  value: string | number | undefined,
  limit: number,
): number | null {
  if (typeof value === "number") {
    return Number.isFinite(value) && Math.abs(value) <= limit ? value : null;
  }
  if (typeof value === "string" && value.trim() !== "") {
    const parsed = Number(value);
    return Number.isFinite(parsed) && Math.abs(parsed) <= limit ? parsed : null;
  }
  return null;
}

/** Return approximate coordinates from Cloudflare edge metadata with no external calls. */
export async function onRequestGet({
  request,
}: LocationContext): Promise<Response> {
  const latitude = parseCoordinate(request.cf?.latitude, 90);
  const longitude = parseCoordinate(request.cf?.longitude, 180);
  const hasCoordinates = latitude !== null && longitude !== null;
  return Response.json(
    {
      latitude: hasCoordinates ? latitude : null,
      longitude: hasCoordinates ? longitude : null,
    },
    {
      headers: {
        "Cache-Control": "no-store",
      },
    },
  );
}
