from django.urls import path

from . import views

urlpatterns = [
    path("click/initialize/", views.ClickInitializeView.as_view(), name="click-initialize"),
    path("click/prepare/", views.ClickPrepareView.as_view(), name="click-prepare"),
    path("click/complete/", views.ClickCompleteView.as_view(), name="click-complete"),
    path("<uuid:payment_id>/", views.PaymentDetailView.as_view(), name="payment-detail"),
    path("<uuid:payment_id>/refund/", views.PaymentRefundView.as_view(), name="payment-refund"),
]
