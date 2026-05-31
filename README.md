[![Review Assignment Due Date](https://classroom.github.com/assets/deadline-readme-button-22041afd0340ce965d47ae6ef1cefeee28c7c493a6346c4f15d667ab976d596c.svg)](https://classroom.github.com/a/3o16u7QV)

# 🌀 FT Mixer & FT Properties Emphasizer

> **Fourier Transform Image Mixer and Properties Explorer**  
> Angular 17 + Django REST — Team 12 · SBEG 2025 / Spring 2026

---

## 📺 Demo Video

> Click the thumbnail below to watch the full application walkthrough.

[![Demo Video](ScreenShots/Screenshot%202026-04-15%20144525.png)](Record/2026-04-15%2014-37-36.mp4)

> 📁 Video file: [`Record/2026-04-15 14-37-36.gif`](Record/2026-04-15%2014-37-36.gif)

---

## 📑 Table of Contents

- [Overview](#-overview)
- [Project Structure](#-project-structure)
- [Setup & Running](#-setup--running)
  - [Backend](#backend-django)
  - [Frontend](#frontend-angular)
- [Tab 1 — FT Mixer](#-tab-1--ft-mixer)
- [Tab 2 — FT Properties Emphasizer](#-tab-2--ft-properties-emphasizer)
- [API Reference](#-api-reference)
- [Signal Processing Core](#-signal-processing-core)
- [Feature Checklist](#-feature-checklist)

---

## 🔍 Overview

This application is a full-stack image signal processing tool with two major functional tabs:

| Tab | Purpose |
|-----|---------|
| **FT Mixer** | Load up to 4 images, select frequency regions from each, mix their FT components (Real+Imaginary or Magnitude+Phase) and reconstruct two output images |
| **FT Properties Emphasizer** | Apply a rich library of FT operations to a single image — shifts, windows, scaling, differentiation, integration, mirroring, and more — visualising both spatial and frequency-domain results side-by-side |

---

## 📁 Project Structure

```
task03-ft-mixer-and-properties-emphasizer/
├── ScreenShots/        ← Application screenshots
├── Record/             ← Demo video recording
└── ft-mixer/
    ├── backend/
    │   ├── manage.py
    │   ├── requirements.txt
    │   ├── config/
    │   │   ├── settings.py
    │   │   ├── urls.py
    │   │   └── wsgi.py
    │   └── ft_viewer/
    │       ├── image_signal.py   ← ALL signal processing logic
    │       ├── views.py          ← Thin Django REST views
    │       ├── urls.py           ← API route definitions
    │       └── apps.py
    └── frontend/
        ├── angular.json
        ├── package.json
        ├── tsconfig.json
        └── src/
            ├── main.ts
            ├── index.html
            ├── styles.scss
            └── app/
                ├── app.component.ts / .html / .scss
                ├── image-viewer/
                │   ├── image-viewer.component.ts / .html / .scss
                │   ├── resize-panel.component.ts / .html / .scss
                │   └── image-signal.service.ts
                └── ft-properties/
                    └── ft-properties.component.ts / .html / .scss
```

---

## ⚙️ Setup & Running

### Backend (Django)

**Prerequisites:** Python 3.11+

```bash
cd ft-mixer/backend
python -m venv venv

# Activate virtual environment
# Windows:
venv\Scripts\activate
# Linux / macOS:
source venv/bin/activate

pip install -r requirements.txt
python manage.py migrate
python manage.py runserver 8000
```

Backend is now live at **http://localhost:8000**

---

### Frontend (Angular)

**Prerequisites:** Node.js 18+ · Angular CLI

```bash
npm install -g @angular/cli

cd ft-mixer/frontend
npm install
ng serve
```

Frontend is now live at **http://localhost:4200**

---

## 🎛️ Tab 1 — FT Mixer

The FT Mixer allows you to combine frequency-domain content from up to **4 images** to synthesize **2 output images**.

### Overview Screenshot

![FT Mixer — 4 images loaded with Real+Imaginary mix mode](ScreenShots/Screenshot%202026-04-15%20144525.png)

---

### How It Works

1. **Double-click** any image viewport to upload a PNG / JPG / BMP image.
2. The **left panel** shows the original spatial image; the **right panel** shows the selected FT component (Real, Imaginary, Magnitude, or Phase — selectable via dropdown).
3. Click **Select Region** to activate a draggable, resizable cyan rectangle overlay on the FT panel — this defines the frequency band contributed by that image.
4. Per-image controls beneath each viewer:
   - **Brightness ☀ / Contrast ◑** sliders (drag the left panel to adjust interactively).
   - **REAL / IMAG** (or **MAG / PHASE**) weight sliders — control how much each component contributes.
   - **USE IN Out 1 / Out 2** checkboxes — route each image's contribution to output 1, output 2, or both.
   - **REGION Inner / Outer** radio — use the selected region (inner) or everything outside it (outer).

---

### Size Policies

| Policy | Behaviour |
|--------|-----------|
| **Smallest** | All images unified to the smallest W × H |
| **Largest** | All images unified to the largest W × H |
| **Fixed** | Resize all images to a user-specified W × H |
| **Keep Ratio** | Toggle aspect-ratio preservation during resize |

![Size Policy — Fixed 256×256](ScreenShots/Screenshot%202026-04-15%20144550.png)

---

### Mix Modes

**Real + Imaginary Mode** — Combines the Real and Imaginary FT components from selected image regions.

![Real + Imaginary Mix Mode](ScreenShots/Screenshot%202026-04-15%20144538.png)

**Magnitude + Phase Mode** — Combines the Magnitude and Phase FT components instead.

![Magnitude + Phase Mix Mode](ScreenShots/Screenshot%202026-04-15%20144627.png)

**Different FT Component Views** — Each image's right panel can independently display any of the 4 FT components.

![Mixed component views — Imaginary / Real / Magnitude / Phase](ScreenShots/Screenshot%202026-04-15%20144610.png)

---

### Region Selection

- Click **Select Region** per image to enter region-select mode.
- **Drag** the cyan box to move the selected region.
- **Drag the corner / edge handles** to resize the rectangle freely (independent width & height).
- Toggle **Sync all** to link all four region boxes together.
- Each image's region can independently be **Inner** (use frequencies inside) or **Outer** (use frequencies outside).

![Region selection with resize handles visible](ScreenShots/Screenshot%202026-04-15%20144431.png)

---

### Outputs

- **OUTPUT 1** and **OUTPUT 2** are shown at the bottom, each with a reconstructed spatial image and its FT magnitude.
- Click **⬇ Download** to save either output as a PNG file.

---

## 🔬 Tab 2 — FT Properties Emphasizer

The FT Properties Emphasizer is a single-image laboratory for exploring Fourier Transform properties interactively.

**Double-click** the input viewport to load your image. For every operation, you see:
- **INPUT SPATIAL** — original image
- **INPUT FT** — its Fourier transform (selectable component)
- **OUTPUT SPATIAL / CONVOLVED / GRADIENT / etc.** — result after applying the operation
- **OUTPUT FT** — FT of the result

Operations can be applied either on the **Spatial** domain or directly on the **FT** domain.

---

### Operation: Shift

Translates the image spatially or shifts its spectrum in the frequency domain.

| Parameter | Description |
|-----------|-------------|
| Shift X | Horizontal pixel shift (−width → +width) |
| Shift Y | Vertical pixel shift (−height → +height) |
| Cyclic | Yes = wrap-around; No = zero-pad outside |
| Flip | Reverse direction of shift |

![Shift Operation — spatial domain](ScreenShots/Screenshot%202026-04-15%20144702.png)

---

### Operation: 2D Window Multiply

Applies a 2D window function to the image (spatial convolution / frequency filtering).

**Window types:** Rectangular · Gaussian · Hamming · Hanning

**Modes:**
- **Single Window** — multiply once with a single kernel of given size.
- **Sliding Conv** — convolve with a sliding kernel using configurable overlap %.

| Parameter | Description |
|-----------|-------------|
| Height / Width (px) | Kernel dimensions |
| Overlap (%) | Sliding-conv stride: `stride = kernel × (1 − overlap)` |

![2D Window Multiply — Hamming, Sliding Conv](ScreenShots/Screenshot%202026-04-15%20144723.png)

![2D Window Multiply — Hanning window](ScreenShots/Screenshot%202026-04-15%20144740.png)

![2D Window Multiply — Gaussian window](ScreenShots/Screenshot%202026-04-15%20144805.png)

![2D Window Multiply — Rectangular window](ScreenShots/Screenshot%202026-04-15%20144754.png)

---

### Operation: Stretch / Scale

Zooms or stretches the image spatially, or compresses/expands its spectrum in the frequency domain.

| Parameter | Description |
|-----------|-------------|
| Factor X | Horizontal scale (0.1× → 4×) |
| Factor Y | Vertical scale (0.1× → 4×) |
| Lock X = Y | Maintain aspect ratio |

> Spatial: pixels are zoomed. FT: the spectrum is stretched (equivalent to spatial compression).

![Stretch / Scale operation](ScreenShots/Screenshot%202026-04-15%20144824.png)

---

### Operation: Differentiate

Computes spatial gradients (finite-difference) or multiplies the spectrum by `j·2πf` in the frequency domain.

| Axis | Description |
|------|-------------|
| ∂/∂x | Horizontal gradient (edges along vertical lines) |
| ∂/∂y | Vertical gradient (edges along horizontal lines) |
| \|∇\| | Gradient magnitude — all edges |

![Differentiate — ∂/∂x (horizontal edges)](ScreenShots/Screenshot%202026-04-15%20144845.png)

![Differentiate — gradient magnitude |∇|](ScreenShots/Screenshot%202026-04-15%20144901.png)

![Differentiate — ∂/∂y applied on FT domain](ScreenShots/Screenshot%202026-04-15%20144918.png)

![Differentiate — |∇| on FT domain](ScreenShots/Screenshot%202026-04-15%20144927.png)

---

### Operation: Integrate

Computes the cumulative sum (antiderivative) spatially, or divides the spectrum by `j·2πf` in the frequency domain (DC zeroed).

| Axis | Description |
|------|-------------|
| ∫dx | Horizontal cumulative sum |
| ∫dy | Vertical cumulative sum |
| ∬dxdy | Double integration (both axes) |

![Integrate — ∫dy vertically](ScreenShots/Screenshot%202026-04-15%20144948.png)

![Integrate — ∬dxdy double integration](ScreenShots/Screenshot%202026-04-15%20145011.png)

---

### Operation: Mirror / Symmetry

Reflects the image about a chosen axis.

| Option | Description |
|--------|-------------|
| **Mirror Axis** | X (horizontal flip), Y (vertical flip), Origin (180° rotation) |
| **Duplicate: No** | Flip the entire image about the axis |
| **Duplicate: Yes** | Keep original + paste its reflection on the other side |

![Mirror — X axis, no duplicate, spatial](ScreenShots/Screenshot%202026-04-15%20145055.png)

![Mirror — Y axis, no duplicate, FT domain](ScreenShots/Screenshot%202026-04-15%20145106.png)

![Mirror — Y axis, FT domain result](ScreenShots/Screenshot%202026-04-15%20145142.png)

---

### Operation: Make Odd

Makes the image **odd-symmetric** around its centre.

> An odd signal satisfies `f(−x) = −f(x)`.  
> Spatial: `odd(x) = (f(x) − f(−x)) / 2`.  
> FT: keeps only the imaginary part of the FFT (sets real to zero), then IFFTs back.

![Make Odd — spatial domain](ScreenShots/Screenshot%202026-04-15%20145142.png)

---

### Operation: Make Even

Makes the image **even-symmetric** around its centre.

> An even signal satisfies `f(−x) = f(x)`.  
> Spatial: `even(x) = (f(x) + f(−x)) / 2`.  
> FT: keeps only the real part of the FFT (sets imaginary to zero), then IFFTs back.

![Make Even — spatial domain](ScreenShots/Screenshot%202026-04-15%20145123.png)

![Make Even — FT domain](ScreenShots/Screenshot%202026-04-15%20145132.png)

---

### Operation: Rotate

Rotates the image by an arbitrary angle in the spatial domain. Optionally expands the canvas to show all rotated content, or crops to the original frame size.

| Parameter | Description |
|-----------|-------------|
| Angle | Rotation angle in degrees (0° → 360°) |
| Expand Canvas: Yes | Enlarge canvas to include all rotated content |
| Expand Canvas: No | Keep original size; crop parts outside the frame |

> The output FT magnitude shows the characteristic grid pattern of a rotated spectrum.

![Rotate — 193° spatial rotation, cropped](ScreenShots/Screenshot%202026-04-15%20145155.png)

---

### Operation: Complex Exponential

Multiplies the image by `A · e^{j2π(u₀·x/W + v₀·y/H)}`:

- **Spatial domain** → frequency shift of the spectrum by `(u₀, v₀)` cycles.
- **FT domain** → spatial translation of the image by `(u₀, v₀)` pixels.

| Parameter | Description |
|-----------|-------------|
| Magnitude A | Amplitude of the exponential (0.1 → 5.0) |
| Freq X (u₀) | Horizontal frequency shift (−W/2 → +W/2 cycles) |
| Freq Y (v₀) | Vertical frequency shift (−H/2 → +H/2 cycles) |

![Complex Exponential — spatial shift via phase ramp](ScreenShots/Screenshot%202026-04-15%20145208.png)

---

## 📡 API Reference

### `POST /api/image/upload/`

Upload a base64 image and receive all 4 FT components.

```json
// Request
{ "image": "data:image/png;base64,..." }

// Response
{
  "original":  "data:image/png;base64,...",
  "magnitude": "data:image/png;base64,...",
  "phase":     "data:image/png;base64,...",
  "real":      "data:image/png;base64,...",
  "imaginary": "data:image/png;base64,...",
  "width": 512,
  "height": 512
}
```

---

### `POST /api/image/brightness-contrast/`

Apply brightness and contrast adjustments to an image.

```json
// Request
{ "image": "data:image/png;base64,...", "brightness": 0.2, "contrast": 1.5 }

// Response
{ "image": "data:image/png;base64,..." }
```

---

### `POST /api/image/resize/`

Resize one or more images according to a size policy.

```json
// Request
{
  "images": ["data:image/png;base64,..."],
  "policy": "smallest",   // "smallest" | "largest" | "fixed"
  "fixedWidth": 512,      // required when policy = "fixed"
  "fixedHeight": 512,
  "keepAspectRatio": true
}

// Response
{ "images": [ { /* same as upload response */ } ] }
```

---

### `POST /api/image/mix/`

Mix FT components from multiple images to produce output images.

```json
// Request
{
  "images": [...],
  "mode": "real_imaginary",   // "real_imaginary" | "magnitude_phase"
  "weights": { "real": [65,100,71,50], "imag": [81,76,56,50] },
  "regions": [{ "x": 0.25, "y": 0.25, "w": 0.5, "h": 0.5, "type": "inner" }],
  "outputs": { "out1": [true,true,false,false], "out2": [false,false,true,true] }
}

// Response
{ "output1": "data:image/png;base64,...", "output2": "data:image/png;base64,..." }
```

---

### `POST /api/image/ft-property/`

Apply an FT property operation to an image.

```json
// Request
{
  "image": "data:image/png;base64,...",
  "operation": "shift",    // See operations table below
  "params": { ... },       // Operation-specific parameters
  "applyOn": "spatial"     // "spatial" | "ft"
}

// Response
{
  "output": "data:image/png;base64,...",
  "outputFt": "data:image/png;base64,..."
}
```

**Supported `operation` values:**

| Value | Operation |
|-------|-----------|
| `shift` | Spatial / frequency shift |
| `window_multiply` | 2D window convolution |
| `stretch` | Scale / zoom |
| `differentiate` | Gradient / FT derivative |
| `integrate` | Cumulative sum / FT integral |
| `mirror` | Flip / symmetry |
| `make_odd` | Odd symmetrisation |
| `complex_exponential` | Phase ramp / frequency modulation |

---

## 🧮 Signal Processing Core

All processing lives in `ft-mixer/backend/ft_viewer/image_signal.py`. No logic leaks into `views.py`.

### `compute_fft(image_array)`
2D FFT via `np.fft.fft2`, zero-frequency shifted to centre with `np.fft.fftshift`. Returns a `complex128` array.

### `get_component(fft_array, component)`
Extracts one of four FT components from the shifted FFT:

| Component | Computation |
|-----------|-------------|
| **Magnitude** | `log1p(|FFT|)`, normalised to [0,1] |
| **Phase** | `angle(FFT)` in radians, normalised to [0,1] |
| **Real** | Real part, normalised to [0,1] |
| **Imaginary** | Imaginary part, normalised to [0,1] |

### `resize(image_array, target_size, keep_aspect_ratio)`
Lanczos resampling to `(W, H)`. With `keep_aspect_ratio=True`, letterboxes/pillarboxes with black padding.

`unify_sizes(images, policy, ...)` unifies a list of images using `'smallest'`, `'largest'`, or `'fixed'` policy.

### `apply_brightness_contrast(image_array, brightness, contrast)`
`output = contrast × input + brightness`, clipped to [0,1].

### `mix_images(images, weights, regions, mode, output_assignments)`
Applies region masks to each image's FFT, weights the selected components, sums contributions per output, then IFFTs to reconstruct the spatial image.

### `apply_ft_property(image_array, operation, params, apply_on)`
Dispatcher that routes to one of the 8 FT property operations, handling both spatial and FT execution paths.

---

## ✅ Feature Checklist

### FT Mixer
- [x] Load up to 4 images (PNG, JPG, BMP) via double-click
- [x] FT component dropdown per image (Magnitude / Phase / Real / Imaginary)
- [x] Interactive region selection with draggable, resizable rectangle
- [x] Independent 4-edge + corner resize handles
- [x] Inner / Outer region toggle per image
- [x] Sync-all regions checkbox
- [x] Real + Imaginary mix mode
- [x] Magnitude + Phase mix mode
- [x] Per-component weight sliders (REAL, IMAG / MAG, PHASE)
- [x] Route each image to Output 1 / Output 2 independently
- [x] Size policy: Smallest / Largest / Fixed with optional aspect ratio
- [x] Brightness & contrast drag-to-adjust on left canvas
- [x] Download Output 1 / Output 2 as PNG
- [x] Debounced API calls (80 ms) to avoid backend flooding
- [x] Loading spinner during API calls

### FT Properties Emphasizer
- [x] Shift — spatial & FT domain, cyclic & flip options
- [x] 2D Window Multiply — Rectangular, Gaussian, Hamming, Hanning; Single & Sliding Conv
- [x] Stretch / Scale — independent X/Y factors, lock-ratio toggle
- [x] Differentiate — ∂/∂x, ∂/∂y, |∇|; spatial (finite difference) & FT (multiply by j2πf)
- [x] Integrate — ∫dx, ∫dy, ∬dxdy; spatial (cumulative sum) & FT (divide by j2πf)
- [x] Mirror / Symmetry — X, Y, Origin axes; Duplicate yes/no
- [x] Make Odd — spatial antisymmetry & FT imaginary-only extraction
- [x] Make Even — spatial even-symmetry & FT real-only extraction
- [x] Rotate — arbitrary angle rotation with expand/crop canvas option
- [x] Complex Exponential — frequency shift in spatial domain / spatial translation via FT
- [x] Technical / Simple operation mode toggle
- [x] Multiple FT applications (FTⁿ) counter
- [x] Live Input FT & Output FT display (switchable component)
- [x] Dark / Light mode toggle

---

## 👥 Team

**Team 12 · SBEG 2025 / Spring 2026**

| Person | Deliverable |
|--------|-------------|
| Person 1 | FT Viewer base — `ImageViewerComponent`, `ImageSignalService`, Django backend, B/C drag, FT dropdown, Resize Panel |
| Person 2 | FT Mixer — region selection, weight sliders, output routing, mix API | Integration, polish, and overall QA |
| Person 3 | FT Properties Emphasizer — all 8 operations, Technical/Simple panel, Multiple FT |


---

*Double-click any viewport to load an image · Drag the left panel to adjust brightness/contrast · Cyan overlay shows the selected frequency region*
