from decimal import Decimal
from uuid import uuid4

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Q
from django.db.models import Avg, Count, F, Sum
from django.http import HttpResponse
from django.core.mail import EmailMessage
from django.utils import timezone
from reportlab.pdfgen import canvas
from io import BytesIO

from products.models import Product
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    GoodsReceipt, Purchase, PurchaseItem, PurchaseLandedCost, PurchaseRequest,
    PurchaseRequestItem, PurchaseReturn, Supplier, SupplierCreditNote,
    SupplierInvoice, SupplierPayment,
)
from .serializers import (
	PurchaseSerializer,
	PurchaseReturnSerializer,
	SupplierPaymentSerializer,
	SupplierRefundSerializer,
	SupplierSerializer,
	GoodsReceiptSerializer, PurchaseLandedCostSerializer, PurchaseRequestSerializer,
	SupplierCreditNoteSerializer, SupplierInvoiceSerializer,
	SupplierPaymentAllocationSerializer,
)
from .services import (
	calculate_purchase_totals,
	complete_purchase_return,
	create_purchase_return,
	get_supplier_balance,
	receive_purchase,
	record_supplier_payment,
	record_supplier_refund,
	approve_purchase, approve_supplier_invoice, allocate_supplier_payment,
	post_goods_receipt,
)


MANAGER_ROLES = {
	"owner",
	"manager",
}


def supplier_queryset(user):
	if not user.business_id:
		return Supplier.objects.none()

	return Supplier.objects.filter(
		business_id=user.business_id,
	)


class SupplierListCreateAPIView(APIView):
	permission_classes = [
		IsAuthenticated,
	]

	def get(self, request):
		queryset = supplier_queryset(request.user)
		search = request.query_params.get("search", "").strip()
		active = request.query_params.get("active")

		if search:
			queryset = queryset.filter(
				Q(name__icontains=search)
				| Q(phone__icontains=search)
				| Q(email__icontains=search)
				| Q(tax_number__icontains=search)
			)

		if active == "true":
			queryset = queryset.filter(is_active=True)
		elif active == "false":
			queryset = queryset.filter(is_active=False)

		serializer = SupplierSerializer(
			queryset.order_by("name"),
			many=True,
		)
		return Response(serializer.data)

	def post(self, request):
		if request.user.role not in MANAGER_ROLES:
			return Response(
				{
					"detail": (
						"Only an owner or manager can create suppliers."
					)
				},
				status=status.HTTP_403_FORBIDDEN,
			)

		if not request.user.business_id:
			raise ValidationError(
				{
					"business": (
						"Your account requires a business."
					)
				}
			)

		serializer = SupplierSerializer(data=request.data)
		serializer.is_valid(raise_exception=True)
		name = serializer.validated_data["name"]

		duplicate = Supplier.objects.filter(
			business_id=request.user.business_id,
			name__iexact=name,
		).exists()

		if duplicate:
			raise ValidationError(
				{
					"name": (
						"A supplier with this name already exists."
					)
				}
			)

		supplier = serializer.save(business=request.user.business)
		return Response(
			SupplierSerializer(supplier).data,
			status=status.HTTP_201_CREATED,
		)


class SupplierDetailAPIView(APIView):
	permission_classes = [
		IsAuthenticated,
	]

	def get_object(self, request, supplier_id):
		return (
			supplier_queryset(request.user)
			.filter(id=supplier_id)
			.first()
		)

	def get(self, request, supplier_id):
		supplier = self.get_object(request, supplier_id)

		if not supplier:
			return Response(
				{"detail": "Supplier not found."},
				status=status.HTTP_404_NOT_FOUND,
			)

		return Response(SupplierSerializer(supplier).data)

	def patch(self, request, supplier_id):
		if request.user.role not in MANAGER_ROLES:
			return Response(
				{
					"detail": (
						"Only an owner or manager can update suppliers."
					)
				},
				status=status.HTTP_403_FORBIDDEN,
			)

		supplier = self.get_object(request, supplier_id)

		if not supplier:
			return Response(
				{"detail": "Supplier not found."},
				status=status.HTTP_404_NOT_FOUND,
			)

		serializer = SupplierSerializer(
			supplier,
			data=request.data,
			partial=True,
		)
		serializer.is_valid(raise_exception=True)
		name = serializer.validated_data.get("name", supplier.name)

		duplicate = Supplier.objects.filter(
			business_id=request.user.business_id,
			name__iexact=name,
		).exclude(id=supplier.id).exists()

		if duplicate:
			raise ValidationError(
				{
					"name": (
						"Another supplier already uses this name."
					)
				}
			)

		supplier = serializer.save()
		return Response(SupplierSerializer(supplier).data)


class PurchaseListCreateAPIView(APIView):
	permission_classes = [IsAuthenticated]

	def get(self, request):
		queryset = (
			Purchase.objects.filter(business_id=request.user.business_id)
			.select_related("supplier", "branch")
			.prefetch_related("items__product")
		)
		if request.user.branch_id:
			queryset = queryset.filter(branch_id=request.user.branch_id)
		status_filter = request.query_params.get("status")
		if status_filter:
			queryset = queryset.filter(status=status_filter)
		return Response(PurchaseSerializer(queryset, many=True, context={"request": request}).data)

	@transaction.atomic
	def post(self, request):
		if request.user.role not in MANAGER_ROLES:
			return Response({"detail": "Only an owner or manager can create purchases."}, status=status.HTTP_403_FORBIDDEN)
		if not request.user.business_id:
			raise ValidationError("User has no business.")
		if not request.user.branch_id:
			raise ValidationError("User has no branch.")

		supplier = Supplier.objects.filter(
			id=request.data.get("supplier_id"),
			business_id=request.user.business_id,
			is_active=True,
		).first()
		if not supplier:
			raise ValidationError({"supplier_id": "Invalid supplier."})
		items_data = request.data.get("items") or []
		if not items_data:
			raise ValidationError({"items": "Add at least one product."})

		purchase = Purchase.objects.create(
			business=request.user.business,
			branch=request.user.branch,
			supplier=supplier,
			purchase_number="PO-" + uuid4().hex[:10].upper(),
			notes=request.data.get("notes") or "",
			created_by=request.user,
		)
		used_products = set()
		for line in items_data:
			product_id = line.get("product_id")
			if product_id in used_products:
				raise ValidationError({"items": "The same product cannot appear twice in one purchase."})
			product = Product.objects.filter(
				id=product_id,
				business_id=request.user.business_id,
				is_active=True,
			).first()
			if not product:
				raise ValidationError({"items": f"Invalid product {product_id}."})
			try:
				quantity = Decimal(str(line.get("quantity", "0")))
				cost_price = Decimal(str(line.get("cost_price", "0")))
				tax_rate = Decimal(str(line.get("tax_rate", product.tax_rate)))
			except Exception:
				raise ValidationError({"items": "Invalid quantity, cost price or tax rate."})
			if quantity <= 0:
				raise ValidationError({"items": "Quantity must be greater than zero."})
			if cost_price < 0:
				raise ValidationError({"items": "Cost price cannot be negative."})
			if tax_rate < 0 or tax_rate > 100:
				raise ValidationError({"items": "Tax rate must be between 0 and 100."})
			PurchaseItem.objects.create(purchase=purchase, product=product, quantity=quantity, cost_price=cost_price, tax_rate=tax_rate)
			used_products.add(product_id)

		calculate_purchase_totals(purchase=purchase)
		purchase.refresh_from_db()
		return Response(PurchaseSerializer(purchase, context={"request": request}).data, status=status.HTTP_201_CREATED)


class PurchaseDetailAPIView(APIView):
	permission_classes = [IsAuthenticated]

	def get(self, request, purchase_id):
		queryset = (
			Purchase.objects.filter(business_id=request.user.business_id, id=purchase_id)
			.select_related("supplier", "branch")
			.prefetch_related("items__product")
		)
		if request.user.branch_id:
			queryset = queryset.filter(branch_id=request.user.branch_id)
		purchase = queryset.first()
		if not purchase:
			return Response({"detail": "Purchase not found."}, status=status.HTTP_404_NOT_FOUND)
		return Response(PurchaseSerializer(purchase, context={"request": request}).data)


class ReceivePurchaseAPIView(APIView):
	permission_classes = [IsAuthenticated]

	def post(self, request, purchase_id):
		if request.user.role not in MANAGER_ROLES:
			return Response({"detail": "Only an owner or manager can receive purchases."}, status=status.HTTP_403_FORBIDDEN)
		purchase = Purchase.objects.filter(
			id=purchase_id,
			business_id=request.user.business_id,
		).select_related("supplier", "branch").first()
		if not purchase:
			return Response({"detail": "Purchase not found."}, status=status.HTTP_404_NOT_FOUND)
		if request.user.branch_id and purchase.branch_id != request.user.branch_id:
			return Response({"detail": "Purchase belongs to another branch."}, status=status.HTTP_403_FORBIDDEN)
		try:
			receive_purchase(purchase=purchase, received_by=request.user)
		except DjangoValidationError as exc:
			return Response({"detail": exc.messages[0]}, status=status.HTTP_400_BAD_REQUEST)
		purchase.refresh_from_db()
		return Response(PurchaseSerializer(purchase, context={"request": request}).data)


class SupplierPaymentListCreateAPIView(APIView):
	permission_classes = [IsAuthenticated]

	def get(self, request, supplier_id):
		supplier = Supplier.objects.filter(
			id=supplier_id,
			business_id=request.user.business_id,
		).first()
		if not supplier:
			return Response({"detail": "Supplier not found."}, status=status.HTTP_404_NOT_FOUND)
		queryset = SupplierPayment.objects.filter(
			business_id=request.user.business_id,
			supplier=supplier,
		).select_related("supplier", "purchase", "created_by")
		if request.user.branch_id:
			queryset = queryset.filter(branch_id=request.user.branch_id)
		return Response(SupplierPaymentSerializer(queryset, many=True).data)

	def post(self, request, supplier_id):
		if request.user.role not in MANAGER_ROLES:
			return Response({"detail": "Only an owner or manager can record supplier payments."}, status=status.HTTP_403_FORBIDDEN)
		supplier = Supplier.objects.filter(
			id=supplier_id,
			business_id=request.user.business_id,
			is_active=True,
		).first()
		if not supplier:
			return Response({"detail": "Supplier not found."}, status=status.HTTP_404_NOT_FOUND)
		if not request.user.branch_id:
			raise ValidationError({"branch": "Your account requires a branch."})

		purchase = None
		purchase_id = request.data.get("purchase_id")
		if purchase_id:
			purchase = Purchase.objects.filter(
				id=purchase_id,
				business_id=request.user.business_id,
				supplier=supplier,
				branch_id=request.user.branch_id,
			).first()
			if not purchase:
				raise ValidationError({"purchase_id": "Invalid purchase."})
		try:
			payment = record_supplier_payment(
				business=request.user.business,
				branch=request.user.branch,
				supplier=supplier,
				purchase=purchase,
				amount=request.data.get("amount"),
				payment_method=request.data.get("payment_method"),
				reference=request.data.get("reference"),
				notes=request.data.get("notes"),
				created_by=request.user,
			)
		except (DjangoValidationError, ValueError, TypeError) as exc:
			detail = exc.messages[0] if isinstance(exc, DjangoValidationError) and exc.messages else "Enter a valid payment amount."
			return Response({"detail": detail}, status=status.HTTP_400_BAD_REQUEST)
		return Response(SupplierPaymentSerializer(payment).data, status=status.HTTP_201_CREATED)


class SupplierStatementAPIView(APIView):
	permission_classes = [IsAuthenticated]

	def get(self, request, supplier_id):
		supplier = Supplier.objects.filter(
			id=supplier_id,
			business_id=request.user.business_id,
		).first()
		if not supplier:
			return Response({"detail": "Supplier not found."}, status=status.HTTP_404_NOT_FOUND)
		purchases = Purchase.objects.filter(
			business_id=request.user.business_id,
			supplier=supplier,
			status__in=["received", "invoiced", "closed"],
		)
		payments = SupplierPayment.objects.filter(
			business_id=request.user.business_id,
			supplier=supplier,
		).select_related("purchase")
		if request.user.branch_id:
			purchases = purchases.filter(branch_id=request.user.branch_id)
			payments = payments.filter(branch_id=request.user.branch_id)

		entries = []
		for purchase in purchases:
			entries.append({"date": purchase.purchase_date, "type": "purchase", "reference": purchase.purchase_number, "description": "Goods received", "debit": str(purchase.total_amount), "credit": "0.00"})
		for payment in payments:
			entries.append({"date": payment.payment_date, "type": "payment", "reference": payment.reference or (payment.purchase.purchase_number if payment.purchase else f"PAY-{payment.id}"), "description": f"Supplier payment ({payment.payment_method})", "debit": "0.00", "credit": str(payment.amount)})
		entries.sort(key=lambda entry: entry["date"])
		running_balance = Decimal("0.00")
		for entry in entries:
			running_balance += Decimal(entry["debit"]) - Decimal(entry["credit"])
			entry["running_balance"] = str(running_balance.quantize(Decimal("0.01")))

		balance = get_supplier_balance(business=request.user.business, supplier=supplier)
		return Response({
			"supplier": {"id": supplier.id, "name": supplier.name, "phone": supplier.phone, "email": supplier.email},
			"summary": {key: str(value) for key, value in balance.items()},
			"entries": entries,
		})


class PurchaseReturnListCreateAPIView(APIView):
	permission_classes = [IsAuthenticated]

	def get(self, request):
		queryset = PurchaseReturn.objects.filter(business=request.user.business).select_related("purchase", "supplier", "branch").prefetch_related("items__purchase_item__product", "refunds")
		if request.user.branch_id:
			queryset = queryset.filter(branch=request.user.branch)
		return Response(PurchaseReturnSerializer(queryset, many=True).data)

	def post(self, request):
		if request.user.role not in MANAGER_ROLES:
			return Response({"detail": "Only an owner or manager can create purchase returns."}, status=status.HTTP_403_FORBIDDEN)
		purchase = Purchase.objects.filter(id=request.data.get("purchase"), business=request.user.business).first()
		if not purchase:
			raise ValidationError({"purchase": "Invalid purchase."})
		if request.user.branch_id and purchase.branch_id != request.user.branch_id:
			raise ValidationError({"purchase": "Purchase belongs to another branch."})
		try:
			purchase_return = create_purchase_return(purchase=purchase, items=request.data.get("items", []), reason=request.data.get("reason", ""), created_by=request.user)
		except (DjangoValidationError, ValueError, TypeError) as exc:
			detail = exc.messages[0] if isinstance(exc, DjangoValidationError) and exc.messages else str(exc)
			return Response({"detail": detail}, status=status.HTTP_400_BAD_REQUEST)
		return Response(PurchaseReturnSerializer(purchase_return).data, status=status.HTTP_201_CREATED)


class CompletePurchaseReturnAPIView(APIView):
	permission_classes = [IsAuthenticated]

	def post(self, request, return_id):
		if request.user.role not in MANAGER_ROLES:
			return Response({"detail": "Only an owner or manager can complete purchase returns."}, status=status.HTTP_403_FORBIDDEN)
		purchase_return = PurchaseReturn.objects.filter(id=return_id, business=request.user.business).first()
		if not purchase_return:
			return Response({"detail": "Purchase return not found."}, status=status.HTTP_404_NOT_FOUND)
		if request.user.branch_id and purchase_return.branch_id != request.user.branch_id:
			return Response({"detail": "Purchase return belongs to another branch."}, status=status.HTTP_403_FORBIDDEN)
		try:
			purchase_return = complete_purchase_return(purchase_return=purchase_return, completed_by=request.user)
		except DjangoValidationError as exc:
			return Response({"detail": exc.messages[0]}, status=status.HTTP_400_BAD_REQUEST)
		return Response(PurchaseReturnSerializer(purchase_return).data)


class SupplierRefundCreateAPIView(APIView):
	permission_classes = [IsAuthenticated]

	def post(self, request, return_id):
		if request.user.role not in MANAGER_ROLES:
			return Response({"detail": "Only an owner or manager can record supplier refunds."}, status=status.HTTP_403_FORBIDDEN)
		purchase_return = PurchaseReturn.objects.filter(id=return_id, business=request.user.business).first()
		if not purchase_return:
			return Response({"detail": "Purchase return not found."}, status=status.HTTP_404_NOT_FOUND)
		if request.user.branch_id and purchase_return.branch_id != request.user.branch_id:
			return Response({"detail": "Purchase return belongs to another branch."}, status=status.HTTP_403_FORBIDDEN)
		try:
			refund = record_supplier_refund(purchase_return=purchase_return, amount=request.data.get("amount"), payment_method=request.data.get("payment_method"), reference=request.data.get("reference", ""), received_by=request.user)
		except (DjangoValidationError, ValueError, TypeError) as exc:
			detail = exc.messages[0] if isinstance(exc, DjangoValidationError) and exc.messages else "Enter a valid refund amount."
			return Response({"detail": detail}, status=status.HTTP_400_BAD_REQUEST)
		return Response(SupplierRefundSerializer(refund).data, status=status.HTTP_201_CREATED)


class PurchaseApproveAPIView(APIView):
	permission_classes = [IsAuthenticated]
	def post(self, request, purchase_id):
		if request.user.role not in MANAGER_ROLES: return Response({"detail": "Manager approval required."}, status=403)
		purchase = Purchase.objects.filter(id=purchase_id, business=request.user.business).first()
		if not purchase: return Response({"detail": "Purchase not found."}, status=404)
		try: purchase = approve_purchase(purchase=purchase, approved_by=request.user)
		except DjangoValidationError as exc: return Response({"detail": exc.messages[0]}, status=400)
		return Response(PurchaseSerializer(purchase, context={"request": request}).data)


class GoodsReceiptListCreateAPIView(APIView):
	permission_classes = [IsAuthenticated]
	def get(self, request, purchase_id):
		queryset = GoodsReceipt.objects.filter(purchase_id=purchase_id, purchase__business=request.user.business).prefetch_related("items__purchase_item__product")
		return Response(GoodsReceiptSerializer(queryset, many=True).data)
	def post(self, request, purchase_id):
		purchase = Purchase.objects.filter(id=purchase_id, business=request.user.business).first()
		if not purchase: return Response({"detail": "Purchase not found."}, status=404)
		try: grn = post_goods_receipt(purchase=purchase, quantities=request.data.get("quantities", {}), received_by=request.user, delivery_note_number=request.data.get("delivery_note_number", ""), notes=request.data.get("notes", ""))
		except (DjangoValidationError, ValueError) as exc: return Response({"detail": exc.messages[0] if isinstance(exc, DjangoValidationError) else str(exc)}, status=400)
		return Response(GoodsReceiptSerializer(grn).data, status=201)


class SupplierInvoiceListCreateAPIView(APIView):
	permission_classes = [IsAuthenticated]
	def get(self, request):
		queryset = SupplierInvoice.objects.filter(business=request.user.business).select_related("supplier", "purchase").prefetch_related("allocations")
		return Response(SupplierInvoiceSerializer(queryset, many=True).data)
	def post(self, request):
		purchase = Purchase.objects.filter(id=request.data.get("purchase"), business=request.user.business).select_related("supplier", "branch").first()
		if not purchase: raise ValidationError({"purchase": "Invalid purchase order."})
		data = request.data.copy(); data["purchase"] = purchase.id
		serializer = SupplierInvoiceSerializer(data=data)
		serializer.is_valid(raise_exception=True)
		invoice = serializer.save(business=request.user.business, branch=purchase.branch, supplier=purchase.supplier, created_by=request.user)
		return Response(SupplierInvoiceSerializer(invoice).data, status=201)


class SupplierInvoiceApproveAPIView(APIView):
	permission_classes = [IsAuthenticated]
	def post(self, request, invoice_id):
		if request.user.role not in MANAGER_ROLES: return Response({"detail": "Manager approval required."}, status=403)
		invoice = SupplierInvoice.objects.filter(id=invoice_id, business=request.user.business).first()
		if not invoice: return Response({"detail": "Invoice not found."}, status=404)
		try: invoice = approve_supplier_invoice(invoice=invoice, approved_by=request.user)
		except DjangoValidationError as exc: return Response({"detail": exc.messages[0]}, status=400)
		return Response(SupplierInvoiceSerializer(invoice).data)


class SupplierPaymentAllocationAPIView(APIView):
	permission_classes = [IsAuthenticated]
	def post(self, request, payment_id):
		payment = SupplierPayment.objects.filter(id=payment_id, business=request.user.business).first()
		invoice = SupplierInvoice.objects.filter(id=request.data.get("invoice"), business=request.user.business).first()
		if not payment or not invoice: return Response({"detail": "Payment or invoice not found."}, status=404)
		try: allocation = allocate_supplier_payment(payment=payment, invoice=invoice, amount=request.data.get("amount"))
		except (DjangoValidationError, ValueError, TypeError) as exc: return Response({"detail": exc.messages[0] if isinstance(exc, DjangoValidationError) else "Enter a valid allocation."}, status=400)
		return Response(SupplierPaymentAllocationSerializer(allocation).data, status=201)


class ProcurementInsightsAPIView(APIView):
	permission_classes = [IsAuthenticated]
	def get(self, request):
		business = request.user.business; today = timezone.localdate()
		invoices = SupplierInvoice.objects.filter(business=business).prefetch_related("allocations")
		ageing = {"current": Decimal("0"), "days_1_30": Decimal("0"), "days_31_60": Decimal("0"), "days_61_90": Decimal("0"), "days_90_plus": Decimal("0")}
		for invoice in invoices.exclude(status__in=["paid", "cancelled"]):
			balance = invoice.total_amount - (invoice.allocations.aggregate(v=Sum("amount"))["v"] or 0); days = max((today - (invoice.due_date or invoice.invoice_date)).days, 0)
			bucket = "current" if days == 0 else "days_1_30" if days <= 30 else "days_31_60" if days <= 60 else "days_61_90" if days <= 90 else "days_90_plus"; ageing[bucket] += balance
		performance = []
		for supplier in Supplier.objects.filter(business=business):
			orders = Purchase.objects.filter(supplier=supplier); received = orders.filter(status__in=["received", "invoiced", "closed"])
			performance.append({"supplier": supplier.id, "supplier_name": supplier.name, "orders": orders.count(), "received": received.count(), "fulfilment_rate": round(received.count() * 100 / max(orders.count(), 1), 1), "total_spend": str(received.aggregate(v=Sum("total_amount"))["v"] or 0)})
		price_history = list(PurchaseItem.objects.filter(purchase__business=business).values("product_id", "product__name", "purchase__supplier__name", "cost_price", "purchase__purchase_date").order_by("-purchase__purchase_date")[:200])
		return Response({"supplier_ageing": {k: str(v) for k,v in ageing.items()}, "supplier_performance": performance, "purchase_price_history": price_history})


class PurchaseDocumentAPIView(APIView):
	permission_classes = [IsAuthenticated]
	def get(self, request, purchase_id):
		purchase = Purchase.objects.filter(id=purchase_id, business=request.user.business).select_related("supplier", "business", "branch").prefetch_related("items__product").first()
		if not purchase: return Response({"detail": "Purchase not found."}, status=404)
		buffer = BytesIO(); pdf = canvas.Canvas(buffer); y = 800; pdf.setFont("Helvetica-Bold", 16); pdf.drawString(40, y, f"Purchase Order {purchase.purchase_number}"); y -= 30; pdf.setFont("Helvetica", 10); pdf.drawString(40, y, f"Supplier: {purchase.supplier.name}"); y -= 20; pdf.drawString(40, y, f"Branch: {purchase.branch.name}"); y -= 35
		for item in purchase.items.all(): pdf.drawString(40, y, f"{item.product.name}  {item.quantity} x {item.cost_price}  = {item.total_amount}"); y -= 18
		pdf.setFont("Helvetica-Bold", 11); pdf.drawString(40, y-10, f"Total: {purchase.total_amount}"); pdf.save(); buffer.seek(0)
		response = HttpResponse(buffer.read(), content_type="application/pdf"); response["Content-Disposition"] = f'attachment; filename="{purchase.purchase_number}.pdf"'; return response
	def post(self, request, purchase_id):
		purchase = Purchase.objects.filter(id=purchase_id, business=request.user.business).select_related("supplier").first()
		if not purchase or not purchase.supplier.email: return Response({"detail": "Supplier email is not available."}, status=400)
		EmailMessage(subject=f"Purchase Order {purchase.purchase_number}", body=request.data.get("message") or "Please find our purchase order in DukaOS.", to=[purchase.supplier.email]).send()
		purchase.sent_at = timezone.now(); purchase.save(update_fields=["sent_at", "updated_at"]); return Response({"sent": True, "sent_at": purchase.sent_at})


class PurchaseRequestListCreateAPIView(APIView):
	permission_classes = [IsAuthenticated]
	def get(self, request):
		return Response(PurchaseRequestSerializer(PurchaseRequest.objects.filter(business=request.user.business).prefetch_related("items__product"), many=True).data)
	@transaction.atomic
	def post(self, request):
		items = request.data.get("items") or []
		if not items: raise ValidationError({"items": "Add at least one requested product."})
		purchase_request = PurchaseRequest.objects.create(business=request.user.business, branch=request.user.branch, request_number="PR-" + uuid4().hex[:10].upper(), reason=request.data.get("reason", ""), requested_by=request.user, status="submitted")
		for line in items:
			product = Product.objects.filter(id=line.get("product"), business=request.user.business).first()
			if not product: raise ValidationError({"items": "Invalid product."})
			PurchaseRequestItem.objects.create(purchase_request=purchase_request, product=product, quantity=line.get("quantity"), estimated_cost=line.get("estimated_cost", 0))
		return Response(PurchaseRequestSerializer(purchase_request).data, status=201)
	def patch(self, request):
		if request.user.role not in MANAGER_ROLES: return Response({"detail": "Manager approval required."}, status=403)
		purchase_request = PurchaseRequest.objects.filter(id=request.data.get("id"), business=request.user.business).first()
		if not purchase_request: return Response({"detail": "Purchase request not found."}, status=404)
		action = request.data.get("action")
		if action not in {"approve", "reject", "cancel"}: raise ValidationError({"action": "Invalid action."})
		purchase_request.status = {"approve": "approved", "reject": "rejected", "cancel": "cancelled"}[action]
		if action == "approve": purchase_request.approved_by = request.user
		purchase_request.save(update_fields=["status", "approved_by", "updated_at"]); return Response(PurchaseRequestSerializer(purchase_request).data)


class ProcurementResourceAPIView(APIView):
	permission_classes = [IsAuthenticated]
	def get(self, request, resource):
		mapping = {"credit-notes": (SupplierCreditNote, SupplierCreditNoteSerializer), "landed-costs": (PurchaseLandedCost, PurchaseLandedCostSerializer)}
		if resource not in mapping: return Response(status=404)
		model, serializer = mapping[resource]; queryset = model.objects.filter(**({"supplier__business": request.user.business} if resource == "credit-notes" else {"purchase__business": request.user.business}))
		return Response(serializer(queryset, many=True).data)
	def post(self, request, resource):
		mapping = {"credit-notes": SupplierCreditNoteSerializer, "landed-costs": PurchaseLandedCostSerializer}
		serializer_class = mapping.get(resource)
		if not serializer_class: return Response(status=404)
		serializer = serializer_class(data=request.data); serializer.is_valid(raise_exception=True); instance = serializer.save(); return Response(serializer_class(instance).data, status=201)


class ReorderToPurchaseAPIView(APIView):
	permission_classes = [IsAuthenticated]
	@transaction.atomic
	def post(self, request):
		from inventory.models import Stock
		supplier = Supplier.objects.filter(id=request.data.get("supplier"), business=request.user.business, is_active=True).first()
		if not supplier: raise ValidationError({"supplier": "Select an active supplier."})
		stocks = Stock.objects.filter(business=request.user.business, warehouse__branch=request.user.branch, product__track_stock=True, product__is_active=True).select_related("product")
		low = [stock for stock in stocks if stock.quantity <= stock.product.reorder_level]
		if not low: return Response({"detail": "No reorder suggestions are currently available."}, status=400)
		purchase = Purchase.objects.create(business=request.user.business, branch=request.user.branch, supplier=supplier, purchase_number="PO-" + uuid4().hex[:10].upper(), notes="Automatically created from reorder suggestions.", created_by=request.user)
		for stock in low:
			quantity = max(stock.product.reorder_quantity, stock.product.reorder_level * 2 - stock.quantity)
			PurchaseItem.objects.create(purchase=purchase, product=stock.product, quantity=quantity, cost_price=stock.product.cost_price, tax_rate=stock.product.tax_rate)
		calculate_purchase_totals(purchase=purchase); return Response(PurchaseSerializer(purchase, context={"request": request}).data, status=201)
