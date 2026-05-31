"""
urls.py  —  FT Viewer API routes
"""
from django.urls import path
from .views import (
    ImageUploadView, BrightnessContrastView, ResizeView,
    MixView, RegionOverlayView, ShiftView,
    WindowView, StretchView,
    DifferentiateView, IntegrateView,
    MirrorView,
    MakeEvenView, MakeOddView,
    RotateView,
    ComplexExpView,
    MultiFtView,
)

urlpatterns = [
    path("image/upload/",              ImageUploadView.as_view(),        name="image-upload"),
    path("image/brightness-contrast/", BrightnessContrastView.as_view(), name="brightness-contrast"),
    path("image/resize/",              ResizeView.as_view(),             name="image-resize"),
    path("image/mix/",                 MixView.as_view(),                name="image-mix"),
    path("image/region-overlay/",      RegionOverlayView.as_view(),      name="region-overlay"),
    path("image/shift/",               ShiftView.as_view(),              name="image-shift"),
    path("image/window/",              WindowView.as_view(),             name="image-window"),
    path("image/stretch/",             StretchView.as_view(),            name="image-stretch"),
    path("image/differentiate/",       DifferentiateView.as_view(),      name="image-differentiate"),
    path("image/integrate/",           IntegrateView.as_view(),          name="image-integrate"),
    path("image/mirror/",              MirrorView.as_view(),             name="image-mirror"),
    path("image/make-even/",           MakeEvenView.as_view(),           name="image-make-even"),
    path("image/make-odd/",            MakeOddView.as_view(),            name="image-make-odd"),
    path("image/rotate/",              RotateView.as_view(),             name="image-rotate"),
    path("image/complex-exp/",         ComplexExpView.as_view(),          name="image-complex-exp"),
    path("image/multi-ft/",            MultiFtView.as_view(),             name="image-multi-ft"),

]
