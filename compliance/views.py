from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from .models import EtimsCredential, EtimsInvoice
from .serializers import EtimsCredentialSerializer, EtimsInvoiceSerializer
from .services import EtimsClient
from .tasks import send_etims_invoice_task

MANAGERS = {"owner", "manager"}
class EtimsConfigurationAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request):
        config = EtimsCredential.objects.filter(business=request.user.business).first()
        return Response(EtimsCredentialSerializer(config).data if config else {"kra_pin": request.user.business.kra_pin or "", "branch_id":"00", "device_serial":"", "environment":"sandbox", "integration_type":"oscu", "enabled":False, "auto_submit":True, "require_customer_pin":False, "credentials_configured":False})
    def put(self, request):
        if request.user.role not in MANAGERS: return Response({"detail":"Manager permission required."}, status=403)
        config = EtimsCredential.objects.filter(business=request.user.business).first(); serializer = EtimsCredentialSerializer(config, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True); serializer.save(business=request.user.business); return Response(EtimsCredentialSerializer(serializer.instance).data)

class EtimsTestAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def post(self, request):
        if request.user.role not in MANAGERS: return Response({"detail":"Manager permission required."}, status=403)
        config = EtimsCredential.objects.filter(business=request.user.business).first()
        if not config: return Response({"detail":"Configure eTIMS first."}, status=400)
        try: result = EtimsClient(request.user.business).test_connection(); success = True
        except Exception as exc: result = {"detail": str(exc)}; success = False
        config.last_tested_at = timezone.now(); config.last_test_successful = success; config.save(update_fields=["last_tested_at","last_test_successful","updated_at"])
        return Response({"success":success,"response":result}, status=200 if success else 400)

class EtimsDocumentListAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def get(self, request): return Response(EtimsInvoiceSerializer(EtimsInvoice.objects.filter(business=request.user.business).select_related("sale","sale_return")[:500], many=True).data)

class EtimsDocumentRetryAPIView(APIView):
    permission_classes = [IsAuthenticated]
    def post(self, request, document_id):
        document = EtimsInvoice.objects.filter(id=document_id, business=request.user.business).first()
        if not document: return Response({"detail":"eTIMS document not found."}, status=404)
        if document.status == "acknowledged": return Response(EtimsInvoiceSerializer(document).data)
        send_etims_invoice_task.delay(document.id); document.status = "pending"; document.save(update_fields=["status"])
        return Response(EtimsInvoiceSerializer(document).data, status=202)
