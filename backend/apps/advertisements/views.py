from django.db.models import F
from drf_spectacular.utils import extend_schema
from rest_framework import permissions
from rest_framework.generics import ListAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Advertisement
from .selectors import active_banners_for
from .serializers import BannerSerializer


@extend_schema(tags=["catalog"])
class CustomerBannerListView(ListAPIView):
    serializer_class = BannerSerializer
    permission_classes = [permissions.AllowAny]
    pagination_class = None
    filter_backends: list = []

    def get_queryset(self):
        user = self.request.user if self.request.user.is_authenticated else None
        return active_banners_for(user, "customer")


class BannerClickView(APIView):
    permission_classes = [permissions.AllowAny]

    @extend_schema(tags=["catalog"], request=None, responses=None)
    def post(self, request, banner_id):
        Advertisement.objects.filter(pk=banner_id).update(clicks=F("clicks") + 1)
        return Response({"ok": True})
