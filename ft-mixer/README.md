# FT Viewer — Person 1 Deliverable
## Fourier Transform Image Viewer · Angular + Django

---

## Project Structure

```
ft-mixer/
├── backend/
│   ├── manage.py
│   ├── requirements.txt
│   ├── config/
│   │   ├── settings.py
│   │   ├── urls.py
│   │   └── wsgi.py
│   └── ft_viewer/
│       ├── image_signal.py   ← ALL signal processing (Tasks 1–4)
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
            └── image-viewer/
                ├── image-viewer.component.ts / .html / .scss
                ├── resize-panel.component.ts / .html / .scss
                └── image-signal.service.ts
```

---

## Backend Setup

### Prerequisites
- Python 3.11+

### Install & Run

```bash
cd ft-mixer/backend
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate          # creates SQLite (only for Django internals)
python manage.py runserver 8000
```

Backend is now live at **http://localhost:8000**

---

## Frontend Setup

### Prerequisites
- Node.js 18+
- Angular CLI: `npm install -g @angular/cli`

### Install & Run

```bash
cd ft-mixer/frontend
npm install
ng serve
```

Frontend is now live at **http://localhost:4200**

---

## API Endpoints

| Method | URL | Description |
|--------|-----|-------------|
| POST | `/api/image/upload/` | Upload a base64 image; get all 4 FT components back |
| POST | `/api/image/brightness-contrast/` | Apply B/C to a base64 image |
| POST | `/api/image/resize/` | Resize image(s) per policy |

### POST `/api/image/upload/`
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

### POST `/api/image/brightness-contrast/`
```json
// Request
{ "image": "data:image/png;base64,...", "brightness": 0.2, "contrast": 1.5 }

// Response
{ "image": "data:image/png;base64,..." }
```

### POST `/api/image/resize/`
```json
// Request
{
  "images": ["data:image/png;base64,..."],
  "policy": "smallest",        // "smallest" | "largest" | "fixed"
  "fixedWidth": 512,           // only required when policy = "fixed"
  "fixedHeight": 512,
  "keepAspectRatio": true
}

// Response
{ "images": [ { /* same as upload response */ } ] }
```

---

## Signal Processing — `image_signal.py`

All four core tasks are implemented here, with no logic leaking into `views.py`.

### Task 1 — `compute_fft(image_array)`
Computes the 2-D FFT via `np.fft.fft2` then shifts the zero-frequency
component to the centre with `np.fft.fftshift`. Returns a complex128 array.

### Task 2 — `get_component(fft_array, component)`
Extracts one of the four FT components from the shifted FFT:
- **Magnitude** — `log1p(|FFT|)` for perceptual scaling, then normalised to [0,1]
- **Phase** — `angle(FFT)` in radians, normalised to [0,1]
- **Real** — real part, normalised to [0,1]
- **Imaginary** — imaginary part, normalised to [0,1]

### Task 3 — `resize(image_array, target_size, keep_aspect_ratio)`
Resizes a float32 array to `(width, height)` using Lanczos resampling.
When `keep_aspect_ratio=True`, the image is letterboxed/pillarboxed inside
the target bounding box with black padding.

`unify_sizes(images, policy, ...)` accepts a list and unifies sizes using:
- `'smallest'` — target is the smallest W and H among all images
- `'largest'`  — target is the largest W and H
- `'fixed'`    — target is the user-supplied `(fixedWidth, fixedHeight)`

### Task 4 — `apply_brightness_contrast(image_array, brightness, contrast)`
Applies the formula: `output = contrast × input + brightness`, then clips to
[0, 1]. `brightness` is an additive offset (−1 to +1) and `contrast` is a
multiplicative scale (0 to 4).

---

## Frontend — Angular Components

### `ImageViewerComponent` (`<app-image-viewer>`)
The reusable core component used by all other persons in the project.

| Feature | Implementation |
|---------|---------------|
| Left canvas — original image | `<canvas #originalCanvas>` drawn via `CanvasRenderingContext2D` |
| Right canvas — switchable FT component | `<canvas #ftCanvas>` redrawn on dropdown change |
| FT dropdown (Mag/Phase/Real/Imag) | `<select>` bound via `[(ngModel)]` |
| Double-click → file browser | `(dblclick)` triggers hidden `<input type="file">` |
| Mouse drag → B/C on either canvas | `mousedown` / `mousemove` / `mouseup` handlers; 80 ms debounce to API |
| B/C value indicators | Live-updating `{{ brightness }}` / `{{ contrast }}` display |
| Supports PNG, JPG, BMP | FileReader validates MIME type before uploading |

**Inputs:**
- `externalData: FtComponents | null` — feed pre-processed data in (used after resize)

**Outputs:**
- `imageLoaded: EventEmitter<string>` — emits the raw base64 when a new image is loaded

**Public method:**
- `applyExternalFtData(data: FtComponents)` — called by parent after a global resize

### `ResizePanelComponent` (`<app-resize-panel>`)
Global resize policy control.

**Output:**
- `applyResize: EventEmitter<ResizePolicyConfig>` — emits when the user clicks Apply

### `ImageSignalService`
Angular `HttpClient` wrapper for the three Django REST endpoints.

---

## Feature Checklist

- [x] `compute_fft()` — 2D FFT with fftshift
- [x] `get_component()` — all 4 components (Magnitude, Phase, Real, Imaginary)
- [x] `resize()` — Smallest / Largest / Fixed · with & without aspect ratio
- [x] `apply_brightness_contrast()` — additive brightness, multiplicative contrast
- [x] Canvas displays base64 images
- [x] Mouse drag adjusts brightness (↕) and contrast (↔) on BOTH canvases
- [x] Dropdown switches between all 4 FT components
- [x] Upload works with PNG, JPG, BMP
- [x] Mini-site runs standalone
- [x] Reusable `<app-image-viewer>` component with clean Input/Output API
- [x] Resize Policy Panel with Smallest / Largest / Fixed + aspect ratio option
- [x] Auto-recomputes FT components after resize
- [x] Loading spinner during API calls
- [x] Debounced B/C drag to avoid flooding the backend

---

## How Other Persons Reuse This Component

```typescript
// In any other Angular component/module:
import { ImageViewerComponent } from 'path/to/image-viewer/image-viewer.component';

// In template:
// <app-image-viewer (imageLoaded)="onImage($event)"></app-image-viewer>
// <app-image-viewer [externalData]="someResizedData"></app-image-viewer>
```

The `ImageSignalService` is `providedIn: 'root'` and needs only
`provideHttpClient()` in the app config (already wired in `main.ts`).
