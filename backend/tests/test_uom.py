from decimal import Decimal

import pytest
from sqlalchemy import select

from app.models.masters import Item
from app.services.uom import UomConversionError, convert_qty_by_code


def test_mass_conversions_kg_and_g(db_session) -> None:
    assert convert_qty_by_code(db_session, Decimal("1.5"), "kg", "g") == Decimal("1500.0000")
    assert convert_qty_by_code(db_session, Decimal("200"), "g", "kg") == Decimal("0.2000")
    assert convert_qty_by_code(db_session, Decimal("40"), "kg", "kg") == Decimal("40.0000")


def test_volume_conversions_l_and_ml(db_session) -> None:
    assert convert_qty_by_code(db_session, Decimal("10.5"), "l", "ml") == Decimal("10500.0000")
    assert convert_qty_by_code(db_session, Decimal("250"), "ml", "l") == Decimal("0.2500")


def test_item_specific_carton_and_packet_conversion(db_session) -> None:
    fg_item = db_session.scalar(select(Item).where(Item.sku_code == "FG-MURUKKU-200G"))
    assert fg_item is not None

    assert convert_qty_by_code(db_session, Decimal("9"), "ctn", "pkt", item_id=fg_item.id) == Decimal(
        "180.0000"
    )
    assert convert_qty_by_code(db_session, Decimal("150"), "pkt", "ctn", item_id=fg_item.id) == Decimal(
        "7.5000"
    )


def test_reject_pkt_ctn_without_item_rule(db_session) -> None:
    with pytest.raises(UomConversionError):
        convert_qty_by_code(db_session, Decimal("1"), "ctn", "pkt", item_id=None)


def test_reject_nonsensical_cross_category_conversions(db_session) -> None:
    for from_code, to_code in [("kg", "pcs"), ("kg", "l"), ("g", "pkt"), ("l", "ctn")]:
        with pytest.raises(UomConversionError):
            convert_qty_by_code(db_session, Decimal("10"), from_code, to_code)
