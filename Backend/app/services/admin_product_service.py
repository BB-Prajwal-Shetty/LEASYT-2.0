from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, selectinload
from sqlalchemy.sql.elements import ColumnElement

from app.models.category import Category
from app.models.inventory import Inventory
from app.models.product import Product, ProductAttribute, ProductImage
from app.schemas.admin_product import (
    AdminProductCreateRequest,
    AdminProductUpdateRequest,
)
from app.services.product_service import _escape_like_term


def _product_load_options():
    return (
        selectinload(Product.category),
        selectinload(Product.images),
        selectinload(Product.attributes),
        selectinload(Product.inventory_records).selectinload(Inventory.warehouse),
    )


def _get_product_with_relations(db: Session, product_id: str) -> Product | None:
    return db.scalar(
        select(Product)
        .options(*_product_load_options())
        .where(Product.id == product_id)
    )


def _validate_category_exists(db: Session, category_id: str) -> Category:
    category = db.scalar(select(Category).where(Category.id == category_id))
    if category is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Category not found.",
        )
    return category


def _ensure_unique_slug_and_sku(
    db: Session,
    *,
    slug: str | None = None,
    sku: str | None = None,
    exclude_product_id: str | None = None,
) -> None:
    if slug is not None:
        stmt = select(Product.id).where(Product.slug == slug)
        if exclude_product_id is not None:
            stmt = stmt.where(Product.id != exclude_product_id)
        if db.scalar(stmt) is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Product with this slug already exists.",
            )

    if sku is not None:
        stmt = select(Product.id).where(Product.sku == sku)
        if exclude_product_id is not None:
            stmt = stmt.where(Product.id != exclude_product_id)
        if db.scalar(stmt) is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Product with this SKU already exists.",
            )


def _raise_for_integrity_error(exc: IntegrityError, action: str) -> None:
    message = str(exc.orig or exc).lower()
    if "slug" in message:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Product with this slug already exists.",
        ) from exc
    if "sku" in message:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Product with this SKU already exists.",
        ) from exc
    raise HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail=f"Database error while {action} product.",
    ) from exc


def list_admin_products(
    db: Session,
    *,
    category_id: str | None = None,
    search: str | None = None,
    is_active: bool | None = None,
    featured: bool | None = None,
    skip: int = 0,
    limit: int = 20,
) -> tuple[list[Product], int]:
    """Return a paginated list of products (active and inactive) for admin views."""
    conditions: list[ColumnElement[bool]] = []

    if category_id is not None:
        normalized_category_id = category_id.strip()
        if normalized_category_id:
            conditions.append(Product.category_id == normalized_category_id)

    if is_active is not None:
        conditions.append(Product.is_active.is_(is_active))

    if featured is not None:
        conditions.append(Product.is_featured.is_(featured))

    if search is not None:
        normalized_search = search.strip()
        if normalized_search:
            pattern = f"%{_escape_like_term(normalized_search)}%"
            conditions.append(
                or_(
                    Product.name.ilike(pattern, escape="\\"),
                    Product.sku.ilike(pattern, escape="\\"),
                    Product.description.ilike(pattern, escape="\\"),
                )
            )

    count_stmt = select(func.count(Product.id))
    if conditions:
        count_stmt = count_stmt.where(*conditions)

    total = int(db.scalar(count_stmt) or 0)
    if total == 0 or skip >= total:
        return [], total

    items_stmt = (
        select(Product)
        .options(*_product_load_options())
        .where(*conditions)
        .order_by(Product.name.asc(), Product.id.asc())
        .offset(skip)
        .limit(limit)
    )
    items = list(db.scalars(items_stmt).all())
    return items, total


def get_admin_product_by_id(db: Session, product_id: str) -> Product:
    """Retrieve a single product by ID for admin views, or raise 404."""
    normalized_id = product_id.strip()
    if not normalized_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found.",
        )

    product = _get_product_with_relations(db, normalized_id)
    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found.",
        )
    return product


def create_admin_product(
    db: Session,
    payload: AdminProductCreateRequest,
) -> Product:
    """Create a new product with validated category, uniqueness, images, and attributes."""
    _validate_category_exists(db, payload.category_id)
    _ensure_unique_slug_and_sku(db, slug=payload.slug, sku=payload.sku)

    product = Product(
        category_id=payload.category_id,
        name=payload.name,
        slug=payload.slug,
        sku=payload.sku,
        description=payload.description,
        daily_rental_price=payload.daily_rental_price,
        security_deposit=payload.security_deposit,
        is_active=payload.is_active,
        is_featured=payload.is_featured,
    )

    for img in payload.images:
        product.images.append(
            ProductImage(
                image_url=img.image_url,
                alt_text=img.alt_text,
                display_order=img.display_order,
                is_primary=img.is_primary,
            )
        )

    for attr in payload.attributes:
        product.attributes.append(
            ProductAttribute(
                name=attr.name,
                value=attr.value,
            )
        )

    db.add(product)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        _raise_for_integrity_error(exc, "creating")
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while creating product.",
        ) from exc

    created = _get_product_with_relations(db, product.id)
    if created is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to load created product.",
        )
    return created


def update_admin_product(
    db: Session,
    *,
    product_id: str,
    payload: AdminProductUpdateRequest,
) -> Product:
    """Partially update an existing product without affecting inventory records."""
    product = get_admin_product_by_id(db, product_id)
    fields = payload.model_fields_set

    if "category_id" in fields and payload.category_id is not None:
        _validate_category_exists(db, payload.category_id)
        product.category_id = payload.category_id

    if "slug" in fields and payload.slug is not None and payload.slug != product.slug:
        _ensure_unique_slug_and_sku(db, slug=payload.slug, exclude_product_id=product.id)
        product.slug = payload.slug

    if "sku" in fields and payload.sku is not None and payload.sku != product.sku:
        _ensure_unique_slug_and_sku(db, sku=payload.sku, exclude_product_id=product.id)
        product.sku = payload.sku

    if "name" in fields and payload.name is not None:
        product.name = payload.name
    if "description" in fields:
        product.description = payload.description
    if "daily_rental_price" in fields and payload.daily_rental_price is not None:
        product.daily_rental_price = payload.daily_rental_price
    if "security_deposit" in fields and payload.security_deposit is not None:
        product.security_deposit = payload.security_deposit
    if "is_active" in fields and payload.is_active is not None:
        product.is_active = payload.is_active
    if "is_featured" in fields and payload.is_featured is not None:
        product.is_featured = payload.is_featured

    try:
        if "images" in fields and payload.images is not None:
            product.images.clear()
            db.flush()

            for img in payload.images:
                product.images.append(
                    ProductImage(
                        image_url=img.image_url,
                        alt_text=img.alt_text,
                        display_order=img.display_order,
                        is_primary=img.is_primary,
                    )
                )

        if "attributes" in fields and payload.attributes is not None:
            product.attributes.clear()
            db.flush()

            for attr in payload.attributes:
                product.attributes.append(
                    ProductAttribute(
                        name=attr.name,
                        value=attr.value,
                    )
                )

        db.commit()

    except IntegrityError as exc:
        db.rollback()
        _raise_for_integrity_error(exc, "updating")

    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while updating product.",
        ) from exc 

    updated = _get_product_with_relations(db, product.id)
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found.",
        )
    return updated


def set_admin_product_status(
    db: Session,
    *,
    product_id: str,
    is_active: bool,
) -> Product:
    """Activate or deactivate a product without altering inventory or historical orders."""
    product = get_admin_product_by_id(db, product_id)
    if product.is_active != is_active:
        product.is_active = is_active
        try:
            db.commit()
        except SQLAlchemyError as exc:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Database error while updating product status.",
            ) from exc

    updated = _get_product_with_relations(db, product.id)
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Product not found.",
        )
    return updated