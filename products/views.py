from django.db.models import Q
from django.http import HttpResponse
import csv

from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import (
    Brand,
    Category,
    Product,
    ProductImage,
    ProductVariant,
    Unit,
    VariantType,
    VariantValue,
    TaxClassification,
    ProductPriceTier,
    SupplierProduct,
    ProductBundleItem,
)
from .serializers import (
    BrandSerializer,
    CategorySerializer,
    ProductImageSerializer,
    ProductSerializer,
    ProductVariantSerializer,
    UnitSerializer,
    VariantTypeSerializer,
    VariantValueSerializer,
    TaxClassificationSerializer,
    ProductPriceTierSerializer,
    SupplierProductSerializer,
    ProductBundleItemSerializer,
)
from .services import commit_product_import, public_import_rows, read_product_import, validate_product_import


class BusinessScopedViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]

    def get_business(self):
        user = self.request.user

        if user.business_id:
            return user.business

        if user.branch_id:
            return user.branch.business

        raise ValidationError(
            {
                "business": (
                    "Your account is not assigned to a business. "
                    "Please assign a business before managing products."
                )
            }
        )

    def perform_create(self, serializer):
        serializer.save(
            business=self.get_business()
        )


class CategoryViewSet(BusinessScopedViewSet):
    pagination_class = None
    serializer_class = CategorySerializer

    def get_queryset(self):
        return Category.objects.filter(
            business=self.get_business()
        )


class BrandViewSet(BusinessScopedViewSet):
    pagination_class = None
    serializer_class = BrandSerializer

    def get_queryset(self):
        return Brand.objects.filter(
            business=self.get_business()
        )


class UnitViewSet(BusinessScopedViewSet):
    pagination_class = None
    serializer_class = UnitSerializer

    def get_queryset(self):
        return Unit.objects.filter(
            business=self.get_business()
        )


class VariantTypeViewSet(BusinessScopedViewSet):
    pagination_class = None
    serializer_class = VariantTypeSerializer

    def get_queryset(self):
        return VariantType.objects.filter(
            business=self.get_business()
        ).order_by("name")


class VariantValueViewSet(BusinessScopedViewSet):
    pagination_class = None
    serializer_class = VariantValueSerializer

    def get_queryset(self):
        queryset = (
            VariantValue.objects
            .filter(business=self.get_business())
            .select_related("variant_type")
        )

        variant_type = self.request.query_params.get(
            "variant_type"
        )

        if variant_type:
            queryset = queryset.filter(
                variant_type_id=variant_type
            )

        return queryset.order_by(
            "variant_type__name",
            "name",
        )


class ProductVariantViewSet(BusinessScopedViewSet):
    pagination_class = None
    serializer_class = ProductVariantSerializer

    def get_queryset(self):
        queryset = (
            ProductVariant.objects
            .filter(business=self.get_business())
            .select_related("product")
            .prefetch_related("values__variant_type")
        )

        product = self.request.query_params.get("product")
        status_filter = (
            self.request.query_params.get("status", "all")
            .strip()
            .lower()
        )

        if product:
            queryset = queryset.filter(product_id=product)

        if status_filter == "active":
            queryset = queryset.filter(is_active=True)
        elif status_filter == "inactive":
            queryset = queryset.filter(is_active=False)

        return queryset.order_by("sku")


class TaxClassificationViewSet(BusinessScopedViewSet):
    serializer_class = TaxClassificationSerializer
    pagination_class = None
    def get_queryset(self):
        return TaxClassification.objects.filter(business=self.get_business())


class ProductPriceTierViewSet(BusinessScopedViewSet):
    serializer_class = ProductPriceTierSerializer
    pagination_class = None
    def get_queryset(self):
        queryset = ProductPriceTier.objects.filter(business=self.get_business()).select_related("product")
        return queryset.filter(product_id=self.request.query_params["product"]) if self.request.query_params.get("product") else queryset
    def perform_create(self, serializer):
        product = serializer.validated_data["product"]
        if product.business_id != self.get_business().id:
            raise ValidationError({"product": "Product does not belong to your business."})
        serializer.save(business=self.get_business())


class SupplierProductViewSet(BusinessScopedViewSet):
    serializer_class = SupplierProductSerializer
    pagination_class = None
    def get_queryset(self):
        queryset = SupplierProduct.objects.filter(business=self.get_business()).select_related("product", "supplier")
        return queryset.filter(product_id=self.request.query_params["product"]) if self.request.query_params.get("product") else queryset
    def perform_create(self, serializer):
        product, supplier = serializer.validated_data["product"], serializer.validated_data["supplier"]
        if product.business_id != self.get_business().id or supplier.business_id != self.get_business().id:
            raise ValidationError("Product and supplier must belong to your business.")
        if serializer.validated_data.get("is_preferred"):
            SupplierProduct.objects.filter(product=product).update(is_preferred=False)
        serializer.save(business=self.get_business())


class ProductBundleItemViewSet(BusinessScopedViewSet):
    serializer_class = ProductBundleItemSerializer
    pagination_class = None
    def get_queryset(self):
        queryset = ProductBundleItem.objects.filter(business=self.get_business()).select_related("bundle", "component")
        return queryset.filter(bundle_id=self.request.query_params["bundle"]) if self.request.query_params.get("bundle") else queryset


class ProductPagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


class ProductViewSet(BusinessScopedViewSet):
    serializer_class = ProductSerializer
    pagination_class = ProductPagination

    def get_queryset(self):
        queryset = (
            Product.objects
            .filter(
                business=self.get_business()
            )
            .select_related(
                "category",
                "brand",
                "unit",
            )
            .prefetch_related("images")
        )

        search = self.request.query_params.get(
            "search",
            "",
        ).strip()

        status = self.request.query_params.get(
            "status",
            "all",
        ).strip().lower()

        category = self.request.query_params.get(
            "category",
        )

        brand = self.request.query_params.get(
            "brand",
        )

        if search:
            queryset = queryset.filter(
                Q(name__icontains=search)
                | Q(sku__icontains=search)
                | Q(barcode__icontains=search)
                | Q(category__name__icontains=search)
                | Q(brand__name__icontains=search)
            )

        if status == "active":
            queryset = queryset.filter(
                is_active=True
            )

        elif status == "inactive":
            queryset = queryset.filter(
                is_active=False
            )

        if category:
            queryset = queryset.filter(
                category_id=category
            )

        if brand:
            queryset = queryset.filter(
                brand_id=brand
            )

        return queryset.order_by("name")

    @action(detail=False, methods=["get"], url_path="export")
    def export_products(self, request):
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="dukaos-products.csv"'
        writer = csv.writer(response)
        writer.writerow(["name", "sku", "barcode", "category", "brand", "unit", "cost_price", "selling_price", "wholesale_price", "tax_class", "tax_rate", "reorder_level", "active"])
        for product in self.get_queryset():
            writer.writerow([product.name, product.sku, product.barcode or "", product.category.name, product.brand.name if product.brand else "", product.unit.name, product.cost_price, product.selling_price, product.wholesale_price or "", product.tax_classification.name if product.tax_classification else "", product.tax_rate, product.reorder_level, product.is_active])
        return response

    @action(detail=False, methods=["get"], url_path="labels")
    def labels(self, request):
        raw_ids = request.query_params.get("ids", "")
        try:
            ids = [int(value) for value in raw_ids.split(",") if value]
        except ValueError:
            raise ValidationError({"ids": "Use comma-separated product IDs."})
        products = self.get_queryset().filter(id__in=ids)[:200]
        return Response([{"id": p.id, "name": p.name, "sku": p.sku, "barcode": p.barcode or p.sku, "price": str(p.selling_price)} for p in products])

    @action(detail=False, methods=["get"], url_path="labels-pdf")
    def labels_pdf(self, request):
        from io import BytesIO
        from reportlab.graphics.barcode import code128
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen import canvas
        try:
            ids = [int(value) for value in request.query_params.get("ids", "").split(",") if value]
            copies = max(1, min(20, int(request.query_params.get("copies", "1"))))
        except ValueError:
            raise ValidationError("Invalid label parameters.")
        products = list(self.get_queryset().filter(id__in=ids)[:200])
        buffer = BytesIO(); pdf = canvas.Canvas(buffer, pagesize=A4)
        page_width, page_height = A4; label_width, label_height = 180, 105
        positions = [(25 + col * label_width, page_height - 25 - (row + 1) * label_height) for row in range(7) for col in range(3)]
        index = 0
        for product in products:
            for _ in range(copies):
                if index and index % len(positions) == 0: pdf.showPage()
                x, y = positions[index % len(positions)]
                pdf.rect(x, y, label_width - 8, label_height - 8)
                pdf.setFont("Helvetica-Bold", 9); pdf.drawCentredString(x + 86, y + 82, product.name[:32])
                value = product.barcode or product.sku
                barcode = code128.Code128(value, barHeight=32, barWidth=.7)
                barcode.drawOn(pdf, x + max(6, (172 - barcode.width) / 2), y + 35)
                pdf.setFont("Helvetica", 7); pdf.drawCentredString(x + 86, y + 25, value)
                pdf.setFont("Helvetica-Bold", 10); pdf.drawCentredString(x + 86, y + 10, f"KSh {product.selling_price}")
                index += 1
        pdf.save(); buffer.seek(0)
        response = HttpResponse(buffer.getvalue(), content_type="application/pdf")
        response["Content-Disposition"] = 'inline; filename="product-labels.pdf"'
        return response

    @action(detail=False, methods=["get"], url_path="import-template")
    def import_template(self, request):
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="dukaos-product-import.csv"'
        writer = csv.writer(response)
        writer.writerow(["name", "sku", "barcode", "category", "unit", "cost_price", "selling_price", "tax_rate", "reorder_level", "opening_stock", "warehouse_code"])
        writer.writerow(["Sample Product", "SKU-001", "", "General", "Piece", "100.00", "150.00", "0", "5", "10", "MAIN"])
        return response

    @action(detail=False, methods=["post"], url_path="import", parser_classes=[MultiPartParser, FormParser])
    def import_products(self, request):
        if request.user.role not in ["owner", "manager", "stock_keeper"]:
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        upload = request.FILES.get("file")
        if not upload:
            return Response({"file": ["Select a CSV or XLSX file."]}, status=status.HTTP_400_BAD_REQUEST)
        if upload.size > 5 * 1024 * 1024:
            return Response({"file": ["Import file must not exceed 5 MB."]}, status=status.HTTP_400_BAD_REQUEST)
        duplicate_mode = request.data.get("duplicate_mode", "error")
        try:
            rows = read_product_import(upload)
            if not rows:
                raise ValueError("The import file has no product rows.")
            if len(rows) > 5000:
                raise ValueError("A single import cannot exceed 5,000 rows.")
            if request.data.get("commit") == "true":
                validated, imported = commit_product_import(business=self.get_business(), user=request.user, rows=rows, duplicate_mode=duplicate_mode)
            else:
                validated = validate_product_import(business=self.get_business(), rows=rows, duplicate_mode=duplicate_mode)
                imported = 0
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        errors = sum(bool(item["errors"]) for item in validated)
        response_status = status.HTTP_201_CREATED if request.data.get("commit") == "true" and not errors else status.HTTP_200_OK
        return Response({"rows": public_import_rows(validated), "total": len(validated), "errors": errors, "imported": imported}, status=response_status)

    @action(
        detail=False,
        methods=["get"],
        url_path="lookup",
    )
    def lookup(self, request):
        code = request.query_params.get("code", "").strip()

        if not code:
            return Response(
                {"detail": "A barcode or SKU is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        business = self.get_business()
        variant = (
            ProductVariant.objects
            .filter(business=business, is_active=True)
            .filter(Q(sku__iexact=code) | Q(barcode__iexact=code))
            .select_related("product")
            .prefetch_related("values__variant_type")
            .first()
        )

        if variant:
            product = variant.product

            if not product.is_active:
                return Response(
                    {"detail": "This product is inactive."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            return Response(
                {
                    "type": "variant",
                    "product": ProductSerializer(
                        product,
                        context={"request": request},
                    ).data,
                    "variant": ProductVariantSerializer(
                        variant,
                        context={"request": request},
                    ).data,
                },
                status=status.HTTP_200_OK,
            )

        product = (
            Product.objects
            .filter(business=business, is_active=True)
            .filter(Q(sku__iexact=code) | Q(barcode__iexact=code))
            .select_related("category", "brand", "unit")
            .prefetch_related("images")
            .first()
        )

        if product:
            return Response(
                {
                    "type": "product",
                    "product": ProductSerializer(
                        product,
                        context={"request": request},
                    ).data,
                    "variant": None,
                },
                status=status.HTTP_200_OK,
            )

        return Response(
            {
                "detail": (
                    "No active product or variant matches this barcode or SKU."
                )
            },
            status=status.HTTP_404_NOT_FOUND,
        )

    @action(
        detail=True,
        methods=["post"],
        url_path="images",
        parser_classes=[MultiPartParser, FormParser],
    )
    def upload_image(self, request, pk=None):
        product = self.get_object()
        image = request.FILES.get("image")

        if not image:
            return Response(
                {"image": ["An image file is required."]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        allowed_types = {
            "image/jpeg",
            "image/png",
            "image/webp",
        }

        if image.content_type not in allowed_types:
            return Response(
                {
                    "image": [
                        "Only JPG, PNG and WEBP images are allowed."
                    ]
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        max_size = 5 * 1024 * 1024

        if image.size > max_size:
            return Response(
                {"image": ["Image must not exceed 5 MB."]},
                status=status.HTTP_400_BAD_REQUEST,
            )

        product_image = ProductImage.objects.create(
            product=product,
            image=image,
            is_primary=not product.images.exists(),
        )

        serializer = ProductImageSerializer(
            product_image,
            context={"request": request},
        )

        return Response(
            serializer.data,
            status=status.HTTP_201_CREATED,
        )

    @action(
        detail=True,
        methods=["patch"],
        url_path=r"images/(?P<image_id>\d+)/primary",
    )
    def set_primary_image(self, request, pk=None, image_id=None):
        product = self.get_object()

        try:
            image = product.images.get(id=image_id)
        except ProductImage.DoesNotExist:
            return Response(
                {"detail": "Product image not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        product.images.update(is_primary=False)
        image.is_primary = True
        image.save(update_fields=["is_primary"])

        serializer = ProductImageSerializer(
            image,
            context={"request": request},
        )
        return Response(serializer.data)

    @action(
        detail=True,
        methods=["delete"],
        url_path=r"images/(?P<image_id>\d+)",
    )
    def delete_image(self, request, pk=None, image_id=None):
        product = self.get_object()

        try:
            image = product.images.get(id=image_id)
        except ProductImage.DoesNotExist:
            return Response(
                {"detail": "Product image not found."},
                status=status.HTTP_404_NOT_FOUND,
            )

        was_primary = image.is_primary
        image.delete()

        if was_primary:
            replacement = product.images.order_by("created_at").first()

            if replacement:
                replacement.is_primary = True
                replacement.save(update_fields=["is_primary"])

        return Response(status=status.HTTP_204_NO_CONTENT)
