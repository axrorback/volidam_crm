from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("conversations", views.ConversationViewSet, basename="support-conversation")
router.register("operator/conversations", views.OperatorConversationViewSet, basename="support-operator")

urlpatterns = [
    path("messages/<int:message_id>/attachment/", views.MessageAttachmentView.as_view(), name="support-attachment"),
    *router.urls,
]
