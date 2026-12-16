from rest_framework.generics import ListCreateAPIView
from rest_framework.permissions import IsAuthenticated

from config.api import ResourceDetailView

from .models import Doctor
from .permissions import IsDoctorOwnerOrReadOnly
from .serializers import DoctorSerializer


class DoctorListCreateView(ListCreateAPIView):
    queryset = Doctor.objects.all()
    serializer_class = DoctorSerializer

    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)


class DoctorDetailView(ResourceDetailView):
    queryset = Doctor.objects.all()
    serializer_class = DoctorSerializer
    permission_classes = (IsAuthenticated, IsDoctorOwnerOrReadOnly)
