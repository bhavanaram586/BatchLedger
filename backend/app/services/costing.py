"""
Production Costing Service (Moving Weighted Average books + FIFO comparison).

Why this is designed this way:
1. Books cost uses Moving Weighted Average from the stock ledger plus direct run
   overheads and monthly overheads allocated by kg of good output (because frying
   gas, oil heating, and labour scale with batch weight, not packet count).
2. FIFO comparison replays chronological `stock_movements` lots (`OPENING` /
   `PURCHASE` queues) to compute exact lot-by-lot material + packaging cost for
   each run without duplicating inventory ledgers.
"""

from collections import deque
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.costing import Overhead
from app.models.masters import Sku
from app.models.production import ProductionIssue, ProductionRun
from app.models.stock import StockMovement
from app.services.stock import MONEY_QUANT, QTY_QUANT


@dataclass(frozen=True)
class RunCostSummary:
    run_id: int
    run_no: str
    run_date: str
    sku_name: str
    good_packets: Decimal
    output_kg: Decimal
    material_cost: Decimal
    packaging_cost: Decimal
    direct_overhead: Decimal
    allocated_monthly_overhead: Decimal
    total_overhead: Decimal
    wa_run_total: Decimal
    wa_cost_per_packet: Decimal
    selling_price: Decimal
    margin_per_packet: Decimal
    margin_pct: Decimal
    fifo_mat_pkg_cost: Decimal
    fifo_run_total: Decimal
    fifo_cost_per_packet: Decimal
    books_method_note: str


def compute_run_output_kg(run: ProductionRun) -> Decimal:
    return (
        (Decimal(run.good_packets) * Decimal(run.sku.pack_size_g)) / Decimal("1000")
    ).quantize(QTY_QUANT, rounding=ROUND_HALF_UP)


def compute_fifo_mat_pkg_cost_for_run(db: Session, run: ProductionRun) -> Decimal:
    """Replay chronological stock movements per item to obtain exact FIFO cost for run's issues."""
    item_ids = sorted({iss.item_id for iss in run.issues})
    fifo_total = Decimal("0.00")

    for item_id in item_ids:
        movements = list(
            db.scalars(
                select(StockMovement)
                .where(StockMovement.item_id == item_id)
                .order_by(StockMovement.created_at.asc(), StockMovement.id.asc())
            ).all()
        )
        lots: deque[list[Decimal]] = deque()
        for mov in movements:
            q = Decimal(mov.qty)
            if q > Decimal("0"):
                lots.append([q, Decimal(mov.unit_cost)])
            else:
                need = abs(q)
                consumed_cost = Decimal("0.00")
                while need > Decimal("0") and lots:
                    lot = lots[0]
                    take = min(need, lot[0])
                    consumed_cost += take * lot[1]
                    lot[0] -= take
                    need -= take
                    if lot[0] <= Decimal("0"):
                        lots.popleft()
                if mov.source_doc_type == "PRODUCTION_RUN" and mov.source_doc_id == run.id:
                    fifo_total += consumed_cost.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)

    return fifo_total.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def recalculate_month_costing(db: Session, month_key: str, *, persist: bool = True) -> list[RunCostSummary]:
    runs = list(
        db.scalars(
            select(ProductionRun)
            .options(
                joinedload(ProductionRun.sku).joinedload(Sku.finished_item),
                joinedload(ProductionRun.issues),
            )
            .order_by(ProductionRun.run_date.asc(), ProductionRun.id.asc())
        )
        .unique()
        .all()
    )
    month_runs = [r for r in runs if r.run_date.strftime("%Y-%m") == month_key]
    if not month_runs:
        return []

    overheads = list(db.scalars(select(Overhead).where(Overhead.month_key == month_key)).all())
    direct_by_run: dict[int, Decimal] = {}
    monthly_pool = Decimal("0.00")
    for oh in overheads:
        amt = Decimal(oh.amount)
        if oh.production_run_id is not None:
            direct_by_run[oh.production_run_id] = (
                direct_by_run.get(oh.production_run_id, Decimal("0.00")) + amt
            ).quantize(MONEY_QUANT)
        else:
            monthly_pool = (monthly_pool + amt).quantize(MONEY_QUANT)

    kg_by_run = {r.id: compute_run_output_kg(r) for r in month_runs}
    total_month_kg = sum(kg_by_run.values(), Decimal("0.0000"))

    summaries: list[RunCostSummary] = []
    allocated_so_far = Decimal("0.00")
    for idx, r in enumerate(month_runs):
        direct_oh = direct_by_run.get(r.id, Decimal("0.00"))
        if monthly_pool > Decimal("0") and total_month_kg > Decimal("0"):
            if idx == len(month_runs) - 1:
                alloc_oh = (monthly_pool - allocated_so_far).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
            else:
                alloc_oh = ((monthly_pool * kg_by_run[r.id]) / total_month_kg).quantize(
                    MONEY_QUANT, rounding=ROUND_HALF_UP
                )
                allocated_so_far += alloc_oh
        else:
            alloc_oh = Decimal("0.00")

        total_oh = (direct_oh + alloc_oh).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
        mat_cost = Decimal(r.material_cost)
        pkg_cost = Decimal(r.packaging_cost)
        wa_total = (mat_cost + pkg_cost + total_oh).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
        good_pkts = Decimal(r.good_packets)
        wa_per_pkt = (wa_total / good_pkts).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)

        fifo_mat_pkg = compute_fifo_mat_pkg_cost_for_run(db, r)
        fifo_total = (fifo_mat_pkg + total_oh).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
        fifo_per_pkt = (fifo_total / good_pkts).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)

        if persist:
            r.overhead_cost = total_oh
            r.total_cost = wa_total
            r.cost_per_packet = wa_per_pkt
            r.fifo_cost_per_packet = fifo_per_pkt

        selling_price = Decimal(r.sku.selling_price).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
        margin_pkt = (selling_price - wa_per_pkt).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
        margin_pct = (
            ((margin_pkt / selling_price) * Decimal("100")).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
            if selling_price > Decimal("0")
            else Decimal("0.0")
        )

        summaries.append(
            RunCostSummary(
                run_id=r.id,
                run_no=r.run_no,
                run_date=r.run_date.isoformat(),
                sku_name=r.sku.finished_item.name,
                good_packets=good_pkts,
                output_kg=kg_by_run[r.id],
                material_cost=mat_cost,
                packaging_cost=pkg_cost,
                direct_overhead=direct_oh,
                allocated_monthly_overhead=alloc_oh,
                total_overhead=total_oh,
                wa_run_total=wa_total,
                wa_cost_per_packet=wa_per_pkt,
                selling_price=selling_price,
                margin_per_packet=margin_pkt,
                margin_pct=margin_pct,
                fifo_mat_pkg_cost=fifo_mat_pkg,
                fifo_run_total=fifo_total,
                fifo_cost_per_packet=fifo_per_pkt,
                books_method_note="Weighted average is the books method; FIFO shown for comparison",
            )
        )

    if persist:
        db.flush()
    return summaries


def add_overhead(
    db: Session,
    *,
    production_run_id: int | None,
    month_key: str,
    category: str,
    amount: Decimal,
    notes: str,
    user_id: int,
) -> Overhead:
    if category not in {"LABOUR", "GAS_POWER", "OTHER"}:
        raise ValueError("category must be LABOUR, GAS_POWER, or OTHER")
    amt_dec = Decimal(amount).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
    if amt_dec <= Decimal("0.00"):
        raise ValueError("Overhead amount must be positive")

    effective_month = month_key.strip()
    if production_run_id is not None:
        run = db.get(ProductionRun, production_run_id)
        if not run:
            raise ValueError(f"Unknown production_run_id={production_run_id}")
        effective_month = run.run_date.strftime("%Y-%m")

    oh = Overhead(
        production_run_id=production_run_id,
        month_key=effective_month,
        category=category,
        amount=amt_dec,
        notes=notes.strip(),
        created_by=user_id,
    )
    db.add(oh)
    db.flush()
    recalculate_month_costing(db, effective_month)
    return oh


def get_all_run_costing(db: Session, *, persist: bool = False) -> list[RunCostSummary]:
    month_keys = sorted(
        {r.run_date.strftime("%Y-%m") for r in db.scalars(select(ProductionRun)).all()}
    )
    all_rows: list[RunCostSummary] = []
    for mk in month_keys:
        all_rows.extend(recalculate_month_costing(db, mk, persist=persist))
    all_rows.sort(key=lambda x: x.run_id, reverse=True)
    return all_rows
