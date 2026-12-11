"""Export pre-generated campground coordinates for the /providers coverage map."""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import os
import tempfile
from datetime import UTC, datetime
from pathlib import Path

DEFAULT_OUTPUT = (
    Path(__file__).resolve().parent.parent
    / "src"
    / "frontend"
    / "public"
    / "data"
    / "provider-coverage.json"
)


MAX_LATITUDE = 90
MAX_LONGITUDE = 180


def _valid_coord(lat: float | None, lng: float | None) -> bool:
    """Return True when ``(lat, lng)`` is a mappable non-zero coordinate pair."""
    if lat is None or lng is None:
        return False
    if not (math.isfinite(lat) and math.isfinite(lng)):
        return False
    if abs(lat) > MAX_LATITUDE or abs(lng) > MAX_LONGITUDE:
        return False
    return not (lat == 0 and lng == 0)


async def _populate_all_providers(*, provider_ids: list[int] | None = None) -> None:
    """Populate metadata for all registered providers."""
    from camply.providers import PROVIDERS

    targets = provider_ids or list(PROVIDERS.keys())
    for pid in targets:
        provider_cls = PROVIDERS[pid]
        instance = provider_cls()
        name = instance.provider.name
        try:
            print(f"[{pid:2d}] Populating {name}...", flush=True)
            await instance.populate_database()
            print(f"[{pid:2d}] Done: {name}", flush=True)
        except Exception as exc:
            print(f"[{pid:2d}] WARN {name} failed: {exc}", flush=True)
        finally:
            await instance.async_client.aclose()


async def _export_coverage(*, output_path: Path) -> None:
    """Query enabled campgrounds with coordinates and write compact JSON."""
    from sqlalchemy import select

    from camply.db.config import db
    from camply.db.models.campgrounds import Campground
    from camply.db.models.providers import Provider
    from camply.db.models.recreation_area import RecreationArea

    async with db.get_session() as session:
        providers_rows = (
            (await session.execute(select(Provider).order_by(Provider.id)))
            .scalars()
            .all()
        )
        rec_areas = {
            row.id: (row.latitude, row.longitude)
            for row in (
                await session.execute(
                    select(
                        RecreationArea.id,
                        RecreationArea.latitude,
                        RecreationArea.longitude,
                    )
                )
            ).all()
        }
        campgrounds = (
            await session.execute(
                select(
                    Campground.provider_id,
                    Campground.name,
                    Campground.latitude,
                    Campground.longitude,
                    Campground.recreation_area_id,
                ).where(Campground.enabled.is_(True))
            )
        ).all()

    provider_meta: dict[str, dict[str, object]] = {
        str(p.id): {"name": p.name, "count": 0} for p in providers_rows
    }
    points: list[list[object]] = []

    for pid, name, lat, lng, rec_area_id in campgrounds:
        pid_key = str(pid)
        if pid_key in provider_meta:
            provider_meta[pid_key]["count"] = int(provider_meta[pid_key]["count"]) + 1
        if not _valid_coord(lat, lng) and rec_area_id in rec_areas:
            lat, lng = rec_areas[rec_area_id]
        if not _valid_coord(lat, lng):
            continue
        assert lat is not None and lng is not None
        points.append([round(float(lng), 3), round(float(lat), 3), int(pid), name])

    points.sort(key=lambda item: (item[2], item[0], item[1], item[3]))
    payload = {
        "generatedAt": datetime.now(tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "providers": provider_meta,
        "points": points,
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(payload, separators=(",", ":"), ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    size_kb = output_path.stat().st_size / 1024
    print(
        f"Wrote {output_path} ({size_kb:.1f} KB): {len(points)} mappable campgrounds across {len(provider_meta)} providers.",
        flush=True,
    )


def main() -> None:
    """CLI entrypoint for exporting static provider coverage data."""
    parser = argparse.ArgumentParser(
        description="Export pre-generated campground coordinates for the /providers coverage map.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="Destination JSON file path.",
    )
    parser.add_argument(
        "--populate",
        action="store_true",
        help="Populate a temporary SQLite database from upstream provider metadata before exporting.",
    )
    args = parser.parse_args()

    if args.populate:
        import platformdirs

        with tempfile.TemporaryDirectory(prefix="camply-coverage-") as tmpdir:
            tmp_path = Path(tmpdir)
            data_dir = tmp_path / "data"
            data_dir.mkdir(mode=0o700, exist_ok=True)
            platformdirs.user_data_dir = lambda *a, **kw: str(data_dir)
            db_path = tmp_path / "coverage.sqlite"
            os.environ["CAMPLY_DB_DRIVERNAME"] = "sqlite+aiosqlite"
            os.environ["CAMPLY_DB_HOST"] = f"/{db_path}"

            from camply.db.migration import upgrade_database

            upgrade_database()

            async def run() -> None:
                await _populate_all_providers()
                await _export_coverage(output_path=args.output)

            asyncio.run(run())
    else:
        asyncio.run(_export_coverage(output_path=args.output))


if __name__ == "__main__":
    main()
