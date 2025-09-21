# shop/models.py
from django.db import models

class Product(models.Model):
    TYPE_CHOICES = [
        ("Womens", "Womens"),
        ("Mens", "Mens"),
        ("Kids", "Kids"),
        ("Brands", "Brands"),
        ("Offers", "Offers"),
    ]

    type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    category = models.CharField(max_length=100)
    subcategory = models.CharField(max_length=100)

    name = models.CharField(max_length=255)
    short_description = models.CharField(max_length=255, blank=True)
    mrp = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    # Use JSONField instead of ArrayField for cross-database compatibility
    colors = models.JSONField(default=list, blank=True)         # e.g. ["Black","Blue"]
    sizes = models.JSONField(default=list, blank=True)          # e.g. ["UK3","UK4","UK5"]
    long_description = models.TextField(blank=True)

    # ImageField requires Pillow; store path in media/
    main_image = models.ImageField(upload_to="products/main/", null=True, blank=True)

    # thumbnails as JSON list of strings (paths)
    thumb_images = models.JSONField(default=list, blank=True)  # e.g. ["products/1/thumb1.jpg", ...]

    # filters & reviews as nested JSON
    filters = models.JSONField(default=dict, blank=True)       # e.g. {"style":["Sandals"], "brands":["Skechers"]}
    reviews = models.JSONField(default=list, blank=True)       # list of review objects

    created_at = models.DateTimeField(auto_now_add=True, null=True)
    updated_at = models.DateTimeField(auto_now=True, null=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.type} - {self.name}"


# for cart page
# contact/models.py
from django.conf import settings
from django.db import models
from django.utils import timezone

User = settings.AUTH_USER_MODEL

class Cart(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="cart")
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    def total_items(self):
        return sum(item.quantity for item in self.items.all())

    def subtotal(self):
        return sum(item.product.mrp * item.quantity for item in self.items.all())

    def __str__(self):
        return f"Cart({self.user})"

class CartItem(models.Model):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey("Product", on_delete=models.CASCADE)  # adjust app label if needed
    size = models.CharField(max_length=20, blank=True, null=True)
    quantity = models.PositiveIntegerField(default=1)
    added_at = models.DateTimeField(default=timezone.now)

    class Meta:
        unique_together = ("cart", "product", "size")

    def line_total(self):
        return self.product.mrp * self.quantity

    def __str__(self):
        return f"{self.product.name} x{self.quantity} ({self.size})"


# payment page
from django.db import models

# contact/models.py
from django.conf import settings
from django.db import models
from django.utils import timezone
import uuid

# Use models.JSONField (Django >= 3.1). If you need to support older Django + Postgres-only,
# swap to django.contrib.postgres.fields.JSONField or install django-jsonfield-backport.
JSONField = getattr(models, "JSONField", None) or models.TextField  # fallback to TextField if JSONField not available


class Order(models.Model):
    """
    Order top-level record.
    Stores purchaser/shipping/payment summary and aggregates.
    Items are stored in OrderItem children.
    """

    PAYMENT_CHOICES = [
        ("COD", "Cash On Delivery"),
        ("CARD", "Card"),
        ("UPI", "UPI"),
        ("WALLET", "Wallet"),
        ("GATEWAY", "Gateway"),  # generic gateway
    ]

    STATUS_CHOICES = [
        ("placed", "Placed"),
        ("dispatched", "Dispatched"),
        ("in_transit", "In transit"),
        ("delivered", "Delivered"),
        ("cancelled", "Cancelled"),
    ]

    # Link to user (optional — allow guest checkout)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="orders")

    # Personal details
    first_name = models.CharField(max_length=120)
    last_name = models.CharField(max_length=120)
    email = models.EmailField()
    phone = models.CharField(max_length=30)

    # Shipping details
    address1 = models.CharField("Address line 1", max_length=512)
    city = models.CharField(max_length=120)
    state = models.CharField(max_length=120)
    landmark = models.CharField(max_length=255, blank=True, null=True)
    pincode = models.CharField("Pincode / ZIP", max_length=12)

    # Payment summary
    payment_method = models.CharField(max_length=40, choices=PAYMENT_CHOICES, default="COD")
    # store non-sensitive provider metadata (e.g. last4, provider, txn_id) — do NOT store full card data
    payment_details = JSONField(blank=True, null=True)

    # Totals
    subtotal = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    delivery_fee = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    # optional raw payload for audit/debugging (avoid storing sensitive fields here)
    raw_payload = JSONField(blank=True, null=True)

    # administrative
    order_number = models.CharField(max_length=40, unique=True, blank=True, db_index=True)
    status = models.CharField(max_length=32, choices=STATUS_CHOICES, default="placed")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("-created_at",)
        verbose_name = "Order"
        verbose_name_plural = "Orders"

    def __str__(self):
        return f"Order #{self.order_number or self.pk} — {self.first_name} {self.last_name} — ₹{self.total}"

    def save(self, *args, **kwargs):
        # generate a readable order number if missing
        if not self.order_number:
            # B + 9 hex chars (very unlikely to collide)
            self.order_number = "B" + uuid.uuid4().hex[:9].upper()
        # ensure totals are consistent (if developer forgot to recalc)
        try:
            # only attempt safe recalculation if items exist in DB already
            if self.pk:
                self.recalculate_totals()
        except Exception:
            # do not block save for minor calculation issues
            pass
        super().save(*args, **kwargs)

    def recalculate_totals(self):
        """
        Pulls item totals from related OrderItem rows and updates subtotal/total.
        Call before save when items changed.
        """
        items = self.items.all()
        subtotal = sum([it.line_total() for it in items]) if items else 0
        self.subtotal = subtotal
        # you may apply promotions/taxes here; for now total = subtotal + delivery_fee
        self.total = (self.subtotal or 0) + (self.delivery_fee or 0)

    def subtotal_from_items(self):
        items = self.items.all()
        return sum([it.line_total() for it in items]) if items else 0

class OrderItem(models.Model):
    order = models.ForeignKey(Order, related_name="items", on_delete=models.CASCADE)
    product_id = models.CharField(max_length=120, blank=True, null=True)
    name = models.CharField(max_length=512)
    quantity = models.PositiveIntegerField(default=1)
    size = models.CharField(max_length=60, blank=True, null=True)
    price = models.DecimalField(max_digits=10, decimal_places=2)  # price per item
    created_at = models.DateTimeField(auto_now_add=True)

    def line_total(self):
        return self.price * self.quantity

    def __str__(self):
        return f"{self.name} x{self.quantity} ({self.order.order_number})"
