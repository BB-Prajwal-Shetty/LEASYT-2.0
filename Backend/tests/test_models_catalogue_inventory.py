from collections.abc import Generator
from decimal import Decimal
import uuid

import pytest
from sqlalchemy import create_engine, event, inspect
from sqlalchemy.exc import IntegrityError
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


@pytest.fixture
def db_session() -> Generator[Session, None, None]:
    """Create an isolated in-memory SQLite database with foreign keys enabled."""
    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    session_factory = sessionmaker(bind=engine, class_=Session, expire_on_commit=False)

    with session_factory() as session:
        yield session

    Base.metadata.drop_all(bind=engine)
    engine.dispose()


def test_catalogue_and_inventory_tables_registered(db_session: Session) -> None:
    inspector = inspect(db_session.get_bind())
    table_names = set(inspector.get_table_names())

    assert {
        "categories",
        "products",
        "product_images",
        "product_attributes",
        "warehouses",
        "inventory",
    }.issubset(table_names)


def test_create_categories_and_unique_slug(db_session: Session) -> None:
    category_names = ["Books", "Costumes", "Jewellery", "Gadgets", "Accessories"]
    categories = [
        Category(
            name=name,
            slug=f"  {name.upper()}  ",
            description=f"Rent {name.lower()} in Bengaluru",
            display_order=idx,
        )
        for idx, name in enumerate(category_names)
    ]
    db_session.add_all(categories)
    db_session.commit()

    assert db_session.query(Category).count() == 5
    assert uuid.UUID(categories[0].id)
    assert categories[0].slug == "books"
    assert categories[0].is_active is True
    assert categories[0].created_at is not None

    duplicate_slug_category = Category(
        name="Textbooks",
        slug="books",
    )
    db_session.add(duplicate_slug_category)

    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_create_product_with_category_and_decimal_pricing(
    db_session: Session,
) -> None:
    category = Category(name="Gadgets", slug="gadgets")
    db_session.add(category)
    db_session.commit()

    product = Product(
        category=category,
        name="Sony Alpha A7 IV Camera",
        slug="  Sony-Alpha-A7-IV  ",
        sku="  gad-cam-001 ",
        description="Full-frame mirrorless camera for weekend shoots.",
        daily_rental_price=Decimal("1499.50"),
        security_deposit=Decimal("5000.00"),
        is_featured=True,
    )
    db_session.add(product)
    db_session.commit()
    db_session.refresh(product)
    db_session.refresh(category)

    assert uuid.UUID(product.id)
    assert product.slug == "sony-alpha-a7-iv"
    assert product.sku == "GAD-CAM-001"
    assert product.daily_rental_price == Decimal("1499.50")
    assert product.security_deposit == Decimal("5000.00")
    assert product.is_active is True
    assert product.is_featured is True
    assert product.category.id == category.id
    assert [p.id for p in category.products] == [product.id]


@pytest.mark.parametrize(
    ("daily_price", "deposit"),
    [
        (Decimal("-1.00"), Decimal("500.00")),
        (Decimal("250.00"), Decimal("-10.00")),
    ],
)
def test_product_negative_price_or_deposit_rejected(
    db_session: Session,
    daily_price: Decimal,
    deposit: Decimal,
) -> None:
    category = Category(name="Books", slug="books")
    db_session.add(category)
    db_session.commit()

    product = Product(
        category_id=category.id,
        name="Invalid Pricing Item",
        slug="invalid-pricing-item",
        sku="BOOK-ERR-01",
        daily_rental_price=daily_price,
        security_deposit=deposit,
    )
    db_session.add(product)

    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_multiple_product_images_ordered(db_session: Session) -> None:
    category = Category(name="Costumes", slug="costumes")
    product = Product(
        category=category,
        name="Mysore Silk Sherwani",
        slug="mysore-silk-sherwani",
        sku="COS-SHW-001",
        daily_rental_price=Decimal("799.00"),
        security_deposit=Decimal("2000.00"),
    )
    img_second = ProductImage(
        product=product,
        image_url="https://cdn.example.com/sherwani-back.jpg",
        alt_text="Back view",
        display_order=2,
        is_primary=False,
    )
    img_primary = ProductImage(
        product=product,
        image_url="https://cdn.example.com/sherwani-front.jpg",
        alt_text="Front view",
        display_order=1,
        is_primary=True,
    )

    db_session.add_all([category, product, img_second, img_primary])
    db_session.commit()
    db_session.refresh(product)

    assert len(product.images) == 2
    assert [img.display_order for img in product.images] == [1, 2]
    assert product.images[0].is_primary is True


def test_product_attributes_and_duplicate_prevention(db_session: Session) -> None:
    category = Category(name="Jewellery", slug="jewellery")
    product_a = Product(
        category=category,
        name="Kundan Bridal Necklace",
        slug="kundan-bridal-necklace",
        sku="JWL-KND-001",
        daily_rental_price=Decimal("1200.00"),
        security_deposit=Decimal("4000.00"),
    )
    product_b = Product(
        category=category,
        name="Temple Gold Choker",
        slug="temple-gold-choker",
        sku="JWL-TMP-002",
        daily_rental_price=Decimal("950.00"),
        security_deposit=Decimal("3000.00"),
    )
    db_session.add_all([category, product_a, product_b])
    db_session.commit()

    attr_a = ProductAttribute(product=product_a, name="  Material ", value="22K Gold Plated")
    attr_b = ProductAttribute(product=product_b, name="material", value="Antique Brass")
    db_session.add_all([attr_a, attr_b])
    db_session.commit()

    assert attr_a.name == "material"
    assert len(product_a.attributes) == 1

    duplicate_attr = ProductAttribute(
        product_id=product_a.id,
        name="MATERIAL",
        value="Silver",
    )
    db_session.add(duplicate_attr)

    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_warehouse_creation_and_unique_code(db_session: Session) -> None:
    warehouse = Warehouse(
        name="Bengaluru Central Hub",
        code=" blr-ind-01 ",
        address="100 Feet Road, HAL 2nd Stage",
        locality="Indiranagar",
        city="Bengaluru",
        state="Karnataka",
        postal_code="560038",
    )
    db_session.add(warehouse)
    db_session.commit()
    db_session.refresh(warehouse)

    assert uuid.UUID(warehouse.id)
    assert warehouse.code == "BLR-IND-01"
    assert warehouse.is_active is True

    duplicate_warehouse = Warehouse(
        name="Duplicate Hub",
        code="BLR-IND-01",
        address="80 Feet Road",
        locality="Koramangala",
        city="Bengaluru",
        state="Karnataka",
        postal_code="560034",
    )
    db_session.add(duplicate_warehouse)

    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_inventory_uniqueness_available_quantity_and_multi_warehouse(
    db_session: Session,
) -> None:
    category = Category(name="Accessories", slug="accessories")
    product = Product(
        category=category,
        name="Tumi Cabin Luggage",
        slug="tumi-cabin-luggage",
        sku="ACC-LUG-001",
        daily_rental_price=Decimal("450.00"),
        security_deposit=Decimal("2500.00"),
    )
    wh_blr = Warehouse(
        name="Bengaluru Central",
        code="BLR-01",
        address="12 MG Road",
        locality="MG Road",
        city="Bengaluru",
        state="Karnataka",
        postal_code="560001",
    )
    wh_mys = Warehouse(
        name="Mysuru Hub",
        code="MYS-01",
        address="5 Sayyaji Rao Road",
        locality="Devaraja Mohalla",
        city="Mysuru",
        state="Karnataka",
        postal_code="570001",
    )
    db_session.add_all([category, product, wh_blr, wh_mys])
    db_session.commit()

    inv_blr = Inventory(
        product=product,
        warehouse=wh_blr,
        total_quantity=10,
        reserved_quantity=3,
    )
    inv_mys = Inventory(
        product=product,
        warehouse=wh_mys,
        total_quantity=4,
        reserved_quantity=1,
    )
    db_session.add_all([inv_blr, inv_mys])
    db_session.commit()

    assert inv_blr.available_quantity == 7
    assert inv_mys.available_quantity == 3
    assert len(product.inventory_records) == 2
    assert [r.id for r in wh_blr.inventory_records] == [inv_blr.id]

    duplicate_inv = Inventory(
        product_id=product.id,
        warehouse_id=wh_blr.id,
        total_quantity=5,
        reserved_quantity=0,
    )
    db_session.add(duplicate_inv)

    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


@pytest.mark.parametrize(
    ("total_qty", "reserved_qty"),
    [
        (-1, 0),
        (5, -1),
        (3, 4),
    ],
)
def test_inventory_quantity_constraints(
    db_session: Session,
    total_qty: int,
    reserved_qty: int,
) -> None:
    category = Category(name="Gadgets", slug="gadgets")
    product = Product(
        category=category,
        name="DJI Gimbal",
        slug="dji-gimbal",
        sku="GAD-GMB-01",
        daily_rental_price=Decimal("399.00"),
        security_deposit=Decimal("1500.00"),
    )
    warehouse = Warehouse(
        name="Bengaluru Central",
        code="BLR-01",
        address="12 MG Road",
        locality="MG Road",
        city="Bengaluru",
        state="Karnataka",
        postal_code="560001",
    )
    db_session.add_all([category, product, warehouse])
    db_session.commit()

    invalid_inv = Inventory(
        product_id=product.id,
        warehouse_id=warehouse.id,
        total_quantity=total_qty,
        reserved_quantity=reserved_qty,
    )
    db_session.add(invalid_inv)

    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_deletion_cascades_and_restrictions(db_session: Session) -> None:
    category = Category(name="Gadgets", slug="gadgets")
    product = Product(
        category=category,
        name="GoPro Hero 12",
        slug="gopro-hero-12",
        sku="GAD-GPR-12",
        daily_rental_price=Decimal("599.00"),
        security_deposit=Decimal("3000.00"),
    )
    image = ProductImage(
        product=product,
        image_url="https://cdn.example.com/gopro.jpg",
        is_primary=True,
    )
    attribute = ProductAttribute(product=product, name="resolution", value="5.3K")
    warehouse = Warehouse(
        name="Bengaluru Central",
        code="BLR-01",
        address="12 MG Road",
        locality="MG Road",
        city="Bengaluru",
        state="Karnataka",
        postal_code="560001",
    )
    inventory = Inventory(
        product=product,
        warehouse=warehouse,
        total_quantity=5,
        reserved_quantity=0,
    )
    db_session.add_all([category, product, image, attribute, warehouse, inventory])
    db_session.commit()

    # Deleting a category with existing products must fail
    db_session.delete(category)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Deleting a warehouse with existing inventory must fail
    db_session.delete(warehouse)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Deleting a product cascades to its images, attributes, and inventory
    db_session.delete(product)
    db_session.commit()

    assert db_session.query(ProductImage).count() == 0
    assert db_session.query(ProductAttribute).count() == 0
    assert db_session.query(Inventory).count() == 0
    assert db_session.query(Category).count() == 1
    assert db_session.query(Warehouse).count() == 1