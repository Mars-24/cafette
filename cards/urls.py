from django.urls import path
from .views import *

urlpatterns = [
    path('', cards_dashboard, name='cards-dashboard'),
    path('reports/', cards_dashboard, name='cards-reports'),
    path('analytics/', cards_analytics, name='cards-analytics'),
    path('generic-qr-scan/', GenericQRScanView.as_view(), name='generic-qr-scan'),

    # CardAccount URLs
    path('card-account/my-account/', my_card_account, name='my-card-account'),
    path('card-account/accounts/', card_accounts, name='card-accounts'),
    path('card-account/accounts/<uuid:pk>/detail/', card_account_detail, name='card-account-detail-alt'),
    path('card-account/list/', CardAccountListView.as_view(), name='card-account-list'),
    path('card-account/create/', CardAccountCreateView.as_view(), name='card-account-create'),
    path('card-account/<uuid:pk>/detail/', CardAccountDetailView.as_view(), name='card-account-detail'),
    path('card-account/<uuid:pk>/update/', CardAccountUpdateView.as_view(), name='card-account-update'),
    path('card-account/<uuid:pk>/rotate-qr/', RotateCardQRView.as_view(), name='card-qr-rotate'),
    path('card-account/<uuid:pk>/data-export/', ExportCardDataView.as_view(), name='card-account-data-export'),
    path('card-account/<uuid:pk>/normalization/', normalize_card_balance_view, name='card-account-normalize'),
    path('card-account/<uuid:pk>/analytics/', card_account_analytics, name='card-account-analytics'),
    path('card-account/<uuid:organization_id>/cards/export/', export_organization_cards, name='export-organization-cards'),
    path('card-account/generate/', generate_profile_card_accounts, name='card-account-generate'),
    path('card-account/regenerate/card-files', regenerate_card_files, name='card-files-regenerate'),
    path('card-account/regenerate/card-file/<uuid:pk>/', regenerate_card_file, name='card-file-regenerate'),
    path('card-account/export-overdrawn/', export_overdrawn_cards, name='overdrawn-cards-export'),
    path('card-account/export-student/', export_student_cards, name='student-cards-export'),
    path('card-account/export-cards/<str:qr_version>/', export_cards_by_qr_version, name='export-cards-by-qr-version'),
    path('card-account/rotate-export/', rotate_and_export_reprintable_cards_view, name='rotate-and-export-cards'),
    path('card-account/export-rotated-cards/', export_rotated_cards_view, name='export-rotated-cards'),
    path('card-account/export-normalizable-cards/', export_normalizable_cards, name='export-normalizable-cards'),
    
    # CardRecharge URLs
    path('card-recharge/recharges/', card_recharges, name='card-recharges'),
    path('card-recharge/list/', CardRechargeListView.as_view(), name='card-recharge-list'),
    path('card-recharge/create/', CardRechargeCreateView.as_view(), name='card-recharge-create'),
    path('card-recharge/<uuid:pk>/detail/', CardRechargeDetailView.as_view(), name='card-recharge-detail'),
    path('card-recharge/<uuid:pk>/update/', CardRechargeUpdateView.as_view(), name='card-recharge-update'),
    path('card-recharge/analytics/', card_recharge_analytics, name='card-recharge-analytics'),
    path('card-recharge/cancel/<str:identifier>/', cancel_card_recharge, name='card-recharge-cancel'),
    path('card-recharge/as-parent/', recharge_as_parent, name='recharge-as-parent'),
    path('point-of-recharge/', point_of_recharge, name='point-of-recharge'),
    path('rotate-cards-qr/', rotate_cards_qr, name='rotate-cards-qr'),
    
    # CardDebit URLs
    path('card-debit/list/', CardDebitListView.as_view(), name='card-debit-list'),
    path('card-debit/create/', CardDebitCreateView.as_view(), name='card-debit-create'),
    path('card-debit/<uuid:pk>/detail/', CardDebitDetailView.as_view(), name='card-debit-detail'),
    path('card-debit/<uuid:pk>/update/', CardDebitUpdateView.as_view(), name='card-debit-update'),
    path('point-of-debit/', point_of_debit, name='point-of-debit'),
    
    # CardSnapshot URLs
    path('card-snapshot/list/', CardSnapshotListView.as_view(), name='card-snapshot-list'),
    path('card-snapshot/create/', CardSnapshotCreateView.as_view(), name='card-snapshot-create'),
    path('card-snapshot/<uuid:pk>/detail/', CardSnapshotDetailView.as_view(), name='card-snapshot-detail'),
    path('card-snapshot/<uuid:pk>/update/', CardSnapshotUpdateView.as_view(), name='card-snapshot-update'),
    
    # CardPurchase URLs
    path('card-purchase/purchases/', card_purchases, name='card-purchases'),
    path('card-purchase/list/', CardPurchaseListView.as_view(), name='card-purchase-list'),
    path('card-purchase/<uuid:pk>/detail/', CardPurchaseDetailView.as_view(), name='card-purchase-detail'),
    path('card-purchase/analytics/', card_purchase_analytics, name='card-purchase-analytics'),

    # CardTransaction URLs
    path('card-transaction/transactions/', card_transactions, name='card-transactions'),
    path('card-transaction/list/', CardTransactionListView.as_view(), name='card-transaction-list'),
    path('card-transaction/<uuid:pk>/detail/', CardTransactionDetailView.as_view(), name='card-transaction-detail'),
    path('card-transaction/analytics/', card_transaction_analytics, name='card-transaction-analytics'),
    
    # Mobile Payment URLs (CashPay/SEMOA)
    path('cashpay/payment-create/v1/', create_cashpay_recharge, name='cashpay-payment-create'),
    path('cashpay/payment/status/<str:identifier>/', cashpay_payment_status, name='cashpay-payment-status'),
    path('cashpay/payment/batch/verify/',verify_cashpay_payments,name='cashpay-payment-batch-verify'),
    path('cashpay/payment/verify/<str:identifier>/',verify_cashpay_payment,name='cashpay-payment-verify'),
    path('cashpay/callback/', cashpay_callback, name='cashpay-callback'),
    path('cashpay/corismoney/validate-otp/', validate_corismoney_otp, name='cashpay-corismoney-otp-validate'),

    # FedaPay Payment URLs
    path('fedapay/payment-create/', create_fedapay_recharge, name='fedapay-payment-create'),
    path('fedapay/payment/status/<str:identifier>/', fedapay_payment_status, name='fedapay-payment-status'),
    path('fedapay/callback/', fedapay_callback, name='fedapay-callback'),
    path('fedapay/webhook/', fedapay_webhook, name='fedapay-webhook'),
    path('fedapay/transactions/verify/', verify_feda_transactions, name='fedapay-transactions-verify'),
    path('fedapay/transactions/verify/<uuid:pk>/', verify_feda_transaction, name='fedapay-transaction-verify'),
    path('verify-feda-and-export-data/', verify_feda_and_export_data, name='verify-feda-and-export-data'),

    ]
