"""
Masters API routes: UoMs, conversions, items, recipes, SKUs, parties, and price lists.

Why this is designed this way:
Read access is open to operational roles (with `parties` automatically filtered for
`salesman` to show only their own assigned customers), while all master-data writes
are strictly locked to `admin` via `require_roles("admin")`.
"""

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.deps import get_current_user, get_db, require_roles
from app.models.auth import User
from app.models.masters import (
    CustomerPrice,
    Item,
    Party,
    PriceList,
    Recipe,
    RecipeLine,
    Sku,
    Uom,
    UomConversion,
)
from app.schemas.masters import (
    CustomerPriceOut,
    CustomerPriceUpsert,
    ItemCreate,
    ItemOut,
    PartyCreate,
    PartyOut,
    PriceListOut,
    RecipeCreate,
    RecipeOut,
    SkuCreate,
    SkuOut,
    UomConversionCreate,
    UomConversionOut,
    UomConvertRequest,
    UomConvertResponse,
    UomOut,
)
from app.services.bom import resolve_selling_price
from app.services.uom import UomConversionError, convert_qty_by_code

router = APIRouter(prefix="/masters", tags=["masters"])


@router.get("/uoms", response_model=list[UomOut])
def list_uoms(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[Uom]:
    return list(db.scalars(select(Uom).order_by(Uom.id)).all())


@router.get("/uom-conversions", response_model=list[UomConversionOut])
def list_uom_conversions(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[UomConversion]:
    stmt = (
        select(UomConversion)
        .options(joinedload(UomConversion.from_uom), joinedload(UomConversion.to_uom))
        .order_by(UomConversion.id)
    )
    return list(db.scalars(stmt).all())


@router.post("/uom-conversions", response_model=UomConversionOut, status_code=status.HTTP_201_CREATED)
def create_uom_conversion(
    payload: UomConversionCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
) -> UomConversion:
    if payload.from_uom_id == payload.to_uom_id:
        raise HTTPException(status_code=400, detail="from_uom_id and to_uom_id must differ")
    conv = UomConversion(**payload.model_dump())
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return db.scalar(
        select(UomConversion)
        .options(joinedload(UomConversion.from_uom), joinedload(UomConversion.to_uom))
        .where(UomConversion.id == conv.id)
    )  # type: ignore[return-value]


@router.post("/uoms/convert", response_model=UomConvertResponse)
def preview_uom_convert(
    payload: UomConvertRequest,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> UomConvertResponse:
    try:
        converted = convert_qty_by_code(
            db,
            qty=payload.qty,
            from_code=payload.from_code,
            to_code=payload.to_code,
            item_id=payload.item_id,
        )
    except UomConversionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return UomConvertResponse(
        qty=payload.qty,
        from_code=payload.from_code,
        to_code=payload.to_code,
        converted_qty=converted,
    )


@router.get("/items", response_model=list[ItemOut])
def list_items(
    item_type: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[Item]:
    stmt = select(Item).options(joinedload(Item.base_uom)).order_by(Item.id)
    if item_type:
        stmt = stmt.where(Item.item_type == item_type)
    return list(db.scalars(stmt).all())


@router.post("/items", response_model=ItemOut, status_code=status.HTTP_201_CREATED)
def create_item(
    payload: ItemCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
) -> Item:
    if db.scalar(select(Item).where(Item.sku_code == payload.sku_code)):
        raise HTTPException(status_code=409, detail=f"Item code '{payload.sku_code}' already exists")
    if not db.get(Uom, payload.base_uom_id):
        raise HTTPException(status_code=404, detail="Base UoM not found")

    item = Item(**payload.model_dump())
    db.add(item)
    db.commit()
    return db.scalar(select(Item).options(joinedload(Item.base_uom)).where(Item.id == item.id))  # type: ignore[return-value]


@router.get("/recipes", response_model=list[RecipeOut])
def list_recipes(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[Recipe]:
    stmt = (
        select(Recipe)
        .options(
            joinedload(Recipe.lines)
            .joinedload(RecipeLine.item)
            .joinedload(Item.base_uom)
        )
        .order_by(Recipe.id)
    )
    return list(db.scalars(stmt).unique().all())


@router.post("/recipes", response_model=RecipeOut, status_code=status.HTTP_201_CREATED)
def create_recipe(
    payload: RecipeCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
) -> Recipe:
    if db.scalar(select(Recipe).where(Recipe.code == payload.code)):
        raise HTTPException(status_code=409, detail=f"Recipe code '{payload.code}' already exists")

    recipe = Recipe(code=payload.code, name=payload.name, output_qty_kg=payload.output_qty_kg, notes=payload.notes)
    for line in payload.lines:
        item = db.get(Item, line.item_id)
        if not item or item.item_type != "RAW":
            raise HTTPException(status_code=400, detail=f"Recipe line item {line.item_id} must be an existing RAW item")
        recipe.lines.append(RecipeLine(item_id=line.item_id, qty_per_batch=line.qty_per_batch))

    db.add(recipe)
    db.commit()
    return db.scalar(
        select(Recipe)
        .options(joinedload(Recipe.lines).joinedload(RecipeLine.item).joinedload(Item.base_uom))
        .where(Recipe.id == recipe.id)
    )  # type: ignore[return-value]


@router.get("/skus", response_model=list[SkuOut])
def list_skus(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[Sku]:
    stmt = (
        select(Sku)
        .options(
            joinedload(Sku.finished_item).joinedload(Item.base_uom),
            joinedload(Sku.pouch_item).joinedload(Item.base_uom),
            joinedload(Sku.carton_item).joinedload(Item.base_uom),
            joinedload(Sku.recipe)
            .joinedload(Recipe.lines)
            .joinedload(RecipeLine.item)
            .joinedload(Item.base_uom),
        )
        .order_by(Sku.id)
    )
    return list(db.scalars(stmt).unique().all())


@router.post("/skus", response_model=SkuOut, status_code=status.HTTP_201_CREATED)
def create_sku(
    payload: SkuCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
) -> Sku:
    finished = db.get(Item, payload.finished_item_id)
    pouch = db.get(Item, payload.pouch_item_id)
    carton = db.get(Item, payload.carton_item_id)
    recipe = db.get(Recipe, payload.recipe_id)

    if not finished or finished.item_type != "FINISHED":
        raise HTTPException(status_code=400, detail="finished_item_id must be a FINISHED item")
    if not pouch or pouch.item_type != "PACKING":
        raise HTTPException(status_code=400, detail="pouch_item_id must be a PACKING item")
    if not carton or carton.item_type != "PACKING":
        raise HTTPException(status_code=400, detail="carton_item_id must be a PACKING item")
    if not recipe:
        raise HTTPException(status_code=404, detail="Recipe not found")
    if db.scalar(select(Sku).where(Sku.finished_item_id == payload.finished_item_id)):
        raise HTTPException(status_code=409, detail="SKU already exists for this finished item")

    sku = Sku(**payload.model_dump())
    db.add(sku)
    db.commit()
    return db.scalar(
        select(Sku)
        .options(
            joinedload(Sku.finished_item).joinedload(Item.base_uom),
            joinedload(Sku.pouch_item).joinedload(Item.base_uom),
            joinedload(Sku.carton_item).joinedload(Item.base_uom),
            joinedload(Sku.recipe)
            .joinedload(Recipe.lines)
            .joinedload(RecipeLine.item)
            .joinedload(Item.base_uom),
        )
        .where(Sku.id == sku.id)
    )  # type: ignore[return-value]


@router.get("/parties", response_model=list[PartyOut])
def list_parties(
    party_type: str | None = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[Party]:
    stmt = select(Party).order_by(Party.id)
    if current_user.role.name == "salesman":
        stmt = stmt.where(Party.party_type == "CUSTOMER", Party.salesman_id == current_user.id)
    elif party_type:
        stmt = stmt.where(Party.party_type == party_type)
    return list(db.scalars(stmt).all())


@router.post("/parties", response_model=PartyOut, status_code=status.HTTP_201_CREATED)
def create_party(
    payload: PartyCreate,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
) -> Party:
    party = Party(**payload.model_dump())
    db.add(party)
    db.commit()
    db.refresh(party)
    return party


@router.get("/price-lists", response_model=list[PriceListOut])
def list_price_lists(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> list[PriceList]:
    stmt = select(PriceList).options(joinedload(PriceList.items)).order_by(PriceList.id)
    return list(db.scalars(stmt).unique().all())


@router.post("/customer-prices", response_model=CustomerPriceOut, status_code=status.HTTP_200_OK)
def upsert_customer_price(
    payload: CustomerPriceUpsert,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
) -> CustomerPrice:
    existing = db.scalar(
        select(CustomerPrice).where(
            CustomerPrice.party_id == payload.party_id,
            CustomerPrice.sku_id == payload.sku_id,
        )
    )
    if existing:
        existing.unit_price = payload.unit_price
        cp = existing
    else:
        cp = CustomerPrice(**payload.model_dump())
        db.add(cp)
    db.commit()
    db.refresh(cp)
    return cp


@router.get("/effective-price")
def get_effective_price(
    sku_id: int,
    customer_id: int | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> dict[str, str]:
    sku = db.get(Sku, sku_id)
    if not sku:
        raise HTTPException(status_code=404, detail="SKU not found")
    price: Decimal = resolve_selling_price(db, sku, customer_id=customer_id)
    return {"sku_id": str(sku_id), "unit_price": format(price, "f")}
