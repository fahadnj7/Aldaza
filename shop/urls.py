from django.urls import path, re_path

from . import views


ID = r"(?P<pk>[0-9a-f]{24})"

urlpatterns = [
    path("", views.home, name="home"),
    path("signup/", views.signup, name="signup"),
    path("start/", views.after_login, name="after_login"),
    # shop
    path("shop/", views.catalogue, name="catalogue"),
    path("shop/<slug:slug>/", views.product_detail, name="product_detail"),
    path("bag/", views.cart, name="cart"),
    path("bag/add/", views.cart_add, name="cart_add"),
    path("bag/<str:sku>/update/", views.cart_update, name="cart_update"),
    path("checkout/", views.checkout, name="checkout"),
    path("my-orders/", views.my_orders, name="my_orders"),
    re_path(r"^orders/" + ID + r"/$", views.order_detail, name="order_detail"),
    re_path(r"^orders/" + ID + r"/cancel/$", views.order_cancel, name="order_cancel"),
    # studio (owner only)
    path("studio/", views.studio, name="studio"),
    path("studio/orders/", views.studio_orders, name="studio_orders"),
    path("studio/orders/new/", views.studio_order_new, name="studio_order_new"),
    re_path(r"^studio/orders/" + ID + r"/$", views.order_detail, name="studio_order_detail"),
    re_path(r"^studio/orders/" + ID + r"/(?P<action>[a-z]+)/$", views.studio_order_action, name="studio_order_action"),
    path("studio/customers/", views.studio_customer, name="studio_customer"),
    path("studio/products/", views.studio_products, name="studio_products"),
    path("studio/products/new/", views.studio_product_edit, name="studio_product_new"),
    re_path(r"^studio/products/" + ID + r"/$", views.studio_product_edit, name="studio_product_edit"),
    re_path(r"^studio/products/" + ID + r"/delete/$", views.studio_product_delete, name="studio_product_delete"),
    path("studio/materials/", views.studio_materials, name="studio_materials"),
    path("studio/materials/new/", views.studio_material_edit, name="studio_material_new"),
    re_path(r"^studio/materials/" + ID + r"/$", views.studio_material_edit, name="studio_material_edit"),
    re_path(r"^studio/materials/" + ID + r"/restock/$", views.studio_material_restock, name="studio_material_restock"),
    path("studio/production/", views.studio_production, name="studio_production"),
]
