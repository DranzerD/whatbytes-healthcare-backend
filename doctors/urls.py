from django.urls import path

from .views import DoctorDetailView, DoctorListCreateView

app_name = "doctors"

urlpatterns = [
    path("", DoctorListCreateView.as_view(), name="list"),
    path("<int:pk>/", DoctorDetailView.as_view(), name="detail"),
]
