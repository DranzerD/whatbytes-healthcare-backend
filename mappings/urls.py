from django.urls import path

from .views import MappingDetailView, MappingListCreateView

app_name = "mappings"

urlpatterns = [
    path("", MappingListCreateView.as_view(), name="list"),
    path("<int:pk>/", MappingDetailView.as_view(), name="detail"),
]
