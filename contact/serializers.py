# contact/serializers.py
from rest_framework import serializers
import re

phone_re = re.compile(r'^[0-9]{7,15}$')

class ContactSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=120)
    email = serializers.EmailField()
    phone = serializers.CharField(max_length=20)
    message = serializers.CharField(max_length=5000)

    def validate_phone(self, val):
        if not phone_re.match(val):
            raise serializers.ValidationError("Enter a valid phone (7-15 digits)")
        return val

# contact/serializers.py
from django.contrib.auth import get_user_model
from rest_framework import serializers
from django.contrib.auth.password_validation import validate_password
import re


name_re = re.compile(r"^[A-Za-z\s']+$")  # letters, spaces, apostrophes allowed

class RegisterSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150, required=True)
    email = serializers.EmailField(required=True)
    password = serializers.CharField(write_only=True)
    password2 = serializers.CharField(write_only=True)
    first_name = serializers.CharField(required=False, allow_blank=True)
    last_name = serializers.CharField(required=False, allow_blank=True)

    def validate_username(self, value):
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("Username already exists")
        if not name_re.match(value):
            raise serializers.ValidationError("Username must contain only letters and spaces")
        return value

    def validate_email(self, value):
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("Email already registered")
        return value

    def validate(self, data):
        if data.get("password") != data.get("password2"):
            raise serializers.ValidationError({"password2": "Passwords do not match"})
        # Use Django's password validators (length, complexity, etc.)
        validate_password(data["password"])
        return data

    def create(self, validated_data):
        user = User.objects.create_user(
            username = validated_data["username"],
            email = validated_data["email"],
            password = validated_data["password"],
            first_name = validated_data.get("first_name", ""),
            last_name = validated_data.get("last_name", "")
        )
        return user


# product serailizer
# shop/serializers.py
from rest_framework import serializers
from .models import Product


class ProductSerializer(serializers.ModelSerializer):
    class Meta:
        model = Product
        fields = "__all__"


# contact/serializers.py
from django.contrib.auth import authenticate, get_user_model
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework import serializers

User = get_user_model()

class EmailOrUsernameTokenObtainSerializer(TokenObtainPairSerializer):
    def validate(self, attrs):
        login_input = attrs.get("username")  # frontend sends "username"
        password = attrs.get("password")
        print(login_input)
        # Try to resolve if it's an email
        try:
            user_obj = User.objects.get(email__iexact=login_input)
            login_input = user_obj.username  # map email -> username
            print(f"Resolved email to username: {login_input}")
        except User.DoesNotExist:
            print('issue')
            # Not an email, assume it's already a username
            pass

        # Authenticate with resolved username
        user = authenticate(
            request=self.context.get("request"),
            username=login_input,
            password=password
        )

        if not user:
            raise serializers.ValidationError("Invalid username/email or password")

        # Update attrs with resolved username so TokenObtainPairSerializer can continue
        attrs["username"] = login_input
        data = super().validate(attrs)
        return data


# contact/serializers.py
from decimal import Decimal
from rest_framework import serializers
from django.contrib.auth import get_user_model
from django.conf import settings
from .models import Cart, CartItem, Product

User = get_user_model()


class ProductBriefSerializer(serializers.ModelSerializer):
    # expose 'pk' mapped to model id (optional)
    pk = serializers.IntegerField(source="id", read_only=True)

    # Use ImageField for model ImageField; read_only since product image uploaded on server
    main_image = serializers.ImageField(read_only=True)

    # Provide an absolute URL for the main image if requested (handy for frontend)
    main_image_url = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = Product
        # include id and pk (pk maps to id). You can remove either if you prefer.
        fields = (
            "id",
            "pk",
            "name",
            "short_description",
            "mrp",
            "main_image",
            "main_image_url",
            "colors",
            "sizes",
        )

    def get_main_image_url(self, obj):
        """
        Return an absolute URL for the image when request available in context.
        If no image present or no request in context, return None or the relative path.
        """
        try:
            if not obj.main_image:
                return None
            request = self.context.get("request")
            url = obj.main_image.url
            if request:
                return request.build_absolute_uri(url)
            return url
        except Exception:
            return None


class CartItemSerializer(serializers.ModelSerializer):
    product = ProductBriefSerializer(read_only=True)
    # when client POSTs to add item, they will send 'product_id' (write-only)
    product_id = serializers.PrimaryKeyRelatedField(
        write_only=True, queryset=Product.objects.all(), source="product"
    )

    line_total = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = CartItem
        fields = ("id", "product", "product_id", "size", "quantity", "line_total")

    def get_line_total(self, obj):
        # defensive: ensure Decimal arithmetic and fallback
        try:
            price = obj.product.mrp or Decimal("0.00")
            return price * obj.quantity
        except Exception:
            return None


class AddToCartSerializer(serializers.Serializer):
    product_id = serializers.IntegerField()
    size = serializers.CharField(required=False, allow_blank=True)
    quantity = serializers.IntegerField(default=1, min_value=1)

    def validate_product_id(self, value):
        if not Product.objects.filter(pk=value).exists():
            raise serializers.ValidationError("Product not found.")
        return value


class CartSerializer(serializers.ModelSerializer):
    items = CartItemSerializer(many=True, read_only=True)
    total_items = serializers.SerializerMethodField(read_only=True)
    subtotal = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = Cart
        fields = ("id", "user", "items", "total_items", "subtotal")
        read_only_fields = ("user", "items", "total_items", "subtotal")

    def get_total_items(self, obj):
        # rely on model helper method if present
        if hasattr(obj, "total_items") and callable(getattr(obj, "total_items")):
            try:
                return obj.total_items()
            except Exception:
                pass
        # fallback: sum quantities
        total = 0
        for it in getattr(obj, "items", []).all() if hasattr(obj, "items") else []:
            total += getattr(it, "quantity", 0)
        return total

    def get_subtotal(self, obj):
        if hasattr(obj, "subtotal") and callable(getattr(obj, "subtotal")):
            try:
                return obj.subtotal()
            except Exception:
                pass
        total = Decimal("0.00")
        for it in getattr(obj, "items", []).all() if hasattr(obj, "items") else []:
            try:
                price = it.product.mrp or Decimal("0.00")
                total += price * it.quantity
            except Exception:
                pass
        return total
# contact/serializers.py
from rest_framework import serializers
from .models import Order, OrderItem


class OrderItemSerializer(serializers.ModelSerializer):
    line_total = serializers.SerializerMethodField(read_only=True)

    class Meta:
        model = OrderItem
        fields = (
            "id",
            "product_id",
            "name",
            "quantity",
            "size",
            "price",
            "line_total",
        )

    def get_line_total(self, obj):
        return obj.line_total()


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True)
    user = serializers.PrimaryKeyRelatedField(read_only=True)
    created_at = serializers.DateTimeField(read_only=True)
    updated_at = serializers.DateTimeField(read_only=True)
    order_number = serializers.CharField(read_only=True)
    status = serializers.CharField(read_only=True)

    class Meta:
        model = Order
        fields = (
            "id",
            "order_number",
            "status",
            "user",
            # personal details
            "first_name", "last_name", "email", "phone",
            # shipping
            "address1", "city", "state", "landmark", "pincode",
            # payment
            "payment_method", "payment_details",
            # totals
            "subtotal", "delivery_fee", "total",
            "items",
            "raw_payload",
            # meta
            "created_at", "updated_at",
        )
        read_only_fields = (
            "id", "order_number", "status",
            "user", "subtotal", "total",
            "raw_payload", "created_at", "updated_at",
        )

    def validate(self, data):
        """
        Basic validation on totals.
        """
        if "subtotal" in data and data["subtotal"] < 0:
            raise serializers.ValidationError("Subtotal cannot be negative.")
        if "total" in data and data["total"] < 0:
            raise serializers.ValidationError("Total cannot be negative.")
        return data

    def create(self, validated_data):
        items_data = validated_data.pop("items", [])
        raw = validated_data.pop("raw_payload", None)

        # Attach the current user (if authenticated)
        request = self.context.get("request")
        if request and request.user and request.user.is_authenticated:
            validated_data["user"] = request.user

        # Sanitize payment details
        payment = validated_data.get("payment_details") or {}
        if isinstance(payment, dict) and "card" in payment:
            card = payment.get("card", {})
            number = (card.get("number") or "").replace(" ", "")
            last4 = number[-4:] if len(number) >= 4 else None
            payment = {
                "provider": validated_data.get("payment_method"),
                "card_last4": last4,
            }
        validated_data["payment_details"] = payment

        # Create order
        order = Order.objects.create(**validated_data)

        # Create items
        for item in items_data:
            OrderItem.objects.create(
                order=order,
                product_id=item.get("product_id") or item.get("id"),
                name=item.get("name"),
                quantity=item.get("quantity", 1),
                size=item.get("size"),
                price=item.get("price") or 0,
            )

        # Recalculate totals safely
        order.recalculate_totals()
        order.save()

        # Store sanitized raw payload
        if raw:
            order.raw_payload = raw
            order.save(update_fields=["raw_payload"])

        return order
