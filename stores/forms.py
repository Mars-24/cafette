from django.forms.models import BaseInlineFormSet
from django import forms
from django.forms.models import BaseInlineFormSet, inlineformset_factory
from django.utils.translation import gettext_lazy as _
from .models import *


# -------------------------------
# Inventory Movement forms
# -------------------------------
class InventoryMovementForm(forms.ModelForm):
    class Meta:
        model = InventoryMovement
        # movement_type = 'entry' or 'exit'
        fields = ["movement_type", "reason", "comment"]


class InventoryMovementItemForm(forms.ModelForm):

    def __init__(self, *args, **kwargs):
        self.organization = kwargs.pop("organization", None)
        super().__init__(*args, **kwargs)

        # Always filter product_stock by organization
        if self.organization:
            self.fields["product_stock"].queryset = ProductStock.objects.filter(
                organization=self.organization,
                product__is_active=True
            ).order_by("product__name")
        else:
            self.fields["product_stock"].queryset = ProductStock.objects.none()

    class Meta:
        model = InventoryMovementItem
        fields = ["product_stock", "quantity", "comment"]


class BaseInventoryMovementItemFormSet(BaseInlineFormSet):

    def __init__(self, *args, **kwargs):
        self.organization = kwargs.pop("organization", None)
        super().__init__(*args, **kwargs)

    # Pass organization to every form (including empty_form)
    def get_form_kwargs(self, index):
        kwargs = super().get_form_kwargs(index)
        kwargs["organization"] = self.organization
        return kwargs

    def clean(self):
        super().clean()

        seen = set()

        for form in self.forms:
            if not hasattr(form, "cleaned_data"):
                continue

            if form.cleaned_data.get("DELETE"):
                continue

            stock = form.cleaned_data.get("product_stock")

            if not stock:
                continue

            if stock in seen:
                raise forms.ValidationError(
                    _("The same product cannot be added more than once.")
                )

            seen.add(stock)


InventoryMovementItemFormSet = inlineformset_factory(
    InventoryMovement,
    InventoryMovementItem,
    form=InventoryMovementItemForm,
    formset=BaseInventoryMovementItemFormSet,
    can_delete=True,
)


# -------------------------------
# Inventory Audit views
# -------------------------------
class InventoryAuditForm(forms.ModelForm):
    class Meta:
        model = InventoryAudit
        fields = ["reason", "comment"]


class InventoryAuditItemForm(forms.ModelForm):
    class Meta:
        model = InventoryAuditItem
        fields = ["product_stock", "quantity_expected",
                  "quantity_found", "comment"]

    def __init__(self, *args, **kwargs):
        self.organization = kwargs.pop("organization", None)
        super().__init__(*args, **kwargs)

        self.fields["product_stock"].disabled = True
        self.fields["quantity_expected"].disabled = True

        if self.organization:
            self.fields["product_stock"].queryset = ProductStock.objects.filter(
                organization=self.organization, product__is_active=True
            )
        else:
            self.fields["product_stock"].queryset = ProductStock.objects.none()

    def has_changed(self):
        # Force the form to be treated as changed if it's initial (even with zeros)
        return True


class BaseInventoryAuditItemFormSet(BaseInlineFormSet):

    def __init__(self, *args, **kwargs):
        self.organization = kwargs.pop("organization", None)

        if not self.organization:
            raise ValueError("Organization must be passed.")

        parent_instance = kwargs.get("instance", None)
        print('parent_instance : ', parent_instance)

        # CREATE
        if not parent_instance:
            product_stocks = ProductStock.objects.filter(
                organization=self.organization
            ).order_by("product__name")

            kwargs["queryset"] = InventoryAuditItem.objects.none()

            initial = [
                {
                    "product_stock": ps,
                    "quantity_expected": ps.quantity,
                }
                for ps in product_stocks
            ]

            kwargs["initial"] = initial

            # THIS IS THE FIX
            self.extra = len(initial)

        # UPDATE
        else:
            kwargs["queryset"] = InventoryAuditItem.objects.filter(
                inventory_audit=parent_instance
            )
            self.extra = 0
            print('kwargs : ', kwargs)

        super().__init__(*args, **kwargs)

    def get_form_kwargs(self, index):
        kwargs = super().get_form_kwargs(index)
        kwargs["organization"] = self.organization
        return kwargs

    # <<< THE MAGIC TO SAVE INITIAL FORMS >>>
    def save(self, commit=True):
        """Save all forms, including initial forms that weren't changed."""
        saved_objs = []
        for form in self.forms:
            if form.cleaned_data and not form.cleaned_data.get("DELETE", False):
                # Use save_new for forms without PK
                if form.instance.pk is None:
                    obj = self.save_new(form, commit=commit)
                else:
                    obj = form.save(commit=commit)
                saved_objs.append(obj)
        return saved_objs


InventoryAuditItemFormSet = inlineformset_factory(
    InventoryAudit,
    InventoryAuditItem,
    form=InventoryAuditItemForm,
    formset=BaseInventoryAuditItemFormSet,
    extra=0,
    can_delete=False,
)


# -------------------------------
# Cash Closing forms
# -------------------------------
class CashClosingForm(forms.ModelForm):
    class Meta:
        model = CashClosing
        fields = ["closing_date", "comment"]


class CashClosingItemForm(forms.ModelForm):
    class Meta:
        model = CashClosingItem
        fields = ["denomination", "count"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        # Denomination should not be editable
        self.fields["denomination"].disabled = True

    def has_changed(self):
        # Force save even if count = 0
        return True


class BaseCashClosingItemFormSet(BaseInlineFormSet):
    def __init__(self, *args, **kwargs):
        kwargs.pop("organization", None)
        parent_instance = kwargs.get("instance")

        # CREATE MODE
        if not parent_instance or not parent_instance.pk:
            # Create initial rows for all denominations
            initial_data = [
                {"denomination": denom, "count": 0}
                for denom, _ in CashClosingItem.FCFA_DENOMINATIONS
            ]
            kwargs["queryset"] = CashClosingItem.objects.none()
            kwargs["initial"] = initial_data

            # Dynamically set extra so the forms actually render
            self.extra = len(initial_data)

        # UPDATE MODE
        else:
            # Ensure all denominations exist exactly once
            existing_items = CashClosingItem.objects.filter(
                cash_closing=parent_instance
            )
            existing_denoms = set(
                existing_items.values_list("denomination", flat=True)
            )

            for denom, _ in CashClosingItem.FCFA_DENOMINATIONS:
                if denom not in existing_denoms:
                    CashClosingItem.objects.create(
                        cash_closing=parent_instance,
                        denomination=denom,
                        count=0
                    )

            kwargs["queryset"] = CashClosingItem.objects.filter(
                cash_closing=parent_instance
            ).order_by("denomination")

        super().__init__(*args, **kwargs)


CashClosingItemFormSet = inlineformset_factory(
    CashClosing,
    CashClosingItem,
    form=CashClosingItemForm,
    formset=BaseCashClosingItemFormSet,
    extra=0,
    can_delete=False,
)
