"""Industry valuation multiple benchmarks and taxonomy mapping.

Based on BizBuySell 5-year closed transaction dataset (Q3 2021 - Q2 2026)
and digital business brokerage comps (SaaS, eCommerce, Amazon FBA, Content).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class IndustryBenchmark:
    sector: str
    sub_industry: str
    earnings_multiple: float
    revenue_multiple: float
    median_sale_price: int


# Sector-level averages (BizBuySell Q3 2021 - Q2 2026)
SECTOR_BENCHMARKS: dict[str, IndustryBenchmark] = {
    "Online & Technology": IndustryBenchmark("Online & Technology", "Online & Technology", 3.28, 1.09, 850_000),
    "Automotive & Boat": IndustryBenchmark("Automotive & Boat", "Automotive & Boat", 3.10, 0.71, 500_000),
    "Manufacturing": IndustryBenchmark("Manufacturing", "Manufacturing", 3.04, 0.73, 726_914),
    "Wholesale & Distribution": IndustryBenchmark("Wholesale & Distribution", "Wholesale & Distribution", 2.93, 0.55, 604_000),
    "Education & Children": IndustryBenchmark("Education & Children", "Education & Children", 2.89, 0.84, 350_000),
    "Entertainment & Recreation": IndustryBenchmark("Entertainment & Recreation", "Entertainment & Recreation", 2.81, 0.91, 375_000),
    "Health Care & Fitness": IndustryBenchmark("Health Care & Fitness", "Health Care & Fitness", 2.72, 0.75, 441_162),
    "Building & Construction": IndustryBenchmark("Building & Construction", "Building & Construction", 2.65, 0.59, 750_500),
    "Retail": IndustryBenchmark("Retail", "Retail", 2.63, 0.55, 286_000),
    "Service Businesses": IndustryBenchmark("Service Businesses", "Service Businesses", 2.61, 0.83, 350_000),
    "Pet Services": IndustryBenchmark("Pet Services", "Pet Services", 2.59, 0.73, 226_000),
    "Communication & Media": IndustryBenchmark("Communication & Media", "Communication & Media", 2.47, 0.91, 365_000),
    "Financial Services": IndustryBenchmark("Financial Services", "Financial Services", 2.46, 1.21, 450_000),
    "Food & Restaurants": IndustryBenchmark("Food & Restaurants", "Food & Restaurants", 2.27, 0.42, 200_000),
    "Beauty & Personal Care": IndustryBenchmark("Beauty & Personal Care", "Beauty & Personal Care", 2.12, 0.54, 145_000),
    "Transportation & Storage": IndustryBenchmark("Transportation & Storage", "Transportation & Storage", 1.95, 0.64, 150_000),
}

# Granular sub-industry benchmarks keyed by normalized slug
SUB_INDUSTRY_BENCHMARKS: dict[str, IndustryBenchmark] = {
    # Digital / Online
    "saas": IndustryBenchmark("Online & Technology", "SaaS & Software", 3.50, 1.66, 650_000),
    "ecommerce": IndustryBenchmark("Online & Technology", "eCommerce / DTC", 3.15, 1.06, 550_000),
    "amazon_fba": IndustryBenchmark("Online & Technology", "Amazon FBA / KDP", 2.85, 0.85, 400_000),
    "content_media": IndustryBenchmark("Communication & Media", "Content / Affiliate / Media", 2.65, 1.15, 220_000),
    "mobile_app": IndustryBenchmark("Online & Technology", "Mobile Apps", 3.25, 1.40, 450_000),
    "digital_agency": IndustryBenchmark("Service Businesses", "Digital / Marketing Agency", 2.75, 0.95, 550_000),
    "technology": IndustryBenchmark("Online & Technology", "IT & Tech Services", 3.22, 1.08, 726_800),
    # Automotive
    "car_wash": IndustryBenchmark("Automotive & Boat", "Car Washes", 4.87, 1.96, 800_000),
    "automotive": IndustryBenchmark("Automotive & Boat", "Auto Repair & Service", 2.85, 0.65, 430_000),
    "gas_station": IndustryBenchmark("Automotive & Boat", "Gas Stations & C-Stores", 3.78, 0.52, 630_000),
    # Construction & Trades
    "hvac": IndustryBenchmark("Building & Construction", "HVAC Businesses", 2.83, 0.60, 750_000),
    "plumbing": IndustryBenchmark("Building & Construction", "Plumbing Businesses", 2.61, 0.69, 699_000),
    "electrical": IndustryBenchmark("Building & Construction", "Electrical & Mechanical", 2.77, 0.63, 1_009_000),
    "roofing": IndustryBenchmark("Building & Construction", "Roofing & Construction", 2.65, 0.59, 750_500),
    "construction": IndustryBenchmark("Building & Construction", "Construction Contractors", 2.65, 0.59, 750_500),
    # Services
    "laundromat": IndustryBenchmark("Service Businesses", "Laundromats & Coin Laundry", 3.70, 1.33, 250_000),
    "dry_cleaner": IndustryBenchmark("Service Businesses", "Dry Cleaners", 2.11, 0.77, 253_500),
    "cleaning": IndustryBenchmark("Service Businesses", "Cleaning Businesses", 2.25, 0.72, 281_500),
    "landscaping": IndustryBenchmark("Service Businesses", "Landscaping & Yard Services", 2.49, 0.72, 449_950),
    "pest_control": IndustryBenchmark("Service Businesses", "Pest Control", 2.46, 1.01, 250_000),
    "pool_service": IndustryBenchmark("Service Businesses", "Pool Service & Repair", 2.61, 0.83, 350_000),
    "junk_removal": IndustryBenchmark("Service Businesses", "Waste & Junk Removal", 3.25, 0.93, 500_000),
    "pressure_washing": IndustryBenchmark("Service Businesses", "Exterior & Pressure Washing", 2.45, 0.75, 250_000),
    "sign_print": IndustryBenchmark("Manufacturing", "Sign & Print Shops", 2.61, 0.65, 450_000),
    # Financial & Professional
    "accounting": IndustryBenchmark("Financial Services", "Accounting & Tax Practices", 2.27, 1.08, 450_000),
    "insurance": IndustryBenchmark("Financial Services", "Insurance Agencies", 2.87, 1.52, 500_000),
    # Healthcare & Education & Fitness
    "healthcare": IndustryBenchmark("Health Care & Fitness", "Healthcare & Medical", 2.72, 0.75, 500_000),
    "dental": IndustryBenchmark("Health Care & Fitness", "Dental Practices", 2.75, 0.76, 350_000),
    "gym_fitness": IndustryBenchmark("Health Care & Fitness", "Gyms & Fitness Studios", 2.54, 0.70, 204_000),
    "childcare": IndustryBenchmark("Education & Children", "Childcare & Preschools", 3.28, 0.88, 380_000),
    # Food, Retail, Personal Care, Pets
    "restaurant": IndustryBenchmark("Food & Restaurants", "Restaurants & Bars", 2.18, 0.39, 220_000),
    "liquor_store": IndustryBenchmark("Retail", "Liquor Stores", 3.39, 0.50, 425_000),
    "retail": IndustryBenchmark("Retail", "Retail Businesses", 2.63, 0.55, 286_000),
    "salon_spa": IndustryBenchmark("Beauty & Personal Care", "Salons & Spas", 2.15, 0.54, 145_000),
    "pet": IndustryBenchmark("Pet Services", "Pet Services & Boarding", 2.59, 0.73, 226_000),
    "entertainment": IndustryBenchmark("Entertainment & Recreation", "Amusement & Entertainment", 2.81, 0.91, 375_000),
    # Manufacturing, Logistics & Routes
    "manufacturing": IndustryBenchmark("Manufacturing", "Manufacturing", 3.04, 0.73, 726_914),
    "trucking": IndustryBenchmark("Transportation & Storage", "Trucking & Logistics", 3.00, 0.66, 1_100_000),
    "delivery_route": IndustryBenchmark("Transportation & Storage", "Delivery & Distribution Routes", 1.75, 0.63, 120_000),
    "vending_route": IndustryBenchmark("Retail", "Vending & ATM Routes", 2.30, 1.19, 48_000),
    "default": IndustryBenchmark("Service Businesses", "General Small Business", 2.58, 0.67, 340_000),
}

# Mapping from DealLedger business_type slugs to our sub_industry keys
DEALLEDGER_TYPE_MAP: dict[str, str] = {
    "accounting": "accounting",
    "amusement": "entertainment",
    "atm_route": "vending_route",
    "automotive": "automotive",
    "car_wash": "car_wash",
    "childcare": "childcare",
    "cleaning": "cleaning",
    "construction": "construction",
    "delivery_route": "delivery_route",
    "dry_cleaner": "dry_cleaner",
    "electrical": "electrical",
    "gas_station": "gas_station",
    "gym": "gym_fitness",
    "fitness": "gym_fitness",
    "healthcare": "healthcare",
    "hvac": "hvac",
    "junk_removal": "junk_removal",
    "landscaping": "landscaping",
    "laundromat": "laundromat",
    "liquor_store": "liquor_store",
    "manufacturing": "manufacturing",
    "pest_control": "pest_control",
    "pet": "pet",
    "plumbing": "plumbing",
    "pool_service": "pool_service",
    "pressure_washing": "pressure_washing",
    "restaurant": "restaurant",
    "restaurants": "restaurant",
    "retail": "retail",
    "roofing": "roofing",
    "salon": "salon_spa",
    "salons": "salon_spa",
    "sign_print": "sign_print",
    "technology": "technology",
    "trucking": "trucking",
    "vending": "vending_route",
    "vending_route": "vending_route",
}

KEYWORD_BENCHMARK_RULES: list[tuple[tuple[str, ...], str]] = [
    (("car wash", "carwash"), "car_wash"),
    (("laundromat", "coin laundry", "washateria"), "laundromat"),
    (("hvac", "heating", "air conditioning"), "hvac"),
    (("plumbing", "plumber"), "plumbing"),
    (("electrical contractor", "electrician"), "electrical"),
    (("roofing", "roofer"), "roofing"),
    (("dental", "dentist", "orthodont"), "dental"),
    (("accounting", "cpa", "tax practice", "bookkeeping"), "accounting"),
    (("insurance agency", "insurance book"), "insurance"),
    (("daycare", "day care", "preschool", "childcare", "child care"), "childcare"),
    (("fedex", "bread route", "snack route", "delivery route", "p&d route", "distribution route"), "delivery_route"),
    (("vending", "atm route"), "vending_route"),
    (("gas station", "c-store", "convenience store"), "gas_station"),
    (("liquor store", "wine & spirits", "package store"), "liquor_store"),
    (("pest control", "exterminat"), "pest_control"),
    (("pool service", "pool route", "pool & spa"), "pool_service"),
    (("landscaping", "lawn care", "tree service"), "landscaping"),
    (("cleaning", "janitorial", "maid service"), "cleaning"),
    (("restaurant", "pizzeria", "pizza", "cafe", "bakery", "bar & grill", "tavern", "bistro", "donut", "coffee shop", "qsr"), "restaurant"),
    (("salon", "barber", "med spa", "medspa", "nail", "massage"), "salon_spa"),
    (("gym", "pilates", "yoga", "fitness"), "gym_fitness"),
    (("auto repair", "tire", "collision", "auto body", "mechanic"), "automotive"),
    (("trucking", "freight", "logistics"), "trucking"),
    (("manufacturing", "machine shop", "metal fabricat", "cnc"), "manufacturing"),
    (("saas", "software"), "saas"),
    (("amazon fba", "fba ", "kdp"), "amazon_fba"),
    (("ecommerce", "e-commerce", "shopify", "dtc"), "ecommerce"),
]


def resolve_benchmark(
    raw_type: str | None = None,
    title: str = "",
    monetizations: list[str] | None = None,
) -> IndustryBenchmark:
    """Resolve the best-fit IndustryBenchmark from structured type, monetizations, or title."""
    monetizations = monetizations or []
    mon_lower = " ".join(m.lower() for m in monetizations)

    if mon_lower:
        if "saas" in mon_lower or "software" in mon_lower:
            return SUB_INDUSTRY_BENCHMARKS["saas"]
        if "amazon fba" in mon_lower or "amazon kdp" in mon_lower or "amazon merch" in mon_lower:
            return SUB_INDUSTRY_BENCHMARKS["amazon_fba"]
        if "ecommerce" in mon_lower or "e-commerce" in mon_lower or "dropship" in mon_lower or "shopify" in mon_lower:
            return SUB_INDUSTRY_BENCHMARKS["ecommerce"]
        if "app" in mon_lower:
            return SUB_INDUSTRY_BENCHMARKS["mobile_app"]
        if "agency" in mon_lower or "service" in mon_lower:
            return SUB_INDUSTRY_BENCHMARKS["digital_agency"]
        if any(k in mon_lower for k in ("display", "affiliate", "amazon associates", "content", "youtube", "newsletter", "info product", "subscription")):
            return SUB_INDUSTRY_BENCHMARKS["content_media"]

    if raw_type:
        slug = raw_type.strip().lower().replace("-", "_").replace(" ", "_")
        if slug in DEALLEDGER_TYPE_MAP:
            return SUB_INDUSTRY_BENCHMARKS[DEALLEDGER_TYPE_MAP[slug]]
        if slug in SUB_INDUSTRY_BENCHMARKS:
            return SUB_INDUSTRY_BENCHMARKS[slug]

    title_lower = title.lower()
    for keywords, key in KEYWORD_BENCHMARK_RULES:
        if any(kw in title_lower for kw in keywords):
            return SUB_INDUSTRY_BENCHMARKS[key]

    return SUB_INDUSTRY_BENCHMARKS["default"]


def export_benchmarks_table() -> list[dict]:
    """Export sorted sector-level benchmarks for the frontend UI."""
    rows = [asdict(b) for b in SECTOR_BENCHMARKS.values()]
    rows.sort(key=lambda r: r["earnings_multiple"], reverse=True)
    return rows
