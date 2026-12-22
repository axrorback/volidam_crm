from django.urls import path

from . import views

urlpatterns = [
    path("click/initialize/", views.ClickInitializeView.as_view(), name="click-initialize"),
    path("<uuid:payment_id>/", views.PaymentDetailView.as_view(), name="payment-detail"),
    path("<uuid:payment_id>/refund/", views.PaymentRefundView.as_view(), name="payment-refund"),
]
