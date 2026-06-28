from __future__ import annotations

import argparse
import json
import math
import zipfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from statistics import median
from typing import Any


PKR_PER_USD = 280

XLSX_NS = {
    "main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "rel": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "pkgrel": "http://schemas.openxmlformats.org/package/2006/relationships",
}


@dataclass(frozen=True)
class SubjectApartment:
    city: str
    neighborhood: str
    bedrooms: int
    bathrooms: float
    guest_capacity: int
    furnishing_quality: str = "standard"
    parking: bool = False
    self_check_in: bool = False
    amenities_score: float = 25
    rating: float = 4.8
    reviews: int = 0


@dataclass(frozen=True)
class UnitEconomics:
    monthly_rent_pkr: float
    internet_pkr: float = 0
    utilities_pkr: float = 0
    staff_pkr: float = 0
    maintenance_reserve_pkr: float = 0
    furnishing_depreciation_pkr: float = 0
    cleaning_pkr_per_turnover: float = 0
    laundry_pkr_per_turnover: float = 0
    consumables_pkr_per_booked_night: float = 0
    platform_fee_rate: float = 0.15
    tax_rate: float = 0.0
    discount_rate: float = 0.0
    avg_stay_nights: float = 2.0
    regulatory_risk_score: float = 0.0
    risk_penalty_pkr: float = 0.0


@dataclass(frozen=True)
class DemandContext:
    month: int
    year: int = 2026
    base_occupancy: float = 0.30
    weekend_share: float = 8 / 30
    lead_time_days: int = 14
    event_multiplier: float = 1.0
    occupancy_shock: float = 1.0


@dataclass(frozen=True)
class ComparableListing:
    neighborhood: str
    nightly_price_pkr: float
    bedrooms: int
    guest_capacity: int
    rating: float
    reviews: int
    minimum_nights: int
    cancellation_policy: str
    parking: bool
    self_check_in: bool
    amenities_score: float


@dataclass(frozen=True)
class PriceScenario:
    nightly_price_pkr: int
    market_anchor_pkr: float
    expected_occupied_nights: float
    occupancy_probability: float
    gross_revenue_pkr: float
    net_revenue_per_night_pkr: float
    variable_cost_per_booked_night_pkr: float
    contribution_margin_per_night_pkr: float
    fixed_monthly_costs_pkr: float
    risk_penalty_pkr: float
    expected_monthly_profit_pkr: float
    break_even_occupancy: float | None


DEFAULT_CONFIG: dict[str, Any] = {
    "currency": "PKR",
    "fx_pkr_per_usd": PKR_PER_USD,
    "round_to": 250,
    "price_floor_multiplier": 0.65,
    "price_ceiling_multiplier": 1.65,
    "price_elasticity": 1.75,
    "max_occupancy_probability": 0.85,
    "min_occupancy_probability": 0.04,
    "seasonality": {
        "1": 0.92,
        "2": 1.04,
        "3": 1.02,
        "4": 1.12,
        "5": 0.86,
        "6": 0.98,
        "7": 0.96,
        "8": 0.97,
        "9": 0.99,
        "10": 1.03,
        "11": 1.08,
        "12": 1.10,
    },
    "lead_time": [
        {"max_days": 2, "multiplier": 0.88},
        {"max_days": 7, "multiplier": 0.94},
        {"max_days": 21, "multiplier": 1.00},
        {"max_days": 60, "multiplier": 1.04},
        {"max_days": 9999, "multiplier": 1.08},
    ],
    "quality_multiplier": {
        "budget": 0.88,
        "standard": 1.00,
        "premium": 1.14,
        "luxury": 1.30,
    },
}


def load_config(path: str | Path | None) -> dict[str, Any]:
    config = json.loads(json.dumps(DEFAULT_CONFIG))
    if not path:
        return config
    with Path(path).open("r", encoding="utf-8") as handle:
        return deep_merge(config, json.load(handle))


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def optimize_monthly_price(
    subject: SubjectApartment,
    economics: UnitEconomics,
    demand: DemandContext,
    comparables: list[ComparableListing],
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    cfg = config or DEFAULT_CONFIG
    market_anchor = estimate_market_anchor(subject, comparables, cfg)
    price_grid = build_price_grid(market_anchor, cfg)
    nights_in_month = month_length(demand.year, demand.month)
    scenarios = [
        evaluate_price(price, subject, economics, demand, market_anchor, nights_in_month, cfg)
        for price in price_grid
    ]
    winner = max(scenarios, key=lambda scenario: scenario.expected_monthly_profit_pkr)
    return {
        "recommended": scenario_to_dict(winner),
        "market_summary": market_summary(subject, comparables, market_anchor),
        "scenarios": [scenario_to_dict(scenario) for scenario in scenarios],
    }


def optimize_simple_listing(
    area: str,
    bedrooms: int,
    monthly_rent_pkr: float,
    comparables: list[ComparableListing],
    config: dict[str, Any] | None = None,
    city: str = "Lahore",
    month: int = 11,
    guest_capacity: int | None = None,
    furnishing_quality: str = "standard",
    utilities_pkr: float = 35000,
    internet_pkr: float = 8000,
    cleaning_pkr_per_turnover: float = 2500,
    laundry_pkr_per_turnover: float = 1200,
    consumables_pkr_per_booked_night: float = 650,
    platform_fee_rate: float = 0.15,
    base_occupancy: float = 0.30,
) -> dict[str, Any]:
    subject = SubjectApartment(
        city=city,
        neighborhood=area,
        bedrooms=bedrooms,
        bathrooms=max(1, bedrooms),
        guest_capacity=guest_capacity or max(2, bedrooms * 2),
        furnishing_quality=furnishing_quality,
        parking=True,
        self_check_in=True,
        amenities_score=28 if furnishing_quality == "standard" else 32,
        rating=4.8,
        reviews=0,
    )
    economics = UnitEconomics(
        monthly_rent_pkr=monthly_rent_pkr,
        internet_pkr=internet_pkr,
        utilities_pkr=utilities_pkr,
        maintenance_reserve_pkr=max(monthly_rent_pkr * 0.05, 8000),
        furnishing_depreciation_pkr=max(monthly_rent_pkr * 0.10, 15000),
        cleaning_pkr_per_turnover=cleaning_pkr_per_turnover,
        laundry_pkr_per_turnover=laundry_pkr_per_turnover,
        consumables_pkr_per_booked_night=consumables_pkr_per_booked_night,
        platform_fee_rate=platform_fee_rate,
        avg_stay_nights=2.0,
        regulatory_risk_score=0.2,
        risk_penalty_pkr=max(monthly_rent_pkr * 0.05, 5000),
    )
    demand = DemandContext(month=month, base_occupancy=base_occupancy)
    return optimize_monthly_price(subject, economics, demand, comparables, config)


def evaluate_price(
    nightly_price_pkr: int,
    subject: SubjectApartment,
    economics: UnitEconomics,
    demand: DemandContext,
    market_anchor_pkr: float,
    nights_in_month: int,
    config: dict[str, Any],
) -> PriceScenario:
    occupancy_probability = estimate_occupancy_probability(
        nightly_price_pkr, subject, demand, market_anchor_pkr, config
    )
    expected_occupied_nights = nights_in_month * occupancy_probability
    net_revenue = net_revenue_per_night(nightly_price_pkr, economics)
    variable_cost = variable_cost_per_booked_night(economics)
    contribution = net_revenue - variable_cost
    fixed_costs = fixed_monthly_costs(economics)
    risk_penalty = monthly_risk_penalty(economics, fixed_costs)
    profit = expected_occupied_nights * contribution - fixed_costs - risk_penalty
    break_even = fixed_costs / (contribution * nights_in_month) if contribution > 0 else None
    return PriceScenario(
        nightly_price_pkr=nightly_price_pkr,
        market_anchor_pkr=market_anchor_pkr,
        expected_occupied_nights=expected_occupied_nights,
        occupancy_probability=occupancy_probability,
        gross_revenue_pkr=expected_occupied_nights * nightly_price_pkr,
        net_revenue_per_night_pkr=net_revenue,
        variable_cost_per_booked_night_pkr=variable_cost,
        contribution_margin_per_night_pkr=contribution,
        fixed_monthly_costs_pkr=fixed_costs,
        risk_penalty_pkr=risk_penalty,
        expected_monthly_profit_pkr=profit,
        break_even_occupancy=break_even,
    )


def estimate_market_anchor(
    subject: SubjectApartment,
    comparables: list[ComparableListing],
    config: dict[str, Any],
) -> float:
    if not comparables:
        raise ValueError("at least one comparable listing is required")
    weighted_prices: list[tuple[float, float]] = []
    for comp in comparables:
        weight = comparable_weight(subject, comp)
        quality_adjustment = subject_quality_multiplier(subject, config) / comparable_quality_multiplier(comp)
        capacity_adjustment = 1 + max(subject.guest_capacity - comp.guest_capacity, -4) * 0.035
        bedroom_adjustment = 1 + max(subject.bedrooms - comp.bedrooms, -3) * 0.08
        adjusted_price = comp.nightly_price_pkr * quality_adjustment * capacity_adjustment * bedroom_adjustment
        weighted_prices.append((adjusted_price, weight))
    return weighted_percentile(weighted_prices, 0.55)


def estimate_occupancy_probability(
    nightly_price_pkr: float,
    subject: SubjectApartment,
    demand: DemandContext,
    market_anchor_pkr: float,
    config: dict[str, Any],
) -> float:
    season = float(config["seasonality"].get(str(demand.month), 1.0))
    lead = lead_time_multiplier(demand.lead_time_days, config["lead_time"])
    quality = subject_quality_multiplier(subject, config)
    price_index = nightly_price_pkr / market_anchor_pkr
    price_response = math.exp(-float(config["price_elasticity"]) * (price_index - 1))
    probability = (
        demand.base_occupancy
        * season
        * lead
        * demand.event_multiplier
        * demand.occupancy_shock
        * quality
        * price_response
    )
    return clamp(
        probability,
        float(config["min_occupancy_probability"]),
        float(config["max_occupancy_probability"]),
    )


def net_revenue_per_night(nightly_price_pkr: float, economics: UnitEconomics) -> float:
    after_discount = nightly_price_pkr * (1 - economics.discount_rate)
    return after_discount * (1 - economics.platform_fee_rate - economics.tax_rate)


def variable_cost_per_booked_night(economics: UnitEconomics) -> float:
    avg_stay = max(economics.avg_stay_nights, 1)
    turnover_cost = (economics.cleaning_pkr_per_turnover + economics.laundry_pkr_per_turnover) / avg_stay
    return turnover_cost + economics.consumables_pkr_per_booked_night


def lead_time_multiplier(days_until_stay: int, lead_rules: list[dict[str, Any]]) -> float:
    for rule in sorted(lead_rules, key=lambda item: item["max_days"]):
        if days_until_stay <= int(rule["max_days"]):
            return float(rule["multiplier"])
    return 1.0


def fixed_monthly_costs(economics: UnitEconomics) -> float:
    return (
        economics.monthly_rent_pkr
        + economics.internet_pkr
        + economics.utilities_pkr
        + economics.staff_pkr
        + economics.maintenance_reserve_pkr
        + economics.furnishing_depreciation_pkr
    )


def monthly_risk_penalty(economics: UnitEconomics, fixed_costs: float) -> float:
    score_penalty = fixed_costs * clamp(economics.regulatory_risk_score, 0, 1) * 0.25
    return economics.risk_penalty_pkr + score_penalty


def comparable_weight(subject: SubjectApartment, comp: ComparableListing) -> float:
    weight = 1.0
    subject_area = normalize_text(subject.neighborhood)
    comp_area = normalize_text(comp.neighborhood)
    if subject_area and (subject_area in comp_area or comp_area in subject_area):
        weight += 4.0
    if subject.bedrooms == comp.bedrooms:
        weight += 2.0
    else:
        weight += max(0.0, 1.5 - abs(subject.bedrooms - comp.bedrooms) * 0.5)
    if abs(subject.guest_capacity - comp.guest_capacity) <= 1:
        weight += 1.25
    if comp.reviews >= 10:
        weight += 0.75
    return weight


def subject_quality_multiplier(subject: SubjectApartment, config: dict[str, Any]) -> float:
    furnishing = normalize_text(subject.furnishing_quality)
    base = float(config["quality_multiplier"].get(furnishing, 1.0))
    amenity_factor = 1 + clamp((subject.amenities_score - 25) / 100, -0.12, 0.16)
    parking_factor = 1.03 if subject.parking else 1.0
    check_in_factor = 1.025 if subject.self_check_in else 1.0
    rating_factor = 1 + clamp((subject.rating - 4.75) * 0.08, -0.04, 0.04)
    review_factor = 1 + clamp(math.log1p(subject.reviews) / 100, 0, 0.05)
    return base * amenity_factor * parking_factor * check_in_factor * rating_factor * review_factor


def comparable_quality_multiplier(comp: ComparableListing) -> float:
    amenity_factor = 1 + clamp((comp.amenities_score - 25) / 100, -0.12, 0.16)
    parking_factor = 1.03 if comp.parking else 1.0
    check_in_factor = 1.025 if comp.self_check_in else 1.0
    rating_factor = 1 + clamp((comp.rating - 4.75) * 0.08, -0.04, 0.04)
    review_factor = 1 + clamp(math.log1p(comp.reviews) / 100, 0, 0.05)
    return amenity_factor * parking_factor * check_in_factor * rating_factor * review_factor


def build_price_grid(market_anchor_pkr: float, config: dict[str, Any]) -> list[int]:
    low = market_anchor_pkr * float(config["price_floor_multiplier"])
    high = market_anchor_pkr * float(config["price_ceiling_multiplier"])
    step = int(config["round_to"])
    prices = set()
    current = round_price(low, step)
    while current <= high:
        prices.add(current)
        current += step
    prices.add(round_price(market_anchor_pkr, step))
    return sorted(price for price in prices if price > 0)


def market_summary(
    subject: SubjectApartment,
    comparables: list[ComparableListing],
    market_anchor_pkr: float,
) -> dict[str, Any]:
    all_prices = [comp.nightly_price_pkr for comp in comparables]
    matching = [
        comp.nightly_price_pkr
        for comp in comparables
        if normalize_text(subject.neighborhood) in normalize_text(comp.neighborhood)
    ]
    return {
        "comparable_count": len(comparables),
        "city": subject.city,
        "subject_neighborhood": subject.neighborhood,
        "median_comp_price_pkr": round(median(all_prices), 2),
        "matching_neighborhood_count": len(matching),
        "matching_neighborhood_median_pkr": round(median(matching), 2) if matching else None,
        "estimated_market_anchor_pkr": round(market_anchor_pkr, 2),
    }


def scenario_to_dict(scenario: PriceScenario) -> dict[str, Any]:
    return {
        "nightly_price_pkr": scenario.nightly_price_pkr,
        "market_anchor_pkr": round(scenario.market_anchor_pkr, 2),
        "expected_occupied_nights": round(scenario.expected_occupied_nights, 2),
        "occupancy_probability": round(scenario.occupancy_probability, 4),
        "gross_revenue_pkr": round(scenario.gross_revenue_pkr, 2),
        "net_revenue_per_night_pkr": round(scenario.net_revenue_per_night_pkr, 2),
        "variable_cost_per_booked_night_pkr": round(scenario.variable_cost_per_booked_night_pkr, 2),
        "contribution_margin_per_night_pkr": round(scenario.contribution_margin_per_night_pkr, 2),
        "fixed_monthly_costs_pkr": round(scenario.fixed_monthly_costs_pkr, 2),
        "risk_penalty_pkr": round(scenario.risk_penalty_pkr, 2),
        "expected_monthly_profit_pkr": round(scenario.expected_monthly_profit_pkr, 2),
        "break_even_occupancy": round(scenario.break_even_occupancy, 4)
        if scenario.break_even_occupancy is not None
        else None,
    }


def load_comparables_from_xlsx(path: str | Path, fx_pkr_per_usd: float = PKR_PER_USD) -> list[ComparableListing]:
    rows = read_first_xlsx_sheet(path)
    if not rows:
        return []
    headers = [normalize_header(value) for value in rows[0]]
    comparables = []
    for row in rows[1:]:
        record = {headers[index]: row[index] if index < len(row) else "" for index in range(len(headers))}
        if not record.get("neighborhood") or not record.get("nightly_price"):
            continue
        comparables.append(
            ComparableListing(
                neighborhood=str(record["neighborhood"]).strip(),
                nightly_price_pkr=parse_price(record["nightly_price"], fx_pkr_per_usd),
                bedrooms=int(parse_float(record.get("number_of_bedrooms"), 1)),
                guest_capacity=int(parse_float(record.get("guest_capacity"), 2)),
                rating=parse_float(record.get("rating"), 4.75),
                reviews=int(parse_float(record.get("number_of_reviews"), 0)),
                minimum_nights=int(parse_float(record.get("minimum_night_requirement"), 1)),
                cancellation_policy=str(record.get("cancellation_policy", "")).strip(),
                parking=parse_bool(record.get("parking")),
                self_check_in=parse_bool(record.get("self_check_in")),
                amenities_score=parse_float(record.get("amenities_score"), 25),
            )
        )
    return comparables


def read_first_xlsx_sheet(path: str | Path) -> list[list[str]]:
    with zipfile.ZipFile(path) as zf:
        shared_strings = load_shared_strings(zf)
        sheet_path = workbook_sheet_paths(zf)[0]
        root = ET.fromstring(zf.read(sheet_path))
        rows: list[list[str]] = []
        for row in root.findall("main:sheetData/main:row", XLSX_NS):
            values: list[str] = []
            for cell in row.findall("main:c", XLSX_NS):
                idx = column_index(cell.attrib["r"])
                while len(values) <= idx:
                    values.append("")
                values[idx] = xlsx_cell_value(cell, shared_strings)
            rows.append(values)
        return rows


def load_shared_strings(zf: zipfile.ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in zf.namelist():
        return []
    root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
    strings = []
    for item in root.findall("main:si", XLSX_NS):
        strings.append("".join(node.text or "" for node in item.findall(".//main:t", XLSX_NS)))
    return strings


def workbook_sheet_paths(zf: zipfile.ZipFile) -> list[str]:
    workbook = ET.fromstring(zf.read("xl/workbook.xml"))
    rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
    rel_map = {
        rel.attrib["Id"]: rel.attrib["Target"].lstrip("/")
        for rel in rels.findall("pkgrel:Relationship", XLSX_NS)
    }
    paths = []
    for sheet in workbook.findall("main:sheets/main:sheet", XLSX_NS):
        rel_id = sheet.attrib[f"{{{XLSX_NS['rel']}}}id"]
        target = rel_map[rel_id]
        paths.append(target if target.startswith("xl/") else f"xl/{target}")
    return paths


def xlsx_cell_value(cell: ET.Element, shared_strings: list[str]) -> str:
    inline = cell.find("main:is/main:t", XLSX_NS)
    if inline is not None:
        return inline.text or ""
    value = cell.find("main:v", XLSX_NS)
    if value is None:
        return ""
    raw = value.text or ""
    if cell.attrib.get("t") == "s":
        return shared_strings[int(raw)]
    return raw


def column_index(cell_ref: str) -> int:
    letters = "".join(ch for ch in cell_ref if ch.isalpha())
    index = 0
    for letter in letters:
        index = index * 26 + ord(letter.upper()) - ord("A") + 1
    return index - 1


def subject_from_dict(data: dict[str, Any]) -> SubjectApartment:
    return SubjectApartment(
        city=str(data.get("city", "Lahore")),
        neighborhood=str(data["neighborhood"]),
        bedrooms=int(data["bedrooms"]),
        bathrooms=float(data.get("bathrooms", 1)),
        guest_capacity=int(data["guest_capacity"]),
        furnishing_quality=str(data.get("furnishing_quality", "standard")),
        parking=parse_bool(data.get("parking")),
        self_check_in=parse_bool(data.get("self_check_in")),
        amenities_score=parse_float(data.get("amenities_score"), 25),
        rating=parse_float(data.get("rating"), 4.8),
        reviews=int(parse_float(data.get("reviews"), 0)),
    )


def economics_from_dict(data: dict[str, Any]) -> UnitEconomics:
    return UnitEconomics(**{field: data.get(field, UnitEconomics.__dataclass_fields__[field].default) for field in UnitEconomics.__dataclass_fields__})


def demand_from_dict(data: dict[str, Any]) -> DemandContext:
    return DemandContext(**{field: data.get(field, DemandContext.__dataclass_fields__[field].default) for field in DemandContext.__dataclass_fields__})


def parse_price(value: Any, fx_pkr_per_usd: float) -> float:
    text = str(value).strip().replace(",", "")
    if text.startswith("$"):
        return parse_float(text.replace("$", ""), 0) * fx_pkr_per_usd
    if text.upper().startswith("PKR"):
        return parse_float(text.replace("PKR", ""), 0)
    return parse_float(text, 0)


def parse_float(value: Any, default: float = 0) -> float:
    if value is None or value == "":
        return default
    text = str(value).strip().replace(",", "").replace("$", "")
    try:
        return float(text)
    except ValueError:
        return default


def parse_bool(value: Any) -> bool:
    return normalize_text(str(value)) in {"yes", "true", "free", "available", "1"}


def normalize_header(value: Any) -> str:
    return normalize_text(str(value)).replace(" ", "_").replace("-", "_")


def normalize_text(value: str) -> str:
    return " ".join(value.strip().lower().split())


def weighted_percentile(values: list[tuple[float, float]], percentile: float) -> float:
    ordered = sorted(values, key=lambda item: item[0])
    total_weight = sum(weight for _, weight in ordered)
    if total_weight <= 0:
        return median([value for value, _ in ordered])
    threshold = total_weight * percentile
    running = 0.0
    for value, weight in ordered:
        running += weight
        if running >= threshold:
            return value
    return ordered[-1][0]


def month_length(year: int, month: int) -> int:
    if month == 12:
        next_month = date(year + 1, 1, 1)
    else:
        next_month = date(year, month + 1, 1)
    return (next_month - date(year, month, 1)).days


def round_price(value: float, increment: int) -> int:
    if increment <= 0:
        return int(round(value))
    return int(round(value / increment) * increment)


def clamp(value: float, low: float, high: float) -> float:
    return min(max(value, low), high)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Optimize monthly STR profit for Lahore-first apartments.")
    parser.add_argument(
        "--comparables",
        default="/Users/noor/Desktop/short term rentals data.xlsx",
        help="Path to comparable listings .xlsx.",
    )
    parser.add_argument("--subject", help="Optional path to detailed subject apartment JSON.")
    parser.add_argument("--economics", help="Optional path to detailed unit economics JSON.")
    parser.add_argument("--demand", help="Optional path to detailed demand context JSON.")
    parser.add_argument("--config", help="Optional pricing config JSON.")
    parser.add_argument("--area", help="Area/neighborhood, e.g. 'DHA phase 5' or 'Gulberg'.")
    parser.add_argument("--bedrooms", type=int, help="Number of bedrooms.")
    parser.add_argument("--monthly-rent", type=float, help="Monthly rent in PKR.")
    parser.add_argument("--month", type=int, default=11, help="Month number to price, 1-12.")
    parser.add_argument("--guest-capacity", type=int, help="Guest capacity. Defaults to bedrooms x 2.")
    parser.add_argument(
        "--quality",
        choices=["budget", "standard", "premium", "luxury"],
        default="standard",
        help="Furnishing/listing quality.",
    )
    parser.add_argument("--base-occupancy", type=float, default=0.30, help="Expected market occupancy, 0-1.")
    parser.add_argument("--utilities", type=float, default=35000, help="Monthly utilities in PKR.")
    parser.add_argument("--internet", type=float, default=8000, help="Monthly internet in PKR.")
    parser.add_argument("--interactive", action="store_true", help="Ask for area, rooms, rent, and assumptions.")
    parser.add_argument("--json", action="store_true", help="Print full JSON result instead of a short answer.")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    config = load_config(args.config)
    comparables = load_comparables_from_xlsx(args.comparables, float(config["fx_pkr_per_usd"]))
    if args.subject and args.economics and args.demand:
        with Path(args.subject).open("r", encoding="utf-8") as handle:
            subject = subject_from_dict(json.load(handle))
        with Path(args.economics).open("r", encoding="utf-8") as handle:
            economics = economics_from_dict(json.load(handle))
        with Path(args.demand).open("r", encoding="utf-8") as handle:
            demand = demand_from_dict(json.load(handle))
        result = optimize_monthly_price(subject, economics, demand, comparables, config)
    else:
        simple = collect_simple_inputs(args)
        result = optimize_simple_listing(comparables=comparables, config=config, **simple)
    print(json.dumps(result, indent=2) if args.json else format_recommendation(result))


def collect_simple_inputs(args: argparse.Namespace) -> dict[str, Any]:
    if args.interactive:
        area = prompt_text("Area/neighborhood", args.area)
        bedrooms = prompt_int("Bedrooms", args.bedrooms)
        monthly_rent = prompt_float("Monthly rent in PKR", args.monthly_rent)
        month = prompt_int("Month number, 1-12", args.month)
        quality = prompt_text("Quality: budget, standard, premium, luxury", args.quality)
    else:
        missing = [
            name
            for name, value in {
                "--area": args.area,
                "--bedrooms": args.bedrooms,
                "--monthly-rent": args.monthly_rent,
            }.items()
            if value is None
        ]
        if missing:
            raise SystemExit(f"Missing {', '.join(missing)}. Add --interactive to be prompted.")
        area = args.area
        bedrooms = args.bedrooms
        monthly_rent = args.monthly_rent
        month = args.month
        quality = args.quality
    return {
        "area": area,
        "bedrooms": bedrooms,
        "monthly_rent_pkr": monthly_rent,
        "month": month,
        "guest_capacity": args.guest_capacity,
        "furnishing_quality": quality,
        "base_occupancy": args.base_occupancy,
        "utilities_pkr": args.utilities,
        "internet_pkr": args.internet,
    }


def format_recommendation(result: dict[str, Any]) -> str:
    recommended = result["recommended"]
    summary = result["market_summary"]
    profit = recommended["expected_monthly_profit_pkr"]
    viable = "YES" if profit > 0 and recommended["break_even_occupancy"] <= 0.85 else "NO"
    lines = [
        "Recommended pricing",
        f"Area: {summary['subject_neighborhood']}",
        f"Comparable listings used: {summary['comparable_count']}",
        f"Matching area comps: {summary['matching_neighborhood_count']}",
        f"Market anchor: PKR {summary['estimated_market_anchor_pkr']:,.0f}/night",
        f"Best nightly price: PKR {recommended['nightly_price_pkr']:,.0f}",
        f"Expected occupied nights: {recommended['expected_occupied_nights']:.2f}",
        f"Expected monthly profit: PKR {profit:,.0f}",
        f"Break-even occupancy: {recommended['break_even_occupancy'] * 100:.1f}%",
        f"Sub-lease viable under these assumptions: {viable}",
    ]
    return "\n".join(lines)


def prompt_text(label: str, default: str | None = None) -> str:
    suffix = f" [{default}]" if default else ""
    value = input(f"{label}{suffix}: ").strip()
    return value or str(default or "")


def prompt_int(label: str, default: int | None = None) -> int:
    return int(prompt_text(label, str(default) if default is not None else None))


def prompt_float(label: str, default: float | None = None) -> float:
    return float(prompt_text(label, str(default) if default is not None else None))


if __name__ == "__main__":
    main()
