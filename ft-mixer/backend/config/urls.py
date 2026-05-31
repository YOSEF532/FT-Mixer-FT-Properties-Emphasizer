from django.urls import path, include

urlpatterns = [
    path("api/", include("ft_viewer.urls")),
]
