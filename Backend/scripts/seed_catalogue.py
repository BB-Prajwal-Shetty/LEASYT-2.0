"""Explicit, idempotent catalogue seeding script for LEASYT.

Populates the 100 initial catalogue products across five categories along with
primary ProductImage records and Bengaluru warehouse Inventory records.

Run manually via:
    python -m scripts.seed_catalogue
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
import logging
import re
import sys

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.connection import SessionLocal
from app.models.category import Category
from app.models.inventory import Inventory
from app.models.product import Product, ProductImage
from app.models.warehouse import Warehouse

logger = logging.getLogger(__name__)

DEFAULT_TOTAL_QUANTITY = 5
DEFAULT_RESERVED_QUANTITY = 0

CATEGORY_DEPOSITS: dict[str, Decimal] = {
    "books": Decimal("300.00"),
    "costumes": Decimal("1200.00"),
    "jewellery": Decimal("1800.00"),
    "gadgets": Decimal("2500.00"),
    "accessories": Decimal("700.00"),
}

CATEGORY_SKU_PREFIXES: dict[str, str] = {
    "books": "BK",
    "costumes": "CS",
    "jewellery": "JW",
    "gadgets": "GD",
    "accessories": "AC",
}


@dataclass(frozen=True)
class CatalogueSourceItem:
    """Single source catalogue item matching Frontend/src/data/categoryData.js."""

    sku: str
    name: str
    category_slug: str
    daily_rental_price: Decimal
    image_url: str


@dataclass(frozen=True)
class CatalogueSeedResult:
    """Summary of a catalogue seeding run."""

    warehouse_code: str
    products_inserted: int
    products_skipped: int
    images_inserted: int
    images_skipped: int
    inventory_inserted: int
    inventory_skipped: int


RAW_CATALOGUE_ITEMS: tuple[tuple[str, str, str, str], ...] = (
    # -------------------- BOOKS (20) --------------------
    ("Atomic Habits", "books", "35.00", "https://covers.openlibrary.org/b/id/12886417-L.jpg"),
    ("The Psychology of Money", "books", "35.00", "https://covers.openlibrary.org/b/id/14927094-L.jpg"),
    ("Rich Dad Poor Dad", "books", "30.00", "https://m.media-amazon.com/images/S/compressed.photo.goodreads.com/books/1757619021i/69571.jpg"),
    ("Deep Work", "books", "40.00", "https://covers.openlibrary.org/b/isbn/9781455586691-L.jpg"),
    ("Ikigai: The Japanese Secret to a Long and Happy Life", "books", "30.00", "https://covers.openlibrary.org/b/id/8779011-L.jpg"),
    ("The Alchemist", "books", "25.00", "https://covers.openlibrary.org/b/id/15173647-L.jpg"),
    ("Think and Grow Rich", "books", "30.00", "https://covers.openlibrary.org/b/id/12665566-L.jpg"),
    ("The 5 AM Club", "books", "35.00", "https://m.media-amazon.com/images/S/compressed.photo.goodreads.com/books/1594648564i/53424992.jpg"),
    ("The Intelligent Investor", "books", "55.00", "https://covers.openlibrary.org/b/id/10826961-L.jpg"),
    ("Sapiens: A Brief History of Humankind", "books", "45.00", "https://covers.openlibrary.org/b/id/8594920-L.jpg"),
    ("Clean Code", "books", "85.00", "https://covers.openlibrary.org/b/id/5547794-L.jpg"),
    ("Designing Data-Intensive Applications", "books", "110.00", "https://covers.openlibrary.org/b/id/8434671-L.jpg"),
    ("Zero to One", "books", "40.00", "https://covers.openlibrary.org/b/id/14858425-L.jpg"),
    ("The Lean Startup", "books", "45.00", "https://m.media-amazon.com/images/S/compressed.photo.goodreads.com/books/1394265182i/12969026.jpg"),
    ("Start with Why", "books", "35.00", "https://covers.openlibrary.org/b/id/8051751-L.jpg"),
    ("The Power of Habit", "books", "40.00", "https://m.media-amazon.com/images/S/compressed.photo.goodreads.com/books/1545854312i/12609433.jpg"),
    ("Meditations by Marcus Aurelius", "books", "30.00", "https://covers.openlibrary.org/b/id/8231762-L.jpg"),
    ("Dune by Frank Herbert", "books", "50.00", "https://covers.openlibrary.org/b/id/11157826-L.jpg"),
    ("The Subtle Art of Not Giving a F*ck", "books", "35.00", "https://covers.openlibrary.org/b/id/15161037-L.jpg"),
    ("Thinking, Fast and Slow", "books", "50.00", "https://covers.openlibrary.org/b/id/7889800-L.jpg"),

    # -------------------- COSTUMES (20) --------------------
    ("Royal White Sherwani with Red Dupatta", "costumes", "950.00", "https://images.pexels.com/photos/37439727/pexels-photo-37439727.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Grey & Blue Indo-Western Sherwani", "costumes", "850.00", "https://images.pexels.com/photos/13624152/pexels-photo-13624152.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Festive Yellow Men's Kurta Set", "costumes", "380.00", "https://images.pexels.com/photos/29138637/pexels-photo-29138637.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Classic Men's Cotton-Silk Kurta", "costumes", "320.00", "https://images.pexels.com/photos/35542188/pexels-photo-35542188.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Golden Nehru Jacket & Kurta Set", "costumes", "520.00", "https://images.pexels.com/photos/18694185/pexels-photo-18694185.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Royal Red & Gold Bridal Lehenga", "costumes", "1450.00", "https://images.pexels.com/photos/33101418/pexels-photo-33101418.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Blush Pink Embroidered Bridal Lehenga", "costumes", "1250.00", "https://images.pexels.com/photos/13022464/pexels-photo-13022464.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Royal Blue Banarasi Silk Saree", "costumes", "580.00", "https://images.pexels.com/photos/38890438/pexels-photo-38890438.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Kanchipuram Festive Silk Saree", "costumes", "620.00", "https://images.pexels.com/photos/10317106/pexels-photo-10317106.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Traditional Kerala Kasavu Saree", "costumes", "420.00", "https://images.pexels.com/photos/37880418/pexels-photo-37880418.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Royal Purple Flowing Anarkali Suit", "costumes", "650.00", "https://images.pexels.com/photos/34673508/pexels-photo-34673508.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Crimson Bridal Anarkali Dress", "costumes", "720.00", "https://images.pexels.com/photos/1253366/pexels-photo-1253366.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Red Satin High-Slit Evening Gown", "costumes", "780.00", "https://images.pexels.com/photos/34846758/pexels-photo-34846758.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Emerald Green Evening Dress", "costumes", "690.00", "https://images.pexels.com/photos/40096196/pexels-photo-40096196.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Black Sequin Cocktail Party Dress", "costumes", "550.00", "https://images.pexels.com/photos/39424466/pexels-photo-39424466.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Classic Black Tailored Tuxedo", "costumes", "890.00", "https://images.pexels.com/photos/37263534/pexels-photo-37263534.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Navy Blue Formal Two-Piece Suit", "costumes", "720.00", "https://images.pexels.com/photos/34687888/pexels-photo-34687888.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Maroon Velvet Party Blazer", "costumes", "490.00", "https://images.pexels.com/photos/31202761/pexels-photo-31202761.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Women's Structured Fashion Blazer", "costumes", "440.00", "https://images.pexels.com/photos/33401596/pexels-photo-33401596.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Gothic Witch Themed Costume Set", "costumes", "460.00", "https://images.pexels.com/photos/40225449/pexels-photo-40225449.jpeg?auto=compress&cs=tinysrgb&w=800"),

    # -------------------- JEWELLERY (20) --------------------
    ("Traditional Gold Bridal Necklace Set", "jewellery", "850.00", "https://images.pexels.com/photos/28347076/pexels-photo-28347076.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Floral Gold Necklace & Earring Combo", "jewellery", "680.00", "https://images.pexels.com/photos/29385412/pexels-photo-29385412.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Rose Gold & Diamond Bridal Necklace", "jewellery", "920.00", "https://images.pexels.com/photos/3641064/pexels-photo-3641064.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Minimalist Gold Pearl Pendant Necklace", "jewellery", "220.00", "https://images.pexels.com/photos/38909336/pexels-photo-38909336.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Diamond-Studded Pearl Choker Necklace", "jewellery", "540.00", "https://images.pexels.com/photos/37467312/pexels-photo-37467312.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Classic Freshwater Pearl Strand", "jewellery", "260.00", "https://images.pexels.com/photos/29161744/pexels-photo-29161744.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Gold Medallion Chain Necklace", "jewellery", "280.00", "https://images.pexels.com/photos/19025993/pexels-photo-19025993.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Sapphire Pendant Gold Chain Necklace", "jewellery", "340.00", "https://images.pexels.com/photos/35075669/pexels-photo-35075669.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Silver Heart Pendant Necklace", "jewellery", "180.00", "https://images.pexels.com/photos/34349397/pexels-photo-34349397.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Gold Jhumka Earrings with Ruby Accents", "jewellery", "240.00", "https://images.pexels.com/photos/29415954/pexels-photo-29415954.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Rose Gold Diamond Drop Earrings", "jewellery", "310.00", "https://images.pexels.com/photos/40179577/pexels-photo-40179577.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Pearl & Gold Hoop Earrings", "jewellery", "190.00", "https://images.pexels.com/photos/17854910/pexels-photo-17854910.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Triangle Diamond Floral Stud Earrings", "jewellery", "210.00", "https://images.pexels.com/photos/37304727/pexels-photo-37304727.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Intricately Woven Gold Bangles Set", "jewellery", "390.00", "https://images.pexels.com/photos/40315331/pexels-photo-40315331.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Gold & Stone Festive Bangles", "jewellery", "320.00", "https://images.pexels.com/photos/37485318/pexels-photo-37485318.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Gold Leaf-Design Statement Bangle", "jewellery", "270.00", "https://images.pexels.com/photos/29385411/pexels-photo-29385411.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Silver Gemstone Tennis Bracelet", "jewellery", "350.00", "https://images.pexels.com/photos/266621/pexels-photo-266621.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Emerald-Cut Diamond Statement Ring", "jewellery", "290.00", "https://images.pexels.com/photos/29495766/pexels-photo-29495766.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Bridal Maang Tikka & Nath Set", "jewellery", "420.00", "https://images.pexels.com/photos/18694202/pexels-photo-18694202.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Ethnic Bell Anklets (Payal Pair)", "jewellery", "160.00", "https://images.pexels.com/photos/6676687/pexels-photo-6676687.jpeg?auto=compress&cs=tinysrgb&w=800"),

    # -------------------- GADGETS (20) --------------------
    ("Apple iPad Air M2 & Apple Pencil", "gadgets", "650.00", "https://images.pexels.com/photos/16150335/pexels-photo-16150335.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Canon EOS R Mirrorless Camera", "gadgets", "1450.00", "https://images.pexels.com/photos/30550462/pexels-photo-30550462.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Canon EOS C50 Cinema Camera (15-35mm)", "gadgets", "2200.00", "https://images.pexels.com/photos/39579144/pexels-photo-39579144.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Sony Alpha A7 III Mirrorless Camera", "gadgets", "1550.00", "https://images.pexels.com/photos/16471745/pexels-photo-16471745.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Fujifilm X-T5 Mirrorless Camera", "gadgets", "1350.00", "https://images.pexels.com/photos/32933556/pexels-photo-32933556.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("GoPro Hero Action Camera Kit", "gadgets", "450.00", "https://images.pexels.com/photos/12379698/pexels-photo-12379698.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Fujifilm Instax Mini Instant Camera", "gadgets", "280.00", "https://images.pexels.com/photos/2438300/pexels-photo-2438300.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Canon EF 50mm f/1.8 Prime Lens", "gadgets", "320.00", "https://images.pexels.com/photos/19832748/pexels-photo-19832748.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("DJI Mini 4 Pro Drone Combo", "gadgets", "1600.00", "https://images.pexels.com/photos/35074004/pexels-photo-35074004.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Sony Over-Ear Studio Headphones", "gadgets", "290.00", "https://images.pexels.com/photos/14314197/pexels-photo-14314197.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("JBL Portable Bluetooth Speaker", "gadgets", "250.00", "https://images.pexels.com/photos/18589085/pexels-photo-18589085.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("JBL PartyBox Speaker & Dual Mics", "gadgets", "850.00", "https://images.pexels.com/photos/20802524/pexels-photo-20802524.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Marshall Portable Bluetooth Speaker", "gadgets", "420.00", "https://images.pexels.com/photos/31683433/pexels-photo-31683433.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Full HD Home Theatre Projector", "gadgets", "620.00", "https://images.pexels.com/photos/6062806/pexels-photo-6062806.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("PlayStation 5 Console & DualSense", "gadgets", "790.00", "https://images.pexels.com/photos/33513532/pexels-photo-33513532.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Xbox Series Console & Controller", "gadgets", "690.00", "https://images.pexels.com/photos/16776031/pexels-photo-16776031.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Nintendo Switch Handheld Console", "gadgets", "520.00", "https://images.pexels.com/photos/34482311/pexels-photo-34482311.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Apple Watch Smartwatch", "gadgets", "380.00", "https://images.pexels.com/photos/14691505/pexels-photo-14691505.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Studio Condenser Microphone Kit", "gadgets", "360.00", "https://images.pexels.com/photos/7158591/pexels-photo-7158591.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Amazon Kindle E-Reader", "gadgets", "180.00", "https://images.pexels.com/photos/11660268/pexels-photo-11660268.jpeg?auto=compress&cs=tinysrgb&w=800"),

    # -------------------- ACCESSORIES (20) --------------------
    ("Brown Leather Travel Backpack", "accessories", "240.00", "https://images.pexels.com/photos/25860811/pexels-photo-25860811.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Padded DSLR Camera Backpack", "accessories", "320.00", "https://images.pexels.com/photos/41045418/pexels-photo-41045418.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Minimalist Brown Leather Handbag", "accessories", "260.00", "https://images.pexels.com/photos/23223838/pexels-photo-23223838.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Canvas & Leather Everyday Tote Bag", "accessories", "180.00", "https://images.pexels.com/photos/35685402/pexels-photo-35685402.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Heritage Leather Weekender Duffel Bag", "accessories", "390.00", "https://images.pexels.com/photos/1058959/pexels-photo-1058959.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Herschel Canvas Duffel Travel Bag", "accessories", "290.00", "https://images.pexels.com/photos/9582664/pexels-photo-9582664.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Hard-Shell Travel Trolley Suitcase", "accessories", "340.00", "https://images.pexels.com/photos/17290869/pexels-photo-17290869.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Brown Leather Laptop Sleeve Bag", "accessories", "190.00", "https://images.pexels.com/photos/21391562/pexels-photo-21391562.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Black Leather Executive Briefcase", "accessories", "310.00", "https://images.pexels.com/photos/35633111/pexels-photo-35633111.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Crossbody Leather Messenger Bag", "accessories", "220.00", "https://images.pexels.com/photos/27204288/pexels-photo-27204288.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Quilted Black Evening Clutch Bag", "accessories", "210.00", "https://images.pexels.com/photos/978665/pexels-photo-978665.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Classic Ray-Ban Aviator Sunglasses", "accessories", "160.00", "https://images.pexels.com/photos/249210/pexels-photo-249210.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Round Black Frame Sunglasses", "accessories", "140.00", "https://images.pexels.com/photos/40474279/pexels-photo-40474279.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Stainless Steel Chronograph Watch", "accessories", "420.00", "https://images.pexels.com/photos/36526490/pexels-photo-36526490.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Vintage Leather Strap Analog Watch", "accessories", "280.00", "https://images.pexels.com/photos/33339070/pexels-photo-33339070.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Brown Leather Bifold Wallet", "accessories", "120.00", "https://images.pexels.com/photos/13225343/pexels-photo-13225343.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Embossed Black Leather Formal Belt", "accessories", "110.00", "https://images.pexels.com/photos/35336352/pexels-photo-35336352.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Professional Camera Tripod Stand", "accessories", "230.00", "https://images.pexels.com/photos/38107168/pexels-photo-38107168.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("Circular Polarising Camera Lens Filter", "accessories", "150.00", "https://images.pexels.com/photos/39442458/pexels-photo-39442458.jpeg?auto=compress&cs=tinysrgb&w=800"),
    ("K&F Concept Camera Gear Shoulder Bag", "accessories", "260.00", "https://images.pexels.com/photos/39969389/pexels-photo-39969389.jpeg?auto=compress&cs=tinysrgb&w=800"),
)


def _build_catalogue_items() -> tuple[CatalogueSourceItem, ...]:
    category_counts: dict[str, int] = {slug: 0 for slug in CATEGORY_DEPOSITS}
    items: list[CatalogueSourceItem] = []

    for name, category_slug, price_str, image_url in RAW_CATALOGUE_ITEMS:
        category_counts[category_slug] += 1
        index = category_counts[category_slug]
        prefix = CATEGORY_SKU_PREFIXES[category_slug]
        sku = f"LEASYT-{prefix}-{index:03d}"
        items.append(
            CatalogueSourceItem(
                sku=sku,
                name=name,
                category_slug=category_slug,
                daily_rental_price=Decimal(price_str),
                image_url=image_url,
            )
        )

    return tuple(items)


CATALOGUE_ITEMS: tuple[CatalogueSourceItem, ...] = _build_catalogue_items()


def _slugify(name: str) -> str:
    cleaned = name.lower().replace("'", "").replace("\u2019", "")
    slug = re.sub(r"[^a-z0-9]+", "-", cleaned).strip("-")
    if not slug:
        raise ValueError(f"Unable to generate slug from product name: {name!r}")
    return slug


def _generate_unique_slug(base_slug: str, used_slugs: set[str]) -> str:
    candidate = base_slug
    suffix = 2
    while candidate in used_slugs:
        candidate = f"{base_slug}-{suffix}"
        suffix += 1
    used_slugs.add(candidate)
    return candidate


def _load_categories_by_slug(db: Session) -> dict[str, Category]:
    expected_slugs = tuple(CATEGORY_DEPOSITS.keys())
    categories = db.scalars(
        select(Category).where(Category.slug.in_(expected_slugs))
    ).all()
    categories_by_slug = {category.slug: category for category in categories}

    missing = [slug for slug in expected_slugs if slug not in categories_by_slug]
    if missing:
        raise RuntimeError(
            "Required categories are missing from the database: "
            f"{', '.join(missing)}. Run 'python -m scripts.seed_database' first."
        )

    inactive = [
        slug for slug, cat in categories_by_slug.items() if not cat.is_active
    ]
    if inactive:
        raise RuntimeError(
            "Required categories are inactive: "
            f"{', '.join(sorted(inactive))}."
        )

    return categories_by_slug


def _load_active_bengaluru_warehouse(db: Session) -> Warehouse:
    warehouses = db.scalars(
        select(Warehouse)
        .where(
            Warehouse.is_active.is_(True),
            func.lower(Warehouse.city).in_(("bengaluru", "bangalore")),
        )
        .order_by(Warehouse.code.asc())
    ).all()

    if not warehouses:
        raise RuntimeError(
            "No active Bengaluru warehouse found. Ensure an active Bengaluru "
            "warehouse exists (e.g. via 'python -m scripts.seed_database') "
            "before seeding the catalogue."
        )

    if len(warehouses) > 1:
        logger.warning(
            "Multiple active Bengaluru warehouses found; using warehouse code=%s.",
            warehouses[0].code,
        )

    return warehouses[0]


def seed_catalogue(db: Session) -> CatalogueSeedResult:
    """Seed the 100 LEASYT catalogue products inside a single transaction."""
    categories_by_slug = _load_categories_by_slug(db)
    warehouse = _load_active_bengaluru_warehouse(db)

    used_slugs: set[str] = set(db.scalars(select(Product.slug)).all())
    products_inserted = 0
    products_skipped = 0
    images_inserted = 0
    images_skipped = 0
    inventory_inserted = 0
    inventory_skipped = 0

    try:
        for item in CATALOGUE_ITEMS:
            category = categories_by_slug[item.category_slug]
            security_deposit = CATEGORY_DEPOSITS[item.category_slug]
            slug = _generate_unique_slug(_slugify(item.name), used_slugs)

            product = db.scalar(select(Product).where(Product.sku == item.sku))

            if product is None:
                product = Product(
                    category_id=category.id,
                    name=item.name,
                    slug=slug,
                    sku=item.sku,
                    daily_rental_price=item.daily_rental_price,
                    security_deposit=security_deposit,
                    is_active=True,
                    # Source catalogueData.js does not define featured items.
                    is_featured=False,
                )
                db.add(product)
                db.flush()
                products_inserted += 1
            else:
                products_skipped += 1

            existing_image = db.scalar(
                select(ProductImage).where(
                    ProductImage.product_id == product.id
                )
            )
            if existing_image is None:
                db.add(
                    ProductImage(
                        product_id=product.id,
                        image_url=item.image_url,
                        alt_text=item.name,
                        display_order=1,
                        is_primary=True,
                    )
                )
                images_inserted += 1
            else:
                images_skipped += 1

            existing_inventory = db.scalar(
                select(Inventory).where(
                    Inventory.product_id == product.id,
                    Inventory.warehouse_id == warehouse.id,
                )
            )
            if existing_inventory is None:
                db.add(
                    Inventory(
                        product_id=product.id,
                        warehouse_id=warehouse.id,
                        total_quantity=DEFAULT_TOTAL_QUANTITY,
                        reserved_quantity=DEFAULT_RESERVED_QUANTITY,
                    )
                )
                inventory_inserted += 1
            else:
                inventory_skipped += 1

        db.commit()
    except Exception:
        db.rollback()
        raise

    return CatalogueSeedResult(
        warehouse_code=warehouse.code,
        products_inserted=products_inserted,
        products_skipped=products_skipped,
        images_inserted=images_inserted,
        images_skipped=images_skipped,
        inventory_inserted=inventory_inserted,
        inventory_skipped=inventory_skipped,
    )


def main() -> int:
    """CLI entry point for explicit catalogue seeding."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )

    db: Session = SessionLocal()
    try:
        result = seed_catalogue(db)
    except Exception as exc:
        logger.exception("Catalogue seeding failed; transaction rolled back: %s", exc)
        return 1
    finally:
        db.close()

    summary = (
        f"Catalogue seed completed (warehouse={result.warehouse_code}): "
        f"products_inserted={result.products_inserted}, "
        f"products_skipped={result.products_skipped}, "
        f"images_inserted={result.images_inserted}, "
        f"images_skipped={result.images_skipped}, "
        f"inventory_inserted={result.inventory_inserted}, "
        f"inventory_skipped={result.inventory_skipped}"
    )
    print(summary)
    logger.info(summary)
    return 0


if __name__ == "__main__":
    sys.exit(main())
