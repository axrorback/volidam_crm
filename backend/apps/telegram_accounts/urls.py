from django.urls import path

from . import views

urlpatterns = [
    path("session/", views.BotSessionView.as_view(), name="bot-session"),
    path("otp/request/", views.BotOTPRequestView.as_view(), name="bot-otp-request"),
    path("otp/verify/", views.BotOTPVerifyView.as_view(), name="bot-otp-verify"),
    path("register/", views.BotRegisterView.as_view(), name="bot-register"),
]
