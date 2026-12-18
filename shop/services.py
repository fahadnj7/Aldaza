"""
Business rules for the shop (orders, stock and production).
The views call these functions so the views stay short.
"""
import random
from decimal import Decimal

from django.conf import settings
from django.db import connection
from django.utils import timezone

from .models import (
    Batch, CustomerInfo, Material, MaterialUse, Order, OrderLine, Payment, Product,
)

ZERO = Decimal("0.000")
DELIVERY_FEE = Decimal(settings.ALDAZA_DELIVERY_FEE)
FREE_DELIVERY_FROM = Decimal(settings.ALDAZA_FREE_DELIVERY_FROM)


class RuleError(Exception):
    # raised when something is not allowed, the message is shown to the user
    pass


def make_reference(prefix):
    # e.g. AD2612-4821
    return prefix + timezone.localdate().strftime("%y%m") + "-" + str(random.randint(1000, 999999))


def money(value):
    return Decimal(value).quantize(Decimal("0.001"))


# ---- catalogue and stock ----

def take_stock(product_id, sku, qty):
    # same idea as $elemMatch in Lab 6: only update the size if it has enough stock,
    # then "variants.$.stock" changes the size that matched
    products = connection.get_collection("products")
    result = products.update_one(
        {"_id": product_id, "variants": {"$elemMatch": {"sku": sku, "stock": {"$gte": qty}}}},
        {"$inc": {"variants.$.stock": -qty}},
    )
    return result.modified_count == 1


def return_stock(product_id, sku, qty):
    products = connection.get_collection("products")
    products.update_one(
        {"_id": product_id, "variants.sku": sku},
        {"$inc": {"variants.$.stock": qty}},
    )


def low_stock_report():
    rows = []
    for product in Product.objects.filter(is_active=True):
        for v in product.variants:
            if v.stock <= v.low_stock_at:
                rows.append((product, v))
    return rows


def find_variants(skus):
    # returns {sku: (product, variant)}
    found = {}
    for product in Product.objects.filter(variants__sku__in=list(skus)):
        for v in product.variants:
            if v.sku in skus:
                found[v.sku] = (product, v)
    return found


# ---- orders ----

def normalise_phone(raw):
    # keep only the digits, remove 973 at the start
    digits = ""
    for ch in str(raw):
        if ch.isdigit():
            digits += ch
    if digits.startswith("973") and len(digits) == 11:
        digits = digits[3:]
    if len(digits) != 8:
        raise RuleError("Enter an 8-digit Bahraini phone number, e.g. 3967 7566.")
    return digits


def delivery_fee_for(items_total, fulfilment):
    if fulfilment != "delivery" or items_total >= FREE_DELIVERY_FROM:
        return ZERO
    return DELIVERY_FEE


def create_order(name, phone, area, address, items, channel, fulfilment, payment_method,
                 already_paid=False, notes="", account=None, staff=None):
    # items is a list of (sku, qty)
    phone = normalise_phone(phone)

    # add up the same sku if it was chosen twice
    wanted = {}
    for sku, qty in items:
        if qty and qty > 0:
            wanted[sku] = wanted.get(sku, 0) + qty
    if not wanted:
        raise RuleError("Add at least one product to the order.")
    if fulfilment == "delivery" and not area:
        raise RuleError("Choose the delivery area.")

    variants = find_variants(wanted)

    # check everything first so we don't take half an order
    for sku, qty in wanted.items():
        if sku not in variants:
            raise RuleError(sku + " is no longer available.")
        product, v = variants[sku]
        if not product.is_active:
            raise RuleError(product.name + " is not on sale at the moment.")
        if v.stock < qty:
            raise RuleError(f"Only {max(v.stock, 0)} left of {product.name} {v.display}.")

    # take the stock and build the order lines
    lines = []
    for sku, qty in wanted.items():
        product, v = variants[sku]
        if not take_stock(product.pk, sku, qty):
            raise RuleError(f"{product.name} {v.display} just sold out. Please try again.")
        lines.append(OrderLine(
            product_id=product.pk, sku=sku, name=product.name, name_ar=product.name_ar,
            size=v.display, unit_price=v.price, qty=qty, subtotal=money(v.price * qty),
        ))

    items_total = ZERO
    for line in lines:
        items_total += line.subtotal
    fee = delivery_fee_for(items_total, fulfilment)

    paid = already_paid and payment_method != "cash"
    payment = Payment(method=payment_method, status=Payment.STATUS_UNPAID)
    if paid:
        payment.status = Payment.STATUS_PAID
        payment.paid_at = timezone.now()

    return Order.objects.create(
        reference=make_reference("AD"),
        channel=channel,
        customer=CustomerInfo(name=name.strip(), phone=phone, area=area, address=address),
        account=account,
        lines=lines,
        payment=payment,
        fulfilment=fulfilment,
        items_total=items_total,
        delivery_fee=fee,
        total=items_total + fee,
        notes=notes,
        handled_by=staff.username if staff else "",
    )


def confirm_order(order, staff):
    if order.status != Order.STATUS_NEW:
        raise RuleError("Only new orders can be confirmed.")
    order.status = Order.STATUS_CONFIRMED
    order.confirmed_at = timezone.now()
    order.handled_by = staff.username
    order.save()


def pack_order(order, staff):
    if order.status != Order.STATUS_CONFIRMED:
        raise RuleError("Confirm the order before packing it.")
    order.status = Order.STATUS_PACKED
    order.packed_at = timezone.now()
    order.handled_by = staff.username
    order.save()


def mark_paid(order, staff, reference=""):
    if order.status == Order.STATUS_CANCELLED:
        raise RuleError("This order was cancelled.")
    if order.payment.is_paid:
        raise RuleError("This order is already marked as paid.")
    order.payment.status = Payment.STATUS_PAID
    order.payment.paid_at = timezone.now()
    order.payment.reference = reference
    order.handled_by = staff.username
    order.save()


def deliver_order(order, staff):
    if order.status != Order.STATUS_PACKED:
        raise RuleError("Pack the order before marking it delivered.")
    if not order.payment.is_paid:
        if order.payment.method != "cash":
            raise RuleError("Payment by " + order.payment.get_method_display()
                            + " hasn't been received yet. Mark it paid first.")
        # cash is paid when the order is delivered
        order.payment.status = Payment.STATUS_PAID
        order.payment.paid_at = timezone.now()
    order.status = Order.STATUS_DELIVERED
    order.delivered_at = timezone.now()
    order.handled_by = staff.username
    order.save()


def cancel_order(order, user):
    # customers can only cancel new orders, the owner can cancel any open order
    if user.is_staff:
        if not order.is_open:
            raise RuleError("This order can no longer be cancelled.")
    elif order.status != Order.STATUS_NEW:
        raise RuleError("The shop has already confirmed this order. Message us on WhatsApp to change it.")
    for line in order.lines:
        return_stock(line.product_id, line.sku, line.qty)
    order.status = Order.STATUS_CANCELLED
    order.cancelled_at = timezone.now()
    order.save()


def customer_history(phone):
    # query 1 in the report
    return Order.objects.filter(customer__phone=phone).order_by("-created_at")


def unpaid_orders():
    # query 2 in the report: BenefitPay / transfer orders not paid yet, oldest first
    return (Order.objects.filter(payment__status=Payment.STATUS_UNPAID)
            .exclude(payment__method="cash")
            .exclude(status=Order.STATUS_CANCELLED)
            .order_by("created_at"))


# ---- production batches ----

def production_plan(product, variant, quantity):
    # recipe amounts are per 100 ml, so needed = amount x size x bottles / 100
    if not product.recipe:
        raise RuleError(product.name + " has no recipe yet. Add one before making a batch.")
    if quantity < 1:
        raise RuleError("Make at least one bottle.")
    plan = []
    for line in product.recipe:
        material = Material.objects.filter(pk=line.material_id).first()
        if material is None:
            raise RuleError("The material " + line.material_name + " no longer exists. Update the recipe.")
        needed = (line.amount * variant.size * quantity / 100).quantize(Decimal("0.01"))
        short_by = needed - material.stock
        if short_by < 0:
            short_by = Decimal("0")
        plan.append({
            "material": material,
            "needed": needed,
            "cost": money(needed * material.cost_per_unit),
            "short_by": short_by,
            "enough": short_by == 0,
        })
    return plan


def make_batch(product, sku, quantity, staff, notes=""):
    variant = product.variant(sku)
    if variant is None:
        raise RuleError("Choose a size to make.")
    plan = production_plan(product, variant, quantity)

    short = [row for row in plan if not row["enough"]]
    if short:
        names = ", ".join(row["material"].name for row in short)
        raise RuleError("Not enough materials: " + names + ". Restock first or make fewer bottles.")

    # use the materials
    used = []
    total_cost = ZERO
    for row in plan:
        material = row["material"]
        material.stock = material.stock - row["needed"]
        material.save()
        used.append(MaterialUse(material_id=material.pk, name=material.name,
                                amount=row["needed"], unit=material.unit))
        total_cost += row["cost"]

    # add the new bottles to stock
    return_stock(product.pk, sku, quantity)

    return Batch.objects.create(
        reference=make_reference("B"),
        product=product,
        product_name=product.name,
        sku=sku,
        size=variant.display,
        quantity=quantity,
        materials_used=used,
        material_cost=total_cost,
        notes=notes,
        made_by=staff.username,
    )


def restock_material(material, amount):
    if amount <= 0:
        raise RuleError("Enter an amount above zero.")
    material.stock = material.stock + amount
    material.save()
