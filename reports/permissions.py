from rest_framework.exceptions import PermissionDenied, ValidationError

from businesses.models import Branch


REPORT_ACCESS_MATRIX = {
    "owner": {"*"},
    "admin": {"*"},
    "manager": {"executive", "sales", "products", "staff", "returns", "inventory", "purchases", "customers", "profitability"},
    "accountant": {"executive", "sales", "products", "returns", "inventory", "purchases", "customers", "profitability"},
    "cashier": {"sales", "returns"},
}
SENSITIVE_REPORTS = {"executive", "profitability", "customers", "purchases"}
FINANCIAL_ACTIONS = {"export", "schedule", "deliver"}


def normalize_role(value):
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip().lower()
    for attribute in ("slug", "code", "name", "title"):
        role_value = getattr(value, attribute, None)
        if role_value:
            return str(role_value).strip().lower()
    return str(value).strip().lower()


def get_user_role(user):
    if getattr(user, "is_superuser", False):
        return "owner"
    role = normalize_role(getattr(user, "role", None))
    aliases = {
        "super admin": "owner", "superadmin": "owner", "business owner": "owner", "business_owner": "owner",
        "administrator": "admin", "branch manager": "manager", "branch_manager": "manager",
        "accounts": "accountant", "accounting": "accountant", "sales cashier": "cashier", "pos cashier": "cashier",
    }
    return aliases.get(role, role)


def get_user_business(user):
    business = getattr(user, "business", None)
    if not business:
        raise PermissionDenied("Your account is not linked to a business.")
    return business


def user_has_branch(user, branch):
    if getattr(user, "is_superuser", False):
        return True
    business = get_user_business(user)
    if branch.business_id != business.id:
        return False
    primary = getattr(user, "branch", None)
    if primary and primary.id == branch.id:
        return True
    manager = getattr(user, "branches", None)
    if manager is not None:
        try:
            return manager.filter(pk=branch.pk, business=business).exists()
        except (AttributeError, TypeError):
            pass
    return False


def role_can_access_all_branches(role):
    return role in {"owner", "admin"}


def ensure_report_permission(user, report_type, action="view"):
    if not getattr(user, "is_authenticated", False):
        raise PermissionDenied("Authentication is required.")
    role = get_user_role(user)
    allowed = REPORT_ACCESS_MATRIX.get(role, set())
    if "*" not in allowed and report_type not in allowed:
        raise PermissionDenied("You do not have permission to access this report.")
    if role == "cashier" and action in FINANCIAL_ACTIONS:
        raise PermissionDenied("Cashiers cannot perform this report action.")
    return role


def resolve_permitted_report_branch(request, *, requested_branch_id=None, report_type="sales", action="view"):
    user = request.user
    role = ensure_report_permission(user, report_type, action)
    business = get_user_business(user)
    if role_can_access_all_branches(role):
        if not requested_branch_id:
            return None
        branch = Branch.objects.filter(pk=requested_branch_id, business=business).first()
        if not branch:
            raise ValidationError({"branch": "Invalid branch for this business."})
        return branch
    primary = getattr(user, "branch", None)
    if requested_branch_id:
        branch = Branch.objects.filter(pk=requested_branch_id, business=business).first()
        if not branch:
            raise ValidationError({"branch": "Invalid branch."})
        if not user_has_branch(user, branch):
            raise PermissionDenied("You cannot access reports for this branch.")
        return branch
    if primary:
        if primary.business_id != business.id:
            raise PermissionDenied("Your assigned branch does not belong to your business.")
        return primary
    manager = getattr(user, "branches", None)
    if manager is not None:
        try:
            branches = manager.filter(business=business)
            if branches.count() == 1:
                return branches.first()
            if branches.count() > 1:
                raise ValidationError({"branch": "Select one of your assigned branches."})
        except AttributeError:
            pass
    raise PermissionDenied("Your account has no report branch assignment.")


def enforce_object_business(user, obj):
    business = get_user_business(user)
    object_business_id = getattr(obj, "business_id", None)
    if object_business_id and object_business_id != business.id:
        raise PermissionDenied("You cannot access this resource.")
    return obj


class ReportAccessMixin:
    report_type = None
    report_action = "view"

    def enforce_report_access(self, request, *, report_type=None, action=None, branch_id=None):
        resolved_type = report_type or self.report_type
        if not resolved_type:
            raise RuntimeError("report_type is required.")
        return resolve_permitted_report_branch(
            request, requested_branch_id=branch_id, report_type=resolved_type, action=action or self.report_action,
        )
