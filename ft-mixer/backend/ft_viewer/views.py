"""
views.py  —  Django REST API for the FT Mixer (Part A)
All views are thin: validate, delegate to image_signal.py, respond.
"""

import json
import threading
from django.http import JsonResponse
from django.views import View
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator

from .image_signal import (
    process_image, process_brightness_contrast, process_resize,
    mix_images, get_region_overlay, apply_shift,
    apply_window, apply_window_conv, apply_stretch,
    apply_differentiate, apply_integrate,
    apply_mirror,
    apply_make_even, apply_make_odd,
    apply_rotate,
    apply_complex_exp,
    apply_multi_ft,
)


@method_decorator(csrf_exempt, name="dispatch")
class BaseAPIView(View):
    def json_body(self, request) -> dict:
        try:
            return json.loads(request.body)
        except (json.JSONDecodeError, UnicodeDecodeError):
            return {}

    def error(self, message: str, status: int = 400) -> JsonResponse:
        return JsonResponse({"error": message}, status=status)


class ImageUploadView(BaseAPIView):
    def post(self, request):
        data = self.json_body(request)
        b64 = data.get("image")
        if not b64:
            return self.error("Missing 'image' field.")
        try:
            result = process_image(b64)
            return JsonResponse(result)
        except Exception as exc:
            return self.error(f"Processing failed: {exc}", status=500)


class BrightnessContrastView(BaseAPIView):
    def post(self, request):
        data = self.json_body(request)
        b64 = data.get("image")
        brightness = float(data.get("brightness", 0.0))
        contrast = float(data.get("contrast", 1.0))
        if not b64:
            return self.error("Missing 'image' field.")
        try:
            result = process_brightness_contrast(b64, brightness, contrast)
            return JsonResponse({"image": result})
        except Exception as exc:
            return self.error(f"Processing failed: {exc}", status=500)


class ResizeView(BaseAPIView):
    def post(self, request):
        data = self.json_body(request)
        images = data.get("images", [])
        policy = data.get("policy", "smallest")
        fixed_w = data.get("fixedWidth")
        fixed_h = data.get("fixedHeight")
        keep_ar = bool(data.get("keepAspectRatio", False))
        if not images:
            return self.error("No images provided.")
        if policy == "fixed" and (not fixed_w or not fixed_h):
            return self.error("fixedWidth and fixedHeight required for fixed policy.")
        try:
            results = process_resize(images, policy, fixed_w, fixed_h, keep_ar)
            return JsonResponse({"images": results})
        except Exception as exc:
            return self.error(f"Resize failed: {exc}", status=500)


class MixView(BaseAPIView):
    """
    POST /api/image/mix/
    Body: {
      "images":             ["<b64>", ...],        # 1-4 images
      "weightsA":           [wa1, wa2, wa3, wa4],  # magnitude (or real) weights  0-100
      "weightsB":           [wb1, wb2, wb3, wb4],  # phase (or imaginary) weights  0-100
      "mode":               "magnitude_phase" | "real_imaginary",
      "regionPercent":      float,                 # 0-100, inner rectangle size
      "regionTypes":        ["inner"|"outer", ...],
      "simulateBottleneck": bool
    }
    Returns: { "result": "<b64 PNG>" }
    """
    def post(self, request):
        data = self.json_body(request)
        images       = data.get("images", [])
        weights_a    = data.get("weightsA", [])
        weights_b    = data.get("weightsB", [])
        mode         = data.get("mode", "magnitude_phase")
        regions      = data.get("regions", [])
        region_types = data.get("regionTypes", ["inner"] * len(images))
        simulate     = bool(data.get("simulateBottleneck", False))

        if not images:
            return self.error("No images provided.")
        n = len(images)
        if len(weights_a) != n: weights_a = [50.0] * n
        if len(weights_b) != n: weights_b = [50.0] * n
        if len(region_types) != n: region_types = ["inner"] * n
        default_region = {"cx": 0.5, "cy": 0.5, "w": 0.5, "h": 0.5}
        if len(regions) != n: regions = [default_region] * n

        try:
            result = mix_images(
                b64_images=images,
                weights_a=[float(w) for w in weights_a],
                weights_b=[float(w) for w in weights_b],
                mode=mode,
                regions=regions,
                region_types=region_types,
                simulate_bottleneck=simulate,
            )
            return JsonResponse({"result": result})
        except Exception as exc:
            return self.error(f"Mix failed: {exc}", status=500)


class RegionOverlayView(BaseAPIView):
    """
    POST /api/image/region-overlay/
    Body: {
      "image": "<b64>",
      "component": "magnitude"|"phase"|"real"|"imaginary",
      "regionPercentW": float,
      "regionPercentH": float,
      "regionType": "inner"|"outer"
    }
    Returns: { "image": "<b64 PNG with overlay>" }
    """
    def post(self, request):
        data = self.json_body(request)
        b64             = data.get("image")
        component       = data.get("component", "magnitude")
        region_pct_w    = float(data.get("regionPercentW", 50))
        region_pct_h    = float(data.get("regionPercentH", 50))
        cx              = float(data.get("cx", 0.5))
        cy              = float(data.get("cy", 0.5))
        region_type     = data.get("regionType", "inner")

        if not b64:
            return self.error("Missing 'image' field.")
        try:
            result = get_region_overlay(b64, component, region_pct_w, region_pct_h, cx, cy, region_type)
            return JsonResponse({"image": result})
        except Exception as exc:
            return self.error(f"Overlay failed: {exc}", status=500)


class ShiftView(BaseAPIView):
    """
    POST /api/image/shift/
    Body: {
      "image":   "<b64>",
      "shiftX":  int,        # pixels right (negative = left)
      "shiftY":  int,        # pixels down  (negative = up)
      "cyclic":  bool,       # wrap-around shift
      "flip":    bool,       # flip both axes before shifting
      "fill":    "black" | "white" | "mirror",
      "targets": { "spatial": bool, "ft": bool }
    }
    Returns:
      { "spatial"?: "<b64>", "ft_magnitude"?: "<b64>", ... }
    """
    def post(self, request):
        data    = self.json_body(request)
        b64     = data.get("image")
        if not b64:
            return self.error("Missing 'image' field.")
        shift_x = int(data.get("shiftX", 0))
        shift_y = int(data.get("shiftY", 0))
        cyclic  = bool(data.get("cyclic", True))
        flip    = bool(data.get("flip",   False))
        fill    = str(data.get("fill",    "black"))
        targets = data.get("targets", {"spatial": True, "ft": False})
        try:
            result = apply_shift(b64, shift_x, shift_y, cyclic, flip, fill, targets)
            return JsonResponse(result)
        except Exception as exc:
            return self.error(f"Shift failed: {exc}", status=500)


class WindowView(BaseAPIView):
    """
    POST /api/image/window/
    Body (single-window mode):
      {
        "mode":        "single",                           // default
        "image":       "<b64>",
        "window_type": "rectangular"|"gaussian"|"hamming"|"hanning",
        "params":      { "win_height": 0-100, "win_width": 0-100,
                         "sigma_y": 0-100, "sigma_x": 0-100 },
        "targets":     { "spatial": bool, "ft": bool }
      }
    Body (sliding-window convolution mode):
      {
        "mode":          "conv",
        "image":         "<b64>",
        "window_type":   "rectangular"|"hanning"|"hamming"|"gaussian"|"blackman"|"bartlett",
        "kernel_height": int,       // kernel height in pixels (default 15)
        "kernel_width":  int,       // kernel width  in pixels (default 15)
        "overlap_pct":   float,     // overlap % between positions (0-95, default 50)
        "params":        { ... },   // per-type extra params (gaussian: sigma_y, sigma_x)
        "targets":       { "spatial": bool, "ft": bool }
      }
    Returns: { "spatial", "window_image"|"kernel_image",
               "ft_magnitude", "ft_phase", "ft_real", "ft_imaginary" }
    """
    def post(self, request):
        data        = self.json_body(request)
        b64         = data.get("image")
        mode        = str(data.get("mode", "single"))
        window_type = str(data.get("window_type", "hanning"))
        params      = data.get("params", {})
        targets     = data.get("targets", {"spatial": True, "ft": False})
        if not b64:
            return self.error("Missing 'image' field.")
        try:
            if mode == "conv":
                kernel_h   = int(data.get("kernel_height", 15))
                kernel_w   = int(data.get("kernel_width",  15))
                overlap_pct = float(data.get("overlap_pct", 50.0))
                result = apply_window_conv(
                    b64, window_type,
                    kernel_height=kernel_h,
                    kernel_width=kernel_w,
                    overlap_pct=overlap_pct,
                    params=params,
                    targets=targets,
                )
            else:
                result = apply_window(b64, window_type, params, targets)
            return JsonResponse(result)
        except Exception as exc:
            return self.error(f"Window failed: {exc}", status=500)



class StretchView(BaseAPIView):
    """
    POST /api/image/stretch/
    Body: {
      "image":    "<b64>",
      "factorX":  float,   // horizontal scale factor (>0, can be fractional)
      "factorY":  float,   // vertical scale factor
      "targets":  { "spatial": bool, "ft": bool }
    }
    Returns: {
      "spatial":      "<b64>",
      "ft_magnitude": "<b64>",
      "ft_phase":     "<b64>",
      "ft_real":      "<b64>",
      "ft_imaginary": "<b64>"
    }
    """
    def post(self, request):
        data     = self.json_body(request)
        b64      = data.get("image")
        factor_x = float(data.get("factorX", 1.0))
        factor_y = float(data.get("factorY", 1.0))
        targets  = data.get("targets", {"spatial": True, "ft": False})
        if not b64:
            return self.error("Missing 'image' field.")
        try:
            result = apply_stretch(b64, factor_x, factor_y, targets)
            return JsonResponse(result)
        except Exception as exc:
            return self.error(f"Stretch failed: {exc}", status=500)


class DifferentiateView(BaseAPIView):
    """
    POST /api/image/differentiate/
    Body: {
      "image":   "<b64>",
      "axes":    "x" | "y" | "xy",
      "targets": { "spatial": bool, "ft": bool }
    }
    Returns: { "spatial": "<b64>", "ft_magnitude": ..., "ft_phase": ..., ... }
    """
    def post(self, request):
        data    = self.json_body(request)
        b64     = data.get("image")
        axes    = str(data.get("axes", "xy"))
        targets = data.get("targets", {"spatial": True, "ft": False})
        if not b64:
            return self.error("Missing 'image' field.")
        if axes not in ("x", "y", "xy"):
            return self.error("axes must be 'x', 'y', or 'xy'.")
        try:
            result = apply_differentiate(b64, axes, targets)
            return JsonResponse(result)
        except Exception as exc:
            return self.error(f"Differentiate failed: {exc}", status=500)


class IntegrateView(BaseAPIView):
    """
    POST /api/image/integrate/
    Body: {
      "image":   "<b64>",
      "axes":    "x" | "y" | "xy",
      "targets": { "spatial": bool, "ft": bool }
    }
    Returns: { "spatial": "<b64>", "ft_magnitude": ..., "ft_phase": ..., ... }
    """
    def post(self, request):
        data    = self.json_body(request)
        b64     = data.get("image")
        axes    = str(data.get("axes", "xy"))
        targets = data.get("targets", {"spatial": True, "ft": False})
        if not b64:
            return self.error("Missing 'image' field.")
        if axes not in ("x", "y", "xy"):
            return self.error("axes must be 'x', 'y', or 'xy'.")
        try:
            result = apply_integrate(b64, axes, targets)
            return JsonResponse(result)
        except Exception as exc:
            return self.error(f"Integrate failed: {exc}", status=500)


class MirrorView(BaseAPIView):
    """
    POST /api/image/mirror/
    Body: {
      "image":     "<b64>",
      "axis":      "x" | "y" | "origin",
      "duplicate": bool,
      "targets":   { "spatial": bool, "ft": bool }
    }
    Returns: { "spatial": "<b64>", "ft_magnitude": ..., ... }
    """
    def post(self, request):
        data = self.json_body(request)
        b64  = data.get("image")
        if not b64:
            return self.error("Missing 'image' field.")
        try:
            result = apply_mirror(
                b64_image=b64,
                axis=data.get('axis', 'y'),
                duplicate=bool(data.get('duplicate', False)),
                targets=data.get('targets', {"spatial": True, "ft": False}),
            )
            return JsonResponse(result)
        except Exception as exc:
            return self.error(f"Mirror failed: {exc}", status=500)


class MakeEvenView(BaseAPIView):
    """
    POST /api/image/make-even/
    Body: { "image": "<b64>", "targets": { "spatial": bool, "ft": bool } }
    Returns: { "spatial": "<b64>", "ft_magnitude": ..., ... }
    """
    def post(self, request):
        data = self.json_body(request)
        b64  = data.get("image")
        if not b64:
            return self.error("Missing 'image' field.")
        try:
            result = apply_make_even(
                b64_image=b64,
                targets=data.get('targets', {"spatial": True, "ft": False}),
            )
            return JsonResponse(result)
        except Exception as exc:
            return self.error(f"Make-even failed: {exc}", status=500)


class MakeOddView(BaseAPIView):
    """
    POST /api/image/make-odd/
    Body: { "image": "<b64>", "targets": { "spatial": bool, "ft": bool } }
    Returns: { "spatial": "<b64>", "ft_magnitude": ..., ... }
    """
    def post(self, request):
        data = self.json_body(request)
        b64  = data.get("image")
        if not b64:
            return self.error("Missing 'image' field.")
        try:
            result = apply_make_odd(
                b64_image=b64,
                targets=data.get('targets', {"spatial": True, "ft": False}),
            )
            return JsonResponse(result)
        except Exception as exc:
            return self.error(f"Make-odd failed: {exc}", status=500)
        
class RotateView(BaseAPIView):
    """
    POST /api/image/rotate/
    Body: {
      "image":   "<b64>",
      "angle":   int,        // degrees 0-360
      "expand":  bool,       // enlarge canvas to fit
      "targets": { "spatial": bool, "ft": bool }
    }
    Returns: { "spatial": "<b64>", "ft_magnitude": ..., ... }
    """
    def post(self, request):
        data = self.json_body(request)
        b64  = data.get("image")
        if not b64:
            return self.error("Missing 'image' field.")
        try:
            result = apply_rotate(
                b64_image=b64,
                angle=int(data.get('angle', 0)),
                expand=bool(data.get('expand', False)),
                targets=data.get('targets', {"spatial": True, "ft": False}),
            )
            return JsonResponse(result)
        except Exception as exc:
            return self.error(f"Rotate failed: {exc}", status=500)        
        

class ComplexExpView(BaseAPIView):
    """
    POST /api/image/complex-exp/
    Body: {
      "image":     "<b64>",
      "magnitude": float,
      "freqX":     int,
      "freqY":     int,
      "targets":   { "spatial": bool, "ft": bool }
    }
    Returns: { "spatial": "<b64>", "ft_magnitude": ..., ... }
    """
    def post(self, request):
        data = self.json_body(request)
        b64  = data.get("image")
        if not b64:
            return self.error("Missing 'image' field.")
        try:
            result = apply_complex_exp(
                b64_image=b64,
                magnitude=data.get('magnitude', 1.0),
                freq_x=data.get('freqX', 0),
                freq_y=data.get('freqY', 0),
                targets=data.get('targets', {'spatial': True, 'ft': False}),
            )
            return JsonResponse(result)
        except Exception as exc:
            return self.error(f"Complex-exp failed: {exc}", status=500)


class MultiFtView(BaseAPIView):
    """
    POST /api/image/multi-ft/
    Body: { "image": "<b64>", "n": int }
    Returns: {
      "is_spatial":    bool,
      "image":         "<b64 PNG>" | null,
      "ft_magnitude":  "<b64 PNG>" | null,
      ...
    }
    """
    def post(self, request):
        data = self.json_body(request)
        b64  = data.get("image")
        if not b64:
            return self.error("Missing 'image' field.")
        n = int(data.get("n", 1))
        if n < 0:
            return self.error("n must be a non-negative integer.")
        try:
            result = apply_multi_ft(b64, n)
            return JsonResponse(result)
        except Exception as exc:
            return self.error(f"Multi-FT failed: {exc}", status=500)