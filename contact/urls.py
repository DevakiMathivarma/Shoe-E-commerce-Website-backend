# contact/urls.py
from django.urls import path
from django.urls import path, include
from .views import ContactView
from .views import RegisterView, GoogleLoginView,EmailLoginView,ProductListView
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView
from .views import EmailOrUsernameTokenObtainView, CartRetrieveView, AddToCartView, UpdateCartItemView, RemoveCartItemView
from rest_framework.routers import DefaultRouter
from .views import OrderViewSet
from .views import subscribe

router = DefaultRouter()
router.register("orders", OrderViewSet, basename="order")

urlpatterns = [
    path("api/contact/", ContactView.as_view(), name="api-contact"),
    path("auth/register/", RegisterView.as_view(), name="auth-register"),
    path("auth/google/", GoogleLoginView.as_view(), name="auth-google"),
    path("auth/token/", EmailOrUsernameTokenObtainView.as_view(), name="token_obtain_pair"),  # login
    path("auth/token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("auth/login-email/", EmailLoginView.as_view(), name="auth-login-email"),
   
    path('api/products/', ProductListView.as_view(), name='api-products'),
     # cart
    path("api/cart/", CartRetrieveView.as_view(), name="api-cart"),
    path("api/cart/add/", AddToCartView.as_view(), name="api-cart-add"),
    path("api/cart/item/<int:pk>/", UpdateCartItemView.as_view(), name="api-cart-item-update"),
    path("api/cart/item/<int:pk>/remove/", RemoveCartItemView.as_view(), name="api-cart-item-remove"),
    # payment
     path("api/", include(router.urls)),
     path("api/subscribe/", subscribe, name="subscribe"),
]
