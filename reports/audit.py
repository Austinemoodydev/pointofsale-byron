from django.conf import settings

from .models import ReportAuditLog

SENSITIVE_AUDIT_KEYS={"password","password1","password2","token","access_token","refresh_token","jwt","authorization","cookie","secret","client_secret","api_key","apikey","smtp_password","mpesa_consumer_secret","mpesa_passkey","card_number","cvv","cvc","pin"}


def get_request_ip(request):
    if request is None:return None
    if getattr(settings,"REPORT_AUDIT_TRUST_X_FORWARDED_FOR",False):
        forwarded=request.META.get("HTTP_X_FORWARDED_FOR")
        if forwarded:return forwarded.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def get_request_user_agent(request):
    return "" if request is None else request.META.get("HTTP_USER_AGENT","")[:2000]

def sanitize_audit_value(value):
    max_length=getattr(settings,"REPORT_AUDIT_METADATA_MAX_STRING_LENGTH",2000)
    if isinstance(value,dict):return {str(key):"[REDACTED]" if str(key).lower() in SENSITIVE_AUDIT_KEYS else sanitize_audit_value(item) for key,item in value.items()}
    if isinstance(value,(list,tuple)):return [sanitize_audit_value(item) for item in value]
    if isinstance(value,str):return value[:max_length]+("...[TRUNCATED]" if len(value)>max_length else "")
    if value is None or isinstance(value,(bool,int,float)):return value
    return str(value)[:max_length]


def log_report_audit(*,action,report_type="",request=None,user=None,business=None,branch=None,obj=None,object_type="",object_id=None,metadata=None):
    if request is not None:
        user=user or getattr(request,"user",None)
        business=business or getattr(user,"business",None)
    if business is None:return None
    if obj is not None:
        object_type=object_type or obj.__class__.__name__;object_id=object_id or getattr(obj,"pk",None);branch=branch or getattr(obj,"branch",None)
    return ReportAuditLog.objects.create(business=business,user=user if getattr(user,"is_authenticated",False) else None,branch=branch,action=action,report_type=report_type or "",object_type=object_type or "",object_id=object_id,ip_address=get_request_ip(request),user_agent=get_request_user_agent(request),metadata=sanitize_audit_value(metadata or {}))
