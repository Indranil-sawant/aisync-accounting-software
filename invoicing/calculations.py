"""
Pure Decimal financial calculation engine for invoices and quotations.
All monetary calculations use ROUND_HALF_UP to 2 decimal places.
Backend calculations are the exclusive financial source of truth.
"""
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import List

TWO_PLACES = Decimal('0.01')
ZERO = Decimal('0.00')
HUNDRED = Decimal('100.00')


def round_money(value) -> Decimal:
    """Round a numeric/Decimal value to 2 decimal places using ROUND_HALF_UP."""
    if value is None:
        return ZERO
    d = Decimal(str(value)) if not isinstance(value, Decimal) else value
    return d.quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


@dataclass
class LineCalculation:
    base_amount: Decimal
    item_discount: Decimal
    net_amount: Decimal
    taxable_amount: Decimal
    cgst_amount: Decimal
    sgst_amount: Decimal
    igst_amount: Decimal
    tax_amount: Decimal
    line_total: Decimal


@dataclass
class DocumentTotals:
    subtotal: Decimal
    item_discount_total: Decimal
    invoice_discount_amount: Decimal
    discount_total: Decimal
    additional_charges: Decimal
    taxable_amount: Decimal
    cgst_total: Decimal
    sgst_total: Decimal
    igst_total: Decimal
    tax_total: Decimal
    grand_total: Decimal
    lines: List[LineCalculation]


def split_gst_amount(tax_amount: Decimal, supply_type: str):
    """Split total GST into CGST+SGST (intra-state) or IGST (inter-state) without penny drift."""
    tax_amount = round_money(tax_amount)
    if tax_amount <= ZERO:
        return ZERO, ZERO, ZERO
    if supply_type == 'inter_state':
        return ZERO, ZERO, tax_amount
    cgst = round_money(tax_amount / Decimal('2'))
    sgst = tax_amount - cgst
    return cgst, sgst, ZERO


def calculate_line_item(
    *,
    billing_mode: str,
    quantity: Decimal,
    unit_price: Decimal,
    hours: Decimal,
    hourly_rate: Decimal,
    resource_charges: Decimal,
    discount_amount: Decimal,
    gst_rate: Decimal,
    tax_mode: str,
    supply_type: str,
) -> LineCalculation:
    """Compute line item base, net, taxable, tax breakdown, and line total."""
    qty = Decimal(str(quantity or 0))
    u_price = Decimal(str(unit_price or 0))
    hrs = Decimal(str(hours or 0))
    h_rate = Decimal(str(hourly_rate or 0))
    res = Decimal(str(resource_charges or 0))
    disc = Decimal(str(discount_amount or 0))
    rate = Decimal(str(gst_rate or 0))

    if billing_mode == 'hourly':
        work_amount = hrs * h_rate
    else:
        work_amount = qty * u_price

    base_amount = round_money(work_amount + res)
    item_discount = min(round_money(disc), base_amount)
    item_discount = max(item_discount, ZERO)
    net_amount = round_money(base_amount - item_discount)

    if tax_mode == 'none' or rate <= ZERO or net_amount <= ZERO:
        return LineCalculation(
            base_amount=base_amount,
            item_discount=item_discount,
            net_amount=net_amount,
            taxable_amount=net_amount,
            cgst_amount=ZERO,
            sgst_amount=ZERO,
            igst_amount=ZERO,
            tax_amount=ZERO,
            line_total=net_amount,
        )

    if tax_mode == 'inclusive':
        line_total = net_amount
        divisor = Decimal('1') + (rate / HUNDRED)
        taxable_amount = round_money(line_total / divisor)
        tax_amount = round_money(line_total - taxable_amount)
    else:
        # GST-exclusive
        taxable_amount = net_amount
        tax_amount = round_money(taxable_amount * rate / HUNDRED)
        line_total = round_money(taxable_amount + tax_amount)

    cgst, sgst, igst = split_gst_amount(tax_amount, supply_type)
    return LineCalculation(
        base_amount=base_amount,
        item_discount=item_discount,
        net_amount=net_amount,
        taxable_amount=taxable_amount,
        cgst_amount=cgst,
        sgst_amount=sgst,
        igst_amount=igst,
        tax_amount=tax_amount,
        line_total=line_total,
    )


def calculate_document_totals(
    *,
    raw_items: list,
    tax_mode: str,
    supply_type: str,
    discount_type: str = 'flat',
    discount_value: Decimal = ZERO,
    additional_charges: Decimal = ZERO,
) -> DocumentTotals:
    """
    Calculate full document totals with exact reconciliation.
    If an invoice-level discount is provided, it is applied proportionally across
    item net amounts before tax calculation so GST reconciles to the exact paisa.
    """
    disc_val = max(Decimal(str(discount_value or 0)), ZERO)
    extra = max(round_money(additional_charges or 0), ZERO)

    # First pass: compute base & item-level net amounts
    prelim_lines = []
    subtotal = ZERO
    item_discount_total = ZERO
    total_items_net = ZERO

    for item in raw_items:
        lc = calculate_line_item(
            billing_mode=item.get('billing_mode', 'fixed'),
            quantity=item.get('quantity', 1),
            unit_price=item.get('unit_price', 0),
            hours=item.get('hours', 0),
            hourly_rate=item.get('hourly_rate', 0),
            resource_charges=item.get('resource_charges', 0),
            discount_amount=item.get('discount_amount', 0),
            gst_rate=item.get('gst_rate', 0),
            tax_mode=tax_mode,
            supply_type=supply_type,
        )
        prelim_lines.append((item, lc))
        subtotal += lc.base_amount
        item_discount_total += lc.item_discount
        total_items_net += lc.net_amount

    # Invoice-level discount
    if discount_type == 'percent':
        capped_pct = min(disc_val, HUNDRED)
        invoice_discount = round_money(total_items_net * capped_pct / HUNDRED)
    else:
        invoice_discount = min(round_money(disc_val), total_items_net)

    # If invoice-level discount > 0 and total_items_net > 0, prorate discount across items for tax accuracy
    final_lines: List[LineCalculation] = []
    if invoice_discount > ZERO and total_items_net > ZERO:
        remaining_disc = invoice_discount
        for idx, (item, lc) in enumerate(prelim_lines):
            if idx == len(prelim_lines) - 1:
                prorated = remaining_disc
            else:
                prorated = round_money(invoice_discount * lc.net_amount / total_items_net)
                prorated = min(prorated, lc.net_amount, remaining_disc)
                remaining_disc -= prorated

            adjusted_lc = calculate_line_item(
                billing_mode=item.get('billing_mode', 'fixed'),
                quantity=item.get('quantity', 1),
                unit_price=item.get('unit_price', 0),
                hours=item.get('hours', 0),
                hourly_rate=item.get('hourly_rate', 0),
                resource_charges=item.get('resource_charges', 0),
                discount_amount=lc.item_discount + prorated,
                gst_rate=item.get('gst_rate', 0),
                tax_mode=tax_mode,
                supply_type=supply_type,
            )
            # Keep original item_discount on the line for display clarity
            adjusted_lc.item_discount = lc.item_discount
            final_lines.append(adjusted_lc)
    else:
        final_lines = [lc for _, lc in prelim_lines]

    taxable_amount = sum((l.taxable_amount for l in final_lines), ZERO)
    cgst_total = sum((l.cgst_amount for l in final_lines), ZERO)
    sgst_total = sum((l.sgst_amount for l in final_lines), ZERO)
    igst_total = sum((l.igst_amount for l in final_lines), ZERO)
    tax_total = sum((l.tax_amount for l in final_lines), ZERO)
    lines_grand = sum((l.line_total for l in final_lines), ZERO)

    grand_total = round_money(lines_grand + extra)
    discount_total = round_money(item_discount_total + invoice_discount)

    return DocumentTotals(
        subtotal=round_money(subtotal),
        item_discount_total=round_money(item_discount_total),
        invoice_discount_amount=round_money(invoice_discount),
        discount_total=discount_total,
        additional_charges=extra,
        taxable_amount=round_money(taxable_amount),
        cgst_total=round_money(cgst_total),
        sgst_total=round_money(sgst_total),
        igst_total=round_money(igst_total),
        tax_total=round_money(tax_total),
        grand_total=grand_total,
        lines=final_lines,
    )
