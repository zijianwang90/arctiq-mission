"""Clean ground truth for Distribution and Finance.

Amounts are integer cents and weights are integer grams, so totals are exact.
Raw files and reference answers are both derived from this truth.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone

from .rng import Rng, WeightedChoice
from .settings import Settings


@dataclass(frozen=True)
class Warehouse:
    warehouse_id: str
    warehouse_name: str
    city: str
    state: str
    region: str
    base_line_cents: int  # handling charge per shipment line
    per_kg_cents: int


@dataclass(frozen=True)
class Category:
    name: str
    price_cents: tuple[int, int]
    cost_ratio_bp: tuple[int, int]  # standard cost as basis points of list price
    weight_g: tuple[int, int]
    qty: tuple[int, int]
    items: tuple[str, ...]


@dataclass(frozen=True)
class Product:
    sku: str
    product_name: str
    category: str
    list_price_cents: int
    standard_cost_cents: int
    unit_weight_g: int
    popularity: int


@dataclass(frozen=True)
class Customer:
    customer_id: str
    customer_name: str
    segment: str
    home_region: str  # used only to choose a warehouse; not published
    discount_bp: tuple[int, int]
    activity: int


@dataclass(frozen=True)
class OrderLine:
    order_line_id: str
    order_id: str
    customer_id: str
    order_date: date
    sku: str
    qty_ordered: int
    unit_price_cents: int


@dataclass(frozen=True)
class Shipment:
    shipment_line_id: str
    shipment_id: str
    order_line_id: str
    sku: str
    warehouse_id: str
    ship_date: date
    qty_shipped: int
    freight_cents: int
    event_time: datetime


@dataclass(frozen=True)
class Truth:
    warehouses: tuple[Warehouse, ...]
    products: tuple[Product, ...]
    customers: tuple[Customer, ...]
    order_lines: tuple[OrderLine, ...]
    shipments: tuple[Shipment, ...]


WAREHOUSES = (
    Warehouse("WH-01", "Newark Distribution Center", "Newark", "NJ", "East", 350, 90),
    Warehouse("WH-02", "Atlanta Distribution Center", "Atlanta", "GA", "South", 300, 80),
    Warehouse("WH-03", "Chicago Distribution Center", "Chicago", "IL", "Central", 300, 85),
    Warehouse("WH-04", "Dallas Distribution Center", "Dallas", "TX", "South", 280, 75),
    Warehouse("WH-05", "Reno Distribution Center", "Reno", "NV", "West", 450, 120),
)
REGIONS = ("East", "South", "Central", "West")
REGION_WEIGHTS = (30, 30, 20, 20)

CATEGORIES = (
    Category("Fasteners", (200, 4000), (4000, 5500), (100, 2000), (10, 200),
             ("Hex Bolt Pack", "Wood Screw Box", "Anchor Kit", "Washer Pack")),
    Category("Abrasives", (500, 6000), (4500, 6000), (200, 3000), (5, 60),
             ("Sanding Disc", "Grinding Wheel", "Flap Disc")),
    Category("Safety", (800, 12000), (4500, 6000), (200, 2500), (5, 80),
             ("Safety Glasses", "Work Gloves", "Hard Hat", "Ear Plug Box")),
    Category("Electrical", (1000, 25000), (5000, 6500), (300, 5000), (2, 40),
             ("Wire Spool", "Circuit Breaker", "Junction Box")),
    Category("Plumbing", (1000, 20000), (5000, 6500), (500, 6000), (2, 40),
             ("Ball Valve", "PEX Fitting Kit", "Pipe Wrench")),
    Category("Hand Tools", (1500, 18000), (4500, 6000), (300, 4000), (1, 25),
             ("Socket Set", "Framing Hammer", "Utility Knife")),
    Category("Power Tools", (8000, 60000), (6200, 7500), (2000, 12000), (1, 8),
             ("Cordless Drill", "Angle Grinder", "Circular Saw")),
    Category("Adhesives", (400, 5000), (4000, 5500), (200, 2000), (5, 80),
             ("Epoxy Kit", "Thread Locker", "Construction Adhesive")),
)

# Segment, weight, discount range in basis points.
SEGMENTS = (
    ("Contractor", 50, (0, 500)),
    ("Manufacturer", 30, (500, 1200)),
    ("Retailer", 20, (1000, 1800)),
)

# Construction-driven seasonality, January to December.
MONTH_WEIGHTS = (7, 7, 9, 10, 11, 10, 9, 9, 10, 10, 8, 6)

NAME_FIRST = ("Apex", "Summit", "Ironwood", "Granite", "Harbor", "Prairie", "Northline",
              "Bluewater", "Redstone", "Cedar", "Keystone", "Silverline", "Frontier",
              "Oakridge", "Lakeside", "Pinecrest")
NAME_SECOND = ("Builders", "Fabrication", "Mechanical", "Construction", "Industrial",
               "Hardware", "Maintenance", "Contracting", "Manufacturing", "Supply")
NAME_SUFFIX = ("Inc.", "LLC", "Co.", "Group", "Ltd.")


def scale(amount: int, basis_points: int) -> int:
    """Round ``amount * basis_points / 10000`` half up, in integers."""
    return (amount * basis_points + 5000) // 10000


def build_truth(settings: Settings, rng: Rng) -> Truth:
    products = _products(rng, settings.skus)
    customers = _customers(rng, settings.customers)
    order_lines = _order_lines(rng, settings, products, customers)
    shipments = _shipments(rng, settings, products, customers, order_lines)
    return Truth(WAREHOUSES, products, customers, order_lines, shipments)


def _products(rng: Rng, count: int) -> tuple[Product, ...]:
    products = []
    for i in range(count):
        category = CATEGORIES[i % len(CATEGORIES)]
        list_price = rng.int_between(*category.price_cents)
        products.append(Product(
            sku=f"SKU-{i + 1:05d}",
            product_name=f"{rng.pick(category.items)} Model {100 + i}",
            category=category.name,
            list_price_cents=list_price,
            standard_cost_cents=scale(list_price, rng.int_between(*category.cost_ratio_bp)),
            unit_weight_g=rng.int_between(*category.weight_g),
            popularity=rng.int_between(1, 10),
        ))
    return tuple(products)


def _customers(rng: Rng, count: int) -> tuple[Customer, ...]:
    segments = WeightedChoice(SEGMENTS, [weight for _, weight, _ in SEGMENTS])
    regions = WeightedChoice(REGIONS, REGION_WEIGHTS)
    names: set[str] = set()
    customers = []
    for i in range(count):
        name = ""
        while not name or name in names:
            name = f"{rng.pick(NAME_FIRST)} {rng.pick(NAME_SECOND)} {rng.pick(NAME_SUFFIX)}"
        names.add(name)
        segment, _, discount = segments.pick(rng)
        activity = rng.int_between(1, 10) * (4 if rng.chance(0.1) else 1)
        customers.append(Customer(
            customer_id=f"C-{i + 1:04d}",
            customer_name=name,
            segment=segment,
            home_region=regions.pick(rng),
            discount_bp=discount,
            activity=activity,
        ))
    return tuple(customers)


def _order_dates(settings: Settings) -> WeightedChoice:
    """Weights each eligible order date by its month's seasonality."""
    days = []
    weights = []
    day = settings.start_date
    while day <= settings.last_order_date:
        days.append(day)
        weights.append(MONTH_WEIGHTS[day.month - 1])
        day += timedelta(days=1)
    return WeightedChoice(days, weights)


def _order_lines(rng: Rng, settings: Settings, products: tuple[Product, ...],
                 customers: tuple[Customer, ...]) -> tuple[OrderLine, ...]:
    dates = _order_dates(settings)
    buyers = WeightedChoice(customers, [c.activity for c in customers])
    catalog = WeightedChoice(products, [p.popularity for p in products])
    categories = {c.name: c for c in CATEGORIES}

    drafts = []  # (order_date, draft_index, customer, line_count)
    total = 0
    while total < settings.order_lines:
        count = min(rng.int_between(1, 5), settings.order_lines - total)
        drafts.append((dates.pick(rng), len(drafts), buyers.pick(rng), count))
        total += count
    drafts.sort(key=lambda draft: (draft[0], draft[1]))

    lines = []
    for order_number, (order_date, _, customer, count) in enumerate(drafts, start=1):
        for _ in range(count):
            product = catalog.pick(rng)
            low, high = categories[product.category].qty
            draw = rng.random()
            qty = low + int(draw * draw * (high - low + 1))  # skew toward small orders
            discount = rng.int_between(*customer.discount_bp)
            lines.append(OrderLine(
                order_line_id=f"OL-{len(lines) + 1:07d}",
                order_id=f"SO-{order_number:06d}",
                customer_id=customer.customer_id,
                order_date=order_date,
                sku=product.sku,
                qty_ordered=qty,
                unit_price_cents=scale(product.list_price_cents, 10000 - discount),
            ))
    return tuple(lines)


def _shipments(rng: Rng, settings: Settings, products: tuple[Product, ...],
               customers: tuple[Customer, ...],
               order_lines: tuple[OrderLine, ...]) -> tuple[Shipment, ...]:
    product_by_sku = {p.sku: p for p in products}
    region_by_customer = {c.customer_id: c.home_region for c in customers}
    warehouses_by_region = {
        region: [w for w in WAREHOUSES if w.region == region] for region in REGIONS
    }

    parts = []  # (ship_date, order_id, warehouse_id, order_line_id, part, qty, line)
    for line in order_lines:
        if rng.chance(settings.unshipped_rate):
            continue
        if rng.chance(0.8):
            warehouse = rng.pick(warehouses_by_region[region_by_customer[line.customer_id]])
        else:
            warehouse = rng.pick(WAREHOUSES)
        first = min(line.order_date + timedelta(days=rng.int_between(0, 3)), settings.end_date)
        if line.qty_ordered >= 2 and rng.chance(settings.split_rate):
            first_qty = rng.int_between(1, line.qty_ordered - 1)
            second = min(first + timedelta(days=rng.int_between(2, 6)), settings.end_date)
            parts.append((first, line.order_id, warehouse.warehouse_id, line.order_line_id, 1,
                          first_qty, line))
            parts.append((second, line.order_id, warehouse.warehouse_id, line.order_line_id, 2,
                          line.qty_ordered - first_qty, line))
        else:
            parts.append((first, line.order_id, warehouse.warehouse_id, line.order_line_id, 1,
                          line.qty_ordered, line))
    parts.sort(key=lambda part: part[:5])

    warehouse_by_id = {w.warehouse_id: w for w in WAREHOUSES}
    shipments = []
    shipment_count = 0
    previous_key = None
    for ship_date, order_id, warehouse_id, _, _, qty, line in parts:
        key = (ship_date, order_id, warehouse_id)
        if key != previous_key:
            shipment_count += 1
            previous_key = key
        warehouse = warehouse_by_id[warehouse_id]
        product = product_by_sku[line.sku]
        weight_cost = qty * product.unit_weight_g * warehouse.per_kg_cents // 1000
        freight = scale(warehouse.base_line_cents + weight_cost, rng.int_between(9000, 11000))
        event_time = datetime.combine(ship_date, time(0), tzinfo=timezone.utc) + timedelta(
            seconds=rng.int_between(5 * 3600, 24 * 3600 - 1))
        shipments.append(Shipment(
            shipment_line_id=f"SL-{len(shipments) + 1:07d}",
            shipment_id=f"SH-{shipment_count:06d}",
            order_line_id=line.order_line_id,
            sku=line.sku,
            warehouse_id=warehouse_id,
            ship_date=ship_date,
            qty_shipped=qty,
            freight_cents=freight,
            event_time=event_time,
        ))
    return tuple(shipments)
