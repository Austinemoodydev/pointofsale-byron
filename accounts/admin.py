from django import forms
from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import User
from businesses.models import Branch
class UserAdminForm(forms.ModelForm):

    class Meta:
        model = User
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        business = self.instance.business

        if business:
            self.fields["branch"].queryset = Branch.objects.filter(
                business=business
            )
        else:
            self.fields["branch"].queryset = Branch.objects.none()
@admin.register(User)
class CustomUserAdmin(UserAdmin):
    form = UserAdminForm
    list_display = (
        "username",
        "email",
        "phone",
        "business",
        "branch",
        "role",
        "is_active",
    )

    list_filter = (
        "role",
        "is_active",
        "business",
        "branch",
    )

    search_fields = (
        "username",
        "email",
        "phone",
    )

    fieldsets = UserAdmin.fieldsets + (
        (
            "DukaOS Information",
            {
                "fields": (
                    "phone",
                    "business",
                    "branch",
                    "role",
                    "pin",
                )
            },
        ),
    )

    add_fieldsets = UserAdmin.add_fieldsets + (
        (
            "DukaOS Information",
            {
                "fields": (
                    "phone",
                    "business",
                    "branch",
                    "role",
                    "pin",
                )
            },
        ),
    )