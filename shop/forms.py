from decimal import Decimal

from django import forms
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User

from .models import UNIT_CHOICES, Material, Order, Payment, Product
from .services import RuleError, normalise_phone

AREAS = [
    "A'ali", "Amwaj Islands", "Arad", "Askar", "Awali", "Budaiya", "Busaiteen", "Diyar Al Muharraq",
    "Galali", "Hamad Town", "Hidd", "Isa Town", "Janabiyah", "Jidhafs", "Juffair", "Manama",
    "Muharraq", "Riffa", "Saar", "Sanabis", "Seef", "Sitra", "Tubli", "Zallaq",
]
AREA_CHOICES = [("", "Choose area")] + [(a, a) for a in AREAS]


class BootstrapMixin:
    # adds the Bootstrap classes to every field so the forms look the same
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if isinstance(field.widget, (forms.CheckboxInput, forms.RadioSelect)):
                field.widget.attrs["class"] = "form-check-input"
            elif isinstance(field.widget, forms.Select):
                field.widget.attrs["class"] = "form-select"
            else:
                field.widget.attrs["class"] = "form-control"


class SignUpForm(BootstrapMixin, UserCreationForm):
    first_name = forms.CharField(max_length=150, label="Full name")
    email = forms.EmailField()

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "first_name", "email")


class LoginForm(BootstrapMixin, AuthenticationForm):
    pass


# ---- orders ----
class CustomerFieldsMixin(forms.Form):
    name = forms.CharField(max_length=100, label="Full name")
    phone = forms.CharField(max_length=20, label="Mobile number",
                            widget=forms.TextInput(attrs={"inputmode": "tel", "placeholder": "3xxx xxxx"}))
    fulfilment = forms.ChoiceField(choices=Order.FULFILMENT_CHOICES, initial="delivery",
                                   widget=forms.RadioSelect, label="Delivery or pick-up")
    area = forms.ChoiceField(choices=AREA_CHOICES, required=False)
    address = forms.CharField(max_length=200, required=False, label="Block, road, building",
                              widget=forms.TextInput(attrs={"placeholder": "e.g. Block 338, Road 3803, Bldg 12"}))
    notes = forms.CharField(max_length=200, required=False, label="Notes (optional)",
                            widget=forms.TextInput(attrs={"placeholder": "Gift wrap, delivery time, card message"}))

    def clean_phone(self):
        try:
            return normalise_phone(self.cleaned_data["phone"])
        except RuleError as exc:
            raise forms.ValidationError(str(exc))

    def clean(self):
        data = super().clean()
        if data.get("fulfilment") == "delivery" and not data.get("area"):
            self.add_error("area", "Choose the delivery area.")
        return data


class CheckoutForm(BootstrapMixin, CustomerFieldsMixin):
    payment_method = forms.ChoiceField(
        choices=[("cash", "Cash on delivery"), ("benefitpay", "BenefitPay")],
        initial="cash", widget=forms.RadioSelect, label="Payment",
    )


class StaffOrderForm(BootstrapMixin, CustomerFieldsMixin):
    # used by the owner to log an Instagram / WhatsApp order

    channel = forms.ChoiceField(choices=[c for c in Order.CHANNEL_CHOICES if c[0] != "website"], initial="instagram")
    payment_method = forms.ChoiceField(choices=Payment.METHOD_CHOICES, initial="benefitpay", label="Payment method")
    already_paid = forms.BooleanField(required=False, label="Customer has already paid (BenefitPay or transfer)")


class OrderLineForm(BootstrapMixin, forms.Form):
    sku = forms.ChoiceField(label="Product", required=False)
    qty = forms.IntegerField(min_value=1, max_value=50, required=False, initial=1, label="Qty")

    def __init__(self, *args, sku_choices=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["sku"].choices = [("", "Choose product")] + list(sku_choices)


OrderLineFormSet = forms.formset_factory(OrderLineForm, extra=4, max_num=10)


def sku_choices(only_in_stock=False):
    # dropdown options grouped by product, one option per size
    groups = []
    for p in Product.objects.filter(is_active=True).order_by("name"):
        options = []
        for v in p.variants:
            if only_in_stock and v.stock <= 0:
                continue
            options.append((v.sku, f"{p.name} {v.display}, {v.price:.3f} BHD ({v.stock} in stock)"))
        if options:
            groups.append((p.name, options))
    return groups


class MarkPaidForm(BootstrapMixin, forms.Form):
    reference = forms.CharField(max_length=60, required=False, label="Payment reference (optional)",
                                widget=forms.TextInput(attrs={"placeholder": "BenefitPay ref"}))


# ---- products ----
class ProductForm(BootstrapMixin, forms.ModelForm):
    # the notes are ArrayFields, so the form takes them as "Saffron, Rose, Oud"
    class Meta:
        model = Product
        fields = ["name", "name_ar", "slug", "category", "description", "photo",
                  "top_notes", "heart_notes", "base_notes", "is_active", "featured"]
        labels = {"name": "Name (English)", "name_ar": "Name (Arabic)", "is_active": "Show in the shop",
                  "featured": "Feature on the home page"}
        help_texts = {"top_notes": "Separate with commas."}
        widgets = {"description": forms.Textarea(attrs={"rows": 3}),
                   "name_ar": forms.TextInput(attrs={"dir": "rtl", "lang": "ar"})}

    def clean_slug(self):
        return self.cleaned_data["slug"].lower()


class VariantForm(BootstrapMixin, forms.Form):
    sku = forms.CharField(max_length=30, label="SKU")
    size = forms.IntegerField(min_value=1)
    unit = forms.ChoiceField(choices=UNIT_CHOICES, initial="ml")
    label = forms.CharField(max_length=80, required=False)
    price = forms.DecimalField(min_value=Decimal("0.500"), max_digits=8, decimal_places=3, label="Price (BHD)")
    stock = forms.IntegerField(min_value=0, help_text="Normally changed by orders and batches.")
    low_stock_at = forms.IntegerField(min_value=0, label="Alert at")

    def clean_sku(self):
        return self.cleaned_data["sku"].strip().upper()


class BaseVariantFormSet(forms.BaseFormSet):
    def clean(self):
        skus = [f.cleaned_data["sku"] for f in self.forms
                if f.cleaned_data and not f.cleaned_data.get("DELETE") and f.cleaned_data.get("sku")]
        if len(skus) != len(set(skus)):
            raise forms.ValidationError("Each size needs its own SKU.")
        if not skus:
            raise forms.ValidationError("Add at least one size.")


VariantFormSet = forms.formset_factory(VariantForm, formset=BaseVariantFormSet, extra=1, can_delete=True)


class RecipeLineForm(BootstrapMixin, forms.Form):
    material = forms.ChoiceField(required=False)
    amount = forms.DecimalField(min_value=Decimal("0.01"), max_digits=8, decimal_places=2,
                                required=False, label="Per 100 ml / g")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["material"].choices = [("", "Choose material")] + [
            (str(m.pk), f"{m.name} ({m.unit})") for m in Material.objects.all()
        ]


RecipeFormSet = forms.formset_factory(RecipeLineForm, extra=2, can_delete=True)


# ---- materials and production ----
class MaterialForm(BootstrapMixin, forms.ModelForm):
    class Meta:
        model = Material
        fields = ["name", "name_ar", "unit", "stock", "low_stock_at", "cost_per_unit", "supplier"]
        labels = {"name_ar": "Arabic name", "low_stock_at": "Alert when stock falls to",
                  "cost_per_unit": "Cost per ml / g (BHD)"}
        widgets = {"name_ar": forms.TextInput(attrs={"dir": "rtl", "lang": "ar"})}


class RestockForm(BootstrapMixin, forms.Form):
    amount = forms.DecimalField(min_value=Decimal("0.01"), max_digits=10, decimal_places=2, label="Amount received")


class BatchForm(BootstrapMixin, forms.Form):
    sku = forms.ChoiceField(label="Product and size")
    quantity = forms.IntegerField(min_value=1, max_value=500, initial=10, label="Bottles to make")
    notes = forms.CharField(max_length=200, required=False, label="Notes (optional)")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        groups = []
        for p in Product.objects.order_by("name"):
            if p.recipe:
                groups.append((p.name,
                               [(v.sku, f"{p.name} {v.display} ({v.stock} in stock)") for v in p.variants]))
        self.fields["sku"].choices = [("", "Choose")] + groups
