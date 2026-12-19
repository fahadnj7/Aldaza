from datetime import datetime

from bson import ObjectId
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required, user_passes_test
from django.db.models import Q, Sum
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import services
from .forms import (
    BatchForm, CheckoutForm, MarkPaidForm, MaterialForm, OrderLineFormSet, ProductForm,
    RecipeFormSet, RestockForm, SignUpForm, StaffOrderForm, VariantFormSet, sku_choices,
)
from .models import Batch, Material, Order, Product, RecipeLine, Variant
from .services import RuleError


def is_staff(user):
    return user.is_staff


# only the owner (staff user) can open the studio pages
staff_required = user_passes_test(is_staff)


def get_cart_lines(request):
    # the bag is saved in the session as {sku: qty}
    cart = request.session.get("cart", {})
    found = services.find_variants(cart.keys())
    lines = []
    for sku, qty in cart.items():
        if sku in found:
            product, v = found[sku]
            lines.append((product, v, qty, v.price * qty))
    return lines


def get_order_for_user(request, pk):
    # customers can only see their own orders
    order = get_object_or_404(Order, pk=pk)
    if not request.user.is_staff and order.account_id != request.user.pk:
        raise Http404("Order not found.")
    return order


# ---- public pages ----

def home(request):
    products = list(Product.objects.filter(is_active=True))
    featured = [p for p in products if p.featured][:4]
    if not featured:
        featured = products[:4]
    counts = {}
    for p in products:
        counts[p.category] = counts.get(p.category, 0) + 1
    categories = []
    for key, label in Product.CATEGORY_CHOICES:
        if counts.get(key):
            categories.append((key, label, counts[key]))
    return render(request, "shop/home.html", {"featured": featured, "categories": categories})


def signup(request):
    if request.user.is_authenticated:
        return redirect("after_login")
    form = SignUpForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, "Welcome, " + (user.first_name or user.username) + ".")
        return redirect("catalogue")
    return render(request, "registration/signup.html", {"form": form})


@login_required
def after_login(request):
    # owner goes to the studio, customers go to their orders
    if request.user.is_staff:
        return redirect("studio")
    return redirect("my_orders")


# ---- functionality 1: catalogue ----

def catalogue(request):
    products = Product.objects.filter(is_active=True)
    category = request.GET.get("category", "")
    note = request.GET.get("note", "").strip().lower()
    if category:
        products = products.filter(category=category)
    if note:
        products = products.filter(all_notes=note)
    all_notes = set()
    for p in Product.objects.filter(is_active=True):
        all_notes.update(p.all_notes)
    return render(request, "shop/catalogue.html", {
        "products": products,
        "category": category,
        "note": note,
        "categories": Product.CATEGORY_CHOICES,
        "all_notes": sorted(all_notes),
    })


def product_detail(request, slug):
    product = get_object_or_404(Product, slug=slug)
    if not product.is_active and not request.user.is_staff:
        raise Http404("Product not found.")
    related = []
    if product.all_notes:
        related = Product.objects.filter(is_active=True, all_notes__in=product.all_notes[:3]).exclude(pk=product.pk)[:4]
    return render(request, "shop/product_detail.html", {"product": product, "related": related})


# ---- functionality 2: orders (customer) ----

@require_POST
def cart_add(request):
    sku = request.POST.get("sku", "")
    try:
        qty = int(request.POST.get("qty", 1))
    except ValueError:
        qty = 1
    qty = max(1, min(qty, 20))

    found = services.find_variants([sku])
    if sku not in found:
        messages.error(request, "Choose a size first.")
        return redirect("catalogue")
    product, v = found[sku]

    cart = request.session.get("cart", {})
    new_qty = cart.get(sku, 0) + qty
    if new_qty > v.stock:
        messages.error(request, f"Only {max(v.stock, 0)} of {product.name} {v.display} available.")
        return redirect("product_detail", slug=product.slug)
    cart[sku] = new_qty
    request.session["cart"] = cart
    messages.success(request, f"{product.name} {v.display} added to your bag.")
    return redirect("cart")


@require_POST
def cart_update(request, sku):
    cart = request.session.get("cart", {})
    try:
        qty = int(request.POST.get("qty", 0))
    except ValueError:
        qty = 0
    if qty <= 0:
        cart.pop(sku, None)
    else:
        cart[sku] = min(qty, 20)
    request.session["cart"] = cart
    return redirect("cart")


def cart(request):
    lines = get_cart_lines(request)
    items_total = sum(line[3] for line in lines)
    return render(request, "shop/cart.html", {
        "lines": lines,
        "items_total": items_total,
        "fee": services.delivery_fee_for(items_total, "delivery"),
        "free_from": services.FREE_DELIVERY_FROM,
    })


@login_required
def checkout(request):
    lines = get_cart_lines(request)
    if not lines:
        messages.info(request, "Your bag is empty.")
        return redirect("catalogue")

    # fill the form with the details from the customer's last order
    initial = {"name": request.user.get_full_name() or request.user.username}
    last = request.user.orders.order_by("-created_at").first()
    if last:
        initial["phone"] = last.customer.phone
        initial["area"] = last.customer.area
        initial["address"] = last.customer.address

    form = CheckoutForm(request.POST or None, initial=initial)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        items = [(v.sku, qty) for product, v, qty, subtotal in lines]
        try:
            order = services.create_order(
                name=d["name"], phone=d["phone"], area=d["area"], address=d["address"],
                items=items, channel="website", fulfilment=d["fulfilment"],
                payment_method=d["payment_method"], notes=d["notes"], account=request.user,
            )
        except RuleError as e:
            messages.error(request, str(e))
        else:
            request.session["cart"] = {}
            messages.success(request, "Order placed. We'll confirm it on WhatsApp shortly.")
            return redirect("order_detail", pk=order.pk)

    items_total = sum(line[3] for line in lines)
    return render(request, "shop/checkout.html", {
        "form": form,
        "lines": lines,
        "items_total": items_total,
        "fee": services.DELIVERY_FEE,
        "free_from": services.FREE_DELIVERY_FROM,
    })


@login_required
def my_orders(request):
    orders = request.user.orders.order_by("-created_at")
    return render(request, "shop/my_orders.html", {"orders": orders})


@login_required
def order_detail(request, pk):
    order = get_order_for_user(request, pk)
    if request.user.is_staff:
        history = services.customer_history(order.customer.phone).exclude(pk=order.pk)[:8]
        return render(request, "studio/order_detail.html", {
            "order": order, "history": history, "paid_form": MarkPaidForm(),
        })
    return render(request, "shop/order_detail.html", {"order": order})


@require_POST
@login_required
def order_cancel(request, pk):
    order = get_order_for_user(request, pk)
    try:
        services.cancel_order(order, request.user)
        messages.success(request, "Order " + order.reference + " cancelled. The items are back in stock.")
    except RuleError as e:
        messages.error(request, str(e))
    return redirect("order_detail", pk=order.pk)


# ---- studio: dashboard ----

@staff_required
def studio(request):
    today = timezone.localdate()
    month_start = timezone.make_aware(datetime(today.year, today.month, 1))
    unpaid = list(services.unpaid_orders())
    unpaid_total = sum(o.total for o in unpaid)
    sales = Order.objects.filter(status=Order.STATUS_DELIVERED, delivered_at__gte=month_start).aggregate(t=Sum("total"))["t"] or 0
    low_materials = [m for m in Material.objects.all() if m.is_low]
    by_status = {}
    for status in Order.OPEN_STATUSES:
        by_status[status] = Order.objects.filter(status=status).count()
    return render(request, "studio/dashboard.html", {
        "today": today,
        "new_orders": Order.objects.filter(status=Order.STATUS_NEW).order_by("created_at")[:8],
        "to_pack": Order.objects.filter(status=Order.STATUS_CONFIRMED).order_by("created_at")[:8],
        "to_deliver": Order.objects.filter(status=Order.STATUS_PACKED).order_by("created_at")[:8],
        "unpaid": unpaid[:8],
        "unpaid_count": len(unpaid),
        "unpaid_total": unpaid_total,
        "low_stock": services.low_stock_report()[:8],
        "low_materials": low_materials[:8],
        "sales": sales,
        "by_status": by_status,
    })


# ---- studio: orders (functionality 2) ----

@staff_required
def studio_orders(request):
    status = request.GET.get("status", "")
    channel = request.GET.get("channel", "")
    q = request.GET.get("q", "").strip()

    if status == "unpaid":
        orders = services.unpaid_orders()
    elif status:
        orders = Order.objects.filter(status=status).order_by("-created_at")
    else:
        orders = Order.objects.all().order_by("-created_at")
    if channel:
        orders = orders.filter(channel=channel)
    if q:
        # search by reference, name or phone
        orders = orders.filter(Q(reference__icontains=q) | Q(customer__name__icontains=q) | Q(customer__phone__contains=q))

    return render(request, "studio/orders.html", {
        "orders": orders[:100],
        "status": status,
        "channel": channel,
        "q": q,
        "statuses": Order.STATUS_CHOICES,
        "channels": Order.CHANNEL_CHOICES,
    })


@staff_required
def studio_order_new(request):
    form = StaffOrderForm(request.POST or None)
    formset = OrderLineFormSet(request.POST or None, prefix="line",
                               form_kwargs={"sku_choices": sku_choices(only_in_stock=True)})

    # look up a returning customer by phone number (query 1)
    history = None
    phone = request.GET.get("phone", "")
    if phone:
        try:
            history = services.customer_history(services.normalise_phone(phone))[:10]
        except RuleError as e:
            messages.error(request, str(e))
        else:
            initial = {"phone": phone}
            if history:
                last = history[0]
                initial.update(name=last.customer.name, area=last.customer.area,
                               address=last.customer.address, channel=last.channel)
            if request.method != "POST":
                form = StaffOrderForm(initial=initial)

    if request.method == "POST" and form.is_valid() and formset.is_valid():
        d = form.cleaned_data
        items = []
        for f in formset:
            if f.cleaned_data.get("sku"):
                items.append((f.cleaned_data["sku"], f.cleaned_data["qty"] or 1))
        try:
            order = services.create_order(
                name=d["name"], phone=d["phone"], area=d["area"], address=d["address"],
                items=items, channel=d["channel"], fulfilment=d["fulfilment"],
                payment_method=d["payment_method"], already_paid=d["already_paid"],
                notes=d["notes"], staff=request.user,
            )
        except RuleError as e:
            messages.error(request, str(e))
        else:
            messages.success(request, "Order saved and stock reserved.")
            return redirect("order_detail", pk=order.pk)

    return render(request, "studio/order_new.html", {
        "form": form, "formset": formset, "history": history, "phone": phone,
    })


@require_POST
@staff_required
def studio_order_action(request, pk, action):
    order = get_object_or_404(Order, pk=pk)
    try:
        if action == "confirm":
            services.confirm_order(order, request.user)
            messages.success(request, "Order confirmed.")
        elif action == "pack":
            services.pack_order(order, request.user)
            messages.success(request, "Order packed and ready to go.")
        elif action == "deliver":
            services.deliver_order(order, request.user)
            messages.success(request, "Order delivered.")
        elif action == "pay":
            services.mark_paid(order, request.user, request.POST.get("reference", ""))
            messages.success(request, "Payment recorded.")
        elif action == "cancel":
            services.cancel_order(order, request.user)
            messages.success(request, "Order cancelled. The items are back in stock.")
        else:
            raise Http404
    except RuleError as e:
        messages.error(request, str(e))

    # the dashboard buttons send the user back to the dashboard
    if request.POST.get("next") == "/studio/":
        return redirect("studio")
    return redirect("order_detail", pk=order.pk)


@staff_required
def studio_customer(request):
    phone = request.GET.get("phone", "")
    orders = []
    error = ""
    if phone:
        try:
            orders = list(services.customer_history(services.normalise_phone(phone)))
        except RuleError as e:
            error = str(e)
    spent = sum(o.total for o in orders if o.status == Order.STATUS_DELIVERED)
    owed = sum(o.total for o in orders if not o.payment.is_paid and o.status != Order.STATUS_CANCELLED)
    return render(request, "studio/customer.html", {
        "phone": phone,
        "orders": orders,
        "error": error,
        "spent": spent,
        "owed": owed,
        "customer": orders[0].customer if orders else None,
    })


# ---- studio: products (functionality 1) ----

@staff_required
def studio_products(request):
    return render(request, "studio/products.html", {
        "products": Product.objects.order_by("category", "name"),
        "low": services.low_stock_report(),
    })


@staff_required
def studio_product_edit(request, pk=None):
    if pk:
        product = get_object_or_404(Product, pk=pk)
        # put the embedded sizes and recipe into the formsets
        variant_initial = []
        for v in product.variants:
            variant_initial.append({"sku": v.sku, "size": v.size, "unit": v.unit, "label": v.label,
                                    "price": v.price, "stock": v.stock, "low_stock_at": v.low_stock_at})
        recipe_initial = []
        for r in product.recipe:
            recipe_initial.append({"material": str(r.material_id), "amount": r.amount})
    else:
        product = Product()
        variant_initial = None
        recipe_initial = None

    if request.method == "POST":
        form = ProductForm(request.POST, request.FILES, instance=product)
        variants = VariantFormSet(request.POST, prefix="v")
        recipe = RecipeFormSet(request.POST, prefix="r")
    else:
        form = ProductForm(instance=product)
        variants = VariantFormSet(prefix="v", initial=variant_initial)
        recipe = RecipeFormSet(prefix="r", initial=recipe_initial)

    if request.method == "POST" and form.is_valid() and variants.is_valid() and recipe.is_valid():
        product = form.save(commit=False)

        product.variants = []
        for f in variants:
            d = f.cleaned_data
            if d and not d.get("DELETE"):
                product.variants.append(Variant(
                    sku=d["sku"], size=d["size"], unit=d["unit"], label=d["label"],
                    price=d["price"], stock=d["stock"], low_stock_at=d["low_stock_at"],
                ))

        product.recipe = []
        for f in recipe:
            d = f.cleaned_data
            if d and not d.get("DELETE") and d.get("material") and d.get("amount"):
                material = Material.objects.get(pk=d["material"])
                product.recipe.append(RecipeLine(
                    material_id=ObjectId(d["material"]), material_name=material.name,
                    unit=material.unit, amount=d["amount"],
                ))

        product.save()
        messages.success(request, product.name + " saved.")
        return redirect("studio_products")

    return render(request, "studio/product_form.html", {
        "form": form, "variants": variants, "recipe": recipe, "product": product, "is_edit": bool(pk),
    })


@staff_required
def studio_product_delete(request, pk):
    product = get_object_or_404(Product, pk=pk)
    # don't delete a product that is still in an open order
    open_orders = Order.objects.filter(status__in=Order.OPEN_STATUSES, lines__product_id=product.pk).count()
    if request.method == "POST":
        if open_orders:
            messages.error(request, "This product is in open orders. Hide it from the shop instead.")
            return redirect("studio_product_edit", pk=product.pk)
        name = product.name
        product.delete()
        messages.success(request, name + " deleted.")
        return redirect("studio_products")
    return render(request, "studio/product_confirm_delete.html", {"product": product, "open_orders": open_orders})


# ---- studio: materials and production (functionality 3) ----

@staff_required
def studio_materials(request):
    return render(request, "studio/materials.html", {
        "materials": Material.objects.all(), "restock_form": RestockForm(),
    })


@staff_required
def studio_material_edit(request, pk=None):
    if pk:
        material = get_object_or_404(Material, pk=pk)
    else:
        material = Material()
    form = MaterialForm(request.POST or None, instance=material)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, material.name + " saved.")
        return redirect("studio_materials")
    return render(request, "studio/material_form.html", {"form": form, "material": material, "is_edit": bool(pk)})


@require_POST
@staff_required
def studio_material_restock(request, pk):
    material = get_object_or_404(Material, pk=pk)
    form = RestockForm(request.POST)
    if form.is_valid():
        amount = form.cleaned_data["amount"]
        services.restock_material(material, amount)
        messages.success(request, f"Added {amount} {material.unit} of {material.name}.")
    else:
        messages.error(request, "Enter an amount above zero.")

    # the restock box on the production page sends the user back there
    if request.POST.get("next", "").startswith("/studio/production/"):
        return redirect(request.POST["next"])
    return redirect("studio_materials")


@staff_required
def studio_production(request):
    form = BatchForm(request.POST or request.GET or None, initial={"quantity": 10})
    plan = None
    product = None
    variant = None

    if form.is_bound and form.is_valid():
        sku = form.cleaned_data["sku"]
        qty = form.cleaned_data["quantity"]
        found = services.find_variants([sku])
        if sku in found:
            product, variant = found[sku]
            if request.method == "POST":
                try:
                    services.make_batch(product, sku, qty, request.user, form.cleaned_data["notes"])
                except RuleError as e:
                    messages.error(request, str(e))
                else:
                    messages.success(request, f"Batch made: {qty} x {product.name} {variant.display} added to stock.")
                    return redirect("studio_production")
            try:
                plan = services.production_plan(product, variant, qty)
            except RuleError as e:
                messages.error(request, str(e))

    can_make = False
    plan_cost = 0
    if plan:
        can_make = all(row["enough"] for row in plan)
        plan_cost = sum(row["cost"] for row in plan)

    return render(request, "studio/production.html", {
        "form": form,
        "plan": plan,
        "product": product,
        "variant": variant,
        "can_make": can_make,
        "plan_cost": plan_cost,
        "batches": Batch.objects.order_by("-created_at")[:15],
        "restock_form": RestockForm(),
    })
