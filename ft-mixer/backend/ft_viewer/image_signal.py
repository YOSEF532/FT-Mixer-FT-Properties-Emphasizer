import numpy as np
from PIL import Image
import io
import base64
import time
from scipy.ndimage import zoom as scipy_zoom
from scipy.signal import fftconvolve
<<<<<<< Updated upstream


# ── Encode / decode helpers ────────────────────────────────────────────────────

def _decode_b64_rgb(b64_str: str) -> np.ndarray:
    if "," in b64_str:
        b64_str = b64_str.split(",", 1)[1]
    raw = base64.b64decode(b64_str)
    img = Image.open(io.BytesIO(raw)).convert("RGB")
    return np.array(img, dtype=np.float32) / 255.0


def _decode_b64_gray(b64_str: str) -> np.ndarray:
    if "," in b64_str:
        b64_str = b64_str.split(",", 1)[1]
    raw = base64.b64decode(b64_str)
    img = Image.open(io.BytesIO(raw)).convert("L")
    return np.array(img, dtype=np.float32) / 255.0


def _decode_b64(b64_str: str) -> np.ndarray:
    return _decode_b64_gray(b64_str)


def _encode_b64_rgb(arr: np.ndarray) -> str:
    arr = np.clip(arr, 0.0, 1.0)
    img = Image.fromarray((arr * 255).astype(np.uint8), mode="RGB")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def _encode_b64_gray(arr: np.ndarray) -> str:
    arr = np.clip(arr, 0.0, 1.0)
    img = Image.fromarray((arr * 255).astype(np.uint8), mode="L")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def _encode_b64(arr: np.ndarray) -> str:
    return _encode_b64_gray(arr)


def _rgb_to_luminance(rgb: np.ndarray) -> np.ndarray:
    return (0.299 * rgb[..., 0] +
            0.587 * rgb[..., 1] +
            0.114 * rgb[..., 2]).astype(np.float32)


def _normalize(arr: np.ndarray) -> np.ndarray:
    lo, hi = arr.min(), arr.max()
    if hi == lo:
        return np.zeros_like(arr)
    return (arr - lo) / (hi - lo)


# ── Core FFT helpers ───────────────────────────────────────────────────────────

def compute_fft(image_array: np.ndarray) -> np.ndarray:
    """FFT2 with DC shifted to centre. Returns complex array."""
    fft_raw = np.fft.fft2(image_array)
    return np.fft.fftshift(fft_raw)


def get_component(fft_array: np.ndarray, component: str) -> np.ndarray:
    """Extract and normalise one visualisable component from a centred complex FFT."""
    component = component.lower().strip()
    if component == "magnitude":
        raw = np.log1p(np.abs(fft_array))
    elif component == "phase":
        raw = np.angle(fft_array)
    elif component == "real":
        raw = np.sign(fft_array.real) * np.log1p(np.abs(fft_array.real))

    elif component in ("imaginary", "imag"):
        raw = np.sign(fft_array.imag) * np.log1p(np.abs(fft_array.imag))
    else:
        raise ValueError(f"Unknown component '{component}'.")
    return _normalize(raw).astype(np.float32)

def _fft_to_images(fft: np.ndarray) -> dict:
    """Render all four components of a centred complex FFT to base64 PNGs."""
    return {
        "ft_magnitude": _encode_b64_gray(get_component(fft, "magnitude")),
        "ft_phase":     _encode_b64_gray(get_component(fft, "phase")),
        "ft_real":      _encode_b64_gray(get_component(fft, "real")),
        "ft_imaginary": _encode_b64_gray(get_component(fft, "imaginary")),
    }


# ── DSP: spatial shift on a 2-D signal ────────────────────────────────────────

def _spatial_shift(gray: np.ndarray, shift_x: int, shift_y: int,
                   cyclic: bool, fill: str) -> np.ndarray:
    """
    Shift a 2-D grayscale array by (shift_x cols right, shift_y rows down).

    cyclic=True  → np.roll (wraps, equivalent to circular convolution in DFT)
    cyclic=False → linear shift; vacated region filled with 'black'|'white'|'mirror'
                   implemented via zero-padding so the linear shift is exact and
                   no energy from the other side aliases in.
    """
    H, W = gray.shape

    if cyclic:
        out = np.roll(gray, shift=shift_y, axis=0)
        out = np.roll(out,  shift=shift_x, axis=1)
        return out

    # --- non-cyclic: paste into zero/white/mirror canvas ---
    if fill == "white":
        out = np.ones((H, W), dtype=np.float32)
    elif fill == "mirror":
        py, px = abs(shift_y), abs(shift_x)
        padded = np.pad(gray, ((py, py), (px, px)), mode="reflect")
        y0 = py - shift_y
        x0 = px - shift_x
        return padded[y0: y0 + H, x0: x0 + W].astype(np.float32)
    else:  # black
        out = np.zeros((H, W), dtype=np.float32)

    src_y0 = max(0, -shift_y); src_y1 = min(H, H - shift_y)
    src_x0 = max(0, -shift_x); src_x1 = min(W, W - shift_x)
    dst_y0 = max(0,  shift_y); dst_y1 = min(H, H + shift_y)
    dst_x0 = max(0,  shift_x); dst_x1 = min(W, W + shift_x)
    if src_y1 > src_y0 and src_x1 > src_x0:
        out[dst_y0:dst_y1, dst_x0:dst_x1] = gray[src_y0:src_y1, src_x0:src_x1]
    return out


def _rgb_spatial_shift(rgb: np.ndarray, shift_x: int, shift_y: int,
                        cyclic: bool, fill: str) -> np.ndarray:
    """Apply _spatial_shift independently to each RGB channel."""
    return np.stack(
        [_spatial_shift(rgb[..., c], shift_x, shift_y, cyclic, fill)
         for c in range(rgb.shape[2])],
        axis=-1,
    ).astype(np.float32)


# ── DSP: FT-domain shift — the Fourier Shift Theorem ─────────────────────────

def _ft_domain_shift(gray: np.ndarray, shift_x: int, shift_y: int,
                     cyclic: bool) -> tuple[np.ndarray, np.ndarray]:
    """
    Apply a shift in the Fourier domain using the Shift Theorem.

    For a real signal x[n,m] of size H×W, shifting by (dx, dy) samples is
    equivalent to multiplying its DFT by the linear phase ramp:

        F_shifted(u,v) = F(u,v) · e^{-j2π(u·dx/W + v·dy/H)}

    where u ∈ [0..W-1], v ∈ [0..H-1] in standard (unshifted) DFT indexing.

    cyclic=True  → exact application of the theorem (DFT is inherently periodic).
    cyclic=False → zero-pad to (H + 2|dy|) × (W + 2|dx|) before the FFT so the
                   shift does not alias, then crop the IFFT output back to H×W.
                   This implements a linear (non-periodic) shift without spatial
                   domain manipulation.

    Returns (shifted_gray [H,W], modified_fft_centred [H,W] complex)
    The returned fft is always H×W (centred) so all downstream visualisers work.
    """
    H, W = gray.shape

    if cyclic:
        # --- exact cyclic shift via phase ramp ---
        fft_centred = compute_fft(gray)            # DC at centre
        fft_std     = np.fft.ifftshift(fft_centred) # DC back to corner for indexing

        # Frequency axes in standard (unshifted) DFT order: 0,1,…,W-1
        u = np.fft.fftfreq(W, d=1.0) * W   # = [0,1,…,W//2,-W//2+1,…,-1]
        v = np.fft.fftfreq(H, d=1.0) * H
        uu, vv = np.meshgrid(u, v)          # (H, W) grids

        # Phase ramp: multiply F(u,v) by e^{-j2π(u·dx/W + v·dy/H)}
        ramp = np.exp(-1j * 2 * np.pi * (uu * shift_x / W + vv * shift_y / H))
        fft_shifted_std = fft_std * ramp

        # IFFT → real spatial output (imaginary part is numerical noise)
        spatial = np.fft.ifft2(fft_shifted_std).real.astype(np.float32)
        fft_shifted_centred = np.fft.fftshift(fft_shifted_std)
        return spatial, fft_shifted_centred

    else:
        # --- non-cyclic: zero-pad → shift theorem → crop ---
        py, px = abs(shift_y), abs(shift_x)
        Hp, Wp = H + 2 * py, W + 2 * px

        # Embed original signal at the centre of the padded array
        padded = np.zeros((Hp, Wp), dtype=np.float32)
        padded[py: py + H, px: px + W] = gray

        fft_pad_std = np.fft.fft2(padded)

        u = np.fft.fftfreq(Wp, d=1.0) * Wp
        v = np.fft.fftfreq(Hp, d=1.0) * Hp
        uu, vv = np.meshgrid(u, v)

        ramp = np.exp(-1j * 2 * np.pi * (uu * shift_x / Wp + vv * shift_y / Hp))
        fft_shifted_pad = fft_pad_std * ramp

        shifted_padded = np.fft.ifft2(fft_shifted_pad).real

        # Crop the result: the shifted signal sits at (py + shift_y, px + shift_x)
        # in the padded frame. We want to extract exactly H×W starting there,
        # clamped so we never read outside the padded array.
        crop_y = py + shift_y
        crop_x = px + shift_x
        crop_y = max(0, min(Hp - H, crop_y))
        crop_x = max(0, min(Wp - W, crop_x))
        spatial = shifted_padded[crop_y: crop_y + H, crop_x: crop_x + W].astype(np.float32)

        # Compute the centred FFT of the cropped spatial result for display
        fft_shifted_centred = compute_fft(spatial)
        return spatial, fft_shifted_centred


# ── DSP: FT-domain flip — time-reversal theorem ───────────────────────────────

def _ft_domain_flip(gray: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """
    Flip (time-reversal) applied in the Fourier domain.

    numpy's flip maps index n → H-1-n (not n → -n mod H), so the exact
    DFT relationship is:

        F{flip(x)}(u,v) = F*(u,v) · e^{-j2π(u(W-1)/W + v(H-1)/H)}

    i.e. complex conjugate PLUS a one-sample linear phase correction that
    accounts for the index offset of 1.  Pure conjugation (classic time-
    reversal theorem) only holds for periodic/circular signals where
    n → -n mod N coincides with n → N-1-n — which requires N=1, trivially.

    Returns (flipped_gray [H,W], modified_fft_centred [H,W] complex)
    """
    H, W = gray.shape
    fft_centred = compute_fft(gray)

    # Build the one-sample phase correction in centred frequency coordinates
    u = np.fft.fftshift(np.fft.fftfreq(W) * W)   # centred: [-W/2 .. W/2-1]
    v = np.fft.fftshift(np.fft.fftfreq(H) * H)
    uu, vv = np.meshgrid(u, v)
    phase_corr = np.exp(-1j * 2 * np.pi * (uu * (W - 1) / W + vv * (H - 1) / H))

    fft_flipped = np.conj(fft_centred) * phase_corr
    spatial     = np.fft.ifft2(np.fft.ifftshift(fft_flipped)).real.astype(np.float32)
    return spatial, fft_flipped


# ── Main apply_shift entry point ───────────────────────────────────────────────

def apply_shift(
    b64_image: str,
    shift_x: int,
    shift_y: int,
    cyclic: bool = True,
    flip: bool = False,
    fill: str = "black",
    targets: dict | None = None,
) -> dict:
    """
    Apply shift (and optional flip) to an image, in the spatial or FT domain.

    targets = { "spatial": bool, "ft": bool }

    ┌─────────────────────┬──────────────────────────────┬──────────────────────────────────┐
    │ Operation           │ Image Result (Spatial)        │ Fourier Result (Frequency)       │
    ├─────────────────────┼──────────────────────────────┼──────────────────────────────────┤
    │ "spatial" target    │ Object moves                  │ No change in Magnitude;          │
    │ (Translate Image)   │ (up/down/left/right)          │ Phase rotates                    │
    ├─────────────────────┼──────────────────────────────┼──────────────────────────────────┤
    │ "ft" target         │ Image covered by a periodic   │ Center of the FT moves away      │
    │ (Translate Spectrum)│ "texture" or "bars"           │ from the origin                  │
    └─────────────────────┴──────────────────────────────┴──────────────────────────────────┘

    "spatial" target — Translate Image
    ────────────────────────────────────
    Shift/flip the pixel array directly (object moves in spatial domain).
    FT result: magnitude is UNCHANGED (shift theorem guarantees this for cyclic
    shifts); only the phase rotates by the linear ramp e^{-j2π(u·dx/W + v·dy/H)}.
    The ft_magnitude output therefore shows the original spectrum magnitude,
    and ft_phase shows the phase with the linear ramp applied.

    "ft" target — Translate Spectrum
    ──────────────────────────────────
    Shift the spectrum centre away from the origin by multiplying the spatial
    signal by a complex exponential (modulation theorem, dual of the shift
    theorem).  Spatially this produces a periodic sinusoidal "texture" or
    "bars" overlaid on the image.  In the frequency domain the FT centre (DC)
    moves away from the origin by (shift_x, shift_y) bins.

    Flip:  apply the time-reversal theorem in the FT domain:
               F_out(u,v) = F*_in(u,v)   [complex conjugate]

    When both "spatial" and "ft" are selected, both pipelines run independently
    and their outputs are merged (spatial-domain result takes the 'spatial' key,
    FT-domain result takes the 'ft_*' keys).

    Returns dict with keys (whichever were requested):
        spatial       : base64 RGB PNG of the output spatial image
        ft_magnitude  : base64 gray PNG of log-magnitude of output FT
        ft_phase      : base64 gray PNG of phase of output FT
        ft_real       : base64 gray PNG of real part of output FT
        ft_imaginary  : base64 gray PNG of imaginary part of output FT
    """
    if targets is None:
        targets = {"spatial": True, "ft": False}

    rgb  = _decode_b64_rgb(b64_image)
    gray = _rgb_to_luminance(rgb)
    H, W = gray.shape


    result: dict = {}

    # ── "spatial" target: Translate Image ─────────────────────────────────────
    # Behaviour per table:
    #   • Spatial  → object moves (up/down/left/right)
    #   • Fourier  → magnitude UNCHANGED, phase rotates
    #
    # Implementation: shift pixels directly, then reconstruct the FT components
    # so that ft_magnitude shows the ORIGINAL magnitude (invariant to shift) and
    # ft_phase shows the original phase PLUS the linear phase ramp that encodes
    # the spatial displacement.
    if targets.get("spatial", False):
        rgb_shifted = rgb
        if flip:
            rgb_shifted = np.flip(rgb_shifted, axis=(0, 1)).copy()

        rgb_shifted = _rgb_spatial_shift(rgb_shifted, shift_x, shift_y, cyclic, fill)
        result["spatial"] = _encode_b64_rgb(rgb_shifted)

        if not targets.get("ft", False):
            # Magnitude is invariant to a cyclic shift; reconstruct explicitly so
            # that the magnitude display is bit-for-bit identical to the original.
            fft_original = compute_fft(gray)
            original_magnitude = np.abs(fft_original)

            # Build the linear phase ramp in centred frequency coordinates
            # φ(u,v) = −2π(u·dx/W + v·dy/H)
            u = np.fft.fftshift(np.fft.fftfreq(W)) * W   # centred freq axes
            v = np.fft.fftshift(np.fft.fftfreq(H)) * H
            uu, vv = np.meshgrid(u, v)
            phase_ramp = -2.0 * np.pi * (uu * shift_x / W + vv * shift_y / H)

            # Rotated phase = original phase + ramp
            original_phase = np.angle(fft_original)
            rotated_phase  = original_phase + phase_ramp

            # Rebuild complex FFT from (unchanged) magnitude and (rotated) phase
            fft_shifted_reconstructed = original_magnitude * np.exp(1j * rotated_phase)

            result.update(_fft_to_images(fft_shifted_reconstructed))

    # ── "ft" target: Translate Spectrum ───────────────────────────────────────
    # Behaviour per table:
    #   • Spatial  → image covered by a periodic "texture" or "bars"
    #   • Fourier  → centre of the FT moves away from the origin
    #
    # Implementation: multiply the spatial signal by a complex sinusoid
    # (modulation / dual-shift theorem).  This shifts the entire spectrum by
    # (shift_x, shift_y) bins, moving the DC centre away from the origin.
    # The IFFT of this modulated spectrum produces a cosine-modulated version
    # of the original image — visible as periodic "bars" or "texture".
    if targets.get("ft", False):
        g = gray.copy()

        # Optional flip via time-reversal theorem before modulation
        if flip:
            g, _ = _ft_domain_flip(g)

        # Multiply spatial signal by complex exponential to shift the spectrum
        # f_mod[n,m] = f[n,m] · e^{j2π(shift_x·m/W + shift_y·n/H)}
        # DFT of f_mod is F(u − shift_x, v − shift_y): spectrum centre shifts away
        n = np.arange(H)
        m = np.arange(W)
        mm, nn = np.meshgrid(m, n)
        modulation = np.exp(1j * 2.0 * np.pi * (shift_x * mm / W + shift_y * nn / H))
        g_modulated = g.astype(np.complex128) * modulation

        # Spatial result: real part of the modulated signal, normalised for display
        spatial_bars = _normalize(g_modulated.real).astype(np.float32)
        spatial_rgb  = np.stack([spatial_bars] * 3, axis=-1)

        # Frequency result: FFT of the modulated signal — DC has moved off-centre
        fft_modulated = compute_fft(g_modulated)

        result.update(_fft_to_images(fft_modulated))

        # Write 'spatial' only when the spatial-domain path was NOT also requested
        if not targets.get("spatial", False):
            result["spatial"] = _encode_b64_rgb(spatial_rgb)

    return result


# ── Existing functions (unchanged) ────────────────────────────────────────────

def resize(image_array: np.ndarray, target_size: tuple, keep_aspect_ratio: bool = False) -> np.ndarray:
    tw, th = target_size
    is_rgb = image_array.ndim == 3
    mode   = "RGB" if is_rgb else "L"
    pil_img = Image.fromarray((np.clip(image_array, 0, 1) * 255).astype(np.uint8), mode=mode)
    if keep_aspect_ratio:
        # Scale to fit within (tw, th) while maintaining aspect ratio — works for
        # both upscaling (fit to largest) and downscaling (fit to smallest).
        # thumbnail() only ever shrinks, so we compute the scale manually instead.
        src_w, src_h = pil_img.size
        scale = min(tw / src_w, th / src_h)
        new_w = max(1, round(src_w * scale))
        new_h = max(1, round(src_h * scale))
        pil_img = pil_img.resize((new_w, new_h), Image.LANCZOS)
        # Zero-pad to exact target dimensions so all images share the same shape
        canvas = Image.new(mode, (tw, th), 0)
        canvas.paste(pil_img, ((tw - new_w) // 2, (th - new_h) // 2))
        pil_img = canvas
    else:
        pil_img = pil_img.resize((tw, th), Image.LANCZOS)
    return np.array(pil_img, dtype=np.float32) / 255.0


def unify_sizes(images: list, policy: str = "smallest", fixed_size=None, keep_aspect_ratio: bool = False) -> list:
    if not images:
        return []
    shapes = [img.shape for img in images]
    if policy == "smallest":
        target_h = min(s[0] for s in shapes)
        target_w = min(s[1] for s in shapes)
    elif policy == "largest":
        target_h = max(s[0] for s in shapes)
        target_w = max(s[1] for s in shapes)
    elif policy == "fixed":
        if fixed_size is None:
            raise ValueError("fixed_size must be provided when policy='fixed'.")
        target_w, target_h = fixed_size
    else:
        raise ValueError(f"Unknown resize policy '{policy}'.")
    return [resize(img, (target_w, target_h), keep_aspect_ratio=keep_aspect_ratio) for img in images]


def apply_brightness_contrast(image_array: np.ndarray, brightness: float = 0.0, contrast: float = 1.0) -> np.ndarray:
    adjusted = contrast * image_array + brightness
    return np.clip(adjusted, 0.0,   1.0).astype(np.float32)


def _make_region_mask(shape: tuple, region_percent_w: float, region_percent_h: float,
                      region_type: str,
                      cx_norm: float = 0.5, cy_norm: float = 0.5) -> np.ndarray:
    H, W = shape
    cx = int(cx_norm * W)
    cy = int(cy_norm * H)
    half_x = max(1, int(W * region_percent_w / 200))
    half_y = max(1, int(H * region_percent_h / 200))
    mask = np.zeros((H, W), dtype=bool)
    y0 = max(0, cy - half_y)
    y1 = min(H, cy + half_y)
    x0 = max(0, cx - half_x)
    x1 = min(W, cx + half_x)
    mask[y0:y1, x0:x1] = True
    if region_type == "outer":
        mask = ~mask
    return mask


def mix_images(
    b64_images: list,
    weights_a: list,
    weights_b: list,
    mode: str,
    regions: list,          # per-image dicts: {cx: 0-1, cy: 0-1, size: 0-1}
    region_types: list,
    simulate_bottleneck: bool = False,
) -> str:
    if simulate_bottleneck:
        time.sleep(10)

    rgb_ffts = []
    shape = None
    for b64 in b64_images:
        rgb = _decode_b64_rgb(b64)
        if shape is None:
            shape = rgb.shape[:2]
=======
from abc import ABC, abstractmethod
from typing import Optional


# ═══════════════════════════════════════════════════════════
#  UTILITY CLASSES  (unchanged)
# ═══════════════════════════════════════════════════════════

class ImageCodec:
    @staticmethod
    def decode_rgb(b64_str: str) -> np.ndarray:
        if "," in b64_str:
            b64_str = b64_str.split(",", 1)[1]
        raw = base64.b64decode(b64_str)
        img = Image.open(io.BytesIO(raw)).convert("RGB")
        return np.array(img, dtype=np.float32) / 255.0

    @staticmethod
    def decode_gray(b64_str: str) -> np.ndarray:
        if "," in b64_str:
            b64_str = b64_str.split(",", 1)[1]
        raw = base64.b64decode(b64_str)
        img = Image.open(io.BytesIO(raw)).convert("L")
        return np.array(img, dtype=np.float32) / 255.0

    @staticmethod
    def decode(b64_str: str) -> np.ndarray:
        return ImageCodec.decode_gray(b64_str)

    @staticmethod
    def encode_rgb(arr: np.ndarray) -> str:
        arr = np.clip(arr, 0.0, 1.0)
        img = Image.fromarray((arr * 255).astype(np.uint8), mode="RGB")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()

    @staticmethod
    def encode_gray(arr: np.ndarray) -> str:
        arr = np.clip(arr, 0.0, 1.0)
        img = Image.fromarray((arr * 255).astype(np.uint8), mode="L")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()

    @staticmethod
    def encode(arr: np.ndarray) -> str:
        return ImageCodec.encode_gray(arr)


class ImageUtils:
    @staticmethod
    def rgb_to_luminance(rgb: np.ndarray) -> np.ndarray:
        return (
            0.299 * rgb[..., 0]
            + 0.587 * rgb[..., 1]
            + 0.114 * rgb[..., 2]
        ).astype(np.float32)

    @staticmethod
    def normalize(arr: np.ndarray) -> np.ndarray:
        lo, hi = arr.min(), arr.max()
        if hi == lo:
            return np.zeros_like(arr)
        return (arr - lo) / (hi - lo)

    @staticmethod
    def freq_axes_centred(H: int, W: int):
        u = np.fft.fftshift(np.fft.fftfreq(W)) * W
        v = np.fft.fftshift(np.fft.fftfreq(H)) * H
        return np.meshgrid(u, v)


class FFTProcessor:
    @staticmethod
    def compute(image_array: np.ndarray) -> np.ndarray:
        return np.fft.fftshift(np.fft.fft2(image_array))

    @staticmethod
    def get_component(fft_array: np.ndarray, component: str) -> np.ndarray:
        component = component.lower().strip()
        if component == "magnitude":
            raw = np.log1p(np.abs(fft_array))
        elif component == "phase":
            raw = np.angle(fft_array)
        elif component == "real":
            raw = np.sign(fft_array.real) * np.log1p(np.abs(fft_array.real))
        elif component in ("imaginary", "imag"):
            raw = np.sign(fft_array.imag) * np.log1p(np.abs(fft_array.imag))
>>>>>>> Stashed changes
        else:
            raise ValueError(f"Unknown component '{component}'.")
        return ImageUtils.normalize(raw).astype(np.float32)

    @staticmethod
    def to_images(fft: np.ndarray) -> dict:
        return {
            "ft_magnitude": ImageCodec.encode_gray(
                FFTProcessor.get_component(fft, "magnitude")
            ),
            "ft_phase": ImageCodec.encode_gray(
                FFTProcessor.get_component(fft, "phase")
            ),
            "ft_real": ImageCodec.encode_gray(
                FFTProcessor.get_component(fft, "real")
            ),
            "ft_imaginary": ImageCodec.encode_gray(
                FFTProcessor.get_component(fft, "imaginary")
            ),
        }


class ImageResizer:
    @staticmethod
    def resize(
        image_array: np.ndarray,
        target_size: tuple,
        keep_aspect_ratio: bool = False,
    ) -> np.ndarray:
        tw, th = target_size
        is_rgb = image_array.ndim == 3
        mode = "RGB" if is_rgb else "L"
        pil_img = Image.fromarray(
            (np.clip(image_array, 0, 1) * 255).astype(np.uint8), mode=mode
        )
        if keep_aspect_ratio:
            src_w, src_h = pil_img.size
            scale = min(tw / src_w, th / src_h)
            new_w = max(1, round(src_w * scale))
            new_h = max(1, round(src_h * scale))
            pil_img = pil_img.resize((new_w, new_h), Image.LANCZOS)
            canvas = Image.new(mode, (tw, th), 0)
            canvas.paste(pil_img, ((tw - new_w) // 2, (th - new_h) // 2))
            pil_img = canvas
        else:
            pil_img = pil_img.resize((tw, th), Image.LANCZOS)
        return np.array(pil_img, dtype=np.float32) / 255.0

    @staticmethod
    def unify_sizes(
        images: list,
        policy: str = "smallest",
        fixed_size=None,
        keep_aspect_ratio: bool = False,
    ) -> list:
        if not images:
            return []
        shapes = [img.shape for img in images]
        if policy == "smallest":
            target_h = min(s[0] for s in shapes)
            target_w = min(s[1] for s in shapes)
        elif policy == "largest":
            target_h = max(s[0] for s in shapes)
            target_w = max(s[1] for s in shapes)
        elif policy == "fixed":
            if fixed_size is None:
                raise ValueError("fixed_size must be provided when policy='fixed'.")
            target_w, target_h = fixed_size
        else:
            raise ValueError(f"Unknown resize policy '{policy}'.")
        return [
            ImageResizer.resize(
                img, (target_w, target_h), keep_aspect_ratio=keep_aspect_ratio
            )
            for img in images
        ]


class WindowFactory:
    @staticmethod
    def make_2d_window(H: int, W: int, window_type: str, params: dict) -> np.ndarray:
        t = window_type.lower()
        if t == "rectangular":
            return WindowFactory._rectangular_window(H, W, params)
        elif t == "gaussian":
            return WindowFactory._gaussian_window(H, W, params)
        elif t == "hamming":
            return WindowFactory._named_window(H, W, params, np.hamming)
        elif t == "hanning":
            return WindowFactory._named_window(H, W, params, np.hanning)
        elif t == "blackman":
            return WindowFactory._named_window(H, W, params, np.blackman, clip=True)
        elif t == "bartlett":
            return WindowFactory._named_window(H, W, params, np.bartlett)
        else:
            raise ValueError(f"Unknown window type '{window_type}'.")

    @staticmethod
    def make_kernel(
        window_type: str, kernel_h: int, kernel_w: int, params: dict
    ) -> np.ndarray:
        t = window_type.lower()
        if t == "rectangular":
            h1d = np.ones(kernel_h, dtype=np.float32)
            w1d = np.ones(kernel_w, dtype=np.float32)
        elif t == "hanning":
            h1d = np.hanning(kernel_h).astype(np.float32)
            w1d = np.hanning(kernel_w).astype(np.float32)
        elif t == "hamming":
            h1d = np.hamming(kernel_h).astype(np.float32)
            w1d = np.hamming(kernel_w).astype(np.float32)
        elif t == "blackman":
            h1d = np.blackman(kernel_h).astype(np.float32)
            w1d = np.blackman(kernel_w).astype(np.float32)
        elif t == "bartlett":
            h1d = np.bartlett(kernel_h).astype(np.float32)
            w1d = np.bartlett(kernel_w).astype(np.float32)
        elif t == "gaussian":
            sigma_y_pct = float(params.get("sigma_y", 33))
            sigma_x_pct = float(params.get("sigma_x", 33))
            sigma_y = max(1e-3, (kernel_h / 2) * sigma_y_pct / 100)
            sigma_x = max(1e-3, (kernel_w / 2) * sigma_x_pct / 100)
            y = np.arange(kernel_h) - kernel_h / 2
            x = np.arange(kernel_w) - kernel_w / 2
            h1d = np.exp(-0.5 * (y / sigma_y) ** 2).astype(np.float32)
            w1d = np.exp(-0.5 * (x / sigma_x) ** 2).astype(np.float32)
        else:
            raise ValueError(f"Unknown window type '{window_type}'.")
        kernel = np.outer(h1d, w1d)
        total = kernel.sum()
        if total > 1e-12:
            kernel /= total
        return kernel.astype(np.float32)

    @staticmethod
    def _rectangular_window(H, W, params):
        win_h_pct = float(params.get("win_height", 100))
        win_w_pct = float(params.get("win_width", 100))
        win_h = max(1, int(round(H * win_h_pct / 100)))
        win_w = max(1, int(round(W * win_w_pct / 100)))
        win = np.zeros((H, W), dtype=np.float32)
        y0 = (H - win_h) // 2
        x0 = (W - win_w) // 2
        win[y0 : y0 + win_h, x0 : x0 + win_w] = 1.0
        return win

    @staticmethod
    def _gaussian_window(H, W, params):
        sigma_y_pct = float(params.get("sigma_y", 25))
        sigma_x_pct = float(params.get("sigma_x", 25))
        sigma_y = max(1e-3, (H / 2) * sigma_y_pct / 100)
        sigma_x = max(1e-3, (W / 2) * sigma_x_pct / 100)
        y = np.arange(H) - H / 2
        x = np.arange(W) - W / 2
        yy, xx = np.meshgrid(y, x, indexing="ij")
        win = np.exp(-0.5 * ((yy / sigma_y) ** 2 + (xx / sigma_x) ** 2))
        return win.astype(np.float32)
    @staticmethod
    def _named_window(H, W, params, fn, clip=False):
        win_h_pct = float(params.get("win_height", 100))
        win_w_pct = float(params.get("win_width", 100))
        win_h = max(1, int(round(H * win_h_pct / 100)))
        win_w = max(1, int(round(W * win_w_pct / 100)))
        h1d = fn(win_h).astype(np.float32)
        w1d = fn(win_w).astype(np.float32)
        if clip:
            h1d = np.clip(h1d, 0.0, None)
            w1d = np.clip(w1d, 0.0, None)
        inner = np.outer(h1d, w1d)
        win = np.zeros((H, W), dtype=np.float32)
        y0 = (H - win_h) // 2
        x0 = (W - win_w) // 2
        win[y0 : y0 + win_h, x0 : x0 + win_w] = inner
        return win


<<<<<<< Updated upstream
    
    else:
        raise ValueError(f"Unknown window type '{window_type}'.")
=======
class RegionMask:
    @staticmethod
    def make(
        shape: tuple,
        region_percent_w: float,
        region_percent_h: float,
        region_type: str,
        cx_norm: float = 0.5,
        cy_norm: float = 0.5,
    ) -> np.ndarray:
        H, W = shape
        cx = int(cx_norm * W)
        cy = int(cy_norm * H)
        half_x = max(1, int(W * region_percent_w / 200))
        half_y = max(1, int(H * region_percent_h / 200))
        mask = np.zeros((H, W), dtype=bool)
        y0 = max(0, cy - half_y)
        y1 = min(H, cy + half_y)
        x0 = max(0, cx - half_x)
        x1 = min(W, cx + half_x)
        mask[y0:y1, x0:x1] = True
        if region_type == "outer":
            mask = ~mask
        return mask

    @staticmethod
    def overlay(
        state: "ImageState",
        component: str,
        region_percent_w: float,
        region_percent_h: float,
        cx_norm: float,
        cy_norm: float,
        region_type: str,
    ) -> str:
        comp_arr = state.get_fft_component(component)
        H, W = state.shape
        mask = RegionMask.make(
            (H, W), region_percent_w, region_percent_h,
            region_type, cx_norm, cy_norm,
        )
        rgb = np.stack([comp_arr, comp_arr, comp_arr], axis=-1)
        overlay_color = np.array([0.0, 0.85, 1.0], dtype=np.float32)
        alpha = 0.35
        rgb[mask] = (1 - alpha) * rgb[mask] + alpha * overlay_color

        cx = int(cx_norm * W)
        cy = int(cy_norm * H)
        half_x = max(1, int(W * region_percent_w / 200))
        half_y = max(1, int(H * region_percent_h / 200))
        y0 = max(0, cy - half_y)
        y1 = min(H - 1, cy + half_y)
        x0 = max(0, cx - half_x)
        x1 = min(W - 1, cx + half_x)
        border_color = np.array([0.0, 1.0, 1.0], dtype=np.float32)
        for t in range(2):
            if y0 + t < H:
                rgb[y0 + t, x0 : x1 + 1] = border_color
            if y1 - t >= 0:
                rgb[y1 - t, x0 : x1 + 1] = border_color
            if x0 + t < W:
                rgb[y0 : y1 + 1, x0 + t] = border_color
            if x1 - t >= 0:
                rgb[y0 : y1 + 1, x1 - t] = border_color
        return ImageCodec.encode_rgb(rgb)
>>>>>>> Stashed changes


# ═══════════════════════════════════════════════════════════
#  IMAGE STATE 
# ═══════════════════════════════════════════════════════════

class ImageState:
    """
    Lazily-cached container for an image and all its derived
    representations.  Nothing is computed until first access;
    every result is stored so it is never recomputed.
    """

    # ── construction ────────────────────────────────────────
    def __init__(self, b64_image: str):
        self._b64: Optional[str] = b64_image
        self._rgb: Optional[np.ndarray] = None
        self._gray: Optional[np.ndarray] = None
        self._fft: Optional[np.ndarray] = None
        self._freq_axes: Optional[tuple] = None
        self._rgb_fft: Optional[np.ndarray] = None

    @classmethod
    def from_rgb(cls, rgb: np.ndarray) -> "ImageState":
        obj = object.__new__(cls)
        obj._b64 = None
        obj._rgb = rgb.astype(np.float32)
        obj._gray = None
        obj._fft = None
        obj._freq_axes = None
        obj._rgb_fft = None
        return obj

    @classmethod
    def from_gray(cls, gray: np.ndarray) -> "ImageState":
        obj = object.__new__(cls)
        obj._b64 = None
        g = gray.astype(np.float32)
        obj._rgb = np.stack([g, g, g], axis=-1)
        obj._gray = g
        obj._fft = None
        obj._freq_axes = None
        obj._rgb_fft = None
        return obj

    # ── core lazy properties ────────────────────────────────
    @property
    def b64(self) -> str:
        if self._b64 is None:
            self._b64 = ImageCodec.encode_rgb(self.rgb)
        return self._b64

    @property
    def rgb(self) -> np.ndarray:
        if self._rgb is None:
            self._rgb = ImageCodec.decode_rgb(self._b64)
        return self._rgb

    @property
    def gray(self) -> np.ndarray:
        if self._gray is None:
            self._gray = ImageUtils.rgb_to_luminance(self.rgb)
        return self._gray

    @property
    def H(self) -> int:
        return self.rgb.shape[0]

    @property
    def W(self) -> int:
        return self.rgb.shape[1]

    @property
    def shape(self) -> tuple:
        return (self.H, self.W)

    @property
    def fft(self) -> np.ndarray:
        if self._fft is None:
            self._fft = FFTProcessor.compute(self.gray)
        return self._fft

    @property
    def freq_axes(self) -> tuple:
        """Returns (uu, vv) centered frequency meshgrid."""
        if self._freq_axes is None:
            self._freq_axes = ImageUtils.freq_axes_centred(self.H, self.W)
        return self._freq_axes

    @property
    def rgb_fft(self) -> np.ndarray:
        """Per-channel FFT, shape (H, W, 3) complex."""
        if self._rgb_fft is None:
            self._rgb_fft = np.stack(
                [FFTProcessor.compute(self.rgb[..., c]) for c in range(3)],
                axis=-1,
            )
        return self._rgb_fft

    # ── convenience helpers ─────────────────────────────────
    def get_fft_component(self, name: str) -> np.ndarray:
        return FFTProcessor.get_component(self.fft, name)

    def fft_to_images(self) -> dict:
        return FFTProcessor.to_images(self.fft)

    def encode_rgb_image(self) -> str:
        return ImageCodec.encode_rgb(self.rgb)

    def process_image_dict(self) -> dict:
        fft = self.fft
        return {
            "original":  ImageCodec.encode_rgb(self.rgb),
            "magnitude": ImageCodec.encode_gray(
                FFTProcessor.get_component(fft, "magnitude")),
            "phase":     ImageCodec.encode_gray(
                FFTProcessor.get_component(fft, "phase")),
            "real":      ImageCodec.encode_gray(
                FFTProcessor.get_component(fft, "real")),
            "imaginary": ImageCodec.encode_gray(
                FFTProcessor.get_component(fft, "imaginary")),
            "width":     self.W,
            "height":    self.H,
        }


# ═══════════════════════════════════════════════════════════
#  BASE OPERATION (refactored)
# ═══════════════════════════════════════════════════════════

class BaseImageOperation(ABC):
    @abstractmethod
    def apply(self, *args, **kwargs) -> dict:
        pass

    def _default_targets(self) -> dict:
        return {"spatial": True, "ft": False}


# ═══════════════════════════════════════════════════════════
#  PROCESSORS (all refactored to use ImageState)
# ═══════════════════════════════════════════════════════════

class BrightnessContrastProcessor(BaseImageOperation):
    def apply(
        self,
        state: ImageState,
        brightness: float = 0.0,
        contrast: float = 1.0,
    ) -> str:
        adjusted = np.clip(
            contrast * state.rgb + brightness, 0.0, 1.0
        ).astype(np.float32)
        return ImageCodec.encode_rgb(adjusted)


class ShiftProcessor(BaseImageOperation):
    def apply(
        self,
        state: ImageState,
        shift_x: int,
        shift_y: int,
        cyclic: bool = True,
        flip: bool = False,
        fill: str = "black",
        targets: Optional[dict] = None,
    ) -> dict:
        if targets is None:
            targets = self._default_targets()

        H, W = state.shape
        result: dict = {}

        # ── spatial target ──────────────────────────────────
        if targets.get("spatial", False):
            rgb_shifted = state.rgb.copy()
            if flip:
                rgb_shifted = np.flip(rgb_shifted, axis=(0, 1)).copy()
            rgb_shifted = self._rgb_spatial_shift(
                rgb_shifted, shift_x, shift_y, cyclic, fill
            )
            result["spatial"] = ImageCodec.encode_rgb(rgb_shifted)

        # ── NOT ft target → derive ft from spatial shift ────
        if not targets.get("ft", False):
            fft_original = state.fft
            original_magnitude = np.abs(fft_original)
            uu, vv = state.freq_axes
            phase_ramp = -2.0 * np.pi * (uu * shift_x / W + vv * shift_y / H)
            original_phase = np.angle(fft_original)
            rotated_phase = original_phase + phase_ramp
            fft_shifted = original_magnitude * np.exp(1j * rotated_phase)
            result.update(FFTProcessor.to_images(fft_shifted))

        # ── ft target → frequency-domain shift ──────────────
        if targets.get("ft", False):
            g = state.gray.copy()
            if flip:
                g, _ = self._ft_domain_flip(g, state)
            n = np.arange(H)
            m = np.arange(W)
            mm, nn = np.meshgrid(m, n)
            modulation = np.exp(
                1j * 2.0 * np.pi * (shift_x * mm / W + shift_y * nn / H)
            )
            g_modulated = g.astype(np.complex128) * modulation
            spatial_bars = ImageUtils.normalize(g_modulated.real).astype(np.float32)
            spatial_rgb = np.stack([spatial_bars] * 3, axis=-1)
            fft_modulated = FFTProcessor.compute(g_modulated)
            result.update(FFTProcessor.to_images(fft_modulated))
            if not targets.get("spatial", False):
                result["spatial"] = ImageCodec.encode_rgb(spatial_rgb)

        return result

    # ── private helpers ─────────────────────────────────────
    def _spatial_shift(
        self, gray: np.ndarray, shift_x: int, shift_y: int,
        cyclic: bool, fill: str,
    ) -> np.ndarray:
        H, W = gray.shape
        if cyclic:
            out = np.roll(gray, shift=shift_y, axis=0)
            out = np.roll(out, shift=shift_x, axis=1)
            return out
        if fill == "white":
            out = np.ones((H, W), dtype=np.float32)
        elif fill == "mirror":
            py, px = abs(shift_y), abs(shift_x)
            padded = np.pad(gray, ((py, py), (px, px)), mode="reflect")
            y0 = py - shift_y
            x0 = px - shift_x
            return padded[y0 : y0 + H, x0 : x0 + W].astype(np.float32)
        else:
            out = np.zeros((H, W), dtype=np.float32)
        src_y0 = max(0, -shift_y)
        src_y1 = min(H, H - shift_y)
        src_x0 = max(0, -shift_x)
        src_x1 = min(W, W - shift_x)
        dst_y0 = max(0, shift_y)
        dst_y1 = min(H, H + shift_y)
        dst_x0 = max(0, shift_x)
        dst_x1 = min(W, W + shift_x)
        if src_y1 > src_y0 and src_x1 > src_x0:
            out[dst_y0:dst_y1, dst_x0:dst_x1] = gray[src_y0:src_y1, src_x0:src_x1]
        return out

    def _rgb_spatial_shift(
        self, rgb: np.ndarray, shift_x: int, shift_y: int,
        cyclic: bool, fill: str,
    ) -> np.ndarray:
        return np.stack(
            [
                self._spatial_shift(rgb[..., c], shift_x, shift_y, cyclic, fill)
                for c in range(rgb.shape[2])
            ],
            axis=-1,
        ).astype(np.float32)

    def _ft_domain_flip(
        self, gray: np.ndarray, state: ImageState
    ) -> tuple:
        H, W = state.shape
        fft_centred = state.fft
        uu, vv = state.freq_axes
        phase_corr = np.exp(
            -1j * 2 * np.pi * (uu * (W - 1) / W + vv * (H - 1) / H)
        )
        fft_flipped = np.conj(fft_centred) * phase_corr
        spatial = np.fft.ifft2(
            np.fft.ifftshift(fft_flipped)
        ).real.astype(np.float32)
        return spatial, fft_flipped


class WindowProcessor(BaseImageOperation):
    def apply(
        self,
        state: ImageState,
        window_type: str = "hanning",
        params: Optional[dict] = None,
        targets: Optional[dict] = None,
    ) -> dict:
        if params is None:
            params = {}
        if targets is None:
            targets = self._default_targets()

        H, W = state.shape
        win = WindowFactory.make_2d_window(H, W, window_type, params)

        result: dict = {
            "window_image": ImageCodec.encode_gray(ImageUtils.normalize(win))
        }

        if targets.get("spatial", False):
            windowed_rgb = np.clip(
                state.rgb * win[..., np.newaxis], 0.0, 1.0
            ).astype(np.float32)
            result["spatial"] = ImageCodec.encode_rgb(windowed_rgb)
            windowed_gray = ImageUtils.rgb_to_luminance(windowed_rgb)
            fft = FFTProcessor.compute(windowed_gray)
            result.update(FFTProcessor.to_images(fft))

        if targets.get("ft", False):
            fft_windowed = state.fft * win
            spatial_out = np.fft.ifft2(np.fft.ifftshift(fft_windowed)).real
            spatial_out = ImageUtils.normalize(spatial_out).astype(np.float32)
            spatial_rgb = np.stack([spatial_out] * 3, axis=-1)
            result["spatial"] = ImageCodec.encode_rgb(spatial_rgb)
            result.update(FFTProcessor.to_images(fft_windowed))

        return result


class WindowConvProcessor(BaseImageOperation):
    def apply(
        self,
        state: ImageState,
        window_type: str = "hanning",
        kernel_height: int = 15,
        kernel_width: int = 15,
        overlap_pct: float = 50.0,
        params: Optional[dict] = None,
        targets: Optional[dict] = None,
    ) -> dict:
        if params is None:
            params = {}
        if targets is None:
            targets = self._default_targets()

        H, W = state.shape
        kh = max(3, min(int(kernel_height), H))
        kw = max(3, min(int(kernel_width), W))
        kernel = WindowFactory.make_kernel(window_type, kh, kw, params)

        result: dict = {
            "kernel_image": ImageCodec.encode_gray(ImageUtils.normalize(kernel))
        }

        if targets.get("spatial", False):
            convolved_rgb = np.stack(
                [
                    self._conv2d(state.rgb[..., c], kernel, kh, kw, overlap_pct)
                    for c in range(3)
                ],
                axis=-1,
            )
            convolved_rgb = np.clip(
                ImageUtils.normalize(convolved_rgb), 0.0, 1.0
            ).astype(np.float32)
            result["spatial"] = ImageCodec.encode_rgb(convolved_rgb)
            convolved_gray = ImageUtils.rgb_to_luminance(convolved_rgb)
            fft = FFTProcessor.compute(convolved_gray)
            result.update(FFTProcessor.to_images(fft))

        if targets.get("ft", False):
            fft_centred = state.fft
            conv_real = self._conv2d(
                fft_centred.real.astype(np.float32), kernel, kh, kw, overlap_pct
            )
            conv_imag = self._conv2d(
                fft_centred.imag.astype(np.float32), kernel, kh, kw, overlap_pct
            )
            fft_conv = conv_real.astype(np.complex128) + 1j * conv_imag.astype(
                np.complex128
            )
            spatial_out = np.fft.ifft2(np.fft.ifftshift(fft_conv)).real
            spatial_out = ImageUtils.normalize(spatial_out).astype(np.float32)
            spatial_rgb = np.stack([spatial_out] * 3, axis=-1)
            result["spatial"] = ImageCodec.encode_rgb(spatial_rgb)
            result.update(FFTProcessor.to_images(fft_conv))

        return result

    def _conv2d(
        self,
        channel: np.ndarray,
        kernel: np.ndarray,
        kh: int,
        kw: int,
        overlap_pct: float,
    ) -> np.ndarray:
        overlap = float(np.clip(overlap_pct, 0.0, 95.0))
        stride_h = max(1, round(kh * (1.0 - overlap / 100.0)))
        stride_w = max(1, round(kw * (1.0 - overlap / 100.0)))
        if stride_h == 1 and stride_w == 1:
            return fftconvolve(channel, kernel, mode="same").astype(np.float32)
        ch, cw = channel.shape
        out = np.zeros((ch, cw), dtype=np.float64)
        count = np.zeros((ch, cw), dtype=np.float64)
        half_kh = kh // 2
        half_kw = kw // 2
        for cy in range(half_kh, ch - half_kh + 1, stride_h):
            for cx in range(half_kw, cw - half_kw + 1, stride_w):
                y0, y1 = cy - half_kh, cy - half_kh + kh
                x0, x1 = cx - half_kw, cx - half_kw + kw
                patch = channel[y0:y1, x0:x1]
                if patch.shape != kernel.shape:
                    continue
                value = (patch * kernel).sum()
                out[y0:y1, x0:x1] += value * kernel
                count[y0:y1, x0:x1] += kernel
        mask = count > 1e-12
        out[mask] /= count[mask]
        border_mask = ~mask
        if border_mask.any():
            full = fftconvolve(channel, kernel, mode="same")
            out[border_mask] = full[border_mask]
        return out.astype(np.float32)


class StretchProcessor(BaseImageOperation):
    def apply(
        self,
        state: ImageState,
        factor_x: float = 1.0,
        factor_y: float = 1.0,
        targets: Optional[dict] = None,
    ) -> dict:
        if targets is None:
            targets = self._default_targets()
        factor_x = max(0.05, float(factor_x))
        factor_y = max(0.05, float(factor_y))

        H, W = state.shape
        result: dict = {}

        if targets.get("spatial", False):
            stretched_rgb = np.clip(
                scipy_zoom(state.rgb, (factor_y, factor_x, 1), order=3),
                0.0, 1.0,
            ).astype(np.float32)
            result["spatial"] = ImageCodec.encode_rgb(stretched_rgb)
            stretched_gray = ImageUtils.rgb_to_luminance(stretched_rgb)
            fft = FFTProcessor.compute(stretched_gray)
            result.update(FFTProcessor.to_images(fft))

        if targets.get("ft", False):
            fft_centred = state.fft
            fft_real = fft_centred.real.astype(np.float32)
            fft_imag = fft_centred.imag.astype(np.float32)
            stretched_real = scipy_zoom(fft_real, (factor_y, factor_x), order=1)
            stretched_imag = scipy_zoom(fft_imag, (factor_y, factor_x), order=1)
            sH, sW = stretched_real.shape
            out_real = np.zeros((H, W), dtype=np.float32)
            out_imag = np.zeros((H, W), dtype=np.float32)
            copy_h = min(sH, H)
            copy_w = min(sW, W)
            src_y0 = (sH - copy_h) // 2
            src_x0 = (sW - copy_w) // 2
            dst_y0 = (H - copy_h) // 2
            dst_x0 = (W - copy_w) // 2
            out_real[dst_y0 : dst_y0 + copy_h, dst_x0 : dst_x0 + copy_w] = (
                stretched_real[src_y0 : src_y0 + copy_h, src_x0 : src_x0 + copy_w]
            )
            out_imag[dst_y0 : dst_y0 + copy_h, dst_x0 : dst_x0 + copy_w] = (
                stretched_imag[src_y0 : src_y0 + copy_h, src_x0 : src_x0 + copy_w]
            )
            fft_stretched = (out_real + 1j * out_imag).astype(np.complex64)
            spatial_out = ImageUtils.normalize(
                np.fft.ifft2(np.fft.ifftshift(fft_stretched)).real
            ).astype(np.float32)
            spatial_rgb = np.stack([spatial_out] * 3, axis=-1)
            result["spatial"] = ImageCodec.encode_rgb(spatial_rgb)
            result.update(FFTProcessor.to_images(fft_stretched))

        return result


class DifferentiateProcessor(BaseImageOperation):
    def apply(
        self,
        state: ImageState,
        axes: str = "xy",
        targets: Optional[dict] = None,
    ) -> dict:
        if targets is None:
            targets = self._default_targets()

        H, W = state.shape
        result: dict = {}

        if targets.get("spatial", False):
            fft_centred = state.fft
            uu, vv = state.freq_axes
            ramp_x = 1j * 2 * np.pi * uu / W
            ramp_y = 1j * 2 * np.pi * vv / H

            if axes == "x":
                fft_diff = fft_centred * ramp_x
                spatial_out = ImageUtils.normalize(
                    np.fft.ifft2(np.fft.ifftshift(fft_diff)).real
                ).astype(np.float32)
                result["spatial"] = ImageCodec.encode_rgb(
                    np.stack([spatial_out] * 3, axis=-1)
                )
                result.update(FFTProcessor.to_images(fft_diff))
            elif axes == "y":
                fft_diff = fft_centred * ramp_y
                spatial_out = ImageUtils.normalize(
                    np.fft.ifft2(np.fft.ifftshift(fft_diff)).real
                ).astype(np.float32)
                result["spatial"] = ImageCodec.encode_rgb(
                    np.stack([spatial_out] * 3, axis=-1)
                )
                result.update(FFTProcessor.to_images(fft_diff))
            else:
                fft_dx = fft_centred * ramp_x
                fft_dy = fft_centred * ramp_y
                dx = np.fft.ifft2(np.fft.ifftshift(fft_dx)).real
                dy = np.fft.ifft2(np.fft.ifftshift(fft_dy)).real
                grad_mag = ImageUtils.normalize(
                    np.sqrt(dx ** 2 + dy ** 2)
                ).astype(np.float32)
                result["spatial"] = ImageCodec.encode_rgb(
                    np.stack([grad_mag] * 3, axis=-1)
                )
                result.update(
                    FFTProcessor.to_images(FFTProcessor.compute(grad_mag))
                )

        if targets.get("ft", False):
            x = np.fft.fftshift(np.fft.fftfreq(W)) * W
            y = np.fft.fftshift(np.fft.fftfreq(H)) * H
            xx, yy = np.meshgrid(x, y)
            ramp_x = -1j * 2 * np.pi * xx / W
            ramp_y = -1j * 2 * np.pi * yy / H
            gray = state.gray

            if axes == "x":
                weighted = gray.astype(np.complex128) * ramp_x
                spatial_out = ImageUtils.normalize(np.abs(weighted)).astype(
                    np.float32
                )
                fft_dF = FFTProcessor.compute(weighted)
            elif axes == "y":
                weighted = gray.astype(np.complex128) * ramp_y
                spatial_out = ImageUtils.normalize(np.abs(weighted)).astype(
                    np.float32
                )
                fft_dF = FFTProcessor.compute(weighted)
            else:
                wx = gray.astype(np.complex128) * ramp_x
                wy = gray.astype(np.complex128) * ramp_y
                spatial_out = ImageUtils.normalize(
                    np.sqrt(np.abs(wx) ** 2 + np.abs(wy) ** 2)
                ).astype(np.float32)
                fft_dF = FFTProcessor.compute((wx + wy).astype(np.complex128))

            result["spatial"] = ImageCodec.encode_rgb(
                np.stack([spatial_out] * 3, axis=-1)
            )
            result.update(FFTProcessor.to_images(fft_dF))

        return result


class IntegrateProcessor(BaseImageOperation):
    EPS = 1e-10

    def apply(
        self,
        state: ImageState,
        axes: str = "xy",
        targets: Optional[dict] = None,
    ) -> dict:
        if targets is None:
            targets = self._default_targets()

        H, W = state.shape
        result: dict = {}

        if targets.get("spatial", False):
            fft_centred = state.fft
            uu, vv = state.freq_axes
            fft_int = self._divide_fft(fft_centred, uu, vv, W, H, axes)
            spatial_out = ImageUtils.normalize(
                np.fft.ifft2(np.fft.ifftshift(fft_int)).real
            ).astype(np.float32)
            result["spatial"] = ImageCodec.encode_rgb(
                np.stack([spatial_out] * 3, axis=-1)
            )
            result.update(FFTProcessor.to_images(fft_int))

        if targets.get("ft", False):
            x = np.fft.fftshift(np.fft.fftfreq(W)) * W
            y = np.fft.fftshift(np.fft.fftfreq(H)) * H
            xx, yy = np.meshgrid(x, y)
            g = state.gray.astype(np.complex128)
            g_int = self._divide_spatial(g, xx, yy, W, H, axes)
            spatial_out = ImageUtils.normalize(np.abs(g_int)).astype(np.float32)
            result["spatial"] = ImageCodec.encode_rgb(
                np.stack([spatial_out] * 3, axis=-1)
            )
            result.update(FFTProcessor.to_images(FFTProcessor.compute(g_int)))

        return result

    def _safe_divide(self, arr, divisor):
        safe = np.where(np.abs(divisor) < self.EPS, self.EPS, divisor)
        out = arr / safe
        out[np.abs(divisor) < self.EPS] = 0.0
        return out

    def _divide_fft(self, fft_centred, uu, vv, W, H, axes):
        if axes == "x":
            return self._safe_divide(fft_centred, 1j * 2 * np.pi * uu / W)
        elif axes == "y":
            return self._safe_divide(fft_centred, 1j * 2 * np.pi * vv / H)
        else:
            out = self._safe_divide(fft_centred, 1j * 2 * np.pi * uu / W)
            return self._safe_divide(out, 1j * 2 * np.pi * vv / H)

    def _divide_spatial(self, g, xx, yy, W, H, axes):
        if axes == "x":
            return self._safe_divide(g, -1j * 2 * np.pi * xx / W)
        elif axes == "y":
            return self._safe_divide(g, -1j * 2 * np.pi * yy / H)
        else:
            out = self._safe_divide(g, -1j * 2 * np.pi * xx / W)
            return self._safe_divide(out, -1j * 2 * np.pi * yy / H)


class MirrorProcessor(BaseImageOperation):
    def apply(
        self,
        state: ImageState,
        axis: str = "y",
        duplicate: bool = False,
        targets: Optional[dict] = None,
    ) -> dict:
        if targets is None:
            targets = self._default_targets()

        result: dict = {}

        if targets.get("spatial", False):
            mirrored_rgb = np.clip(
                self._rgb_mirror_axis(state.rgb, axis, duplicate), 0.0, 1.0
            ).astype(np.float32)
            result["spatial"] = ImageCodec.encode_rgb(mirrored_rgb)
            if not targets.get("ft", False):
                fft = FFTProcessor.compute(
                    ImageUtils.rgb_to_luminance(mirrored_rgb)
                )
                result.update(FFTProcessor.to_images(fft))

        if targets.get("ft", False):
            if not duplicate:
                fft_centred = state.fft
                if axis == "x":
                    fft_mirrored = np.flip(fft_centred, axis=0)
                elif axis == "y":
                    fft_mirrored = np.flip(fft_centred, axis=1)
                else:
                    fft_mirrored = np.flip(np.flip(fft_centred, axis=0), axis=1)
                spatial_out = ImageUtils.normalize(
                    np.fft.ifft2(np.fft.ifftshift(fft_mirrored)).real
                ).astype(np.float32)
                if not targets.get("spatial", False):
                    result["spatial"] = ImageCodec.encode_rgb(
                        np.stack([spatial_out] * 3, axis=-1)
                    )
                result.update(FFTProcessor.to_images(fft_mirrored))
            else:
                mirrored_gray = np.clip(
                    self._mirror_axis(state.gray, axis, duplicate), 0.0, 1.0
                ).astype(np.float32)
                fft = FFTProcessor.compute(mirrored_gray)
                if not targets.get("spatial", False):
                    result["spatial"] = ImageCodec.encode_rgb(
                        np.stack([mirrored_gray] * 3, axis=-1)
                    )
                result.update(FFTProcessor.to_images(fft))

        return result

    def _mirror_axis(
        self, gray: np.ndarray, axis: str, duplicate: bool = False
    ) -> np.ndarray:
        if axis == "x":
            flipped = np.flip(gray, axis=0)
            if duplicate:
                return np.concatenate([gray, flipped], axis=0).astype(np.float32)
        elif axis == "y":
            flipped = np.flip(gray, axis=1)
            if duplicate:
                return np.concatenate([gray, flipped], axis=1).astype(np.float32)
        else:
            flipped = np.flip(np.flip(gray, axis=0), axis=1)
            if duplicate:
                top = np.concatenate([gray, np.flip(gray, axis=1)], axis=1)
                bot = np.concatenate([np.flip(gray, axis=0), flipped], axis=1)
                return np.concatenate([top, bot], axis=0).astype(np.float32)
        return flipped.astype(np.float32)

    def _rgb_mirror_axis(
        self, rgb: np.ndarray, axis: str, duplicate: bool = False
    ) -> np.ndarray:
        return np.stack(
            [
                self._mirror_axis(rgb[..., c], axis, duplicate)
                for c in range(rgb.shape[2])
            ],
            axis=-1,
        ).astype(np.float32)


class EvenOddProcessor(BaseImageOperation):
    def apply_even(
        self, state: ImageState, targets: Optional[dict] = None
    ) -> dict:
        if targets is None:
            targets = self._default_targets()

        result: dict = {}

        if targets.get("spatial", False):
            gray = state.gray
            flipped = np.roll(
                np.roll(np.flip(np.flip(gray, axis=0), axis=1), 1, axis=0),
                1, axis=1,
            )
            even_gray = ((gray + flipped) / 2.0).astype(np.float32)
            result["spatial"] = ImageCodec.encode_rgb(
                np.stack([even_gray] * 3, axis=-1)
            )
            if not targets.get("ft", False):
                result.update(
                    FFTProcessor.to_images(FFTProcessor.compute(even_gray))
                )

        if targets.get("ft", False):
            fft_even = state.fft.real.astype(np.complex128)
            spatial_out = ImageUtils.normalize(
                np.fft.ifft2(np.fft.ifftshift(fft_even)).real
            ).astype(np.float32)
            if not targets.get("spatial", False):
                result["spatial"] = ImageCodec.encode_rgb(
                    np.stack([spatial_out] * 3, axis=-1)
                )
            result.update(FFTProcessor.to_images(fft_even))

        return result

    def apply_odd(
        self, state: ImageState, targets: Optional[dict] = None
    ) -> dict:
        if targets is None:
            targets = self._default_targets()

        result: dict = {}

        if targets.get("spatial", False):
            gray = state.gray
            flipped = np.roll(
                np.roll(np.flip(np.flip(gray, axis=0), axis=1), 1, axis=0),
                1, axis=1,
            )
            odd_gray = ImageUtils.normalize(
                ((gray - flipped) / 2.0)
            ).astype(np.float32)
            result["spatial"] = ImageCodec.encode_rgb(
                np.stack([odd_gray] * 3, axis=-1)
            )
            if not targets.get("ft", False):
                result.update(
                    FFTProcessor.to_images(FFTProcessor.compute(odd_gray))
                )

        if targets.get("ft", False):
            fft_odd = (1j * state.fft.imag).astype(np.complex128)
            spatial_out = ImageUtils.normalize(
                np.fft.ifft2(np.fft.ifftshift(fft_odd)).real
            ).astype(np.float32)
            if not targets.get("spatial", False):
                result["spatial"] = ImageCodec.encode_rgb(
                    np.stack([spatial_out] * 3, axis=-1)
                )
            result.update(FFTProcessor.to_images(fft_odd))

        return result

    def apply(self, *args, **kwargs) -> dict:
        raise NotImplementedError("Use apply_even() or apply_odd() directly.")


class RotateProcessor(BaseImageOperation):
    def apply(
        self,
        state: ImageState,
        angle: int = 0,
        expand: bool = False,
        targets: Optional[dict] = None,
    ) -> dict:
        from scipy.ndimage import rotate as scipy_rotate

        if targets is None:
            targets = self._default_targets()
        angle = int(angle) % 360

        result: dict = {}

        if targets.get("spatial", False):
            rotated_rgb = np.clip(
                scipy_rotate(
                    state.rgb, angle, reshape=expand, order=1,
                    mode="constant", cval=0.0,
                ),
                0.0, 1.0,
            ).astype(np.float32)
            result["spatial"] = ImageCodec.encode_rgb(rotated_rgb)
            if not targets.get("ft", False):
                result.update(
                    FFTProcessor.to_images(
                        FFTProcessor.compute(
                            ImageUtils.rgb_to_luminance(rotated_rgb)
                        )
                    )
                )

        if targets.get("ft", False):
            fft_centred = state.fft
            rot_real = scipy_rotate(
                fft_centred.real.astype(np.float64),
                angle, reshape=expand, order=1, mode="constant", cval=0.0,
            )
            rot_imag = scipy_rotate(
                fft_centred.imag.astype(np.float64),
                angle, reshape=expand, order=1, mode="constant", cval=0.0,
            )
            fft_rotated = (rot_real + 1j * rot_imag).astype(np.complex128)
            spatial_out = ImageUtils.normalize(
                np.fft.ifft2(np.fft.ifftshift(fft_rotated)).real
            ).astype(np.float32)
            if not targets.get("spatial", False):
                result["spatial"] = ImageCodec.encode_rgb(
                    np.stack([spatial_out] * 3, axis=-1)
                )
            result.update(FFTProcessor.to_images(fft_rotated))

        return result


class ComplexExpProcessor(BaseImageOperation):
    def apply(
        self,
        state: ImageState,
        magnitude: float = 1.0,
        freq_x: float = 0.0,
        freq_y: float = 0.0,
        targets: Optional[dict] = None,
    ) -> dict:
        if targets is None:
            targets = self._default_targets()
        magnitude = max(0.01, float(magnitude))
        freq_x = float(freq_x)
        freq_y = float(freq_y)

        H, W = state.shape
        result: dict = {}

        if targets.get("spatial", False):
            xx, yy = np.meshgrid(np.arange(W), np.arange(H))
            cexp = magnitude * np.exp(
                1j * 2 * np.pi * (freq_x * xx / W + freq_y * yy / H)
            )
            modulated_rgb = ImageUtils.normalize(
                np.stack(
                    [(state.rgb[..., c] * cexp).real for c in range(3)],
                    axis=-1,
                )
            ).astype(np.float32)
            result["spatial"] = ImageCodec.encode_rgb(modulated_rgb)
            fft_mod = FFTProcessor.compute(
                state.gray.astype(np.complex128) * cexp
            )
            result.update(FFTProcessor.to_images(fft_mod))

        if targets.get("ft", False):
            fft_centred = state.fft
            uu, vv = state.freq_axes
            phase_ramp = magnitude * np.exp(
                1j * 2 * np.pi * (freq_x * uu / W + freq_y * vv / H)
            )
            fft_modified = fft_centred * phase_ramp
            spatial_out = ImageUtils.normalize(
                np.fft.ifft2(np.fft.ifftshift(fft_modified)).real
            ).astype(np.float32)
            if not targets.get("spatial", False):
                result["spatial"] = ImageCodec.encode_rgb(
                    np.stack([spatial_out] * 3, axis=-1)
                )
            result.update(FFTProcessor.to_images(fft_modified))

        return result


class MultiFTProcessor(BaseImageOperation):
    def apply(self, state: ImageState, n: int = 1) -> dict:
        n = max(0, int(n))
        effective = n % 4
        H, W = state.shape

        result: dict = {"is_spatial": (effective % 2 == 0)}

        current = state.gray.astype(np.complex128)
        for _ in range(effective):
            current = np.fft.fft2(current)

        scale = (H * W) ** (effective // 2)
        if scale > 1:
            current = current / scale

        if effective % 2 == 0:
            if effective == 0:
                result["image"] = ImageCodec.encode_rgb(
                    np.stack([state.gray] * 3, axis=-1)
                )
            else:
                spatial = ImageUtils.normalize(current.real).astype(np.float32)
                result["image"] = ImageCodec.encode_rgb(
                    np.stack([spatial] * 3, axis=-1)
                )
        else:
            fft_shifted = np.fft.fftshift(current)
            result.update(FFTProcessor.to_images(fft_shifted))

        return result


class ImageMixer(BaseImageOperation):
    def apply(
        self,
        states: list,  # list[ImageState]
        weights_a: list,
        weights_b: list,
        mode: str,
        regions: list,
        region_types: list,
        simulate_bottleneck: bool = False,
    ) -> str:
        if simulate_bottleneck:
            time.sleep(3)

        # Resize all to the first image's dimensions
        target_shape = states[0].shape
        rgb_ffts = []
        for st in states:
            if st.shape != target_shape:
                resized_rgb = ImageResizer.resize(
                    st.rgb, (target_shape[1], target_shape[0])
                )
                temp = ImageState.from_rgb(resized_rgb)
                rgb_ffts.append(temp.rgb_fft)
            else:
                rgb_ffts.append(st.rgb_fft)

        H, W = target_shape
        total_a = sum(weights_a) or 1.0
        total_b = sum(weights_b) or 1.0

        if mode == "magnitude_phase":
            mixed_fft = self._mix_magnitude_phase(
                rgb_ffts, weights_a, weights_b,
                region_types, regions, H, W, total_a, total_b,
            )
        else:
            mixed_fft = self._mix_real_imag(
                rgb_ffts, weights_a, weights_b,
                region_types, regions, H, W, total_a, total_b,
            )

        result = np.zeros((H, W, 3), dtype=np.float32)
        for c in range(3):
            channel = np.fft.ifft2(np.fft.ifftshift(mixed_fft[..., c])).real
            result[..., c] = ImageUtils.normalize(channel).astype(np.float32)
        return ImageCodec.encode_rgb(result)

    def _mix_magnitude_phase(
        self, rgb_ffts, weights_a, weights_b,
        region_types, regions, H, W, total_a, total_b,
    ):
        mixed_mag = np.zeros((H, W, 3), dtype=np.float64)
        mixed_phase = np.zeros((H, W, 3), dtype=np.float64)
        for fft, wa, wb, rtype, reg in zip(
            rgb_ffts, weights_a, weights_b, region_types, regions
        ):
            mask = self._get_mask(H, W, reg, rtype)
            mask3 = mask[..., np.newaxis]
            mixed_mag += (wa / total_a) * np.abs(fft) * mask3
            mixed_phase += (wb / total_b) * np.angle(fft) * mask3
        return mixed_mag * np.exp(1j * mixed_phase)

    def _mix_real_imag(
        self, rgb_ffts, weights_a, weights_b,
        region_types, regions, H, W, total_a, total_b,
    ):
        mixed_real = np.zeros((H, W, 3), dtype=np.float64)
        mixed_imag = np.zeros((H, W, 3), dtype=np.float64)
        for fft, wa, wb, rtype, reg in zip(
            rgb_ffts, weights_a, weights_b, region_types, regions
        ):
            mask = self._get_mask(H, W, reg, rtype)
            mask3 = mask[..., np.newaxis]
            mixed_real += (wa / total_a) * fft.real * mask3
            mixed_imag += (wb / total_b) * fft.imag * mask3
        return mixed_real + 1j * mixed_imag

    @staticmethod
    def _get_mask(H, W, reg, rtype):
        return RegionMask.make(
            (H, W),
            float(reg.get("w", 0.5)) * 100,
            float(reg.get("h", 0.5)) * 100,
            rtype,
            float(reg.get("cx", 0.5)),
            float(reg.get("cy", 0.5)),
        )


# ═══════════════════════════════════════════════════════════
#  PIPELINE (refactored — creates ImageState once per call)
# ═══════════════════════════════════════════════════════════

class ImagePipeline:
    def __init__(self):
        self._shift = ShiftProcessor()
        self._window = WindowProcessor()
        self._window_conv = WindowConvProcessor()
        self._stretch = StretchProcessor()
        self._differentiate = DifferentiateProcessor()
        self._integrate = IntegrateProcessor()
        self._mirror = MirrorProcessor()
        self._even_odd = EvenOddProcessor()
        self._rotate = RotateProcessor()
        self._complex_exp = ComplexExpProcessor()
        self._multi_ft = MultiFTProcessor()
        self._mixer = ImageMixer()
        self._bc = BrightnessContrastProcessor()

    # ── helpers ─────────────────────────────────────────────
    @staticmethod
    def _state(b64_image: str) -> ImageState:
        return ImageState(b64_image)

    @staticmethod
    def _states(b64_images: list) -> list:
        return [ImageState(b) for b in b64_images]

    # ── public API ──────────────────────────────────────────
    def process_image(self, b64_image: str) -> dict:
        return self._state(b64_image).process_image_dict()

    def process_brightness_contrast(
        self, b64_image: str, brightness: float, contrast: float
    ) -> str:
        return self._bc.apply(self._state(b64_image), brightness, contrast)

    def process_resize(
        self,
        b64_images: list,
        policy: str,
        fixed_width,
        fixed_height,
        keep_aspect_ratio: bool,
    ) -> list:
        states = self._states(b64_images)
        rgb_arrays = [s.rgb for s in states]
        fixed = (fixed_width, fixed_height) if policy == "fixed" else None
        resized = ImageResizer.unify_sizes(
            rgb_arrays,
            policy=policy,
            fixed_size=fixed,
            keep_aspect_ratio=keep_aspect_ratio,
        )
        results = []
        for rgb in resized:
            s = ImageState.from_rgb(rgb)
            results.append(s.process_image_dict())
        return results

    def apply_shift(
        self,
        b64_image: str,
        shift_x: int,
        shift_y: int,
        cyclic: bool = True,
        flip: bool = False,
        fill: str = "black",
        targets: Optional[dict] = None,
    ) -> dict:
        return self._shift.apply(
            self._state(b64_image), shift_x, shift_y, cyclic, flip, fill, targets
        )

    def apply_window(
        self,
        b64_image: str,
        window_type: str = "hanning",
        params: Optional[dict] = None,
        targets: Optional[dict] = None,
    ) -> dict:
        return self._window.apply(
            self._state(b64_image), window_type, params, targets
        )

    def apply_window_conv(
        self,
        b64_image: str,
        window_type: str = "hanning",
        kernel_height: int = 15,
        kernel_width: int = 15,
        overlap_pct: float = 50.0,
        params: Optional[dict] = None,
        targets: Optional[dict] = None,
    ) -> dict:
        return self._window_conv.apply(
            self._state(b64_image),
            window_type, kernel_height, kernel_width,
            overlap_pct, params, targets,
        )

    def apply_stretch(
        self,
        b64_image: str,
        factor_x: float = 1.0,
        factor_y: float = 1.0,
        targets: Optional[dict] = None,
    ) -> dict:
        return self._stretch.apply(
            self._state(b64_image), factor_x, factor_y, targets
        )

    def apply_differentiate(
        self,
        b64_image: str,
        axes: str = "xy",
        targets: Optional[dict] = None,
    ) -> dict:
        return self._differentiate.apply(self._state(b64_image), axes, targets)

    def apply_integrate(
        self,
        b64_image: str,
        axes: str = "xy",
        targets: Optional[dict] = None,
    ) -> dict:
        return self._integrate.apply(self._state(b64_image), axes, targets)

    def apply_mirror(
        self,
        b64_image: str,
        axis: str = "y",
        duplicate: bool = False,
        targets: Optional[dict] = None,
    ) -> dict:
        return self._mirror.apply(
            self._state(b64_image), axis, duplicate, targets
        )

    def apply_make_even(
        self, b64_image: str, targets: Optional[dict] = None
    ) -> dict:
        return self._even_odd.apply_even(self._state(b64_image), targets)

    def apply_make_odd(
        self, b64_image: str, targets: Optional[dict] = None
    ) -> dict:
        return self._even_odd.apply_odd(self._state(b64_image), targets)

    def apply_rotate(
        self,
        b64_image: str,
        angle: int = 0,
        expand: bool = False,
        targets: Optional[dict] = None,
    ) -> dict:
        return self._rotate.apply(
            self._state(b64_image), angle, expand, targets
        )

    def apply_complex_exp(
        self,
        b64_image: str,
        magnitude: float = 1.0,
        freq_x: float = 0.0,
        freq_y: float = 0.0,
        targets: Optional[dict] = None,
    ) -> dict:
        return self._complex_exp.apply(
            self._state(b64_image), magnitude, freq_x, freq_y, targets
        )

    def apply_multi_ft(self, b64_image: str, n: int = 1) -> dict:
        return self._multi_ft.apply(self._state(b64_image), n)

    def mix_images(
        self,
        b64_images: list,
        weights_a: list,
        weights_b: list,
        mode: str,
        regions: list,
        region_types: list,
        simulate_bottleneck: bool = False,
    ) -> str:
        return self._mixer.apply(
            self._states(b64_images),
            weights_a, weights_b, mode,
            regions, region_types, simulate_bottleneck,
        )

    def get_region_overlay(
        self,
        b64_image: str,
        component: str,
        region_percent_w: float,
        region_percent_h: float,
        cx_norm: float,
        cy_norm: float,
        region_type: str,
    ) -> str:
        return RegionMask.overlay(
            self._state(b64_image),
            component,
            region_percent_w, region_percent_h,
            cx_norm, cy_norm, region_type,
        )


# ═══════════════════════════════════════════════════════════
#  MODULE-LEVEL CONVENIENCE FUNCTIONS (same signatures)
# ═══════════════════════════════════════════════════════════

pipeline = ImagePipeline()


def process_image(b64_image: str) -> dict:
    return pipeline.process_image(b64_image)


def process_brightness_contrast(
    b64_image: str, brightness: float, contrast: float
) -> str:
    return pipeline.process_brightness_contrast(b64_image, brightness, contrast)


def process_resize(
    b64_images: list, policy: str,
    fixed_width, fixed_height, keep_aspect_ratio: bool,
) -> list:
    return pipeline.process_resize(
        b64_images, policy, fixed_width, fixed_height, keep_aspect_ratio
    )


def apply_shift(
    b64_image: str, shift_x: int, shift_y: int,
    cyclic: bool = True, flip: bool = False,
    fill: str = "black", targets: dict = None,
) -> dict:
    return pipeline.apply_shift(
        b64_image, shift_x, shift_y, cyclic, flip, fill, targets
    )


def apply_window(
    b64_image: str, window_type: str = "hanning",
    params: dict = None, targets: dict = None,
) -> dict:
    return pipeline.apply_window(b64_image, window_type, params, targets)


def apply_window_conv(
    b64_image: str, window_type: str = "hanning",
    kernel_height: int = 15, kernel_width: int = 15,
    overlap_pct: float = 50.0,
    params: dict = None, targets: dict = None,
) -> dict:
    return pipeline.apply_window_conv(
        b64_image, window_type,
        kernel_height, kernel_width,
        overlap_pct, params, targets,
    )


def apply_stretch(
    b64_image: str, factor_x: float = 1.0,
    factor_y: float = 1.0, targets: dict = None,
) -> dict:
    return pipeline.apply_stretch(b64_image, factor_x, factor_y, targets)


def apply_differentiate(
    b64_image: str, axes: str = "xy", targets: dict = None,
) -> dict:
    return pipeline.apply_differentiate(b64_image, axes, targets)


def apply_integrate(
    b64_image: str, axes: str = "xy", targets: dict = None,
) -> dict:
    return pipeline.apply_integrate(b64_image, axes, targets)


def apply_mirror(
    b64_image: str, axis: str = "y",
    duplicate: bool = False, targets: dict = None,
) -> dict:
    return pipeline.apply_mirror(b64_image, axis, duplicate, targets)


def apply_make_even(b64_image: str, targets: dict = None) -> dict:
    return pipeline.apply_make_even(b64_image, targets)


def apply_make_odd(b64_image: str, targets: dict = None) -> dict:
    return pipeline.apply_make_odd(b64_image, targets)


def apply_rotate(
    b64_image: str, angle: int = 0,
    expand: bool = False, targets: dict = None,
) -> dict:
    return pipeline.apply_rotate(b64_image, angle, expand, targets)


def apply_complex_exp(
    b64_image: str, magnitude: float = 1.0,
    freq_x: float = 0.0, freq_y: float = 0.0,
    targets: dict = None,
) -> dict:
    return pipeline.apply_complex_exp(
        b64_image, magnitude, freq_x, freq_y, targets
    )


def apply_multi_ft(b64_image: str, n: int = 1) -> dict:
    return pipeline.apply_multi_ft(b64_image, n)


def mix_images(
    b64_images: list, weights_a: list, weights_b: list,
    mode: str, regions: list, region_types: list,
    simulate_bottleneck: bool = False,
) -> str:
    return pipeline.mix_images(
        b64_images, weights_a, weights_b,
        mode, regions, region_types, simulate_bottleneck,
    )


def get_region_overlay(
    b64_image: str, component: str,
    region_percent_w: float, region_percent_h: float,
    cx_norm: float, cy_norm: float, region_type: str,
) -> str:
    return pipeline.get_region_overlay(
        b64_image, component,
        region_percent_w, region_percent_h,
        cx_norm, cy_norm, region_type,
    )

<<<<<<< Updated upstream
    rgb  = _decode_b64_rgb(b64_image)
    gray = _rgb_to_luminance(rgb)
    H, W = gray.shape

    result: dict = {"is_spatial": (effective % 2 == 0)}

    # ── Actually compute FFT `effective` times ─────────────────────────────
    current = gray.astype(np.complex128)
    for _ in range(effective):
        current = np.fft.fft2(current)

    scale = (H * W) ** (effective // 2)
    if scale > 1:
        current = current / scale

    # ── Package result ─────────────────────────────────────────────────────
    if effective % 2 == 0:
        # Spatial-domain result
        if effective == 0:
            # Identity — return the original RGB image unchanged
            spatial_rgb = np.stack([gray] * 3, axis=-1)
            result["image"] = _encode_b64_rgb(spatial_rgb)

        else:
            # e.g. effective==2: result is N·f(-x,-y), normalise for display
            spatial = _normalize(current.real).astype(np.float32)
            spatial_rgb = np.stack([spatial] * 3, axis=-1)
            result["image"] = _encode_b64_rgb(spatial_rgb)
    else:
        # Frequency-domain result — shift DC to centre for visualisation
        fft_shifted = np.fft.fftshift(current)
        result.update(_fft_to_images(fft_shifted))

    return result
=======

__all__ = [
    "ImageState",
    "ImagePipeline",
    "ImageCodec",
    "ImageUtils",
    "FFTProcessor",
    "ImageResizer",
    "WindowFactory",
    "RegionMask",
    "BaseImageOperation",
    "BrightnessContrastProcessor",
    "ShiftProcessor",
    "WindowProcessor",
    "WindowConvProcessor",
    "StretchProcessor",
    "DifferentiateProcessor",
    "IntegrateProcessor",
    "MirrorProcessor",
    "EvenOddProcessor",
    "RotateProcessor",
    "ComplexExpProcessor",
    "MultiFTProcessor",
    "ImageMixer",
    "pipeline",
    "process_image",
    "process_brightness_contrast",
    "process_resize",
    "apply_shift",
    "apply_window",
    "apply_window_conv",
    "apply_stretch",
    "apply_differentiate",
    "apply_integrate",
    "apply_mirror",
    "apply_make_even",
    "apply_make_odd",
    "apply_rotate",
    "apply_complex_exp",
    "apply_multi_ft",
    "mix_images",
    "get_region_overlay",
] 
>>>>>>> Stashed changes
