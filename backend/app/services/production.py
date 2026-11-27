"""
Production Run and Variance Engine service.

Why this is designed this way:
Executes raw material issues, packaging issues (good + damaged pouches and cartons),
variance evaluation (`|variance| > tolerance_pct`, strictly beyond 3% by default),
FG batch creation with shelf-life expiry, and FG stock receipt inside ONE atomic
database transaction so a negative-stock error on any single input rolls back
the entire production run cleanly.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models.masters import Item, Recipe, RecipeLine, Sku
from app.models.production import Batch, ProductionIssue, ProductionOutput, ProductionRun
from app.services.bom import expected_packets_per_batch, planned_packaging
from app.services.stock import COST_QUANT, MONEY_QUANT, QTY_QUANT, record_movement

PCT_QUANT = Decimal("0.01")


@dataclass(frozen=True)
class RawIssueInput:
    item_id: int
    actual_qty: Decimal


def compute_variance(planned: Decimal, actual: Decimal, tolerance_pct: Decimal) -> tuple[Decimal, bool]:
    planned_dec = Decimal(planned)
    actual_dec = Decimal(actual)
    if planned_dec == Decimal("0"):
        return Decimal("0.00"), False
    variance_pct = (((actual_dec - planned_dec) / planned_dec) * Decimal("100")).quantize(
        PCT_QUANT, rounding=ROUND_HALF_UP
    )
    # Section 5.3: "Flag when |variance| > tolerance (default 3%). Exactly 3% is not flagged ('beyond')."
    is_flagged = abs(variance_pct) > Decimal(tolerance_pct)
    return variance_pct, is_flagged


def _next_run_no(db: Session) -> str:
    count = db.scalar(select(func.count(ProductionRun.id))) or 0
    return f"RUN-{count + 1:04d}"


def create_production_run(
    db: Session,
    *,
    sku_id: int,
    batches_count: Decimal,
    run_date: date,
    raw_issues: list[RawIssueInput],
    good_packets: Decimal,
    damaged_pouches: Decimal,
    cartons_used: Decimal,
    scrap_kg: Decimal,
    notes: str,
    user_id: int,
) -> ProductionRun:
    sku = db.scalar(
        select(Sku)
        .options(
            joinedload(Sku.finished_item),
            joinedload(Sku.pouch_item),
            joinedload(Sku.carton_item),
            joinedload(Sku.recipe).joinedload(Recipe.lines).joinedload(RecipeLine.item),
        )
        .where(Sku.id == sku_id)
    )
    if not sku:
        raise ValueError(f"Unknown sku_id={sku_id}")

    batches_dec = Decimal(batches_count).quantize(QTY_QUANT, rounding=ROUND_HALF_UP)
    good_dec = Decimal(good_packets).quantize(QTY_QUANT, rounding=ROUND_HALF_UP)
    damaged_dec = Decimal(damaged_pouches).quantize(QTY_QUANT, rounding=ROUND_HALF_UP)
    cartons_dec = Decimal(cartons_used).quantize(QTY_QUANT, rounding=ROUND_HALF_UP)
    scrap_dec = Decimal(scrap_kg).quantize(QTY_QUANT, rounding=ROUND_HALF_UP)

    if batches_dec <= Decimal("0") or good_dec <= Decimal("0"):
        raise ValueError("batches_count and good_packets must be positive")
    if damaged_dec < Decimal("0") or cartons_dec < Decimal("0") or scrap_dec < Decimal("0"):
        raise ValueError("damaged_pouches, cartons_used, and scrap_kg cannot be negative")

    expected_pkts = (
        expected_packets_per_batch(sku.recipe.output_qty_kg, sku.pack_size_g) * batches_dec
    ).quantize(QTY_QUANT, rounding=ROUND_HALF_UP)
    yield_var, yield_flag = compute_variance(
        expected_pkts, good_dec, sku.finished_item.tolerance_pct
    )

    run = ProductionRun(
        run_no=_next_run_no(db),
        sku_id=sku.id,
        batches_count=batches_dec,
        run_date=run_date,
        status="COMPLETED",
        expected_packets=expected_pkts,
        good_packets=good_dec,
        yield_variance_pct=yield_var,
        yield_flagged=yield_flag,
        notes=notes,
        created_by=user_id,
    )
    db.add(run)
    db.flush()

    raw_by_item = {r.item_id: Decimal(r.actual_qty).quantize(QTY_QUANT, rounding=ROUND_HALF_UP) for r in raw_issues}
    material_cost = Decimal("0.00")

    for r_line in sku.recipe.lines:
        if r_line.item_id not in raw_by_item:
            raise ValueError(f"Missing actual issued quantity for recipe item '{r_line.item.name}'")
        actual_qty = raw_by_item[r_line.item_id]
        if actual_qty <= Decimal("0"):
            raise ValueError(f"Issued quantity for '{r_line.item.name}' must be positive")

        planned_qty = (Decimal(r_line.qty_per_batch) * batches_dec).quantize(
            QTY_QUANT, rounding=ROUND_HALF_UP
        )
        var_pct, is_flagged = compute_variance(planned_qty, actual_qty, r_line.item.tolerance_pct)

        mov = record_movement(
            db,
            item_id=r_line.item_id,
            qty_delta=-actual_qty,
            movement_type="PROD_ISSUE",
            source_doc_type="PRODUCTION_RUN",
            source_doc_id=run.id,
            user_id=user_id,
            notes=f"Raw issue for {run.run_no}",
        )
        line_cost = abs(Decimal(mov.value)).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
        material_cost = (material_cost + line_cost).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)

        db.add(
            ProductionIssue(
                run_id=run.id,
                item_id=r_line.item_id,
                issue_category="RAW",
                planned_qty=planned_qty,
                actual_qty=actual_qty,
                variance_pct=var_pct,
                is_flagged=is_flagged,
                unit_cost=mov.unit_cost,
                total_cost=line_cost,
            )
        )

    # Packaging: pouches consumed = good + damaged; planned = good packets
    pkg_plan = planned_packaging(sku, good_dec)
    pouches_consumed = (good_dec + damaged_dec).quantize(QTY_QUANT, rounding=ROUND_HALF_UP)
    pouch_var, pouch_flag = compute_variance(
        pkg_plan.planned_pouches, pouches_consumed, sku.pouch_item.tolerance_pct
    )
    pouch_mov = record_movement(
        db,
        item_id=sku.pouch_item_id,
        qty_delta=-pouches_consumed,
        movement_type="PROD_ISSUE",
        source_doc_type="PRODUCTION_RUN",
        source_doc_id=run.id,
        user_id=user_id,
        notes=f"Pouches ({good_dec} good + {damaged_dec} damaged) for {run.run_no}",
    )
    pouch_cost = abs(Decimal(pouch_mov.value)).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
    db.add(
        ProductionIssue(
            run_id=run.id,
            item_id=sku.pouch_item_id,
            issue_category="PACKING",
            planned_qty=pkg_plan.planned_pouches,
            actual_qty=pouches_consumed,
            variance_pct=pouch_var,
            is_flagged=pouch_flag,
            unit_cost=pouch_mov.unit_cost,
            total_cost=pouch_cost,
        )
    )

    carton_var, carton_flag = compute_variance(
        pkg_plan.planned_cartons, cartons_dec, sku.carton_item.tolerance_pct
    )
    if cartons_dec > Decimal("0"):
        carton_mov = record_movement(
            db,
            item_id=sku.carton_item_id,
            qty_delta=-cartons_dec,
            movement_type="PROD_ISSUE",
            source_doc_type="PRODUCTION_RUN",
            source_doc_id=run.id,
            user_id=user_id,
            notes=f"Cartons used for {run.run_no}",
        )
        carton_unit_cost = carton_mov.unit_cost
        carton_cost = abs(Decimal(carton_mov.value)).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
    else:
        carton_unit_cost = Decimal("0.000000")
        carton_cost = Decimal("0.00")

    db.add(
        ProductionIssue(
            run_id=run.id,
            item_id=sku.carton_item_id,
            issue_category="PACKING",
            planned_qty=pkg_plan.planned_cartons,
            actual_qty=cartons_dec,
            variance_pct=carton_var,
            is_flagged=carton_flag,
            unit_cost=carton_unit_cost,
            total_cost=carton_cost,
        )
    )

    packaging_cost = (pouch_cost + carton_cost).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
    total_cost = (material_cost + packaging_cost).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
    unit_fg_cost = (total_cost / good_dec).quantize(COST_QUANT, rounding=ROUND_HALF_UP)

    run.material_cost = material_cost
    run.packaging_cost = packaging_cost
    run.overhead_cost = Decimal("0.00")
    run.total_cost = total_cost
    run.cost_per_packet = (total_cost / good_dec).quantize(QTY_QUANT, rounding=ROUND_HALF_UP)

    batch = Batch(
        batch_no=f"FG-{run_date.strftime('%Y%m%d')}-{run.id:04d}",
        sku_id=sku.id,
        production_run_id=run.id,
        mfg_date=run_date,
        expiry_date=run_date + timedelta(days=sku.shelf_life_days),
        qty_produced=good_dec,
        qty_remaining=good_dec,
    )
    db.add(batch)
    db.flush()

    db.add(
        ProductionOutput(
            run_id=run.id,
            good_packets=good_dec,
            damaged_pouches=damaged_dec,
            cartons_used=cartons_dec,
            scrap_kg=scrap_dec,
            batch_id=batch.id,
        )
    )

    record_movement(
        db,
        item_id=sku.finished_item_id,
        qty_delta=good_dec,
        movement_type="PROD_OUTPUT",
        source_doc_type="PRODUCTION_RUN",
        source_doc_id=run.id,
        user_id=user_id,
        unit_cost=unit_fg_cost,
        total_value_override=total_cost,
        batch_no=batch.batch_no,
        notes=f"FG output {run.run_no} (Batch {batch.batch_no})",
    )

    db.flush()
    from app.services.costing import recalculate_month_costing

    recalculate_month_costing(db, run_date.strftime("%Y-%m"))
    return run
