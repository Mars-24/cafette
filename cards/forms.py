# forms.py
from django import forms
from .models import CardTransaction, CardAccount

class CardTransactionForm(forms.ModelForm):
    class Meta:
        model = CardTransaction
        fields = ['card_account', 'transaction_type', 'amount', 'description']
    
    def __init__(self, *args, **kwargs):
        card_account = kwargs.pop('card_account', None)
        super().__init__(*args, **kwargs)
        if card_account:
            self.fields['card_account'].initial = card_account
            self.fields['card_account'].disabled = True  # user can't change it

class CardAccountForm(forms.ModelForm):
    class Meta:
        model = CardAccount
        fields = "__all__"

    def __init__(self, *args, **kwargs):
        self.request = kwargs.pop("request", None)
        super().__init__(*args, **kwargs)

        if self.request and not self.instance.pk:
            org = self.request.user.profile.current_organization
            if org:
                self.initial["card_number"] = (
                    f"{org.card_prefix}{org.next_card_number:05d}"
                )
