from django.shortcuts import render

# Create your views here.
from decimal import Decimal

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.exceptions import ValidationError as DRFValidationError
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Sum

from products.models import Product, ProductVariant

from businesses.models import Branch
from .models import Stock, VariantStock, Warehouse, StockBatch, StockTransfer, StockTransferItem, StockCount, StockCountItem, StockSerialNumber, StockReservation, StockDisposition
from .serializers import StockSerializer, VariantStockSerializer, WarehouseSerializer, StockBatchSerializer, StockTransferSerializer, StockCountSerializer, StockSerialSerializer, StockReservationSerializer, StockDispositionSerializer
from .services import record_stock_transaction, transition_transfer


def can_manage_inventory(user):
    return user.role in ["owner", "manager", "stock_keeper"]


def _inventory_object(request, model, pk):
    return model.objects.filter(pk=pk, business_id=request.user.business_id).first()


class StockTransferListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request):
        rows = StockTransfer.objects.filter(business_id=request.user.business_id).select_related("source", "destination", "requested_by").prefetch_related("items__product")
        return Response(StockTransferSerializer(rows, many=True).data)
    @transaction.atomic
    def post(self, request):
        if not can_manage_inventory(request.user): return Response({"detail":"Permission denied."}, status=403)
        source = Warehouse.objects.filter(pk=request.data.get("source"), business_id=request.user.business_id, is_active=True).first()
        destination = Warehouse.objects.filter(pk=request.data.get("destination"), business_id=request.user.business_id, is_active=True).first()
        if not source or not destination or source.id == destination.id: raise DRFValidationError("Choose two different active warehouses.")
        raw_items = request.data.get("items") or []
        if not raw_items: raise DRFValidationError({"items":"Add at least one transfer item."})
        from django.utils import timezone
        reference = f"TRF-{timezone.now():%Y%m%d%H%M%S%f}"
        transfer = StockTransfer.objects.create(business=request.user.business, reference=reference, source=source, destination=destination, notes=request.data.get("notes", ""), requested_by=request.user)
        for raw in raw_items:
            product = Product.objects.filter(pk=raw.get("product"), business_id=request.user.business_id, is_active=True).first()
            quantity = Decimal(str(raw.get("quantity_requested", 0)))
            if not product or quantity <= 0: raise DRFValidationError("Every item requires an active product and positive quantity.")
            StockTransferItem.objects.create(transfer=transfer, product=product, quantity_requested=quantity)
        return Response(StockTransferSerializer(transfer).data, status=201)


class StockTransferActionAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def post(self, request, pk, action):
        transfer = _inventory_object(request, StockTransfer, pk)
        if not transfer: return Response({"detail":"Transfer not found."}, status=404)
        if action in {"approve", "cancel"} and request.user.role not in ["owner", "manager"]: return Response({"detail":"Manager approval required."}, status=403)
        try: transfer = transition_transfer(transfer=transfer, action=action, user=request.user, received_quantities=request.data.get("received_quantities"))
        except DjangoValidationError as exc: raise DRFValidationError(getattr(exc, "message", str(exc)))
        return Response(StockTransferSerializer(transfer).data)


class StockCountListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request):
        rows = StockCount.objects.filter(business_id=request.user.business_id).select_related("warehouse").prefetch_related("items__product")
        return Response(StockCountSerializer(rows, many=True).data)
    @transaction.atomic
    def post(self, request):
        if not can_manage_inventory(request.user): return Response({"detail":"Permission denied."}, status=403)
        warehouse = Warehouse.objects.filter(pk=request.data.get("warehouse"), business_id=request.user.business_id).first()
        if not warehouse: raise DRFValidationError("Warehouse not found.")
        from django.utils import timezone
        count = StockCount.objects.create(business=request.user.business, warehouse=warehouse, reference=f"CNT-{timezone.now():%Y%m%d%H%M%S%f}", is_cycle_count=bool(request.data.get("is_cycle_count")), notes=request.data.get("notes", ""), created_by=request.user)
        raw_items = request.data.get("items") or []
        for raw in raw_items:
            product = Product.objects.filter(pk=raw.get("product"), business_id=request.user.business_id).first()
            if not product: raise DRFValidationError("Invalid count product.")
            expected = Stock.objects.filter(warehouse=warehouse, product=product).values_list("quantity", flat=True).first() or Decimal("0")
            counted = Decimal(str(raw.get("counted_quantity", 0)))
            StockCountItem.objects.create(count=count, product=product, expected_quantity=expected, counted_quantity=counted, variance=counted-expected)
        return Response(StockCountSerializer(count).data, status=201)


class StockCountActionAPIView(APIView):
    permission_classes = [IsAuthenticated]
    @transaction.atomic
    def post(self, request, pk, action):
        from django.utils import timezone
        count = _inventory_object(request, StockCount, pk)
        if not count: return Response({"detail":"Stock count not found."}, status=404)
        if action == "submit" and count.status == "draft": count.status="submitted"; count.submitted_at=timezone.now()
        elif action == "approve" and count.status == "submitted" and request.user.role in ["owner","manager"]:
            for item in count.items.select_related("product"):
                if item.variance: record_stock_transaction(business=count.business, branch=count.warehouse.branch, warehouse=count.warehouse, product=item.product, transaction_type="adjustment", quantity=item.variance, created_by=request.user, reference=count.reference, notes="Approved physical count variance")
            count.status="approved"; count.approved_at=timezone.now(); count.approved_by=request.user
        elif action == "reject" and count.status == "submitted" and request.user.role in ["owner","manager"]: count.status="rejected"
        else: raise DRFValidationError("This count action is not allowed in its current state.")
        count.save(); return Response(StockCountSerializer(count).data)


class InventoryResourceAPIView(APIView):
    permission_classes = [IsAuthenticated]
    models = {"serials": (StockSerialNumber, StockSerialSerializer), "reservations": (StockReservation, StockReservationSerializer), "dispositions": (StockDisposition, StockDispositionSerializer)}
    def get(self, request, resource):
        if resource not in self.models: return Response({"detail":"Unknown inventory resource."}, status=404)
        model, serializer = self.models[resource]
        rows = model.objects.filter(business_id=request.user.business_id).select_related("warehouse", "product")
        return Response(serializer(rows, many=True).data)
    def post(self, request, resource):
        if resource not in self.models: return Response({"detail":"Unknown inventory resource."}, status=404)
        if not can_manage_inventory(request.user): return Response({"detail":"Permission denied."}, status=403)
        model, serializer_class = self.models[resource]
        warehouse = Warehouse.objects.filter(pk=request.data.get("warehouse"), business_id=request.user.business_id).first()
        product = Product.objects.filter(pk=request.data.get("product"), business_id=request.user.business_id).first()
        if not warehouse or not product: raise DRFValidationError("Invalid warehouse or product.")
        serializer = serializer_class(data=request.data); serializer.is_valid(raise_exception=True)
        if resource == "reservations":
            quantity = serializer.validated_data["quantity"]
            available = Stock.objects.filter(warehouse=warehouse, product=product).values_list("quantity", flat=True).first() or Decimal("0")
            reserved = StockReservation.objects.filter(warehouse=warehouse, product=product, status="active").aggregate(total=Sum("quantity"))["total"] or Decimal("0")
            if quantity <= 0 or quantity > available - reserved: raise DRFValidationError(f"Only {available - reserved} unreserved units are available.")
        if resource == "dispositions" and serializer.validated_data["quantity"] <= 0:
            raise DRFValidationError("Disposition quantity must be positive.")
        extras = {"business":request.user.business, "warehouse":warehouse, "product":product}
        if resource == "reservations": extras["created_by"] = request.user
        if resource == "dispositions": extras["reported_by"] = request.user
        row = serializer.save(**extras); return Response(serializer_class(row).data, status=201)


class InventoryResourceActionAPIView(APIView):
    permission_classes = [IsAuthenticated]
    @transaction.atomic
    def post(self, request, resource, pk, action):
        from django.utils import timezone
        if resource == "reservations":
            row = _inventory_object(request, StockReservation, pk)
            if not row or action not in {"release","fulfill"}: raise DRFValidationError("Invalid reservation action.")
            row.status = "released" if action == "release" else "fulfilled"; row.save(update_fields=["status"])
            return Response(StockReservationSerializer(row).data)
        row = _inventory_object(request, StockDisposition, pk)
        if not row or action not in {"approve","dispose","reject"}: raise DRFValidationError("Invalid disposition action.")
        if request.user.role not in ["owner","manager"]: return Response({"detail":"Manager approval required."}, status=403)
        if action == "approve" and row.status == "quarantined":
            record_stock_transaction(business=row.business, branch=row.warehouse.branch, warehouse=row.warehouse, product=row.product, transaction_type="damage", quantity=-row.quantity, created_by=request.user, reference=f"DISP-{row.id}", notes=row.notes or row.reason)
            row.status="approved"; row.approved_by=request.user; row.approved_at=timezone.now()
        elif action == "dispose" and row.status == "approved": row.status="disposed"
        elif action == "reject" and row.status == "quarantined": row.status="rejected"
        else: raise DRFValidationError("Action is not allowed in the current state.")
        row.save(); return Response(StockDispositionSerializer(row).data)


class InventoryInsightsAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request):
        from django.db.models import DecimalField, ExpressionWrapper, F, Sum
        from django.utils import timezone
        stocks = Stock.objects.filter(business_id=request.user.business_id).select_related("product", "warehouse")
        valuation = stocks.aggregate(total=Sum(ExpressionWrapper(F("quantity")*F("product__cost_price"), output_field=DecimalField())))["total"] or 0
        reorder = [{"product":s.product_id,"product_name":s.product.name,"warehouse":s.warehouse_id,"warehouse_name":s.warehouse.name,"quantity":str(s.quantity),"reorder_level":str(s.product.reorder_level),"suggested_quantity":str(max((s.maximum_quantity or s.product.reorder_level*2)-s.quantity, Decimal("0")))} for s in stocks if s.quantity <= s.product.reorder_level]
        ageing = [{"product_name":s.product.name,"warehouse_name":s.warehouse.name,"quantity":str(s.quantity),"age_days":(timezone.now()-s.created_at).days,"value":str(s.quantity*s.product.cost_price)} for s in stocks.order_by("created_at")]
        reservations = StockReservation.objects.filter(business_id=request.user.business_id,status="active").aggregate(total=Sum("quantity"))["total"] or 0
        return Response({"valuation":str(valuation),"reorder_suggestions":reorder,"stock_ageing":ageing,"active_reserved_quantity":str(reservations),"transfer_summary":{status:StockTransfer.objects.filter(business_id=request.user.business_id,status=status).count() for status in ["requested","approved","dispatched","in_transit","received"]}})


class StockBatchListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        batches = StockBatch.objects.filter(business_id=request.user.business_id).select_related("warehouse", "product", "variant")
        if request.user.role not in ["owner", "manager"] and request.user.branch_id:
            batches = batches.filter(warehouse__branch_id=request.user.branch_id)
        if request.query_params.get("product"):
            batches = batches.filter(product_id=request.query_params["product"])
        if request.query_params.get("expiry") == "attention":
            from datetime import timedelta
            from django.utils import timezone
            batches = batches.filter(expires_at__lte=timezone.localdate() + timedelta(days=30))
        return Response(StockBatchSerializer(batches, many=True).data)

    def post(self, request):
        if not can_manage_inventory(request.user):
            return Response({"detail": "Permission denied."}, status=403)
        warehouse = Warehouse.objects.filter(pk=request.data.get("warehouse"), business_id=request.user.business_id, is_active=True).first()
        product = Product.objects.filter(pk=request.data.get("product"), business_id=request.user.business_id, is_active=True).first()
        if not warehouse or not product:
            raise DRFValidationError("Select a valid warehouse and product in your business.")
        serializer = StockBatchSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        variant = serializer.validated_data.get("variant")
        if variant and (variant.business_id != request.user.business_id or variant.product_id != product.id):
            raise DRFValidationError({"variant": "Variant does not belong to this product."})
        quantity = serializer.validated_data["quantity"]
        if quantity <= 0:
            raise DRFValidationError({"quantity": "Batch quantity must be greater than zero."})
        stock_model = VariantStock if variant else Stock
        stock_filters = {"warehouse": warehouse, "product": product}
        if variant:
            stock_filters["variant"] = variant
        stock_quantity = stock_model.objects.filter(**stock_filters).values_list("quantity", flat=True).first() or Decimal("0")
        allocated_quantity = StockBatch.objects.filter(
            warehouse=warehouse,
            product=product,
            variant=variant,
        ).aggregate(total=Sum("quantity"))["total"] or Decimal("0")
        if allocated_quantity + quantity > stock_quantity:
            raise DRFValidationError({
                "quantity": f"Only {stock_quantity - allocated_quantity} unassigned units are in stock for this lot."
            })
        batch = serializer.save(business=request.user.business, warehouse=warehouse, product=product)
        return Response(StockBatchSerializer(batch).data, status=201)


class StockBatchDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def patch(self, request, pk):
        if not can_manage_inventory(request.user):
            return Response({"detail": "Permission denied."}, status=403)
        batch = StockBatch.objects.filter(pk=pk, business_id=request.user.business_id).first()
        if not batch:
            return Response({"detail": "Batch not found."}, status=404)
        allowed = {key: value for key, value in request.data.items() if key in {"batch_number", "quantity", "manufactured_at", "expires_at", "cost_price", "notes"}}
        serializer = StockBatchSerializer(batch, data=allowed, partial=True)
        serializer.is_valid(raise_exception=True)
        if "quantity" in serializer.validated_data:
            quantity = serializer.validated_data["quantity"]
            if quantity < 0:
                raise DRFValidationError({"quantity": "Batch quantity cannot be negative."})
            stock_model = VariantStock if batch.variant_id else Stock
            stock_filters = {"warehouse": batch.warehouse, "product": batch.product}
            if batch.variant_id:
                stock_filters["variant_id"] = batch.variant_id
            stock_quantity = stock_model.objects.filter(**stock_filters).values_list("quantity", flat=True).first() or Decimal("0")
            other_batches = StockBatch.objects.filter(
                warehouse=batch.warehouse,
                product=batch.product,
                variant_id=batch.variant_id,
            ).exclude(pk=batch.pk).aggregate(total=Sum("quantity"))["total"] or Decimal("0")
            if other_batches + quantity > stock_quantity:
                raise DRFValidationError({
                    "quantity": f"Only {stock_quantity - other_batches} units are available for this batch."
                })
        serializer.save()
        return Response(serializer.data)


class WarehouseListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        warehouses = Warehouse.objects.filter(business_id=request.user.business_id).select_related("branch")
        if request.user.role not in ["owner", "manager"] and request.user.branch_id:
            warehouses = warehouses.filter(branch_id=request.user.branch_id)
        return Response(WarehouseSerializer(warehouses, many=True).data)

    @transaction.atomic
    def post(self, request):
        if request.user.role not in ["owner", "manager"]:
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        branch = Branch.objects.filter(id=request.data.get("branch"), business_id=request.user.business_id, is_active=True).first()
        if not branch:
            raise DRFValidationError({"branch": "Select an active branch in your business."})
        serializer = WarehouseSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if serializer.validated_data.get("is_default"):
            Warehouse.objects.filter(business_id=request.user.business_id, branch=branch).update(is_default=False)
        warehouse = serializer.save(business_id=request.user.business_id, branch=branch)
        return Response(WarehouseSerializer(warehouse).data, status=status.HTTP_201_CREATED)


class WarehouseDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, pk):
        if request.user.role not in ["owner", "manager"]:
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        warehouse = Warehouse.objects.filter(id=pk, business_id=request.user.business_id).first()
        if not warehouse:
            return Response({"detail": "Warehouse not found."}, status=status.HTTP_404_NOT_FOUND)
        serializer = WarehouseSerializer(warehouse, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        branch = serializer.validated_data.get("branch", warehouse.branch)
        if branch.business_id != request.user.business_id:
            raise DRFValidationError({"branch": "Branch does not belong to your business."})
        if serializer.validated_data.get("is_default"):
            Warehouse.objects.filter(business_id=request.user.business_id, branch=branch).exclude(id=warehouse.id).update(is_default=False)
        updated = serializer.save()
        return Response(WarehouseSerializer(updated).data)


class InventoryStockListAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        warehouse_id = request.query_params.get("warehouse")
        stocks = Stock.objects.filter(business_id=request.user.business_id).select_related("product", "warehouse")
        variants = VariantStock.objects.filter(business_id=request.user.business_id).select_related("product", "variant", "warehouse")
        if request.user.role not in ["owner", "manager"] and request.user.branch_id:
            stocks = stocks.filter(branch_id=request.user.branch_id)
            variants = variants.filter(branch_id=request.user.branch_id)
        if warehouse_id:
            stocks = stocks.filter(warehouse_id=warehouse_id)
            variants = variants.filter(warehouse_id=warehouse_id)
        return Response({"products": StockSerializer(stocks, many=True).data, "variants": VariantStockSerializer(variants, many=True).data})


class InventoryAdjustmentAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        if not can_manage_inventory(request.user):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
        from products.models import Product, ProductVariant
        warehouse = Warehouse.objects.filter(id=request.data.get("warehouse"), business_id=request.user.business_id, is_active=True).first()
        if not warehouse:
            raise DRFValidationError({"warehouse": "Active warehouse not found."})
        if request.user.role == "stock_keeper" and warehouse.branch_id != request.user.branch_id:
            raise DRFValidationError({"warehouse": "You cannot adjust another branch's warehouse."})
        product = Product.objects.filter(id=request.data.get("product"), business_id=request.user.business_id, is_active=True).first()
        if not product:
            raise DRFValidationError({"product": "Active product not found."})
        variant = None
        if request.data.get("variant"):
            variant = ProductVariant.objects.filter(id=request.data["variant"], product=product, business_id=request.user.business_id, is_active=True).first()
            if not variant:
                raise DRFValidationError({"variant": "Active product variant not found."})
        try:
            stock, ledger = record_stock_transaction(
                business=request.user.business,
                branch=warehouse.branch,
                warehouse=warehouse,
                product=product,
                variant=variant,
                transaction_type="adjustment",
                quantity=request.data.get("quantity"),
                reference=request.data.get("reference"),
                notes=request.data.get("notes") or "Manual inventory adjustment",
                created_by=request.user,
            )
        except (DjangoValidationError, ValueError, TypeError) as exc:
            raise DRFValidationError({"detail": getattr(exc, "message", str(exc))})
        return Response({"stock_id": stock.id, "quantity": str(stock.quantity), "transaction_id": ledger.id}, status=status.HTTP_201_CREATED)


class POSStockAvailabilityAPIView(APIView):

    permission_classes = [
        IsAuthenticated,
    ]

    def get(self, request):

        user = request.user

        if not user.business_id:
            return Response(
                {
                    "detail": (
                        "Your account is not assigned "
                        "to a business."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not user.branch_id:
            return Response(
                {
                    "detail": (
                        "Your account is not assigned "
                        "to a branch."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        product_id = (
            request.query_params.get(
                "product"
            )
        )

        variant_id = (
            request.query_params.get(
                "variant"
            )
        )

        if not product_id:
            return Response(
                {
                    "detail": (
                        "product query parameter "
                        "is required."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            product = Product.objects.get(
                id=product_id,
                business_id=user.business_id,
                is_active=True,
            )

        except Product.DoesNotExist:
            return Response(
                {
                    "detail": (
                        "Product not found."
                    )
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        if variant_id:

            try:
                variant = (
                    ProductVariant.objects
                    .get(
                        id=variant_id,
                        product=product,
                        business_id=(
                            user.business_id
                        ),
                        is_active=True,
                    )
                )

            except ProductVariant.DoesNotExist:

                return Response(
                    {
                        "detail": (
                            "Variant not found."
                        )
                    },
                    status=(
                        status.HTTP_404_NOT_FOUND
                    ),
                )

            stock = (
                VariantStock.objects
                .filter(
                    business_id=(
                        user.business_id
                    ),
                    branch_id=(
                        user.branch_id
                    ),
                    warehouse__is_default=True,
                    product=product,
                    variant=variant,
                )
                .first()
            )

            quantity = (
                stock.quantity
                if stock
                else Decimal("0")
            )

            minimum_quantity = (
                stock.minimum_quantity
                if stock
                else Decimal("0")
            )

            return Response(
                {
                    "type": "variant",
                    "product_id": (
                        product.id
                    ),
                    "variant_id": (
                        variant.id
                    ),
                    "quantity": str(
                        quantity
                    ),
                    "minimum_quantity": str(
                        minimum_quantity
                    ),
                    "in_stock": (
                        quantity > 0
                    ),
                    "low_stock": (
                        quantity > 0
                        and
                        quantity
                        <= minimum_quantity
                    ),
                }
            )

        stock = (
            Stock.objects
            .filter(
                business_id=(
                    user.business_id
                ),
                branch_id=(
                    user.branch_id
                ),
                warehouse__is_default=True,
                product=product,
            )
            .first()
        )

        quantity = (
            stock.quantity
            if stock
            else Decimal("0")
        )

        minimum_quantity = (
            stock.minimum_quantity
            if stock
            else Decimal("0")
        )

        return Response(
            {
                "type": "product",
                "product_id": product.id,
                "variant_id": None,
                "quantity": str(
                    quantity
                ),
                "minimum_quantity": str(
                    minimum_quantity
                ),
                "in_stock": (
                    quantity > 0
                ),
                "low_stock": (
                    quantity > 0
                    and
                    quantity
                    <= minimum_quantity
                ),
            }
        )


class POSBulkStockAPIView(APIView):

    permission_classes = [
        IsAuthenticated,
    ]

    def get(self, request):

        user = request.user

        if (
            not user.business_id
            or not user.branch_id
        ):
            return Response(
                {
                    "detail": (
                        "Your account requires "
                        "a business and branch."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        product_ids_raw = (
            request.query_params.get(
                "products",
                "",
            )
        )

        if not product_ids_raw:
            return Response(
                {
                    "products": {},
                    "variants": {},
                }
            )

        try:
            product_ids = [
                int(value)
                for value in (
                    product_ids_raw
                    .split(",")
                )
                if value.strip()
            ]

        except ValueError:
            return Response(
                {
                    "detail": (
                        "products must contain "
                        "comma-separated IDs."
                    )
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        allowed_products = set(
            Product.objects
            .filter(
                business_id=(
                    user.business_id
                ),
                id__in=product_ids,
                is_active=True,
            )
            .values_list(
                "id",
                flat=True,
            )
        )

        normal_stock = (
            Stock.objects
            .filter(
                business_id=(
                    user.business_id
                ),
                branch_id=(
                    user.branch_id
                ),
                warehouse__is_default=True,
                product_id__in=(
                    allowed_products
                ),
            )
        )

        variant_stock = (
            VariantStock.objects
            .filter(
                business_id=(
                    user.business_id
                ),
                branch_id=(
                    user.branch_id
                ),
                warehouse__is_default=True,
                product_id__in=(
                    allowed_products
                ),
                variant__is_active=True,
            )
        )

        product_data = {}

        for product_id in (
            allowed_products
        ):
            product_data[str(
                product_id
            )] = {
                "quantity": "0",
                "minimum_quantity": "0",
                "in_stock": False,
                "low_stock": False,
            }

        for stock in normal_stock:

            quantity = (
                stock.quantity
            )

            minimum = (
                stock.minimum_quantity
            )

            product_data[
                str(stock.product_id)
            ] = {
                "quantity": str(
                    quantity
                ),
                "minimum_quantity": str(
                    minimum
                ),
                "in_stock": (
                    quantity > 0
                ),
                "low_stock": (
                    quantity > 0
                    and
                    quantity <= minimum
                ),
            }

        variant_data = {}

        for stock in variant_stock:

            quantity = (
                stock.quantity
            )

            minimum = (
                stock.minimum_quantity
            )

            variant_data[
                str(stock.variant_id)
            ] = {
                "product_id": (
                    stock.product_id
                ),
                "quantity": str(
                    quantity
                ),
                "minimum_quantity": str(
                    minimum
                ),
                "in_stock": (
                    quantity > 0
                ),
                "low_stock": (
                    quantity > 0
                    and
                    quantity <= minimum
                ),
            }

        return Response(
            {
                "products": (
                    product_data
                ),
                "variants": (
                    variant_data
                ),
            }
        )
