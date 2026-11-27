"""
Idempotent database seed script.

Why this is designed this way:
Runs automatically on `docker compose up` without duplicating roles, users, or masters,
ensuring the 6 role logins and benchmark master data (UoMs, Flour, Oil, Spice, Pouch,
Carton, Murukku dough recipe, Murukku 200 g SKU, Retailer A, Distributor B, and Supplier)
are immediately present.
"""

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import SessionLocal
from app.core.security import hash_password
from app.models.auth import Role, User
from app.models.masters import (
    Item,
    Party,
    PriceList,
    PriceListItem,
    Recipe,
    RecipeLine,
    Sku,
    Uom,
    UomConversion,
)
from app.models.production import Batch
from app.models.stock import StockMovement
from app.services.stock import record_movement

ROLES_SEED: list[tuple[str, str]] = [
    ("salesman", "Field salesman: own customers and orders"),
    ("admin", "Admin desk: approvals, invoices, dispatch, payments, masters"),
    ("production", "Production floor: purchases/GRN, raw/packing stock, production runs"),
    ("auditor", "External auditor: read-only access to all reports and exports"),
    ("owner", "Factory owner: executive dashboard and read-only access across modules"),
]

USERS_SEED: list[tuple[str, str, str, str]] = [
    ("salesman.a", "Salesman@123", "Karthik (Salesman A)", "salesman"),
    ("salesman.b", "Salesman@123", "Muthu (Salesman B)", "salesman"),
    ("admin", "Admin@123", "Lakshmi (Admin Desk)", "admin"),
    ("production", "Prod@123", "Senthil (Production Lead)", "production"),
    ("auditor", "Audit@123", "CA Ramesh (Auditor)", "auditor"),
    ("owner", "Owner@123", "Murugan (Owner)", "owner"),
]


def seed_roles_and_users(db: Session) -> dict[str, User]:
    role_map: dict[str, Role] = {}
    for role_name, description in ROLES_SEED:
        role = db.scalar(select(Role).where(Role.name == role_name))
        if not role:
            role = Role(name=role_name, description=description)
            db.add(role)
            db.flush()
        role_map[role_name] = role

    user_map: dict[str, User] = {}
    for username, plain_password, full_name, role_name in USERS_SEED:
        user = db.scalar(select(User).where(User.username == username))
        if not user:
            user = User(
                username=username,
                password_hash=hash_password(plain_password),
                full_name=full_name,
                role_id=role_map[role_name].id,
                is_active=True,
            )
            db.add(user)
            db.flush()
        user_map[username] = user
    return user_map


def seed_masters(db: Session, user_map: dict[str, User]) -> None:
    uoms_seed = [
        ("kg", "Kilogram", "MASS"),
        ("g", "Gram", "MASS"),
        ("l", "Litre", "VOLUME"),
        ("ml", "Millilitre", "VOLUME"),
        ("pcs", "Pieces", "COUNT"),
        ("pkt", "Packet", "COUNT"),
        ("ctn", "Carton", "COUNT"),
    ]
    uom_map: dict[str, Uom] = {}
    for code, name, category in uoms_seed:
        u = db.scalar(select(Uom).where(Uom.code == code))
        if not u:
            u = Uom(code=code, name=name, category=category)
            db.add(u)
            db.flush()
        uom_map[code] = u

    for from_code, to_code, factor in [
        ("kg", "g", Decimal("1000.000000")),
        ("l", "ml", Decimal("1000.000000")),
    ]:
        exists = db.scalar(
            select(UomConversion).where(
                UomConversion.from_uom_id == uom_map[from_code].id,
                UomConversion.to_uom_id == uom_map[to_code].id,
                UomConversion.item_id.is_(None),
            )
        )
        if not exists:
            db.add(
                UomConversion(
                    from_uom_id=uom_map[from_code].id,
                    to_uom_id=uom_map[to_code].id,
                    item_id=None,
                    factor=factor,
                )
            )

    items_seed = [
        ("RAW-FLOUR", "Rice & Besan Flour", "RAW", "kg", "11010000", Decimal("0.00"), Decimal("50.0000")),
        ("RAW-OIL", "Refined Cooking Oil", "RAW", "l", "15119090", Decimal("5.00"), Decimal("20.0000")),
        ("RAW-SPICE", "Salt & Spice Mix", "RAW", "kg", "09109100", Decimal("5.00"), Decimal("3.0000")),
        ("PKG-POUCH-200G", "Murukku 200 g Pouch", "PACKING", "pcs", "39232100", Decimal("18.00"), Decimal("200.0000")),
        ("PKG-CARTON-20", "Master Carton (20 pkts)", "PACKING", "pcs", "48191010", Decimal("18.00"), Decimal("15.0000")),
        ("FG-MURUKKU-200G", "Murukku 200 g", "FINISHED", "pkt", "21069099", Decimal("5.00"), Decimal("50.0000")),
    ]
    item_map: dict[str, Item] = {}
    for sku_code, name, item_type, uom_code, hsn_code, gst_rate, reorder_level in items_seed:
        item = db.scalar(select(Item).where(Item.sku_code == sku_code))
        if not item:
            item = Item(
                sku_code=sku_code,
                name=name,
                item_type=item_type,
                base_uom_id=uom_map[uom_code].id,
                hsn_code=hsn_code,
                gst_rate=gst_rate,
                reorder_level=reorder_level,
                tolerance_pct=Decimal("3.00"),
                is_active=True,
            )
            db.add(item)
            db.flush()
        item_map[sku_code] = item

    # Item-specific UoM conversion: 1 ctn = 20 pkt for Murukku 200 g
    fg_item = item_map["FG-MURUKKU-200G"]
    ctn_conv = db.scalar(
        select(UomConversion).where(
            UomConversion.from_uom_id == uom_map["ctn"].id,
            UomConversion.to_uom_id == uom_map["pkt"].id,
            UomConversion.item_id == fg_item.id,
        )
    )
    if not ctn_conv:
        db.add(
            UomConversion(
                from_uom_id=uom_map["ctn"].id,
                to_uom_id=uom_map["pkt"].id,
                item_id=fg_item.id,
                factor=Decimal("20.000000"),
            )
        )

    # Recipe: Murukku dough (40 kg per batch)
    recipe = db.scalar(select(Recipe).where(Recipe.code == "REC-MURUKKU"))
    if not recipe:
        recipe = Recipe(
            code="REC-MURUKKU",
            name="Murukku dough",
            output_qty_kg=Decimal("40.0000"),
            notes="Standard 40 kg batch yielding 200 x 200g packets",
        )
        recipe.lines = [
            RecipeLine(item_id=item_map["RAW-FLOUR"].id, qty_per_batch=Decimal("40.0000")),
            RecipeLine(item_id=item_map["RAW-OIL"].id, qty_per_batch=Decimal("10.0000")),
            RecipeLine(item_id=item_map["RAW-SPICE"].id, qty_per_batch=Decimal("1.2000")),
        ]
        db.add(recipe)
        db.flush()

    # SKU: Murukku 200 g
    sku = db.scalar(select(Sku).where(Sku.finished_item_id == fg_item.id))
    if not sku:
        sku = Sku(
            finished_item_id=fg_item.id,
            recipe_id=recipe.id,
            pack_size_g=Decimal("200.00"),
            pouch_item_id=item_map["PKG-POUCH-200G"].id,
            carton_item_id=item_map["PKG-CARTON-20"].id,
            packets_per_carton=20,
            selling_price=Decimal("50.00"),
            shelf_life_days=90,
        )
        db.add(sku)
        db.flush()

    # Parties: Retailer A (TN 33), Distributor B (KA 29), Supplier
    parties_seed = [
        (
            "Retailer A",
            "CUSTOMER",
            "RETAILER",
            "33AABCR1234A1Z5",
            "33",
            "Tamil Nadu",
            "12 Gandhi Road, Trichy",
            "9876543210",
            Decimal("15000.00"),
            user_map["salesman.a"].id,
        ),
        (
            "Distributor B",
            "CUSTOMER",
            "DISTRIBUTOR",
            "29AABCD5678B1Z2",
            "29",
            "Karnataka",
            "44 Market Street, Bengaluru",
            "9876501234",
            Decimal("50000.00"),
            user_map["salesman.b"].id,
        ),
        (
            "Sri Murugan Flour Mill",
            "SUPPLIER",
            None,
            "33AABCS9999C1Z1",
            "33",
            "Tamil Nadu",
            "88 Mill Road, Salem",
            "9840011223",
            None,
            None,
        ),
    ]
    for name, ptype, seg, gstin, scode, sname, addr, phone, climit, sid in parties_seed:
        if not db.scalar(select(Party).where(Party.name == name)):
            db.add(
                Party(
                    name=name,
                    party_type=ptype,
                    customer_segment=seg,
                    gstin=gstin,
                    state_code=scode,
                    state_name=sname,
                    address=addr,
                    phone=phone,
                    credit_limit=climit,
                    salesman_id=sid,
                    is_active=True,
                )
            )

    # Default Price List
    plist = db.scalar(select(PriceList).where(PriceList.name == "Standard Wholesale"))
    if not plist:
        plist = PriceList(name="Standard Wholesale", is_default=True, is_active=True)
        plist.items = [PriceListItem(sku_id=sku.id, unit_price=Decimal("50.00"))]
        db.add(plist)


def seed_opening_stock(db: Session, user_map: dict[str, User]) -> None:
    existing_opening = db.scalar(
        select(StockMovement.id).where(StockMovement.movement_type == "OPENING")
    )
    if existing_opening is not None:
        return

    opening_rows = [
        ("RAW-FLOUR", Decimal("100.0000"), Decimal("42.000000")),
        ("RAW-OIL", Decimal("30.0000"), Decimal("140.000000")),
        ("RAW-SPICE", Decimal("5.0000"), Decimal("200.000000")),
        ("PKG-POUCH-200G", Decimal("500.0000"), Decimal("2.500000")),
        ("PKG-CARTON-20", Decimal("30.0000"), Decimal("15.000000")),
        # Documented assumption: opening FG Murukku 200 g valued at ₹30.00/pkt
        ("FG-MURUKKU-200G", Decimal("50.0000"), Decimal("30.000000")),
    ]
    admin_id = user_map["admin"].id
    for sku_code, qty, unit_cost in opening_rows:
        item = db.scalar(select(Item).where(Item.sku_code == sku_code))
        if item:
            record_movement(
                db,
                item_id=item.id,
                qty_delta=qty,
                movement_type="OPENING",
                source_doc_type="OPENING",
                source_doc_id=item.id,
                user_id=admin_id,
                unit_cost=unit_cost,
                batch_no="OPENING-BATCH-01" if item.item_type == "FINISHED" else None,
                notes="Seeded opening balance",
            )
            if item.item_type == "FINISHED":
                sku = db.scalar(select(Sku).where(Sku.finished_item_id == item.id))
                if sku and not db.scalar(select(Batch).where(Batch.batch_no == "OPENING-BATCH-01")):
                    mfg = date.today() - timedelta(days=2)
                    db.add(
                        Batch(
                            batch_no="OPENING-BATCH-01",
                            sku_id=sku.id,
                            production_run_id=None,
                            mfg_date=mfg,
                            expiry_date=mfg + timedelta(days=sku.shelf_life_days),
                            qty_produced=qty,
                            qty_remaining=qty,
                        )
                    )


def seed_all(db: Session) -> None:
    user_map = seed_roles_and_users(db)
    seed_masters(db, user_map)
    seed_opening_stock(db, user_map)
    db.commit()


def run_seed() -> None:
    with SessionLocal() as db:
        seed_all(db)


if __name__ == "__main__":
    run_seed()
    print("Seed completed: roles, users, and benchmark masters verified.")
