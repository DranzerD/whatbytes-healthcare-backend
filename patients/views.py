from rest_framework.generics import ListCreateAPIView

from config.api import ResourceDetailView

from .models import Patient
from .serializers import PatientSerializer


class PatientScope:
    queryset = Patient.objects.all()
    serializer_class = PatientSerializer

    def get_queryset(self):
        return super().get_queryset().filter(created_by=self.request.user)


class PatientListCreateView(PatientScope, ListCreateAPIView):
    def perform_create(self, serializer):
        serializer.save(created_by=self.request.user)


class PatientDetailView(PatientScope, ResourceDetailView):
    pass
