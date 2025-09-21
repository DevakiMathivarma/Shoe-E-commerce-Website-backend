from django.contrib import admin
from .models import Product

@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ('id','name','type','category','subcategory','mrp')
    search_fields = ('name','category','subcategory')
    list_filter = ('type','category')

# contact/admin.py
from django.contrib import admin
from .models import Order, OrderItem


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    readonly_fields = ("product_id", "name", "quantity", "size", "price", "created_at")
    extra = 0
    can_delete = False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = (
        "order_number",
        "first_name",
        "last_name",
        "email",
        "phone",
        "total",
        "payment_method",
        "status",
        "created_at",
    )
    list_filter = ("payment_method", "status", "created_at")
    search_fields = ("order_number", "first_name", "last_name", "email", "phone")
    ordering = ("-created_at",)

    readonly_fields = (
        "order_number",
        "created_at",
        "updated_at",
        "raw_payload",
        "subtotal",
        "total",
    )

    inlines = [OrderItemInline]

    fieldsets = (
        ("Order Info", {
            "fields": (
                "order_number",
                "status",
                "user",
                "created_at",
                "updated_at",
            )
        }),
        ("Customer Info", {
            "fields": (
                "first_name", "last_name", "email", "phone",
            )
        }),
        ("Shipping Info", {
            "fields": (
                "address1", "city", "state", "landmark", "pincode",
            )
        }),
        ("Payment Info", {
            "fields": (
                "payment_method",
                "payment_details",
                "subtotal",
                "delivery_fee",
                "total",
            )
        }),
        ("Debug / Raw", {
            "classes": ("collapse",),
            "fields": ("raw_payload",),
        }),
    )
