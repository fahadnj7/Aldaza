"""
Models for the Al Daza Perfumes shop.

Collections: products, materials, orders, batches.
Sizes, recipe lines, order lines, customer and payment are embedded documents.
"""
from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.templatetags.static import static
from django.utils import timezone
from django_mongodb_backend.fields import (
    ArrayField,
    EmbeddedModelArrayField,
    EmbeddedModelField,
    ObjectIdField,
)
from django_mongodb_backend.models import EmbeddedModel

UNIT_CHOICES = [("ml", "ml"), ("g", "g")]
ZERO = Decimal("0.000")


# ---- embedded documents ----
class Variant(EmbeddedModel):
    # one size of a product, e.g. 50 ml, with its own price and stock

    sku = models.CharField(max_length=30)
    size = models.PositiveIntegerField()
    unit = models.CharField(max_length=2, choices=UNIT_CHOICES, default="ml")
    label = models.CharField(max_length=80, blank=True, help_text="Optional, e.g. 'Gift set'.")
    price = models.DecimalField(max_digits=8, decimal_places=3)
    stock = models.IntegerField(default=0)
    low_stock_at = models.PositiveIntegerField(default=5)

    def __str__(self):
        return self.display

    @property
    def display(self):
        return self.label or f"{self.size} {self.unit}"

    @property
    def is_low(self):
        return 0 < self.stock <= self.low_stock_at

    @property
    def sold_out(self):
        return self.stock <= 0


class RecipeLine(EmbeddedModel):
    # amount of a material needed for 100 ml of the product

    material_id = ObjectIdField()
    material_name = models.CharField(max_length=80)
    unit = models.CharField(max_length=2, choices=UNIT_CHOICES, default="ml")
    amount = models.DecimalField(max_digits=8, decimal_places=2)

    def __str__(self):
        return f"{self.amount} {self.unit} {self.material_name}"


class CustomerInfo(EmbeddedModel):
    name = models.CharField(max_length=100)
    phone = models.CharField(max_length=15)
    area = models.CharField(max_length=60, blank=True)
    address = models.CharField(max_length=200, blank=True)

    def __str__(self):
        return f"{self.name} ({self.phone})"


class OrderLine(EmbeddedModel):
    # name and price are copied so old orders keep the old price

    product_id = ObjectIdField()
    sku = models.CharField(max_length=30)
    name = models.CharField(max_length=100)
    name_ar = models.CharField(max_length=100, blank=True)
    size = models.CharField(max_length=80)
    unit_price = models.DecimalField(max_digits=8, decimal_places=3)
    qty = models.PositiveIntegerField()
    subtotal = models.DecimalField(max_digits=10, decimal_places=3)

    def __str__(self):
        return f"{self.qty} x {self.name} {self.size}"


class Payment(EmbeddedModel):
    METHOD_CHOICES = [
        ("cash", "Cash on delivery"),
        ("benefitpay", "BenefitPay"),
        ("bank_transfer", "Bank transfer"),
    ]
    STATUS_UNPAID, STATUS_PAID = "unpaid", "paid"
    STATUS_CHOICES = [(STATUS_UNPAID, "Unpaid"), (STATUS_PAID, "Paid")]

    method = models.CharField(max_length=20, choices=METHOD_CHOICES)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=STATUS_UNPAID)
    paid_at = models.DateTimeField(null=True, blank=True)
    reference = models.CharField(max_length=60, blank=True)

    def __str__(self):
        return f"{self.get_method_display()}, {self.get_status_display().lower()}"

    @property
    def is_paid(self):
        return self.status == self.STATUS_PAID


class MaterialUse(EmbeddedModel):
    material_id = ObjectIdField()
    name = models.CharField(max_length=80)
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    unit = models.CharField(max_length=2, choices=UNIT_CHOICES)

    def __str__(self):
        return f"{self.amount} {self.unit} {self.name}"


# ---- collections ----
class Product(models.Model):
    CATEGORY_CHOICES = [
        ("perfume", "Perfumes"),
        ("oil", "Oils & musks"),
        ("body_spray", "All-over sprays"),
        ("mist", "Mists"),
        ("bakhoor", "Bakhoor"),
        ("set", "Gift sets"),
    ]

    name = models.CharField(max_length=100, help_text="English name, e.g. Maali.")
    name_ar = models.CharField(max_length=100, help_text="Arabic name, e.g. معالي.")
    slug = models.SlugField(max_length=60, unique=True)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES)
    description = models.TextField(blank=True)
    image = models.CharField(max_length=120, blank=True, help_text="Photo file in static/shop/img/products/.")
    photo = models.FileField(upload_to="products/", blank=True, help_text="Upload a new photo (replaces the one above).")
    top_notes = ArrayField(models.CharField(max_length=40), default=list, blank=True)
    heart_notes = ArrayField(models.CharField(max_length=40), default=list, blank=True)
    base_notes = ArrayField(models.CharField(max_length=40), default=list, blank=True)
    all_notes = ArrayField(models.CharField(max_length=40), default=list, blank=True, editable=False)
    variants = EmbeddedModelArrayField(Variant, default=list, blank=True)
    recipe = EmbeddedModelArrayField(RecipeLine, default=list, blank=True)
    is_active = models.BooleanField(default=True, help_text="Shown in the shop.")
    featured = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "products"
        ordering = ["category", "name"]
        indexes = [models.Index(fields=["category", "is_active"], name="category_active_idx")]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        # keep one lower case list of all the notes so the shop can search by note
        self.all_notes = []
        for note in self.top_notes + self.heart_notes + self.base_notes:
            note = note.strip().lower()
            if note and note not in self.all_notes:
                self.all_notes.append(note)
        super().save(*args, **kwargs)

    @property
    def image_url(self):
        if self.photo:
            return self.photo.url
        return static(f"shop/img/products/{self.image}") if self.image else static("shop/img/logo-black.png")

    def variant(self, sku):
        return next((v for v in self.variants or [] if v.sku == sku), None)

    @property
    def price_from(self):
        prices = [v.price for v in self.variants or []]
        return min(prices) if prices else None

    @property
    def total_stock(self):
        return sum(max(v.stock, 0) for v in self.variants or [])

    @property
    def sold_out(self):
        return all(v.sold_out for v in self.variants or []) if self.variants else True

    @property
    def has_notes(self):
        return bool(self.top_notes or self.heart_notes or self.base_notes)


class Material(models.Model):
    name = models.CharField(max_length=80, unique=True)
    name_ar = models.CharField(max_length=80, blank=True)
    unit = models.CharField(max_length=2, choices=UNIT_CHOICES, default="ml")
    stock = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0"))
    low_stock_at = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("100"))
    cost_per_unit = models.DecimalField(
        max_digits=8, decimal_places=3, default=ZERO, validators=[MinValueValidator(Decimal("0"))],
        help_text="BHD per ml or per g.",
    )
    supplier = models.CharField(max_length=100, blank=True)

    class Meta:
        db_table = "materials"
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def is_low(self):
        return self.stock <= self.low_stock_at


class Order(models.Model):
    CHANNEL_CHOICES = [
        ("instagram", "Instagram"),
        ("whatsapp", "WhatsApp"),
        ("website", "Website"),
        ("in_person", "In person"),
    ]
    STATUS_NEW, STATUS_CONFIRMED, STATUS_PACKED = "new", "confirmed", "packed"
    STATUS_DELIVERED, STATUS_CANCELLED = "delivered", "cancelled"
    STATUS_CHOICES = [
        (STATUS_NEW, "New"),
        (STATUS_CONFIRMED, "Confirmed"),
        (STATUS_PACKED, "Packed"),
        (STATUS_DELIVERED, "Delivered"),
        (STATUS_CANCELLED, "Cancelled"),
    ]
    OPEN_STATUSES = [STATUS_NEW, STATUS_CONFIRMED, STATUS_PACKED]
    FULFILMENT_CHOICES = [("delivery", "Delivery"), ("pickup", "Pick-up")]

    reference = models.CharField(max_length=20, unique=True)
    channel = models.CharField(max_length=12, choices=CHANNEL_CHOICES)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=STATUS_NEW)
    customer = EmbeddedModelField(CustomerInfo)
    account = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="orders",
    )
    lines = EmbeddedModelArrayField(OrderLine, default=list)
    payment = EmbeddedModelField(Payment)
    fulfilment = models.CharField(max_length=10, choices=FULFILMENT_CHOICES, default="delivery")
    items_total = models.DecimalField(max_digits=10, decimal_places=3)
    delivery_fee = models.DecimalField(max_digits=6, decimal_places=3, default=ZERO)
    total = models.DecimalField(max_digits=10, decimal_places=3)
    notes = models.CharField(max_length=200, blank=True)
    handled_by = models.CharField(max_length=150, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)
    packed_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "orders"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["account", "-created_at"], name="account_created_idx"),
            models.Index(fields=["status", "-created_at"], name="status_created_idx"),
        ]
        # the indexes on customer.phone and payment.status are made in
        # mongo_scripts/02_indexes_and_explain.js

    def __str__(self):
        return self.reference

    @property
    def is_open(self):
        return self.status in self.OPEN_STATUSES

    @property
    def item_count(self):
        return sum(line.qty for line in self.lines or [])

    @property
    def age_days(self):
        return (timezone.now() - self.created_at).days


class Batch(models.Model):
    # one production run

    reference = models.CharField(max_length=20, unique=True)
    product = models.ForeignKey(Product, on_delete=models.SET_NULL, null=True, related_name="batches")
    product_name = models.CharField(max_length=100)
    sku = models.CharField(max_length=30)
    size = models.CharField(max_length=80)
    quantity = models.PositiveIntegerField()
    materials_used = EmbeddedModelArrayField(MaterialUse, default=list)
    material_cost = models.DecimalField(max_digits=10, decimal_places=3, default=ZERO)
    notes = models.CharField(max_length=200, blank=True)
    made_by = models.CharField(max_length=150)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "batches"
        ordering = ["-created_at"]

    def __str__(self):
        return self.reference

    @property
    def cost_per_unit(self):
        return (self.material_cost / self.quantity).quantize(Decimal("0.001")) if self.quantity else ZERO
