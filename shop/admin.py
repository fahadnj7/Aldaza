from django.contrib import admin

from .models import Batch, Material, Order, Payment, Product


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "name_ar", "category", "price_from", "total_stock", "is_active", "featured")
    list_filter = ("category", "is_active", "featured")
    search_fields = ("name", "name_ar", "slug")
    prepopulated_fields = {"slug": ("name",)}
    fieldsets = (
        (None, {"fields": ("name", "name_ar", "slug", "category", "description", "is_active", "featured")}),
        ("Photo", {"fields": ("image", "photo")}),
        ("Notes", {"fields": ("top_notes", "heart_notes", "base_notes")}),
        ("Embedded documents", {"fields": ("variants", "recipe")}),
    )


@admin.register(Material)
class MaterialAdmin(admin.ModelAdmin):
    list_display = ("name", "name_ar", "unit", "stock", "low_stock_at", "cost_per_unit", "supplier")
    search_fields = ("name", "name_ar", "supplier")


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("reference", "customer", "channel", "status", "total", "payment", "created_at")
    list_filter = ("status", "channel", "fulfilment")
    search_fields = ("reference",)
    date_hierarchy = "created_at"
    readonly_fields = ("created_at",)
    actions = ("mark_paid",)

    @admin.action(description="Mark selected orders as paid")
    def mark_paid(self, request, queryset):
        n = 0
        for order in queryset.exclude(status=Order.STATUS_CANCELLED):
            if not order.payment.is_paid:
                order.payment.status = Payment.STATUS_PAID
                order.save(update_fields=["payment"])
                n += 1
        self.message_user(request, f"{n} order(s) marked as paid.")


@admin.register(Batch)
class BatchAdmin(admin.ModelAdmin):
    list_display = ("reference", "product_name", "size", "quantity", "material_cost", "made_by", "created_at")
    search_fields = ("reference", "product_name")
    readonly_fields = ("created_at",)
