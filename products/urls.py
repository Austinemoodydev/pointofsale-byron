from rest_framework.routers import DefaultRouter

from .views import (
    BrandViewSet,
    CategoryViewSet,
    ProductVariantViewSet,
    ProductViewSet,
    UnitViewSet,
    VariantTypeViewSet,
    VariantValueViewSet,
    TaxClassificationViewSet,
    ProductPriceTierViewSet,
    SupplierProductViewSet,
    ProductBundleItemViewSet,
)

router = DefaultRouter()

router.register(
    "categories",
    CategoryViewSet,
    basename="category",
)

router.register(
    "brands",
    BrandViewSet,
    basename="brand",
)

router.register(
    "units",
    UnitViewSet,
    basename="unit",
)

router.register(
    "variant-types",
    VariantTypeViewSet,
    basename="variant-type",
)

router.register(
    "variant-values",
    VariantValueViewSet,
    basename="variant-value",
)

router.register(
    "variants",
    ProductVariantViewSet,
    basename="product-variant",
)

router.register("tax-classes", TaxClassificationViewSet, basename="tax-class")
router.register("price-tiers", ProductPriceTierViewSet, basename="price-tier")
router.register("supplier-mappings", SupplierProductViewSet, basename="supplier-product")
router.register("bundle-items", ProductBundleItemViewSet, basename="bundle-item")

router.register(
    "",
    ProductViewSet,
    basename="product",
)

urlpatterns = router.urls
