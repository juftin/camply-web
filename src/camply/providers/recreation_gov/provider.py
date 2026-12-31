import asyncio
import time
import zipfile
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, ClassVar
from urllib.parse import urlencode, urljoin
from zoneinfo import ZoneInfoNotFoundError

import httpx2
import ijson
import platformdirs
import rich.progress
import structlog
from pydantic import ValidationError
from sqlalchemy import select, update

from camply.db.config import db
from camply.db.data.providers import RecreationDotGov
from camply.db.models import Campground, Provider, RecreationArea
from camply.providers.base import (
    BaseProvider,
    CampgroundCapabilities,
    ProviderOfferingCapabilities,
)
from camply.providers.dto import (
    CampgroundSearchResult,
    CampsiteDTO,
    CampsiteType,
    OfferingDescriptor,
    OfferingOpeningDTO,
    OfferingSearchResult,
    ProviderSearchQuery,
    ProviderSearchResult,
    RecreationAreaSearchResult,
    SearchEntityType,
)
from camply.providers.errors import ProviderError
from camply.providers.recreation_gov.config import RecreationGovConfig
from camply.providers.recreation_gov.models.address import AddressData, AddressPopulator
from camply.providers.recreation_gov.models.api import (
    CampsiteAvailabilityResponse,
    RecDotGovAttribute,
    RecDotGovAvailabilityParams,
    RecDotGovCampsite,
    RecDotGovCampsiteResponse,
    RecDotGovCampsiteSearchParams,
    RecDotGovEquipment,
    RecDotGovSearchEnvelope,
    RecDotGovSearchResponse,
    RecDotGovSearchResult,
    RecreationGovCampsiteMetadata,
)
from camply.providers.recreation_gov.models.campgrounds import RecDotGovCampgroundData
from camply.providers.recreation_gov.models.enums import (
    CabinKeywords,
    RecDotGovAvailabilityStatus,
    RecDotGovEquipmentType,
    RVKeywords,
    TentKeywords,
)
from camply.providers.recreation_gov.models.recreation_area import (
    RecDotGovRecreationAreaData,
)
from camply.providers.recreation_gov.offerings import (
    RecreationOffering,
    RecreationOpening,
    offering_coordinates,
    valid_child_coordinates,
)
from camply.providers.recreation_gov.permits import (
    DESOLATION_ID,
    parse_permit_catalog,
    parse_permit_day,
    permit_day_eligible,
)
from camply.providers.recreation_gov.tours import (
    MAMMOTH_ID,
    parse_tour_catalog,
    read_tour_day,
    tour_facility_id,
)
from camply.providers.utils import (
    is_rv_equipment_name,
    normalize_country_code,
    normalize_equipment_labels,
    normalize_state_code,
    parse_vehicle_length_feet,
)

_PERMIT_REQUEST_DAYS = 3
_MAX_SEARCH_RECORDS = 500000
_STATE_CODE_LENGTH = 2
_NEGATIVE_ATTR_VALUES = frozenset(
    {"", "no", "none", "0", "false", "n/a", "not allowed"}
)
_NON_ELECTRIC_KEYWORDS = (
    "nonelectric",
    "non-electric",
    "non electric",
    "no electric",
    "unelectrified",
)

logger = structlog.getLogger()


def map_campsite_type(type_str: str | None) -> CampsiteType:
    """
    Map raw campsite type string to standardized CampsiteType enum.
    """
    if not type_str:
        return CampsiteType.OTHER
    type_lower = type_str.lower()
    if any(member.value in type_lower for member in TentKeywords):
        return CampsiteType.TENT
    if any(member.value in type_lower for member in RVKeywords):
        return CampsiteType.RV
    if any(member.value in type_lower for member in CabinKeywords):
        return CampsiteType.CABIN
    return CampsiteType.OTHER


def _type_indicates_electric(type_str: str | None) -> bool:
    """Return True when a campsite type string describes an electric site."""
    if not type_str:
        return False
    low_type = type_str.lower()
    return "electric" in low_type and not any(
        neg in low_type for neg in _NON_ELECTRIC_KEYWORDS
    )


def check_is_electric(campsite: RecDotGovCampsite) -> bool:
    """
    Check if a campsite supports electric hookup.
    """
    if _type_indicates_electric(campsite.type):
        return True
    for attr in campsite.attributes:
        if (
            "electric" in attr.attribute_name.lower()
            or "electricity" in attr.attribute_name.lower()
        ):
            val = str(attr.attribute_value).strip().lower()
            if val not in _NEGATIVE_ATTR_VALUES:
                return True
    return False


@dataclass
class ZippedDataContents:
    """
    TypedDict for Zipped Data Contents
    """

    json_file: str
    data_model: type[AddressPopulator]
    addresses: str


@dataclass
class _FacilityCapabilityAccumulator:
    """Mutable per-facility capability accumulator populated while streaming RIDB JSON."""

    campsite_types: set[str] = field(default_factory=set)
    has_electric: bool = False
    has_water: bool = False
    has_sewer: bool = False
    pets_allowed: bool = False
    ada_accessible: bool = False
    max_rv_length: int | None = None

    def freeze(self) -> CampgroundCapabilities:
        """Return immutable ``CampgroundCapabilities`` snapshot."""
        return CampgroundCapabilities(
            campsite_types=sorted(self.campsite_types) if self.campsite_types else None,
            has_electric=self.has_electric,
            has_water=self.has_water,
            has_sewer=self.has_sewer,
            pets_allowed=self.pets_allowed,
            ada_accessible=self.ada_accessible,
            max_rv_length=self.max_rv_length,
        )


def _apply_ridb_attribute(
    caps: _FacilityCapabilityAccumulator, *, attr_name: str, attr_val: str
) -> None:
    """Apply a verified RIDB campsite attribute onto a facility capability accumulator."""
    low_name = attr_name.strip().lower()
    low_val = attr_val.strip().lower()
    if low_val in _NEGATIVE_ATTR_VALUES:
        return
    if "electric" in low_name or "electricity" in low_name:
        caps.has_electric = True
    elif (
        "water hookup" in low_name
        or "drinking water" in low_name
        or "potable water" in low_name
        or low_name == "water"
    ):
        caps.has_water = True
    elif "sewer" in low_name:
        caps.has_sewer = True
    elif "pet" in low_name and "no pet" not in low_name:
        caps.pets_allowed = True
    elif "ada" in low_name or "accessible" in low_name:
        caps.ada_accessible = True
    elif "max vehicle length" in low_name or "rv max length" in low_name:
        if parsed_len := parse_vehicle_length_feet(attr_val):
            caps.max_rv_length = max(caps.max_rv_length or 0, parsed_len)


def _stream_ridb_campsites(
    zipped: zipfile.ZipFile,
) -> tuple[dict[str, _FacilityCapabilityAccumulator], dict[str, str]]:
    """Stream overnight campsite records into facility capability accumulators."""
    accumulators: dict[str, _FacilityCapabilityAccumulator] = {}
    campsite_to_facility: dict[str, str] = {}
    with zipped.open("Campsites_API_v1.json") as stream:
        for rec in ijson.items(stream, "RECDATA.item"):
            if str(rec.get("TypeOfUse") or "").strip().lower() == "day":
                continue
            facility_id = str(rec.get("FacilityID") or "").strip()
            campsite_id = str(rec.get("CampsiteID") or "").strip()
            if not facility_id or not campsite_id:
                continue
            campsite_to_facility[campsite_id] = facility_id
            caps = accumulators.setdefault(
                facility_id, _FacilityCapabilityAccumulator()
            )
            if raw_type := rec.get("CampsiteType"):
                low_type = str(raw_type).lower()
                caps.campsite_types.add(map_campsite_type(str(raw_type)).value)
                if "electric" in low_type and not any(
                    neg in low_type for neg in _NON_ELECTRIC_KEYWORDS
                ):
                    caps.has_electric = True
            accessible = rec.get("CampsiteAccessible")
            if accessible is True or str(accessible).strip().lower() in {
                "true",
                "1",
                "yes",
            }:
                caps.ada_accessible = True
    return accumulators, campsite_to_facility


def _stream_ridb_attributes(
    zipped: zipfile.ZipFile,
    accumulators: dict[str, _FacilityCapabilityAccumulator],
    campsite_to_facility: dict[str, str],
) -> None:
    """Apply streamed ``CampsiteAttributes_API_v1.json`` entries per overnight facility."""
    with zipped.open("CampsiteAttributes_API_v1.json") as stream:
        for rec in ijson.items(stream, "RECDATA.item"):
            entity_id = str(rec.get("EntityID") or rec.get("CampsiteID") or "").strip()
            if (facility_id := campsite_to_facility.get(entity_id)) is None:
                continue
            _apply_ridb_attribute(
                accumulators[facility_id],
                attr_name=str(rec.get("AttributeName") or ""),
                attr_val=str(rec.get("AttributeValue") or ""),
            )


def _stream_ridb_equipment(
    zipped: zipfile.ZipFile,
    accumulators: dict[str, _FacilityCapabilityAccumulator],
    campsite_to_facility: dict[str, str],
) -> None:
    """Apply streamed ``PermittedEquipment_API_v1.json`` entries per overnight facility."""
    with zipped.open("PermittedEquipment_API_v1.json") as stream:
        for rec in ijson.items(stream, "RECDATA.item"):
            campsite_id = str(
                rec.get("CampsiteID") or rec.get("EntityID") or ""
            ).strip()
            if (facility_id := campsite_to_facility.get(campsite_id)) is None:
                continue
            caps = accumulators[facility_id]
            eq_name = str(rec.get("EquipmentName") or "").strip()
            if is_rv_equipment_name(eq_name):
                caps.campsite_types.add(CampsiteType.RV.value)
                if eq_len := parse_vehicle_length_feet(rec.get("MaxLength")):
                    caps.max_rv_length = max(caps.max_rv_length or 0, eq_len)
            elif "tent" in eq_name.lower():
                caps.campsite_types.add(CampsiteType.TENT.value)


def _extract_ridb_facility_capabilities(
    zipped: zipfile.ZipFile,
) -> dict[str, CampgroundCapabilities] | None:
    """Stream optional RIDB campsite, attribute, and equipment files with bounded memory."""
    namelist = set(zipped.namelist())
    if "Campsites_API_v1.json" not in namelist:
        return None
    accumulators, campsite_to_facility = _stream_ridb_campsites(zipped)
    if campsite_to_facility and "CampsiteAttributes_API_v1.json" in namelist:
        _stream_ridb_attributes(zipped, accumulators, campsite_to_facility)
    if campsite_to_facility and "PermittedEquipment_API_v1.json" in namelist:
        _stream_ridb_equipment(zipped, accumulators, campsite_to_facility)
    return {facility_id: acc.freeze() for facility_id, acc in accumulators.items()}


def _read_catalog(data_file: Path, contents: ZippedDataContents) -> AddressPopulator:
    """Parse large offline JSON/archive data off the application's event loop."""
    with zipfile.ZipFile(data_file, "r") as zipped:
        addresses = AddressData.model_validate_json(
            zipped.read(contents.addresses)
        ).to_mapping()
        parsed = contents.data_model.model_validate_json(
            zipped.read(contents.json_file)
        )
        parsed.ADDRESSES = addresses
        if isinstance(parsed, RecDotGovCampgroundData):
            parsed.FACILITY_CAPABILITIES = _extract_ridb_facility_capabilities(zipped)
        return parsed


def _offering_search_coordinates(
    item: RecDotGovSearchResult, venue: RecDotGovSearchResult | None
) -> tuple[float, float] | None:
    """Recognize tour search pins copied from the venue rather than the tour."""
    coordinates = offering_coordinates(item.latitude, item.longitude)
    if (
        item.entity_type == "tour"
        and venue
        and coordinates == offering_coordinates(venue.latitude, venue.longitude)
    ):
        return None
    return coordinates


class RecreationGovProvider(BaseProvider):
    """
    Recreation.gov Provider Class
    """

    config = RecreationGovConfig()
    offering_capabilities: ClassVar[ProviderOfferingCapabilities] = (
        ProviderOfferingCapabilities(wilderness_permits=True, scheduled_tours=True)
    )
    """Wilderness permit and scheduled tour support for Recreation.gov."""

    @property
    def provider(self) -> Provider:
        """
        Return the provider instance.
        """
        return RecreationDotGov

    async def _offering_json(
        self, path: str, params: dict[str, str] | None = None
    ) -> object:
        response = await self.async_client.get(
            urljoin(self.config.base_url, path),
            params=params,
            headers=self.headers | {"Accept": "application/json"},
            timeout=30.0,
        )
        response.raise_for_status()
        return response.json()

    async def fetch_permit_catalog(
        self, facility_id: str = DESOLATION_ID
    ) -> list[RecreationOffering]:
        """Fetch a public permit divisions for one facility."""
        return parse_permit_catalog(
            await self._offering_json(f"api/permitcontent/{facility_id}"), facility_id
        )

    async def fetch_offering_catalog(self) -> list[RecreationOffering]:
        """Read the public catalog and enrich the booking models we can monitor."""
        listings = [
            item
            async for page in self._search_pages_for_filter(
                "",
                ["entity_type:(permit OR tour OR ticketfacility)"],
                skip_invalid=True,
            )
            for item in page.results
            if item.entity_type in {"permit", "tour", "ticketfacility"}
            and item.entity_id.isascii()
            and item.entity_id.isdecimal()
            and item.name.strip()
        ]
        area_ids = {
            (item.entity_type, item.entity_id): item.parent_id
            for item in listings
            if item.entity_type in {"permit", "ticketfacility"}
        }
        venues = {
            item.entity_id: item
            for item in listings
            if item.entity_type == "ticketfacility"
        }
        facilities: dict[str, object] = {}
        catalog: list[RecreationOffering] = []
        now = datetime.now(UTC)
        for item in listings:
            native_id = item.entity_id
            facility_id = native_id
            url = f"https://www.recreation.gov/permits/{native_id}"
            if item.entity_type == "ticketfacility":
                url = f"https://www.recreation.gov/ticket/facility/{native_id}"
            elif item.entity_type == "tour":
                parent = item.parent_id or ""
                if parent.isascii() and parent.isdecimal():
                    facility_id = parent
                url = "https://www.recreation.gov/search?" + urlencode({"q": item.name})
            listing = RecreationOffering(
                kind="wilderness_permit"
                if item.entity_type == "permit"
                else "scheduled_tour",
                facility_id=facility_id,
                native_id=native_id
                if item.entity_type == "tour"
                else f"facility:{native_id}",
                name=item.name,
                facility_name=item.parent_name or item.name,
                timezone=item.time_zone or "UTC",
                booking_url=url,
                party_limit=None,
                reservable=item.reservable,
                monitorable=None,
                coordinates=_offering_search_coordinates(
                    item, venues.get(item.parent_id or "")
                ),
                recreation_area_id=area_ids.get(
                    (
                        "ticketfacility"
                        if item.entity_type == "tour"
                        else item.entity_type,
                        facility_id,
                    )
                ),
            )
            try:
                if item.entity_type == "permit":
                    divisions = await self.fetch_permit_catalog(native_id)
                    if native_id != DESOLATION_ID:
                        days = [
                            now.date() + timedelta(days=offset)
                            for offset in range(7, 10)
                        ]
                        ids = {
                            division.native_id
                            for division in divisions
                            if division.monitorable
                        }
                        evidence = (
                            await self.fetch_permit_dates(
                                dict.fromkeys(days, ids),
                                now,
                                facility_id=native_id,
                                require_public=True,
                            )
                            if ids
                            else {}
                        )
                        supported = {
                            division_id
                            for (_, division_id), rows in evidence.items()
                            if rows is not None
                        }
                        divisions = [
                            replace(
                                division,
                                reservable=False
                                if division.native_id not in supported
                                and item.reservable is False
                                else division.reservable,
                                monitorable=True
                                if division.native_id in supported
                                else None,
                                check_dates=division.native_id not in supported,
                            )
                            if division.monitorable
                            else division
                            for division in divisions
                        ]
                    catalog.extend(
                        replace(
                            division,
                            coordinates=valid_child_coordinates(
                                division.coordinates, listing.coordinates
                            ),
                            recreation_area_id=listing.recreation_area_id,
                        )
                        for division in divisions
                    )
                elif item.entity_type == "tour":
                    detail = await self._offering_json(f"api/ticket/tour/{native_id}")
                    facility_id = tour_facility_id(detail, native_id)
                    venue = venues.get(facility_id)
                    listing = replace(
                        listing,
                        facility_id=facility_id,
                        booking_url=f"https://www.recreation.gov/ticket/{facility_id}/ticket/{native_id}",
                        coordinates=_offering_search_coordinates(item, venue),
                        recreation_area_id=area_ids.get(
                            ("ticketfacility", facility_id)
                        ),
                    )
                    if facility_id not in facilities:
                        facilities[facility_id] = await self._offering_json(
                            f"api/ticket/facility/{facility_id}"
                        )
                    tour = parse_tour_catalog(
                        facilities[facility_id],
                        detail,
                        facility_id=facility_id,
                        tour_id=native_id,
                    )
                    venue_coordinates = (
                        offering_coordinates(venue.latitude, venue.longitude)
                        if venue
                        else None
                    )
                    tour_coordinates = valid_child_coordinates(
                        tour.coordinates, venue_coordinates
                    )
                    listing = replace(
                        tour,
                        coordinates=tour_coordinates or listing.coordinates,
                        recreation_area_id=listing.recreation_area_id,
                    )
            except (httpx2.HTTPError, ProviderError, ValueError, ZoneInfoNotFoundError):
                logger.warning(
                    "Offering details unavailable",
                    facility_id=facility_id,
                    offering_id=native_id,
                )
            catalog.append(listing)
        return catalog

    async def fetch_permit_dates(
        self,
        dates: dict[date, set[str]],
        now: datetime,
        *,
        facility_id: str = DESOLATION_ID,
        require_public: bool = False,
        fail_fast: bool = False,
    ) -> dict[tuple[date, str], list[RecreationOpening] | None]:
        """Fetch each requested date once and keep per-division failures isolated."""
        results: dict[tuple[date, str], list[RecreationOpening] | None] = {
            (day, division): []
            for day, divisions in dates.items()
            for division in divisions
        }
        chunks: list[list[date]] = []
        for day in sorted(dates):
            if facility_id == DESOLATION_ID and not permit_day_eligible(day, now):
                continue
            if (
                not chunks
                or len(chunks[-1]) == _PERMIT_REQUEST_DAYS
                or day != chunks[-1][-1] + timedelta(days=1)
            ):
                chunks.append([])
            chunks[-1].append(day)

        for chunk in chunks:
            try:
                body = await self._offering_json(
                    f"api/permits/{facility_id}/availability",
                    {
                        "start_date": f"{chunk[0].isoformat()}T00:00:00.000Z",
                        "end_date": f"{chunk[-1].isoformat()}T00:00:00.000Z",
                        "commercial_acct": "false",
                        "is_lottery": "false",
                    },
                )
            except (httpx2.HTTPError, ProviderError, ValueError) as exc:
                if fail_fast and not isinstance(exc, ValueError):
                    raise
                results.update(
                    dict.fromkeys(
                        (day, division) for day in chunk for division in dates[day]
                    )
                )
                continue
            for day in chunk:
                for division in dates[day]:
                    try:
                        results[day, division] = parse_permit_day(
                            body,
                            {division},
                            day,
                            now,
                            facility_id,
                            require_public=require_public,
                        )
                    except ValueError:
                        results[day, division] = None
        return results

    async def fetch_tour_dates(
        self,
        dates: dict[date, set[str]],
        now: datetime,
        *,
        facility_id: str = MAMMOTH_ID,
        timezone: str = "America/Chicago",
        confirmed_capacity: set[tuple[date, str]] | None = None,
        fail_fast: bool = False,
    ) -> dict[tuple[date, str], list[RecreationOpening] | None]:
        """Share facility requests while isolating malformed departures by tour."""
        results: dict[tuple[date, str], list[RecreationOpening] | None] = {}
        for day, tours in sorted(dates.items()):
            try:
                body = await self._offering_json(
                    f"api/ticket/availability/facility/{facility_id}",
                    {"date": day.isoformat()},
                )
            except (httpx2.HTTPError, ProviderError, ValueError) as exc:
                if fail_fast and not isinstance(exc, ValueError):
                    raise
                results.update(dict.fromkeys((day, tour) for tour in tours))
                continue
            for tour in tours:
                try:
                    openings, verified = read_tour_day(
                        body,
                        day,
                        now,
                        facility_id=facility_id,
                        tour_id=tour,
                        timezone=timezone,
                    )
                    results[day, tour] = openings
                    if verified and confirmed_capacity is not None:
                        confirmed_capacity.add((day, tour))
                except ValueError:
                    results[day, tour] = None
        return results

    async def search_upstream(
        self, query: ProviderSearchQuery
    ) -> list[ProviderSearchResult]:
        """Use upstream relevance and paginate until enough eligible results exist."""
        return await self._search_pages(query)

    async def _complete_search(
        self, query: ProviderSearchQuery
    ) -> list[ProviderSearchResult]:
        """Exhaust native search pages independently of the public display limit."""
        return await self._search_pages(query, complete=True)

    async def get_campground(self, campground_id: str) -> CampgroundSearchResult:
        """Resolve a native campground using exact entity filtering upstream."""
        campground_id = self._native_id(campground_id)
        results = await self._search_pages(
            ProviderSearchQuery(entity_type=SearchEntityType.CAMPGROUND),
            complete=True,
            entity_id=campground_id,
        )
        for result in results:
            if (
                isinstance(result, CampgroundSearchResult)
                and result.campground_id == campground_id
            ):
                return result
        raise ValueError(f"Unknown or unbookable campground ID: {campground_id}")

    async def get_recreation_area(
        self, recreation_area_id: str
    ) -> RecreationAreaSearchResult:
        """Resolve an exact recreation-area entity independently of its children."""
        recreation_area_id = self._native_id(recreation_area_id)
        results = await self._search_pages(
            ProviderSearchQuery(entity_type=SearchEntityType.RECREATION_AREA),
            complete=True,
            entity_id=recreation_area_id,
        )
        for result in results:
            if (
                isinstance(result, RecreationAreaSearchResult)
                and result.recreation_area_id == recreation_area_id
            ):
                return result
        raise ValueError(f"Unknown recreation-area ID: {recreation_area_id}")

    async def filter_campgrounds(
        self,
        campgrounds: list[CampgroundSearchResult],
        *,
        query: str = "",
        state: str | None = None,
    ) -> list[CampgroundSearchResult]:
        """Retain native relevance within bounded batches of selected identities."""
        request = ProviderSearchQuery(
            query=query.strip(),
            state=state.strip().upper() if state is not None else None,
            entity_type=SearchEntityType.CAMPGROUND,
        )
        if not request.query:
            return await super().filter_campgrounds(campgrounds, state=state)
        matched: set[str] = set()
        native_ids = list(dict.fromkeys(c.campground_id for c in campgrounds))
        batch_size = 50
        for start in range(0, len(native_ids), batch_size):
            records = await self._search_pages(
                request,
                complete=True,
                entity_ids=native_ids[start : start + batch_size],
            )
            matched.update(
                result.campground_id
                for result in records
                if isinstance(result, CampgroundSearchResult)
            )
        return [result for result in campgrounds if result.campground_id in matched]

    async def _search_pages(
        self,
        query: ProviderSearchQuery,
        *,
        complete: bool = False,
        entity_id: str | None = None,
        entity_ids: list[str] | None = None,
    ) -> list[ProviderSearchResult]:
        """Validate and aggregate complete pages or stop at a discovery limit."""
        results: dict[tuple[str, str], ProviderSearchResult] = {}
        filters = self._search_filters(query, entity_id, entity_ids)
        async for page in self._search_pages_for_filter(query.query, filters):
            for item in page.results:
                result = self._to_search_result(item)
                if result is not None and result.matches(query, match_text=False):
                    results[(item.entity_type, item.entity_id)] = result
            if not complete and len(results) >= query.limit:
                break
        return list(results.values())

    async def _search_pages_for_filter(
        self, query: str, filters: list[str], *, skip_invalid: bool = False
    ) -> AsyncIterator[RecDotGovSearchResponse]:
        """Yield validated pages until the provider's reported total is reached."""
        start = 0
        expected_total = None
        while True:
            response = await self.async_client.get(
                urljoin(self.config.base_url, self.config.search_endpoint),
                params={"q": query, "fq": filters, "start": start, "size": 50},
                headers={**self.headers, "Referer": self.config.referer_header},
                timeout=30.0,
            )
            response.raise_for_status()
            envelope = RecDotGovSearchEnvelope.model_validate_json(response.content)
            rows = []
            for entry in envelope.results:
                try:
                    rows.append(RecDotGovSearchResult.model_validate(entry))
                except ValidationError:
                    if not skip_invalid:
                        raise
                    logger.warning(
                        "Skipping malformed Recreation.gov catalog listing",
                        page_offset=start,
                    )
            page = RecDotGovSearchResponse(
                start=envelope.start, total=envelope.total, results=rows
            )
            if page.start != start:
                raise ValueError("Recreation.gov returned an unexpected search page")
            if expected_total is None:
                expected_total = page.total
            if page.total != expected_total:
                raise ValueError("Recreation.gov search changed during pagination")
            yield page
            start += len(envelope.results)
            if start >= page.total:
                return
            if not envelope.results or start >= _MAX_SEARCH_RECORDS:
                raise ValueError("Recreation.gov search pagination made no progress")

    @staticmethod
    def _search_filters(
        query: ProviderSearchQuery,
        entity_id: str | None,
        entity_ids: list[str] | None,
    ) -> list[str]:
        """Keep exact native identities separate from relevance text."""
        filters = [
            {
                "campground": "entity_type:campground",
                "recreation_area": "entity_type:recarea",
                None: "entity_type:(campground OR recarea)",
            }[query.entity_type]
        ]
        if query.entity_type == "campground" and query.recreation_area_id is not None:
            filters.append(f"parent_asset_id:{query.recreation_area_id}")
        if entity_id is not None:
            filters.append(f"entity_id:{entity_id}")
        if entity_ids is not None:
            filters.append(f"entity_id:({' OR '.join(entity_ids)})")
        return filters

    @staticmethod
    def _normalized_item_location(
        item: RecDotGovSearchResult,
    ) -> tuple[str | None, str | None]:
        """Normalize ``(state, country)`` codes from a Recreation.gov search record."""
        state = (
            normalize_state_code(
                next(
                    (a.state_code for a in item.addresses if a.state_code),
                    item.state_code,
                ),
                "",
            )
            or None
        )
        country = normalize_country_code(item.country_code, "") or None
        return state, country

    def _to_offering_descriptor(self, item: RecreationOffering) -> OfferingDescriptor:
        """Convert an internal Recreation.gov offering record to the shared DTO."""
        return OfferingDescriptor(
            kind=item.kind,
            provider_id=self.provider.id,
            provider_name=self.provider.name,
            facility_id=item.facility_id,
            facility_name=item.facility_name,
            offering_id=item.native_id,
            name=item.name,
            timezone=item.timezone,
            booking_url=item.booking_url,
            party_limit=item.party_limit,
            active=item.active,
            reservable=item.reservable,
            monitorable=item.monitorable,
            check_dates=item.check_dates,
        )

    @staticmethod
    def _to_opening_dto(item: RecreationOpening) -> OfferingOpeningDTO:
        """Convert an internal Recreation.gov opening record to the shared DTO."""
        return OfferingOpeningDTO(
            offering_id=item.offering_id,
            native_key=item.native_key,
            local_date=item.local_date,
            remaining=item.remaining,
            unit=item.unit,
            starts_at=item.starts_at,
            closes_at=item.closes_at,
        )

    @staticmethod
    def _numeric_id(value: str, label: str = "Recreation.gov ID") -> str:
        """Require a non-blank ASCII decimal ID before URL or Solr interpolation."""
        cleaned = value.strip()
        if not cleaned or not cleaned.isascii() or not cleaned.isdecimal():
            raise ValueError(f"Invalid {label}: expected numeric ID.")
        return cleaned

    @staticmethod
    def _validate_offering_search_args(state: str | None, limit: int) -> str | None:
        """Validate shared offering search bounds and normalize optional state code."""
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("Search limit must be a positive integer.")
        if state is None:
            return None
        normalized = state.strip().upper()
        if (
            len(normalized) != _STATE_CODE_LENGTH
            or not normalized.isascii()
            or not normalized.isalpha()
        ):
            raise ValueError("State code must be a two-letter ASCII code.")
        return normalized

    async def _search_offering_items(
        self,
        query: str,
        filters: list[str],
        *,
        entity_type: str,
        state: str | None,
        limit: int,
        facility_id: str | None = None,
    ) -> list[tuple[RecDotGovSearchResult, str | None, str | None]]:
        """Paginate public Recreation.gov offering search results with shared guards."""
        target_state = self._validate_offering_search_args(state, limit)
        matches: dict[str, tuple[RecDotGovSearchResult, str | None, str | None]] = {}
        async for page in self._search_pages_for_filter(
            query.strip(), filters, skip_invalid=True
        ):
            for item in page.results:
                if (
                    item.entity_type != entity_type
                    or not item.entity_id.isascii()
                    or not item.entity_id.isdecimal()
                    or not item.name.strip()
                ):
                    continue
                if facility_id is not None and item.parent_id != facility_id:
                    continue
                item_state, item_country = self._normalized_item_location(item)
                if target_state is not None and item_state != target_state:
                    continue
                matches.setdefault(item.entity_id, (item, item_state, item_country))
                if len(matches) >= limit:
                    return list(matches.values())
        return list(matches.values())

    async def search_permits(
        self,
        query: str = "",
        *,
        state: str | None = None,
        limit: int = 50,
    ) -> list[OfferingSearchResult]:
        """Search public Recreation.gov wilderness permit facilities."""
        items = await self._search_offering_items(
            query,
            ["entity_type:permit"],
            entity_type="permit",
            state=state,
            limit=limit,
        )
        return [
            OfferingSearchResult(
                kind="wilderness_permit",
                provider_id=self.provider.id,
                provider_name=self.provider.name,
                offering_id=item.entity_id,
                name=item.name,
                facility_id=item.entity_id,
                facility_name=item.name,
                recreation_area_id=item.parent_id,
                recreation_area_name=item.parent_name,
                city=item.city,
                state=item_state,
                country=item_country,
                reservable=item.reservable,
                booking_url=f"https://www.recreation.gov/permits/{item.entity_id}",
            )
            for item, item_state, item_country in items
        ]

    async def list_permit_divisions(
        self,
        facility_id: str,
    ) -> list[OfferingDescriptor]:
        """Fetch permit division descriptors for one Recreation.gov permit facility."""
        resolved_id = self._numeric_id(facility_id, label="permit facility ID")
        divisions = await self.fetch_permit_catalog(resolved_id)
        if resolved_id != DESOLATION_ID:
            # Non-Desolation facilities require date-level verification before
            # being advertised as confirmed monitorable.
            divisions = [
                replace(item, monitorable=None, check_dates=True)
                if item.monitorable is True
                else item
                for item in divisions
            ]
        return [self._to_offering_descriptor(item) for item in divisions]

    async def search_tours(
        self,
        query: str = "",
        *,
        state: str | None = None,
        facility_id: str | None = None,
        limit: int = 50,
    ) -> list[OfferingSearchResult]:
        """Search public Recreation.gov scheduled tours."""
        expected_facility = (
            self._numeric_id(facility_id, label="ticket facility ID")
            if facility_id is not None
            else None
        )
        filters = ["entity_type:tour"]
        if expected_facility is not None:
            filters.append(f"parent_asset_id:{expected_facility}")
        items = await self._search_offering_items(
            query,
            filters,
            entity_type="tour",
            state=state,
            limit=limit,
            facility_id=expected_facility,
        )
        results: list[OfferingSearchResult] = []
        for item, item_state, item_country in items:
            parent = item.parent_id or ""
            resolved_facility = (
                parent if parent.isascii() and parent.isdecimal() else ""
            )
            booking_url = (
                f"https://www.recreation.gov/ticket/{resolved_facility}/ticket/{item.entity_id}"
                if resolved_facility
                else "https://www.recreation.gov/search?" + urlencode({"q": item.name})
            )
            results.append(
                OfferingSearchResult(
                    kind="scheduled_tour",
                    provider_id=self.provider.id,
                    provider_name=self.provider.name,
                    offering_id=item.entity_id,
                    name=item.name,
                    facility_id=resolved_facility,
                    facility_name=item.parent_name,
                    city=item.city,
                    state=item_state,
                    country=item_country,
                    reservable=item.reservable,
                    booking_url=booking_url,
                )
            )
        return results

    async def get_tour(
        self,
        tour_id: str,
    ) -> OfferingDescriptor:
        """Fetch verified metadata for one Recreation.gov scheduled tour."""
        resolved_id = self._numeric_id(tour_id, label="tour ID")
        detail = await self._offering_json(f"api/ticket/tour/{resolved_id}")
        facility_id = tour_facility_id(detail, resolved_id)
        facility = await self._offering_json(f"api/ticket/facility/{facility_id}")
        tour = parse_tour_catalog(
            facility, detail, facility_id=facility_id, tour_id=resolved_id
        )
        return self._to_offering_descriptor(tour)

    async def find_permit_openings(
        self,
        facility_id: str,
        dates: dict[date, set[str]],
        now: datetime,
    ) -> dict[tuple[date, str], list[OfferingOpeningDTO] | None]:
        """Fetch public permit openings while preserving ``None`` for failed checks."""
        resolved_id = self._numeric_id(facility_id, label="permit facility ID")
        raw = await self.fetch_permit_dates(
            dates, now, facility_id=resolved_id, fail_fast=True
        )
        return {
            key: None
            if openings is None
            else [self._to_opening_dto(item) for item in openings]
            for key, openings in raw.items()
        }

    async def find_tour_openings(
        self,
        facility_id: str,
        dates: dict[date, set[str]],
        now: datetime,
        *,
        timezone: str,
    ) -> dict[tuple[date, str], list[OfferingOpeningDTO] | None]:
        """Fetch public tour departure openings while preserving ``None`` for failures."""
        resolved_id = self._numeric_id(facility_id, label="ticket facility ID")
        raw = await self.fetch_tour_dates(
            dates, now, facility_id=resolved_id, timezone=timezone, fail_fast=True
        )
        return {
            key: None
            if openings is None
            else [self._to_opening_dto(item) for item in openings]
            for key, openings in raw.items()
        }

    def _to_search_result(
        self, item: RecDotGovSearchResult
    ) -> ProviderSearchResult | None:
        """Translate the two upstream entity types without inventing park parents."""
        if item.entity_type not in {"campground", "recarea"} or not item.name.strip():
            return None
        if item.entity_type == "campground" and not item.reservable:
            return None
        state, country = self._normalized_item_location(item)
        common: dict[str, Any] = {
            "provider_id": self.provider.id,
            "provider_name": self.provider.name,
            "city": item.city,
            "state": state,
            "country": country,
            "latitude": item.latitude,
            "longitude": item.longitude,
        }
        result: ProviderSearchResult
        if item.entity_type == "recarea":
            result = RecreationAreaSearchResult(
                **common,
                recreation_area_id=item.entity_id,
                recreation_area_name=item.name,
                booking_url=self.get_rec_area_url(item.entity_id),
            )
        else:
            result = CampgroundSearchResult(
                **common,
                campground_id=item.entity_id,
                campground_name=item.name,
                recreation_area_id=item.parent_id,
                recreation_area_name=item.parent_name,
                booking_url=self.get_campground_url(
                    item.entity_id, rec_area_id=item.parent_id
                ),
            )
        return result

    async def sync_metadata(self) -> None:
        """
        Background task to update the database tables.
        """
        await self.populate_database()

    async def enrich_metadata(self) -> None:
        """Retain destination photos and practical details from the cached export."""
        from camply.providers.recreation_gov.enrichment import enrich_metadata

        await enrich_metadata(self)

    async def paginate_recdotgov_campsites(
        self, facility_id: int
    ) -> list[RecDotGovCampsite]:
        """
        Paginate through the Recreation.gov Campsite Metadata.
        """
        endpoint_url = self.config.campsite_search_url
        fq_list = [f"asset_id:{facility_id}"]
        params = RecDotGovCampsiteSearchParams(
            start=0,
            size=1000,
            fq=fq_list,
            include_non_site_specific_campsites=True,
        )
        campsites: list[RecDotGovCampsite] = []
        continue_paginate = True

        headers = self.headers.copy()
        headers.update(
            {
                "Referer": self.config.referer_header,
                "Accept": "application/json",
            }
        )

        while continue_paginate:
            logger.debug(
                "Fetching campsite metadata page",
                facility_id=facility_id,
                start=params.start,
            )
            response = await self.async_client.get(
                endpoint_url,
                params=params.model_dump(),
                headers=headers,
                timeout=30.0,
            )
            response.raise_for_status()
            campsite_response = RecDotGovCampsiteResponse.model_validate_json(
                response.content
            )
            campsites.extend(campsite_response.campsites)
            results = len(campsites)
            params.start = results
            if results >= campsite_response.total or not campsite_response.campsites:
                continue_paginate = False

        return campsites

    async def make_recdotgov_availability_request(
        self,
        campground_id: int,
        month: date,
    ) -> CampsiteAvailabilityResponse:
        """
        Make a monthly availability request to Recreation.gov.
        """
        url = f"{self.config.campsite_availability_url}/{campground_id}/month"
        formatted_month = month.strftime(self.config.api_month_format)
        params = RecDotGovAvailabilityParams(start_date=formatted_month)
        headers = self.headers.copy()
        headers.update(
            {
                "Referer": self.config.referer_header,
                "Accept": "application/json",
            }
        )

        logger.debug(
            "Fetching monthly availability",
            campground_id=campground_id,
            month=formatted_month,
        )
        response = await self.async_client.get(
            url,
            params=params.model_dump(),
            headers=headers,
            timeout=30.0,
        )
        response.raise_for_status()
        return CampsiteAvailabilityResponse.model_validate_json(response.content)

    async def list_campsites(self, park_id: str) -> list[CampsiteDTO]:
        """
        List all campsites in a Recreation.gov campground without date availability queries.
        """
        try:
            facility_id = int(park_id)
        except ValueError as exc:
            raise ValueError(
                f"Invalid Recreation.gov campground ID: {park_id}"
            ) from exc
        raw_sites = await self.paginate_recdotgov_campsites(facility_id=facility_id)
        return [self._campsite_dto_from_metadata(site) for site in raw_sites]

    def _campsite_dto_from_metadata(self, meta_site: RecDotGovCampsite) -> CampsiteDTO:
        """Build a standardized CampsiteDTO directly from Recreation.gov campsite metadata."""
        campsite_type = self._determine_campsite_type(
            site_data=None, meta_site=meta_site
        )
        permitted_eq = meta_site.permitted_equipment
        attrs = meta_site.attributes
        equipment_labels = normalize_equipment_labels(
            eq.equipment_name for eq in permitted_eq
        )
        max_vehicle_length = self._extract_max_vehicle_length(
            campsite_type=campsite_type,
            permitted_eq=permitted_eq,
            attrs=attrs,
        )
        metadata_model = RecreationGovCampsiteMetadata(
            loop=meta_site.loop,
            site=meta_site.name,
            type_of_use=None,
            permitted_equipment=permitted_eq,
            attributes=attrs,
            latitude=meta_site.latitude,
            longitude=meta_site.longitude,
        )
        metadata = metadata_model.model_dump()
        metadata["booking_url"] = (
            f"{self.config.campsite_url_prefix}/{meta_site.campsite_id}"
        )
        capacity = self._extract_capacity(attrs)
        return CampsiteDTO(
            campsite_id=str(meta_site.campsite_id),
            campsite_name=meta_site.name or str(meta_site.campsite_id),
            campsite_type=campsite_type,
            capacity=capacity,
            available_dates=[],
            is_electric=check_is_electric(meta_site),
            is_accessible=meta_site.accessible,
            permitted_equipment=equipment_labels,
            max_vehicle_length=max_vehicle_length,
            metadata=metadata,
        )

    @staticmethod
    def _extract_capacity(attrs: Sequence[RecDotGovAttribute]) -> int:
        """Extract maximum occupancy from Recreation.gov campsite attributes when present."""
        for attr in attrs:
            if attr.attribute_name.strip().lower() in {
                "max num of people",
                "maximum number of people",
            }:
                raw = str(attr.attribute_value).strip()
                if raw.isdecimal():
                    return int(raw)
        return 0

    @staticmethod
    def _extract_max_vehicle_length(
        *,
        campsite_type: CampsiteType,
        permitted_eq: Sequence[RecDotGovEquipment],
        attrs: Sequence[RecDotGovAttribute],
    ) -> int | None:
        """Extract maximum compatible RV or trailer length in whole feet."""
        rv_lengths = [
            parsed
            for eq in permitted_eq
            if is_rv_equipment_name(eq.equipment_name)
            and (parsed := parse_vehicle_length_feet(eq.max_length)) is not None
        ]
        max_vehicle_length = max(rv_lengths) if rv_lengths else None
        if (
            max_vehicle_length is None
            and campsite_type != CampsiteType.TENT
            and (
                not permitted_eq
                or any(is_rv_equipment_name(eq.equipment_name) for eq in permitted_eq)
            )
        ):
            attr_lengths = [
                parsed
                for attr in attrs
                if attr.attribute_name.strip().lower()
                in {"max vehicle length", "rv max length", "driveway length"}
                and (parsed := parse_vehicle_length_feet(str(attr.attribute_value)))
                is not None
            ]
            if attr_lengths:
                max_vehicle_length = max(attr_lengths)
        return max_vehicle_length

    async def find_availabilities(
        self,
        park_id: str,
        start_date: date,
        end_date: date,
    ) -> list[CampsiteDTO]:
        """
        Scan and fetch availabilities.
        """
        if end_date <= start_date:
            raise ValueError("Check-out must be after arrival")

        # Checkout is exclusive, including when it falls on the first of a month.
        months: list[date] = []
        current = date(start_date.year, start_date.month, 1)
        december = 12
        while current < end_date:
            months.append(current)
            if current.month == december:
                current = date(current.year + 1, 1, 1)
            else:
                current = date(current.year, current.month + 1, 1)

        facility_id = int(park_id)

        # Parallel fetch of metadata and availabilities
        campsites_task = asyncio.create_task(
            self.paginate_recdotgov_campsites(facility_id=facility_id)
        )
        availability_tasks = [
            asyncio.create_task(
                self.make_recdotgov_availability_request(
                    campground_id=facility_id, month=m
                )
            )
            for m in months
        ]

        try:
            await asyncio.gather(campsites_task, *availability_tasks)
        except BaseException:
            for task in (campsites_task, *availability_tasks):
                if not task.done() and not task.cancelling():
                    task.cancel()
            await asyncio.gather(
                campsites_task, *availability_tasks, return_exceptions=True
            )
            raise

        metadata_map = {c.campsite_id: c for c in campsites_task.result()}
        return self._process_availability_responses(
            availability_responses=[task.result() for task in availability_tasks],
            metadata_map=metadata_map,
            start_date=start_date,
            end_date=end_date,
        )

    def _process_availability_responses(
        self,
        availability_responses: list[CampsiteAvailabilityResponse],
        metadata_map: dict[int, RecDotGovCampsite],
        start_date: date,
        end_date: date,
    ) -> list[CampsiteDTO]:
        """
        Process raw monthly availability responses into standardized CampsiteDTOs.
        """
        avail_dto_map: dict[str, CampsiteDTO] = {}
        unavail_statuses = {
            RecDotGovAvailabilityStatus.RESERVED.value,
            RecDotGovAvailabilityStatus.NOT_AVAILABLE.value,
            RecDotGovAvailabilityStatus.NOT_RESERVABLE.value,
            RecDotGovAvailabilityStatus.NOT_RESERVABLE_MANAGEMENT.value,
            RecDotGovAvailabilityStatus.NOT_AVAILABLE_CUTOFF.value,
            RecDotGovAvailabilityStatus.LOTTERY.value,
            RecDotGovAvailabilityStatus.OPEN.value,
            RecDotGovAvailabilityStatus.NYR.value,
            RecDotGovAvailabilityStatus.CLOSED.value,
        }

        for parsed_avail in availability_responses:
            for campsite_id, site_data in parsed_avail.campsites.items():
                self._process_single_campsite(
                    campsite_id=campsite_id,
                    site_data=site_data,
                    metadata_map=metadata_map,
                    start_date=start_date,
                    end_date=end_date,
                    unavail_statuses=unavail_statuses,
                    avail_dto_map=avail_dto_map,
                )

        return list(avail_dto_map.values())

    def _get_available_dates(
        self,
        site_data: Any,
        start_date: date,
        end_date: date,
        unavail_statuses: set[str],
    ) -> list[date]:
        """
        Extract and filter available dates within the target range.
        """
        available_dates = []
        for dt, status in site_data.availabilities.items():
            d = dt.date()
            if start_date <= d < end_date and status not in unavail_statuses:
                available_dates.append(d)
        return available_dates

    def _create_campsite_dto(
        self,
        campsite_id: int,
        site_data: Any,
        meta_site: RecDotGovCampsite | None,
        available_dates: list[date],
    ) -> CampsiteDTO:
        """
        Create a strongly-typed CampsiteDTO for a campsite.
        """
        campsite_name = site_data.site
        if meta_site:
            campsite_name = meta_site.name or site_data.site

        campsite_type = self._determine_campsite_type(
            site_data=site_data, meta_site=meta_site
        )

        is_accessible = False
        is_electric = False
        capacity = site_data.max_num_people

        if _type_indicates_electric(site_data.campsite_type):
            is_electric = True

        permitted_eq = []
        attrs = []
        lat = None
        lon = None
        if meta_site:
            is_accessible = meta_site.accessible
            is_electric = check_is_electric(meta_site) or is_electric
            permitted_eq = meta_site.permitted_equipment
            attrs = meta_site.attributes
            lat = meta_site.latitude
            lon = meta_site.longitude

        metadata_model = RecreationGovCampsiteMetadata(
            loop=site_data.loop,
            site=site_data.site,
            type_of_use=site_data.type_of_use,
            permitted_equipment=permitted_eq,
            attributes=attrs,
            latitude=lat,
            longitude=lon,
        )

        equipment_labels = normalize_equipment_labels(
            eq.equipment_name for eq in permitted_eq
        )
        max_vehicle_length = self._extract_max_vehicle_length(
            campsite_type=campsite_type,
            permitted_eq=permitted_eq,
            attrs=attrs,
        )

        return CampsiteDTO(
            campsite_id=str(campsite_id),
            campsite_name=campsite_name,
            campsite_type=campsite_type,
            capacity=capacity,
            available_dates=sorted(available_dates),
            is_electric=is_electric,
            is_accessible=is_accessible,
            permitted_equipment=equipment_labels,
            max_vehicle_length=max_vehicle_length,
            metadata=metadata_model.model_dump(),
        )

    def _process_single_campsite(
        self,
        campsite_id: int,
        site_data: Any,
        metadata_map: dict[int, RecDotGovCampsite],
        start_date: date,
        end_date: date,
        unavail_statuses: set[str],
        avail_dto_map: dict[str, CampsiteDTO],
    ) -> None:
        """
        Process a single campsite's monthly availability.
        """
        available_dates = self._get_available_dates(
            site_data=site_data,
            start_date=start_date,
            end_date=end_date,
            unavail_statuses=unavail_statuses,
        )
        if not available_dates:
            return

        key = str(campsite_id)
        if key in avail_dto_map:
            all_dates = list(set(avail_dto_map[key].available_dates + available_dates))
            all_dates.sort()
            avail_dto_map[key].available_dates = all_dates
        else:
            meta_site = metadata_map.get(campsite_id)
            avail_dto_map[key] = self._create_campsite_dto(
                campsite_id=campsite_id,
                site_data=site_data,
                meta_site=meta_site,
                available_dates=available_dates,
            )

    def _determine_campsite_type(
        self, site_data: Any | None, meta_site: RecDotGovCampsite | None
    ) -> CampsiteType:
        """
        Determine the standardized campsite type from availability and metadata.
        """
        campsite_type = (
            map_campsite_type(site_data.campsite_type)
            if site_data is not None
            else CampsiteType.OTHER
        )
        if campsite_type == CampsiteType.OTHER and meta_site:
            campsite_type = map_campsite_type(meta_site.type)
            if campsite_type == CampsiteType.OTHER and meta_site.permitted_equipment:
                eq_names = {
                    eq.equipment_name.lower()
                    for eq in meta_site.permitted_equipment
                    if eq.equipment_name
                }
                rv_keywords = {member.value for member in RecDotGovEquipmentType}
                if any(any(kw in name for kw in rv_keywords) for name in eq_names):
                    return CampsiteType.RV
                elif any(TentKeywords.TENT.value in name for name in eq_names):
                    return CampsiteType.TENT
        return campsite_type

    data_source: ClassVar[str] = RecreationGovConfig().ridb_export_url
    expiration_time: ClassVar[timedelta] = (
        RecreationGovConfig().offline_cache_expiration
    )
    data_files: ClassVar[list[ZippedDataContents]] = [
        ZippedDataContents(
            json_file="RecAreas_API_v1.json",
            addresses="RecAreaAddresses_API_v1.json",
            data_model=RecDotGovRecreationAreaData,
        ),
        ZippedDataContents(
            json_file="Facilities_API_v1.json",
            addresses="FacilityAddresses_API_v1.json",
            data_model=RecDotGovCampgroundData,
        ),
    ]

    async def download_offline_data(self) -> Path:
        """
        Download offline data for the provider.
        """
        download_dir = Path(
            platformdirs.user_data_dir(appname="camply", ensure_exists=True)
        )
        destination_file = download_dir / "RIDBFullExport_V1_JSON.zip"
        if destination_file.exists():
            age = time.time() - destination_file.stat().st_mtime
            age_delta = timedelta(seconds=age)
            if age_delta < self.expiration_time:
                logger.info(
                    "Using cached offline data",
                    provider=self.provider.name,
                )
                return destination_file
        with destination_file.open("wb") as download_file:
            logger.info(
                "Downloading offline data from %s",
                self.data_source,
                provider=self.provider.name,
            )
            logger.info(
                "Saving Offline data to %s",
                destination_file,
                provider=self.provider.name,
            )
            async with self.async_client.stream("GET", self.data_source) as response:
                total = int(response.headers["Content-Length"])
                with rich.progress.Progress(
                    "[progress.percentage]{task.percentage:>3.0f}%",
                    rich.progress.BarColumn(bar_width=None),
                    rich.progress.DownloadColumn(),
                    rich.progress.TransferSpeedColumn(),
                ) as progress:
                    download_task = progress.add_task("Download", total=total)
                    async for chunk in response.aiter_bytes():
                        download_file.write(chunk)
                        progress.update(
                            download_task, completed=response.num_bytes_downloaded
                        )
        return destination_file

    async def populate_database(self) -> None:
        """
        Process the downloaded offline data.
        """
        logger.info(
            "Populating database",
            provider=self.provider.name,
        )
        async with db.get_session() as session:
            if await session.get(Provider, self.provider.id) is None:
                raise RuntimeError(
                    f"Provider {self.provider.name} (ID {self.provider.id}) not found in database. "
                    "Run database migrations before syncing provider metadata."
                )
        data_file = await self.download_offline_data()
        datasets = [
            await asyncio.to_thread(_read_catalog, data_file, data)
            for data in self.data_files
        ]
        if len(datasets) != len(self.data_files) or any(
            not getattr(dataset, "RECDATA", None) for dataset in datasets
        ):
            raise ValueError(
                "Incomplete Recreation.gov catalog; retaining previous publication"
            )
        async with db.get_session() as session:
            async with session.begin():
                await session.scalar(
                    select(Provider)
                    .where(Provider.id == self.provider.id)
                    .with_for_update()
                )
                for model in (Campground, RecreationArea):
                    await session.execute(
                        update(model)
                        .where(model.provider_id == self.provider.id)
                        .values(enabled=False, reservable=False)
                    )
                for parsed in datasets:
                    await parsed.to_database(session)
                await self.populate_search_table(session, commit=False)
                await session.execute(
                    update(Provider)
                    .where(Provider.id == self.provider.id)
                    .values(catalog_revision=Provider.catalog_revision + 1)
                )

    @classmethod
    def get_rec_area_url(cls, rec_area_id: str) -> str:
        """
        Get the URL for a recreation area
        """
        return f"{cls.config.gateway_url_prefix}/{rec_area_id}"

    @classmethod
    def get_campground_url(
        cls, campground_id: str, *, rec_area_id: str | None = None
    ) -> str:
        """
        Get the URL for a campground
        """
        return f"{cls.config.campground_url_prefix}/{campground_id}"

    @classmethod
    def get_campsite_url(
        cls,
        *,
        campground_id: str,
        campsite_id: str,
        rec_area_id: str | None = None,
    ) -> str:
        """
        Get the direct URL for a campsite
        """
        return f"{cls.config.campsite_url_prefix}/{campsite_id}"
