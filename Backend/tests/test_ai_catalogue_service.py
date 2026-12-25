"""Unit tests for the Jinjurli customer-safe catalogue query service."""

from collections.abc import Iterator
from dataclasses import fields
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.models import (
    Base,
    Category,
    Inventory,
    Product,
    ProductAttribute,
    ProductImage,
    Warehouse,
)
from app.services.ai.catalogue_service import (
    CatalogueAttribute,
    CatalogueCategory,
    CatalogueImage,
    CatalogueProduct,
    CatalogueService,
)


@pytest.fixture()
def db_session() -> Iterator[Session]:
    """Provide an isolated in-memory SQLite session with foreign keys enabled."""
    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(
        dbapi_connection: Any,
        _connection_record: Any,
    ) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, class_=Session, expire_on_commit=False)
    session = session_factory()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def _create_category(
    db_session: Session,
    *,
    name: str,
    slug: str,
    is_active: bool = True,
    display_order: int = 0,
) -> Category:
    category = Category(
        name=name,
        slug=slug,
        is_active=is_active,
        display_order=display_order,
    )
    db_session.add(category)
    db_session.flush()
    return category


def _create_product(
    db_session: Session,
    *,
    category: Category,
    name: str,
    slug: str,
    sku: str,
    description: str | None = "Standard rental item.",
    daily_rental_price: Decimal = Decimal("250.00"),
    security_deposit: Decimal = Decimal("1000.00"),
    is_active: bool = True,
    is_featured: bool = False,
) -> Product:
    product = Product(
        category=category,
        name=name,
        slug=slug,
        sku=sku,
        description=description,
        daily_rental_price=daily_rental_price,
        security_deposit=security_deposit,
        is_active=is_active,
        is_featured=is_featured,
    )
    db_session.add(product)
    db_session.flush()
    return product


def _create_warehouse(
    db_session: Session,
    *,
    name: str,
    code: str,
    is_active: bool = True,
) -> Warehouse:
    warehouse = Warehouse(
        name=name,
        code=code,
        address="100 MG Road",
        locality="Indiranagar",
        city="Bengaluru",
        state="Karnataka",
        postal_code="560038",
        is_active=is_active,
    )
    db_session.add(warehouse)
    db_session.flush()
    return warehouse


def _create_inventory(
    db_session: Session,
    *,
    product: Product,
    warehouse: Warehouse,
    total_quantity: int,
    reserved_quantity: int = 0,
) -> Inventory:
    inventory = Inventory(
        product=product,
        warehouse=warehouse,
        total_quantity=total_quantity,
        reserved_quantity=reserved_quantity,
    )
    db_session.add(inventory)
    db_session.flush()
    return inventory


def test_search_returns_only_active_products_in_active_categories(
    db_session: Session,
) -> None:
    active_cat = _create_category(db_session, name="Gadgets", slug="gadgets", is_active=True)
    inactive_cat = _create_category(db_session, name="Books", slug="books", is_active=False)

    active_product = _create_product(
        db_session,
        category=active_cat,
        name="Mirrorless Camera",
        slug="mirrorless-camera",
        sku="SKU-CAM-01",
        is_active=True,
    )
    _create_product(
        db_session,
        category=active_cat,
        name="Archived Tripod",
        slug="archived-tripod",
        sku="SKU-TRP-01",
        is_active=False,
    )
    _create_product(
        db_session,
        category=inactive_cat,
        name="Hidden Novel",
        slug="hidden-novel",
        sku="SKU-BK-01",
        is_active=True,
    )
    _create_product(
        db_session,
        category=inactive_cat,
        name="Retired Textbook",
        slug="retired-textbook",
        sku="SKU-BK-02",
        is_active=False,
    )
    db_session.commit()

    service = CatalogueService(db_session)
    results = service.search_products(query="   ")

    assert [item.slug for item in results] == [active_product.slug]


def test_search_matches_name_and_description_case_insensitively(
    db_session: Session,
) -> None:
    category = _create_category(db_session, name="Costumes", slug="costumes", is_active=True)

    by_name = _create_product(
        db_session,
        category=category,
        name="Royal Sherwani",
        slug="royal-sherwani",
        sku="SKU-COS-01",
        description="Classic ethnic menswear.",
    )
    by_description = _create_product(
        db_session,
        category=category,
        name="Silk Lehenga",
        slug="silk-lehenga",
        sku="SKU-COS-02",
        description="Ideal for WEDDING celebrations and receptions.",
    )
    _create_product(
        db_session,
        category=category,
        name="Casual Blazer",
        slug="casual-blazer",
        sku="SKU-COS-03",
        description="Everyday formal wear.",
    )
    _create_product(
        db_session,
        category=category,
        name="Minimalist Gown",
        slug="minimalist-gown",
        sku="SKU-COS-04",
        description=None,
    )
    db_session.commit()

    service = CatalogueService(db_session)

    name_results = service.search_products(query="sHeRwAnI")
    assert [item.slug for item in name_results] == [by_name.slug]

    desc_results = service.search_products(query="wedding")
    assert [item.slug for item in desc_results] == [by_description.slug]


def test_search_filters_by_category_slug(db_session: Session) -> None:
    jewellery = _create_category(db_session, name="Jewellery", slug="jewellery", is_active=True)
    gadgets = _create_category(db_session, name="Gadgets", slug="gadgets", is_active=True)
    inactive = _create_category(db_session, name="Vintage", slug="vintage", is_active=False)

    necklace = _create_product(
        db_session,
        category=jewellery,
        name="Temple Necklace",
        slug="temple-necklace",
        sku="SKU-JWL-01",
    )
    _create_product(
        db_session,
        category=gadgets,
        name="Action Camera",
        slug="action-camera",
        sku="SKU-GAD-01",
    )
    _create_product(
        db_session,
        category=inactive,
        name="Vintage Brooch",
        slug="vintage-brooch",
        sku="SKU-VIN-01",
    )
    db_session.commit()

    service = CatalogueService(db_session)

    jewellery_results = service.search_products(category_slug=" jewellery ")
    assert [item.slug for item in jewellery_results] == [necklace.slug]

    assert service.search_products(category_slug="vintage") == []
    assert service.search_products(category_slug="nonexistent") == []

    all_active = service.search_products(category_slug="   ")
    assert {item.slug for item in all_active} == {"temple-necklace", "action-camera"}


def test_search_escapes_sql_like_wildcards_safely(db_session: Session) -> None:
    category = _create_category(db_session, name="Costumes", slug="costumes", is_active=True)

    percent_match = _create_product(
        db_session,
        category=category,
        name="100% Pure Silk Saree",
        slug="pure-silk-saree",
        sku="SKU-WLD-01",
        description="Handloom saree.",
    )
    _create_product(
        db_session,
        category=category,
        name="1000 Thread Count Tunic",
        slug="thread-count-tunic",
        sku="SKU-WLD-02",
        description="Cotton tunic.",
    )
    underscore_match = _create_product(
        db_session,
        category=category,
        name="Kurta_Classic",
        slug="kurta-classic",
        sku="SKU-WLD-03",
        description="Festive wear.",
    )
    _create_product(
        db_session,
        category=category,
        name="KurtaXClassic",
        slug="kurta-x-classic",
        sku="SKU-WLD-04",
        description="Festive wear.",
    )
    backslash_match = _create_product(
        db_session,
        category=category,
        name="Stage\\Prop Sword",
        slug="stage-prop-sword",
        sku="SKU-WLD-05",
        description="Theatre prop.",
    )
    db_session.commit()

    service = CatalogueService(db_session)

    assert [item.slug for item in service.search_products(query="100%")] == [percent_match.slug]
    assert [item.slug for item in service.search_products(query="Kurta_Classic")] == [
        underscore_match.slug
    ]
    assert [item.slug for item in service.search_products(query="Stage\\Prop")] == [
        backslash_match.slug
    ]


def test_search_orders_by_featured_then_name(db_session: Session) -> None:
    category = _create_category(db_session, name="Gadgets", slug="gadgets", is_active=True)

    _create_product(
        db_session,
        category=category,
        name="Alpha Mic",
        slug="alpha-mic",
        sku="SKU-ORD-01",
        is_featured=False,
    )
    _create_product(
        db_session,
        category=category,
        name="Zeta Drone",
        slug="zeta-drone",
        sku="SKU-ORD-02",
        is_featured=True,
    )
    _create_product(
        db_session,
        category=category,
        name="Beta Lens",
        slug="beta-lens",
        sku="SKU-ORD-03",
        is_featured=True,
    )
    _create_product(
        db_session,
        category=category,
        name="Gamma Gimbal",
        slug="gamma-gimbal",
        sku="SKU-ORD-04",
        is_featured=False,
    )
    db_session.commit()

    service = CatalogueService(db_session)
    results = service.search_products()

    assert [item.slug for item in results] == [
        "beta-lens",
        "zeta-drone",
        "alpha-mic",
        "gamma-gimbal",
    ]


def test_get_product_by_slug_returns_expected_product(db_session: Session) -> None:
    category = _create_category(db_session, name="Accessories", slug="accessories", is_active=True)
    product = _create_product(
        db_session,
        category=category,
        name="Designer Clutch",
        slug="designer-clutch",
        sku="SKU-ACC-01",
        description="Evening clutch bag with gold clasp.",
        daily_rental_price=Decimal("349.50"),
        security_deposit=Decimal("1200.00"),
    )
    db_session.commit()

    service = CatalogueService(db_session)
    result = service.get_product_by_slug(" designer-clutch ")

    assert result is not None
    assert result.id == product.id
    assert result.name == "Designer Clutch"
    assert result.slug == "designer-clutch"
    assert result.description == "Evening clutch bag with gold clasp."
    assert result.category_name == "Accessories"
    assert result.category_slug == "accessories"


def test_get_product_by_slug_excludes_missing_inactive_and_inactive_category(
    db_session: Session,
) -> None:
    active_cat = _create_category(db_session, name="Gadgets", slug="gadgets", is_active=True)
    inactive_cat = _create_category(db_session, name="Books", slug="books", is_active=False)

    _create_product(
        db_session,
        category=active_cat,
        name="Inactive Speaker",
        slug="inactive-speaker",
        sku="SKU-EX-01",
        is_active=False,
    )
    _create_product(
        db_session,
        category=inactive_cat,
        name="Book in Inactive Category",
        slug="book-inactive-category",
        sku="SKU-EX-02",
        is_active=True,
    )
    db_session.commit()

    service = CatalogueService(db_session)

    assert service.get_product_by_slug("") is None
    assert service.get_product_by_slug("   ") is None
    assert service.get_product_by_slug("does-not-exist") is None
    assert service.get_product_by_slug("inactive-speaker") is None
    assert service.get_product_by_slug("book-inactive-category") is None


def test_product_images_and_attributes_are_mapped_and_ordered(
    db_session: Session,
) -> None:
    category = _create_category(db_session, name="Jewellery", slug="jewellery", is_active=True)
    product = _create_product(
        db_session,
        category=category,
        name="Kundan Choker Set",
        slug="kundan-choker-set",
        sku="SKU-JWL-09",
    )

    db_session.add_all(
        [
            ProductImage(
                product=product,
                image_url="https://cdn.example.com/kundan-3.jpg",
                alt_text="Back clasp view",
                display_order=2,
                is_primary=False,
            ),
            ProductImage(
                product=product,
                image_url="https://cdn.example.com/kundan-2.jpg",
                alt_text="Secondary view",
                display_order=1,
                is_primary=False,
            ),
            ProductImage(
                product=product,
                image_url="https://cdn.example.com/kundan-1.jpg",
                alt_text="Primary view",
                display_order=1,
                is_primary=True,
            ),
            ProductAttribute(product=product, name="Material", value="Gold-plated alloy"),
            ProductAttribute(product=product, name="color", value="Ruby Red"),
            ProductAttribute(product=product, name="Weight", value="85g"),
        ]
    )
    db_session.commit()

    service = CatalogueService(db_session)
    result = service.get_product_by_slug("kundan-choker-set")

    assert result is not None
    assert result.images == [
        CatalogueImage(
            image_url="https://cdn.example.com/kundan-1.jpg",
            alt_text="Primary view",
            display_order=1,
            is_primary=True,
        ),
        CatalogueImage(
            image_url="https://cdn.example.com/kundan-2.jpg",
            alt_text="Secondary view",
            display_order=1,
            is_primary=False,
        ),
        CatalogueImage(
            image_url="https://cdn.example.com/kundan-3.jpg",
            alt_text="Back clasp view",
            display_order=2,
            is_primary=False,
        ),
    ]
    assert result.attributes == [
        CatalogueAttribute(name="color", value="Ruby Red"),
        CatalogueAttribute(name="material", value="Gold-plated alloy"),
        CatalogueAttribute(name="weight", value="85g"),
    ]


def test_availability_sums_across_multiple_active_warehouses(
    db_session: Session,
) -> None:
    category = _create_category(db_session, name="Gadgets", slug="gadgets", is_active=True)
    product = _create_product(
        db_session,
        category=category,
        name="Sony Mirrorless Kit",
        slug="sony-mirrorless-kit",
        sku="SKU-INV-01",
    )
    wh_indiranagar = _create_warehouse(
        db_session,
        name="Indiranagar Hub",
        code="BLR-IND",
        is_active=True,
    )
    wh_koramangala = _create_warehouse(
        db_session,
        name="Koramangala Hub",
        code="BLR-KOR",
        is_active=True,
    )
    _create_inventory(
        db_session,
        product=product,
        warehouse=wh_indiranagar,
        total_quantity=10,
        reserved_quantity=3,
    )
    _create_inventory(
        db_session,
        product=product,
        warehouse=wh_koramangala,
        total_quantity=6,
        reserved_quantity=2,
    )
    db_session.commit()

    service = CatalogueService(db_session)

    by_slug = service.get_product_by_slug("sony-mirrorless-kit")
    assert by_slug is not None
    assert by_slug.available_quantity == 11

    by_search = service.search_products(query="Sony")
    assert len(by_search) == 1
    assert by_search[0].available_quantity == 11


def test_inactive_warehouses_are_excluded_from_availability(
    db_session: Session,
) -> None:
    category = _create_category(db_session, name="Books", slug="books", is_active=True)
    product = _create_product(
        db_session,
        category=category,
        name="System Design Compendium",
        slug="system-design-compendium",
        sku="SKU-INV-02",
    )
    active_wh = _create_warehouse(
        db_session,
        name="Whitefield Hub",
        code="BLR-WFD",
        is_active=True,
    )
    inactive_wh = _create_warehouse(
        db_session,
        name="Old Depot",
        code="BLR-OLD",
        is_active=False,
    )
    _create_inventory(
        db_session,
        product=product,
        warehouse=active_wh,
        total_quantity=4,
        reserved_quantity=1,
    )
    _create_inventory(
        db_session,
        product=product,
        warehouse=inactive_wh,
        total_quantity=50,
        reserved_quantity=0,
    )
    db_session.commit()

    service = CatalogueService(db_session)
    result = service.get_product_by_slug("system-design-compendium")

    assert result is not None
    assert result.available_quantity == 3


def test_product_without_inventory_returns_zero_availability(
    db_session: Session,
) -> None:
    category = _create_category(db_session, name="Accessories", slug="accessories", is_active=True)
    _create_product(
        db_session,
        category=category,
        name="Velvet Stole",
        slug="velvet-stole",
        sku="SKU-INV-03",
    )
    db_session.commit()

    service = CatalogueService(db_session)

    by_slug = service.get_product_by_slug("velvet-stole")
    assert by_slug is not None
    assert by_slug.available_quantity == 0

    by_search = service.search_products(query="Velvet")
    assert len(by_search) == 1
    assert by_search[0].available_quantity == 0


def test_available_quantity_is_zero_when_fully_reserved(db_session: Session) -> None:
    category = _create_category(db_session, name="Costumes", slug="costumes", is_active=True)
    product = _create_product(
        db_session,
        category=category,
        name="Stage Armour",
        slug="stage-armour",
        sku="SKU-INV-04",
    )
    warehouse = _create_warehouse(
        db_session,
        name="Jayanagar Hub",
        code="BLR-JYN",
        is_active=True,
    )
    _create_inventory(
        db_session,
        product=product,
        warehouse=warehouse,
        total_quantity=2,
        reserved_quantity=2,
    )
    db_session.commit()

    service = CatalogueService(db_session)
    result = service.get_product_by_slug("stage-armour")

    assert result is not None
    assert result.available_quantity == 0


def test_search_respects_default_maximum_and_validates_limit(
    db_session: Session,
) -> None:
    category = _create_category(db_session, name="Books", slug="books", is_active=True)
    for index in range(25):
        _create_product(
            db_session,
            category=category,
            name=f"Catalogue Book {index:02d}",
            slug=f"catalogue-book-{index:02d}",
            sku=f"SKU-LIM-{index:02d}",
        )
    db_session.commit()

    service = CatalogueService(db_session)

    default_results = service.search_products()
    assert len(default_results) == CatalogueService.DEFAULT_LIMIT == 10

    bounded_results = service.search_products(limit=100)
    assert len(bounded_results) == CatalogueService.MAX_LIMIT == 20

    custom_results = service.search_products(limit=5)
    assert len(custom_results) == 5

    with pytest.raises(ValueError):
        service.search_products(limit=0)

    with pytest.raises(ValueError):
        service.search_products(limit=-3)

    with pytest.raises(ValueError):
        service.search_products(limit=True)


def test_returned_dataclasses_do_not_expose_internal_or_admin_fields(
    db_session: Session,
) -> None:
    category = _create_category(db_session, name="Gadgets", slug="gadgets", is_active=True)
    product = _create_product(
        db_session,
        category=category,
        name="Condenser Mic",
        slug="condenser-mic",
        sku="INTERNAL-SECRET-SKU",
        is_featured=True,
    )
    warehouse = _create_warehouse(
        db_session,
        name="Secret Internal Hub",
        code="BLR-SEC",
        is_active=True,
    )
    _create_inventory(
        db_session,
        product=product,
        warehouse=warehouse,
        total_quantity=8,
        reserved_quantity=3,
    )
    db_session.add(
        ProductImage(
            product=product,
            image_url="https://cdn.example.com/mic.jpg",
            alt_text="Mic",
            display_order=0,
            is_primary=True,
        )
    )
    db_session.add(ProductAttribute(product=product, name="Connector", value="XLR"))
    db_session.commit()

    service = CatalogueService(db_session)
    result = service.get_product_by_slug("condenser-mic")

    assert result is not None
    assert isinstance(result, CatalogueProduct)

    product_field_names = {f.name for f in fields(CatalogueProduct)}
    forbidden_fields = {
        "sku",
        "warehouse",
        "warehouse_id",
        "warehouses",
        "inventory",
        "inventory_records",
        "total_quantity",
        "reserved_quantity",
        "is_active",
        "is_featured",
        "category_id",
    }
    assert product_field_names.isdisjoint(forbidden_fields)
    for forbidden in forbidden_fields:
        assert not hasattr(result, forbidden)

    image_field_names = {f.name for f in fields(CatalogueImage)}
    assert image_field_names == {"image_url", "alt_text", "display_order", "is_primary"}

    attribute_field_names = {f.name for f in fields(CatalogueAttribute)}
    assert attribute_field_names == {"name", "value"}


def test_monetary_values_remain_decimal_instances(db_session: Session) -> None:
    category = _create_category(db_session, name="Jewellery", slug="jewellery", is_active=True)
    _create_product(
        db_session,
        category=category,
        name="Bridal Bangle Set",
        slug="bridal-bangle-set",
        sku="SKU-DEC-01",
        daily_rental_price=Decimal("499.50"),
        security_deposit=Decimal("2500.75"),
    )
    db_session.commit()

    service = CatalogueService(db_session)
    result = service.get_product_by_slug("bridal-bangle-set")

    assert result is not None
    assert type(result.daily_rental_price) is Decimal
    assert type(result.security_deposit) is Decimal
    assert result.daily_rental_price == Decimal("499.50")
    assert result.security_deposit == Decimal("2500.75")


def test_get_active_categories_excludes_inactive_and_orders_deterministically(
    db_session: Session,
) -> None:
    _create_category(db_session, name="Gadgets", slug="gadgets", is_active=True, display_order=2)
    _create_category(db_session, name="Books", slug="books", is_active=True, display_order=1)
    _create_category(db_session, name="Hidden", slug="hidden", is_active=False, display_order=0)
    db_session.commit()

    service = CatalogueService(db_session)
    categories = service.get_active_categories()

    assert categories == [
        CatalogueCategory(name="Books", slug="books"),
        CatalogueCategory(name="Gadgets", slug="gadgets"),
    ]


def test_search_filters_by_price_range_featured_and_min_availability_at_db_level(
    db_session: Session,
) -> None:
    gadgets = _create_category(db_session, name="Gadgets", slug="gadgets", is_active=True)
    books = _create_category(db_session, name="Books", slug="books", is_active=True)

    active_wh = _create_warehouse(db_session, name="Main Hub", code="BLR-M", is_active=True)
    inactive_wh = _create_warehouse(db_session, name="Closed Hub", code="BLR-C", is_active=False)

    # First alphabetically/featured products have 0 active stock to verify DB-level filtering
    # does not truncate results before applying min_available_quantity.
    for index in range(12):
        zero_stock = _create_product(
            db_session,
            category=gadgets,
            name=f"AAA OutOfStock Gadget {index:02d}",
            slug=f"aaa-out-of-stock-{index:02d}",
            sku=f"SKU-OOS-{index:02d}",
            daily_rental_price=Decimal("400.00"),
            is_featured=True,
        )
        _create_inventory(
            db_session,
            product=zero_stock,
            warehouse=inactive_wh,
            total_quantity=20,
            reserved_quantity=0,
        )

    matched = _create_product(
        db_session,
        category=gadgets,
        name="Zebra Featured Camera",
        slug="zebra-featured-camera",
        sku="SKU-FLT-01",
        daily_rental_price=Decimal("500.00"),
        is_featured=True,
    )
    non_featured = _create_product(
        db_session,
        category=gadgets,
        name="Zebra Standard Mic",
        slug="zebra-standard-mic",
        sku="SKU-FLT-02",
        daily_rental_price=Decimal("450.00"),
        is_featured=False,
    )
    too_expensive = _create_product(
        db_session,
        category=gadgets,
        name="Zebra Expensive Drone",
        slug="zebra-expensive-drone",
        sku="SKU-FLT-03",
        daily_rental_price=Decimal("1200.00"),
        is_featured=True,
    )
    wrong_category = _create_product(
        db_session,
        category=books,
        name="Zebra Book",
        slug="zebra-book",
        sku="SKU-FLT-04",
        daily_rental_price=Decimal("300.00"),
        is_featured=True,
    )

    for prod, qty in ((matched, 4), (non_featured, 5), (too_expensive, 5), (wrong_category, 5)):
        _create_inventory(
            db_session,
            product=prod,
            warehouse=active_wh,
            total_quantity=qty,
            reserved_quantity=1,
        )
    db_session.commit()

    service = CatalogueService(db_session)

    # Combined filters + limit=2 must still locate `matched` past the 12 zero-stock items
    combined = service.search_products(
        category_slug="gadgets",
        min_daily_price=Decimal("300.00"),
        max_daily_price=Decimal("600.00"),
        min_available_quantity=3,
        is_featured=True,
        limit=2,
    )
    assert [item.slug for item in combined] == ["zebra-featured-camera"]

    price_bounded = service.search_products(
        category_slug="gadgets",
        min_daily_price=Decimal("450.00"),
        max_daily_price=Decimal("500.00"),
    )
    assert [item.slug for item in price_bounded] == [
        "zebra-featured-camera",
        "zebra-standard-mic",
    ]

    non_featured_only = service.search_products(
        category_slug="gadgets",
        is_featured=False,
    )
    assert [item.slug for item in non_featured_only] == ["zebra-standard-mic"]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"min_daily_price": Decimal("-0.01")},
        {"max_daily_price": Decimal("-10.00")},
        {"min_daily_price": Decimal("500.00"), "max_daily_price": Decimal("200.00")},
        {"min_daily_price": 100.5},
        {"max_daily_price": True},
        {"min_daily_price": Decimal("NaN")},
        {"max_daily_price": Decimal("Infinity")},
        {"min_available_quantity": -1},
        {"min_available_quantity": True},
        {"min_available_quantity": 2.5},
        {"is_featured": "yes"},
    ],
)
def test_search_rejects_invalid_filter_inputs(
    db_session: Session,
    kwargs: dict[str, Any],
) -> None:
    service = CatalogueService(db_session)
    with pytest.raises(ValueError):
        service.search_products(**kwargs)