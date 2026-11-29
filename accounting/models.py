from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.signals import pre_delete
from django.dispatch import receiver


class Account(models.Model):
    TYPE_CHOICES = [
        ("asset", "Asset"),
        ("liability", "Liability"),
        ("equity", "Equity"),
        ("revenue", "Revenue"),
        ("expense", "Expense"),
    ]

    business = models.ForeignKey(
        "businesses.Business",
        on_delete=models.CASCADE,
        related_name="accounts",
    )
    code = models.CharField(max_length=20)
    name = models.CharField(max_length=150)
    account_type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    parent = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="children",
    )
    is_active = models.BooleanField(default=True)
    is_system = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(
                fields=["business", "code"],
                name="unique_business_account_code",
            ),
        ]

    def __str__(self):
        return f"{self.code} - {self.name}"

class FinancialYear(models.Model):
    business=models.ForeignKey("businesses.Business",on_delete=models.CASCADE,related_name="financial_years"); name=models.CharField(max_length=80); start_date=models.DateField(); end_date=models.DateField(); status=models.CharField(max_length=20,choices=[("open","Open"),("closed","Closed")],default="open"); created_at=models.DateTimeField(auto_now_add=True)
    class Meta: constraints=[models.UniqueConstraint(fields=["business","name"],name="unique_financial_year_business")]

class AccountingPeriod(models.Model):
    business=models.ForeignKey("businesses.Business",on_delete=models.CASCADE,related_name="accounting_periods"); financial_year=models.ForeignKey(FinancialYear,on_delete=models.CASCADE,related_name="periods"); name=models.CharField(max_length=80); start_date=models.DateField(); end_date=models.DateField(); status=models.CharField(max_length=20,choices=[("open","Open"),("locked","Locked"),("closed","Closed")],default="open"); locked_by=models.ForeignKey("accounts.User",on_delete=models.SET_NULL,null=True,blank=True); locked_at=models.DateTimeField(null=True,blank=True); closed_at=models.DateTimeField(null=True,blank=True)
    class Meta: ordering=["-start_date"]; constraints=[models.UniqueConstraint(fields=["business","start_date","end_date"],name="unique_accounting_period_business")]

class CostCentre(models.Model):
    business=models.ForeignKey("businesses.Business",on_delete=models.CASCADE,related_name="cost_centres"); code=models.CharField(max_length=30); name=models.CharField(max_length=120); branch=models.ForeignKey("businesses.Branch",on_delete=models.SET_NULL,null=True,blank=True); is_active=models.BooleanField(default=True)
    class Meta: constraints=[models.UniqueConstraint(fields=["business","code"],name="unique_cost_centre_business")]


class JournalEntry(models.Model):
    STATUS_CHOICES = [
        ("draft", "Draft"),
        ("posted", "Posted"),
        ("cancelled", "Cancelled"),
    ]
    SOURCE_CHOICES = [
        ("manual", "Manual"),
        ("sale", "Sale"),
        ("purchase", "Purchase"),
        ("payment", "Payment"),
        ("expense", "Expense"),
        ("payroll", "Payroll"),
        ("return", "Return"),
        ("adjustment", "Adjustment"),
        ("reversal", "Reversal"),
    ]

    business = models.ForeignKey("businesses.Business", on_delete=models.CASCADE, related_name="journal_entries")
    branch = models.ForeignKey("businesses.Branch", on_delete=models.PROTECT, related_name="journal_entries")
    entry_number = models.CharField(max_length=50)
    entry_date = models.DateField()
    source_type = models.CharField(max_length=20, choices=SOURCE_CHOICES, default="manual")
    source_reference = models.CharField(max_length=100, blank=True, null=True)
    description = models.TextField(blank=True, null=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="draft")
    created_by = models.ForeignKey("accounts.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="created_journal_entries")
    posted_by = models.ForeignKey("accounts.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="posted_journal_entries")
    posted_at = models.DateTimeField(null=True, blank=True)
    reversed_from = models.OneToOneField("self", on_delete=models.PROTECT, null=True, blank=True, related_name="reversal_entry")
    reversal_reason = models.TextField(blank=True)
    cost_centre = models.ForeignKey(CostCentre,on_delete=models.SET_NULL,null=True,blank=True,related_name="journal_entries")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-entry_date", "-id"]
        constraints = [models.UniqueConstraint(fields=["business", "entry_number"], name="unique_business_journal_number")]

    def __str__(self):
        return self.entry_number

    def save(self, *args, **kwargs):
        if self.pk:
            original = JournalEntry.objects.filter(pk=self.pk).first()
            if original and original.status == "posted":
                protected_fields = ["business_id", "branch_id", "entry_number", "entry_date", "source_type", "source_reference", "description", "reversed_from_id", "reversal_reason"]
                if any(getattr(original, field) != getattr(self, field) for field in protected_fields):
                    raise ValidationError("Posted journal entries cannot be edited. Create a reversal instead.")
                if self.status != "posted":
                    raise ValidationError("Posted journal status cannot be changed directly.")
            if original and original.status == "cancelled":
                raise ValidationError("Cancelled journal entries cannot be edited.")
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.status == "posted":
            raise ValidationError("Posted journal entries cannot be deleted. Create a reversal instead.")
        return super().delete(*args, **kwargs)

    @property
    def total_debit(self):
        return sum((line.debit for line in self.lines.all()), Decimal("0.00"))

    @property
    def total_credit(self):
        return sum((line.credit for line in self.lines.all()), Decimal("0.00"))


class JournalLine(models.Model):
    journal_entry = models.ForeignKey(JournalEntry, on_delete=models.CASCADE, related_name="lines")
    account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="journal_lines")
    description = models.CharField(max_length=255, blank=True, null=True)
    debit = models.DecimalField(max_digits=18, decimal_places=2, default=Decimal("0.00"))
    credit = models.DecimalField(max_digits=18, decimal_places=2, default=Decimal("0.00"))
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]

    def clean(self):
        debit = self.debit or Decimal("0.00")
        credit = self.credit or Decimal("0.00")
        if debit < 0 or credit < 0:
            raise ValidationError("Debit and credit cannot be negative.")
        if debit > 0 and credit > 0:
            raise ValidationError("A journal line cannot contain both debit and credit.")
        if debit == 0 and credit == 0:
            raise ValidationError("A journal line must contain either a debit or a credit.")
        if self.account_id and self.journal_entry_id and self.account.business_id != self.journal_entry.business_id:
            raise ValidationError("Account does not belong to the journal entry business.")

    def save(self, *args, **kwargs):
        if self.journal_entry_id and self.journal_entry.status == "posted":
            if self.pk:
                raise ValidationError("Lines of a posted journal cannot be edited.")
            raise ValidationError("Lines cannot be added to a posted journal.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        if self.journal_entry.status == "posted":
            raise ValidationError("Lines of a posted journal cannot be deleted.")
        return super().delete(*args, **kwargs)

    def __str__(self):
        return f"{self.journal_entry.entry_number} - {self.account.code}"

class BankAccount(models.Model):
    business=models.ForeignKey("businesses.Business",on_delete=models.CASCADE,related_name="bank_accounts"); branch=models.ForeignKey("businesses.Branch",on_delete=models.SET_NULL,null=True,blank=True); account=models.ForeignKey(Account,on_delete=models.PROTECT); name=models.CharField(max_length=120); bank_name=models.CharField(max_length=120); account_number=models.CharField(max_length=80); currency=models.CharField(max_length=10,default="KES"); is_active=models.BooleanField(default=True)

class BankStatementTransaction(models.Model):
    bank_account=models.ForeignKey(BankAccount,on_delete=models.CASCADE,related_name="transactions"); transaction_date=models.DateField(); reference=models.CharField(max_length=150); description=models.CharField(max_length=255,blank=True); amount=models.DecimalField(max_digits=18,decimal_places=2); matched_journal=models.ForeignKey(JournalEntry,on_delete=models.SET_NULL,null=True,blank=True); status=models.CharField(max_length=20,choices=[("unmatched","Unmatched"),("matched","Matched"),("excluded","Excluded")],default="unmatched"); imported_at=models.DateTimeField(auto_now_add=True)

class Budget(models.Model):
    business=models.ForeignKey("businesses.Business",on_delete=models.CASCADE,related_name="budgets"); financial_year=models.ForeignKey(FinancialYear,on_delete=models.CASCADE); account=models.ForeignKey(Account,on_delete=models.CASCADE); branch=models.ForeignKey("businesses.Branch",on_delete=models.SET_NULL,null=True,blank=True); cost_centre=models.ForeignKey(CostCentre,on_delete=models.SET_NULL,null=True,blank=True); amount=models.DecimalField(max_digits=18,decimal_places=2); notes=models.TextField(blank=True)

class FixedAsset(models.Model):
    business=models.ForeignKey("businesses.Business",on_delete=models.CASCADE,related_name="fixed_assets"); branch=models.ForeignKey("businesses.Branch",on_delete=models.PROTECT); name=models.CharField(max_length=150); asset_code=models.CharField(max_length=50); acquisition_date=models.DateField(); cost=models.DecimalField(max_digits=18,decimal_places=2); residual_value=models.DecimalField(max_digits=18,decimal_places=2,default=0); useful_life_months=models.PositiveIntegerField(); accumulated_depreciation=models.DecimalField(max_digits=18,decimal_places=2,default=0); status=models.CharField(max_length=20,choices=[("active","Active"),("disposed","Disposed")],default="active")
    class Meta: constraints=[models.UniqueConstraint(fields=["business","asset_code"],name="unique_fixed_asset_code_business")]

class AccountingDocument(models.Model):
    business=models.ForeignKey("businesses.Business",on_delete=models.CASCADE,related_name="accounting_documents"); branch=models.ForeignKey("businesses.Branch",on_delete=models.PROTECT); document_type=models.CharField(max_length=30,choices=[("expense","Expense"),("supplier_bill","Supplier bill"),("customer_invoice","Customer invoice"),("credit_note","Credit note"),("debit_note","Debit note"),("petty_cash","Petty cash")]); document_number=models.CharField(max_length=80); party_name=models.CharField(max_length=150,blank=True); document_date=models.DateField(); due_date=models.DateField(null=True,blank=True); amount=models.DecimalField(max_digits=18,decimal_places=2); tax_amount=models.DecimalField(max_digits=18,decimal_places=2,default=0); description=models.TextField(blank=True); status=models.CharField(max_length=20,choices=[("draft","Draft"),("approved","Approved"),("posted","Posted"),("paid","Paid"),("cancelled","Cancelled")],default="draft"); journal_entry=models.OneToOneField(JournalEntry,on_delete=models.SET_NULL,null=True,blank=True); created_by=models.ForeignKey("accounts.User",on_delete=models.PROTECT); created_at=models.DateTimeField(auto_now_add=True)
    class Meta: constraints=[models.UniqueConstraint(fields=["business","document_number"],name="unique_accounting_document_business")]

class InventoryValuationPolicy(models.Model):
    business=models.OneToOneField("businesses.Business",on_delete=models.CASCADE,related_name="inventory_valuation_policy"); method=models.CharField(max_length=20,choices=[("weighted_average","Weighted average"),("fifo","FIFO")],default="weighted_average"); loyalty_treatment=models.CharField(max_length=30,choices=[("contra_revenue","Contra revenue"),("deferred_revenue","Deferred revenue")],default="contra_revenue"); effective_date=models.DateField(); updated_at=models.DateTimeField(auto_now=True)

class AccountingAuditLog(models.Model):
    business=models.ForeignKey("businesses.Business",on_delete=models.CASCADE,related_name="accounting_audit_logs"); actor=models.ForeignKey("accounts.User",on_delete=models.SET_NULL,null=True); action=models.CharField(max_length=80); object_type=models.CharField(max_length=80); object_id=models.CharField(max_length=80,blank=True); details=models.JSONField(default=dict); created_at=models.DateTimeField(auto_now_add=True)
    class Meta: ordering=["-created_at"]


@receiver(pre_delete, sender=JournalEntry)
def protect_posted_journal_bulk_delete(sender, instance, **kwargs):
    if instance.status == "posted":
        raise ValidationError("Posted journal entries cannot be deleted. Create a reversal instead.")


@receiver(pre_delete, sender=JournalLine)
def protect_posted_journal_line_bulk_delete(sender, instance, **kwargs):
    if instance.journal_entry.status == "posted":
        origin = kwargs.get("origin")
        if isinstance(origin, JournalEntry) or getattr(origin, "model", None) is JournalEntry:
            raise ValidationError("Posted journal entries cannot be deleted. Create a reversal instead.")
        raise ValidationError("Lines of a posted journal cannot be deleted.")
