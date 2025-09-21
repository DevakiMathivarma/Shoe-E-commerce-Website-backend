# contact/views.py
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from django.core.mail import send_mail
from django.conf import settings
from .serializers import ContactSerializer

class ContactView(APIView):
    def post(self, request):
        serializer = ContactSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)

        data = serializer.validated_data
        subject = f"Website enquiry from {data['name']}"
        body = f"""
Name: {data['name']}
Email: {data['email']}
Phone: {data['phone']}

Message:
{data['message']}
"""
        # send email to site admin
        try:
            send_mail(
                subject=subject,
                message=body,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[settings.DEFAULT_TO_EMAIL],
                fail_silently=False,
            )
        except Exception as e:
            # log exception if you have logging; for now return error
            return Response({"detail": "Failed to send email"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        return Response({"detail": "Message sent"}, status=status.HTTP_200_OK)

# contact/views.py
from rest_framework_simplejwt.views import TokenObtainPairView
from .serializers import EmailOrUsernameTokenObtainSerializer

class EmailOrUsernameTokenObtainView(TokenObtainPairView):
    serializer_class = EmailOrUsernameTokenObtainSerializer

# login/register page
# contact/views.py
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from .serializers import RegisterSerializer
from django.contrib.auth import get_user_model
from rest_framework_simplejwt.tokens import RefreshToken
from google.oauth2 import id_token
from google.auth.transport import requests as google_requests
from django.conf import settings

User = get_user_model()

def tokens_for_user(user):
    refresh = RefreshToken.for_user(user)
    return {
        "refresh": str(refresh),
        "access": str(refresh.access_token),
    }

class RegisterView(APIView):
    permission_classes = []
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        if not serializer.is_valid():
            return Response(serializer.errors, status=status.HTTP_400_BAD_REQUEST)
        user = serializer.save()
        tokens = tokens_for_user(user)
        return Response({"detail":"User created", "tokens": tokens, "user": {"id": user.id, "email": user.email, "username": user.username}}, status=status.HTTP_201_CREATED)

# Google Sign-in: expects client to send {"id_token": "..."} obtained from Google Identity services
class GoogleLoginView(APIView):
    permission_classes = []
    def post(self, request):
        token = request.data.get("id_token")
        if not token:
            return Response({"detail":"ID token required"}, status=status.HTTP_400_BAD_REQUEST)
        try:
            # Verify token
            idinfo = id_token.verify_oauth2_token(token, google_requests.Request(), settings.GOOGLE_CLIENT_ID)
            # idinfo contains 'email', 'email_verified', 'name', 'picture', etc.
            email = idinfo.get("email")
            if not email:
                return Response({"detail":"Google token missing email"}, status=status.HTTP_400_BAD_REQUEST)
            user, created = User.objects.get_or_create(email__iexact=email, defaults={
                "username": email.split("@")[0],
                "email": email,
                "first_name": idinfo.get("given_name", ""),
                "last_name": idinfo.get("family_name", "")
            })
            # If User model requires unique username, ensure username uniqueness:
            if created:
                # ensure username unique (append random if collision)
                base = user.username
                i = 1
                while User.objects.filter(username=user.username).exists():
                    user.username = f"{base}{i}"
                    i += 1
                user.save()

            tokens = tokens_for_user(user)
            return Response({"detail":"Login success", "tokens":tokens, "user": {"id": user.id, "email": user.email, "username": user.username}}, status=status.HTTP_200_OK)
        except ValueError as e:
            return Response({"detail":"Invalid Google token"}, status=status.HTTP_400_BAD_REQUEST)


from django.contrib.auth import authenticate

class EmailLoginView(APIView):
    permission_classes = []
    def post(self, request):
        email = request.data.get("email")
        password = request.data.get("password")
        if not email or not password:
            return Response({"detail":"Email and password required"}, status=status.HTTP_400_BAD_REQUEST)
        try:
            user = User.objects.get(email__iexact=email)
        except User.DoesNotExist:
            return Response({"detail":"Account not found"}, status=status.HTTP_401_UNAUTHORIZED)
        user = authenticate(username=user.username, password=password)
        if user is None:
            return Response({"detail":"Invalid credentials"}, status=status.HTTP_401_UNAUTHORIZED)
        tokens = tokens_for_user(user)
        return Response({"tokens": tokens, "user": {"id": user.id, "email": user.email}}, status=status.HTTP_200_OK)
# shop/views.py
from django.db.models import Q
from rest_framework import generics, filters
from .models import Product
from .serializers import ProductSerializer


def _split_csv_param(val):
    """Return list from comma-separated query param (or [] if empty/None)."""
    if not val:
        return []
    return [v.strip() for v in val.split(",") if v.strip()]


class ProductListView(generics.ListAPIView):
    """
    API: GET /products/?type=Womens&subcategory=Flip%20Flop&color=Black&size=UK4&brand=Skechers
    Supports comma-separated values, e.g. ?color=Black,White
    Supports ordering by fields (example: ?ordering=mrp or ?ordering=-mrp)
    """
    serializer_class = ProductSerializer
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ["name", "short_description", "long_description", "category", "subcategory"]
    ordering_fields = ["mrp", "id"]
    ordering = ["id"]

    def get_queryset(self):
        # debug logs
        print("🔎 Incoming query params:", dict(self.request.query_params))

        qs = Product.objects.all()

        # Read query parameters
        type_param = self.request.query_params.get("type")
        category_param = self.request.query_params.get("category") or self.request.query_params.get("Style")
        subcategory_param = self.request.query_params.get("subcategory")
        color_param = self.request.query_params.get("color")
        size_param = self.request.query_params.get("size")
        brand_param = self.request.query_params.get("brand") or self.request.query_params.get("Brands")

        print("Normalized params →", {
            "type": type_param,
            "category": category_param,
            "subcategory": subcategory_param,
            "color": color_param,
            "size": size_param,
            "brand": brand_param,
        })

        # Allow comma-separated lists
        types = _split_csv_param(type_param)
        categories = _split_csv_param(category_param)
        subcategories = _split_csv_param(subcategory_param)
        colors = _split_csv_param(color_param)
        sizes = _split_csv_param(size_param)
        brands = _split_csv_param(brand_param)

        # Filter by type(s) (case-insensitive)
        if types:
            q = Q()
            for t in types:
                q |= Q(type__iexact=t)
            qs = qs.filter(q)

        # ---------
        # Combined filter: treat requested style values as matching
        # either category or subcategory (OR). This fixes the situation
        # where UI "Style" sometimes maps to category and sometimes to subcategory.
        style_values = []
        if categories:
            style_values.extend(categories)
        if subcategories:
            style_values.extend(subcategories)

        if style_values:
            style_q = Q()
            for v in style_values:
                # match either category OR subcategory (case-insensitive)
                style_q |= Q(category__iexact=v) | Q(subcategory__iexact=v)
            qs = qs.filter(style_q)
        # ---------

        # Filter by colors (case-insensitive JSON field)
        if colors:
            color_q = Q()
            for col in colors:
                color_q |= Q(colors__icontains=col)
            qs = qs.filter(color_q)

        # Filter by sizes (case-insensitive JSON field)
        if sizes:
            size_q = Q()
            for sz in sizes:
                size_q |= Q(sizes__icontains=sz)
            qs = qs.filter(size_q)

        # Filter by brand (case-insensitive JSON inside filters JSONField)
        if brands:
            brand_q = Q()
            for b in brands:
                brand_q |= Q(filters__brands__icontains=b)
            qs = qs.filter(brand_q)

        # Optional text search
        q_text = self.request.query_params.get("q")
        if q_text:
            qs = qs.filter(
                Q(name__icontains=q_text)
                | Q(short_description__icontains=q_text)
                | Q(long_description__icontains=q_text)
            )

        return qs.distinct()


# for cartpage
# contact/views.py
from rest_framework import generics, permissions, status
from rest_framework.views import APIView
from rest_framework.response import Response
from .models import Cart, CartItem, Product
from .serializers import CartSerializer, CartItemSerializer, AddToCartSerializer
from django.shortcuts import get_object_or_404
from django.db import transaction

class EnsureCartMixin:
    def get_or_create_cart(self, user):
        cart, _ = Cart.objects.get_or_create(user=user)
        return cart

class CartRetrieveView(generics.RetrieveAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = CartSerializer

    def get_object(self):
        return self.get_or_create_cart(self.request.user)

    def get_or_create_cart(self, user):
        cart, _ = Cart.objects.get_or_create(user=user)
        return cart

class AddToCartView(APIView, EnsureCartMixin):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, *args, **kwargs):
        serializer = AddToCartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        product_id = serializer.validated_data["product_id"]
        size = serializer.validated_data.get("size", "")
        quantity = serializer.validated_data.get("quantity", 1)
        product = get_object_or_404(Product, pk=product_id)

        cart = self.get_or_create_cart(request.user)
        # check if item exists -> increase
        item, created = CartItem.objects.get_or_create(cart=cart, product=product, size=size, defaults={"quantity": quantity})
        if not created:
            item.quantity += quantity
            item.save()

        # return updated cart count
        cart_serializer = CartSerializer(cart)
        return Response({
            "message": "Added to cart",
            "cart": cart_serializer.data
        }, status=status.HTTP_200_OK)

class UpdateCartItemView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def patch(self, request, pk):
        cart = Cart.objects.get_or_create(user=request.user)[0]
        item = get_object_or_404(CartItem, pk=pk, cart=cart)
        qty = request.data.get("quantity")
        size = request.data.get("size")
        if qty is not None:
            item.quantity = int(qty)
        if size is not None:
            item.size = size
        item.save()
        return Response({"message": "Item updated", "item": CartItemSerializer(item).data})

class RemoveCartItemView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def delete(self, request, pk):
        cart, _ = Cart.objects.get_or_create(user=request.user)
        item = get_object_or_404(CartItem, pk=pk, cart=cart)
        item.delete()
        return Response({"message": "Item removed"}, status=status.HTTP_200_OK)
    
    
from rest_framework import viewsets, status
from rest_framework.response import Response
from rest_framework.permissions import AllowAny
from rest_framework.decorators import action
from django.shortcuts import get_object_or_404
from .models import Order
from django.http import Http404
from .serializers import OrderSerializer
from rest_framework.response import Response
from rest_framework import status
from django.shortcuts import get_object_or_404
from .models import Order, OrderItem
from .serializers import OrderSerializer, OrderItemSerializer
class OrderViewSet(viewsets.ModelViewSet):
    """
    Order API:
      - POST /api/orders/      -> create order (guest or authenticated)
      - GET  /api/orders/      -> list current user's orders (admin sees all)
      - GET  /api/orders/<order_number>/ -> retrieve single order by order_number (or id if configured)
    """

    queryset = Order.objects.all().order_by("-created_at")
    serializer_class = OrderSerializer
    permission_classes = [AllowAny]  # allow guest checkout/listing behavior handled in get_queryset/retrieve
    pagination_class = None
    # <<< IMPORTANT: allow lookup by order_number (alphanumeric) instead of numeric pk

    def get_permissions(self):
        return [permission() for permission in self.permission_classes]

    def get_queryset(self):
        """
        Restrict listing to the authenticated user's orders unless the user is staff.
        If unauthenticated, return empty queryset (no public access to other users' orders).
        """
        user = getattr(self.request, "user", None)
        qs = super().get_queryset()
        if user and user.is_authenticated:
            if user.is_staff:
                return qs  # admin/staff see everything
            return qs.filter(user=user)
        # unauthenticated -> return no orders for list
        return qs.none()

    def _sanitize_raw_payload(self, payload):
        sanitized = dict(payload) if isinstance(payload, dict) else payload
        try:
            payment = sanitized.get("payment") or sanitized.get("payment_details")
            if isinstance(payment, dict):
                details = payment.get("details") or payment.get("details", {})
                card = details.get("card") if isinstance(details, dict) else None
                if isinstance(card, dict):
                    card.pop("number", None)
                    card.pop("cvv", None)
                    details["card"] = card
                    payment["details"] = details
                    if "payment" in sanitized:
                        sanitized["payment"] = payment
                    else:
                        sanitized["payment_details"] = payment
        except Exception:
            pass
        return sanitized

    def create(self, request, *args, **kwargs):
        payload = request.data or {}
        sanitized_payload = self._sanitize_raw_payload(payload)

        data = {}
        personal = payload.get("personal") or {}
        data["first_name"] = personal.get("firstName") or personal.get("first_name") or payload.get("first_name") or payload.get("firstName")
        data["last_name"] = personal.get("lastName") or personal.get("last_name") or payload.get("last_name") or payload.get("lastName")
        data["email"] = personal.get("email") or payload.get("email")
        data["phone"] = personal.get("phone") or payload.get("phone")

        shipping = payload.get("shipping") or {}
        data["address1"] = shipping.get("address1") or shipping.get("address") or payload.get("address1") or payload.get("address")
        data["city"] = shipping.get("city") or payload.get("city")
        data["state"] = shipping.get("state") or payload.get("state")
        data["landmark"] = shipping.get("landmark") or payload.get("landmark")
        data["pincode"] = shipping.get("pincode") or payload.get("pincode")

        pay = payload.get("payment") or {}
        data["payment_method"] = pay.get("method") or payload.get("payment_method") or payload.get("paymentMethod")
        data["payment_details"] = pay.get("details") or payload.get("payment_details") or payload.get("payment")

        try:
            data["subtotal"] = payload.get("subtotal") if payload.get("subtotal") is not None else float(payload.get("subtotal", 0))
        except Exception:
            data["subtotal"] = 0
        try:
            data["delivery_fee"] = payload.get("delivery_fee") if payload.get("delivery_fee") is not None else float(payload.get("delivery_fee", 0))
        except Exception:
            data["delivery_fee"] = 0
        data["total"] = payload.get("total") if payload.get("total") is not None else None

        items = payload.get("items") or payload.get("cart_items") or []
        data["items"] = items
        data["raw_payload"] = sanitized_payload

        if request.user and request.user.is_authenticated:
            data["user"] = request.user.pk

        serializer = self.get_serializer(data=data, context={"request": request})
        try:
            serializer.is_valid(raise_exception=True)
            order = serializer.save()
            out = self.get_serializer(order).data
            Cart.objects.filter(user=request.user).delete()
            return Response(out, status=status.HTTP_201_CREATED)
        except Exception as exc:
            return Response(
                {"detail": "Order creation failed", "error": str(exc)},
                status=status.HTTP_400_BAD_REQUEST
            )


    @action(detail=False, methods=["get"], url_path="last")
    def last_order(self, request):
        """
        Get the last order of the authenticated user.
        Example: GET /api/orders/last/
        """

        # Get the most recent order for this user
        last_order = (
            Order.objects.order_by("-created_at").first()
        )

        if not last_order:
            return Response(
                {"detail": "No orders found"},
                status=status.HTTP_404_NOT_FOUND
            )

        # Get related order items
        order_items = OrderItem.objects.filter(order=last_order)

        # Serialize
        order_data = OrderSerializer(last_order).data
        order_data["items"] = OrderItemSerializer(order_items, many=True).data

        return Response(order_data, status=status.HTTP_200_OK)
    
    def retrieve(self, request, pk=None):
        order = get_object_or_404(Order, pk=pk)

        # fetch items for this order
        items = list(OrderItem.objects.filter(order=order).values())

        # collect product_ids
        product_ids = [item["product_id"] for item in items if item.get("product_id")]

        # fetch product images in one query
        from .models import Product  # adjust import to your app
        products = Product.objects.filter(id__in=product_ids).values("id", "main_image")
        product_map = {p["id"]: p["main_image"] for p in products}

        # attach image to items
        for item in items:
            pid = item.get("product_id")
            item["main_image"] = product_map.get(int(pid)) if pid else None

        order_data = OrderSerializer(order).data
        order_data["items"] = items
        print(order_data)
        return Response(order_data, status=status.HTTP_200_OK)



    def list(self, request, *args, **kwargs):
        qs = self.get_queryset()
        page = self.paginate_queryset(qs)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        serializer = self.get_serializer(qs, many=True)
        return Response(serializer.data)



# shop/views.py
from django.core.mail import send_mail
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.views.decorators.csrf import csrf_exempt
import json
from django.conf import settings
from django.core.validators import validate_email
from django.core.exceptions import ValidationError

@csrf_exempt
@require_POST
def subscribe(request):
    print("subscribe_view called", request.method, request.path)
    try:
        data = json.loads(request.body.decode("utf-8"))
        email = data.get("email", "").strip()
        validate_email(email)
    except (json.JSONDecodeError, KeyError, ValidationError):
        return JsonResponse({"detail": "Invalid email"}, status=400)

    # Send notification to site admin or to a mailing list
    subject = "New newsletter subscription"
    message = f"New subscription from: {email}"
    from_email = settings.DEFAULT_FROM_EMAIL
    recipient_list = [settings.DEFAULT_FROM_EMAIL]  # change to admin email or list

    try:
        send_mail(subject, message, from_email, recipient_list, fail_silently=False)
    except Exception as e:
        # log exception in real app
        return JsonResponse({"detail": "Failed to send email"}, status=500)

    return JsonResponse({"detail": "subscribed"}, status=201)
