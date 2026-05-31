"""
mixer_thread.py  —  Person 2 threading worker
Runs mix() in a background thread, reports progress, supports cancellation.
"""

import threading
import time
from .image_signal import mix, create_region_mask


class MixerWorker:
    """
    Background worker that executes the FT mix operation.

    Usage
    -----
    worker = MixerWorker()
    worker.start_mixing(signals, weights, components, rect, region_type, dummy_delay=True)

    # Poll from a GET /progress endpoint:
    p = worker.progress        # 0-100
    done = worker.is_done
    result = worker.get_result()  # None until done
    """

    def __init__(self):
        self._lock     = threading.Lock()
        self._progress = 0          # 0-100
        self._result   = None       # uint8 ndarray when done
        self._done     = False
        self._cancel   = threading.Event()
        self._thread: threading.Thread | None = None

    # ── Public properties ──────────────────────────────────────────────────

    @property
    def progress(self) -> int:
        with self._lock:
            return self._progress

    @property
    def is_done(self) -> bool:
        with self._lock:
            return self._done

    def get_result(self):
        with self._lock:
            return self._result

    # ── Control ────────────────────────────────────────────────────────────

    def cancel(self):
        """Signal the worker to stop and wait for it to exit."""
        self._cancel.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=15)

    def start_mixing(
        self,
        signals:     list,
        weights:     list,
        components:  list,
        rect:        dict,
        region_type: str  = "inner",
        dummy_delay: bool = False,
    ):
        """Cancel any previous run, then start a new background thread."""
        self.cancel()

        # Reset state
        self._cancel.clear()
        with self._lock:
            self._progress = 0
            self._result   = None
            self._done     = False

        self._thread = threading.Thread(
            target=self._run,
            args=(signals, weights, components, rect, region_type, dummy_delay),
            daemon=True,
        )
        self._thread.start()

    # ── Internal worker ────────────────────────────────────────────────────

    def _set_progress(self, value: int):
        with self._lock:
            self._progress = value

    def _run(self, signals, weights, components, rect, region_type, dummy_delay):
        try:
            # ── Dummy delay (10 × 1 s ticks) ─────────────────────────────
            if dummy_delay:
                for i in range(10):
                    if self._cancel.is_set():
                        return
                    self._set_progress(int((i + 1) * 5))   # 5% … 50%
                    time.sleep(1)

            # ── Stage 1: build region mask (10%) ──────────────────────────
            self._set_progress(10 if not dummy_delay else 55)
            if self._cancel.is_set():
                return

            # Derive shape from first signal for the mask
            import base64, io
            from PIL import Image
            import numpy as np
            b64 = signals[0]
            if "," in b64:
                b64 = b64.split(",", 1)[1]
            raw = base64.b64decode(b64)
            img = Image.open(io.BytesIO(raw)).convert("L")
            shape = (img.height, img.width)

            mask = None
            if rect:
                mask = create_region_mask(shape, rect, region_type)

            # ── Stage 2: run mix (progress 10→90) ─────────────────────────
            # Simulate step-by-step progress for UX
            steps = 8
            base = 55 if dummy_delay else 10
            span = 80

            for step in range(steps):
                if self._cancel.is_set():
                    return
                self._set_progress(base + int(span * step / steps))
                time.sleep(0.05)   # tiny tick so the bar visibly advances

            if self._cancel.is_set():
                return

            result_arr = mix(signals, weights, components, mask, region_type)

            # ── Stage 3: encode result (90→100) ───────────────────────────
            self._set_progress(90)
            if self._cancel.is_set():
                return

            from .image_signal import _encode_b64_gray
            result_b64 = _encode_b64_gray(result_arr.astype('float32') / 255.0)

            with self._lock:
                self._result   = result_b64
                self._progress = 100
                self._done     = True

        except Exception as exc:
            with self._lock:
                self._done     = True
                self._progress = 100
            raise exc
