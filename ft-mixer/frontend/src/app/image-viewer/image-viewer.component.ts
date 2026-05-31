// image-viewer.component.ts — Single viewport for Part A

import {
  Component, ElementRef, OnDestroy, ViewChild,
  Input, Output, EventEmitter, OnInit,
} from '@angular/core';
import { CommonModule, TitleCasePipe } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ImageSignalService, FtComponents } from './image-signal.service';

export type FtComponent = 'magnitude' | 'phase' | 'real' | 'imaginary';

export interface RegionState {
  cx: number;  // normalized center-x  (0–1)
  cy: number;  // normalized center-y  (0–1)
  w:  number;  // width  as fraction of canvas width   (0–1)
  h:  number;  // height as fraction of canvas height  (0–1)
}

@Component({
  selector: 'app-image-viewer',
  standalone: true,
  imports: [CommonModule, FormsModule, TitleCasePipe],
  templateUrl: './image-viewer.component.html',
  styleUrls: ['./image-viewer.component.scss'],
})
export class ImageViewerComponent implements OnInit, OnDestroy {

  @Input() label = 'Image';
  @Input() index = 0;
  @Input() regionType: 'inner' | 'outer' = 'inner';
  @Input() showRegionOverlay = false;
  /** When true, clicking the FT canvas does NOT open the preview modal */
  @Input() disableFtPreview = false;

  @Input() set externalData(data: FtComponents | null) {
    if (data) this._applyFtDataExternal(data);
  }

  @Output() imageLoaded        = new EventEmitter<{ b64: string; index: number }>();
  @Output() ftDataChanged      = new EventEmitter<{ data: FtComponents; index: number }>();
  @Output() regionStateChanged = new EventEmitter<{ region: RegionState; index: number }>();

  @ViewChild('originalCanvas', { static: true }) originalRef!: ElementRef<HTMLCanvasElement>;
  @ViewChild('ftCanvas',       { static: true }) ftRef!:       ElementRef<HTMLCanvasElement>;
  @ViewChild('fileInput',      { static: true }) fileInputRef!: ElementRef<HTMLInputElement>;

  ftComponent: FtComponent = 'magnitude';
  brightness  = 0;
  contrast    = 100;
  ftBrightness = 0;
  ftContrast   = 100;
  isLoading   = false;
  hasImage    = false;
  isRegionSelectMode = false;

  // ── Preview modal state ──────────────────────────────────────────────────
  previewOpen  = false;
  previewSrc   = '';

  // ── Click vs dblclick disambiguation ─────────────────────────────────────
  private _clickTimer: ReturnType<typeof setTimeout> | null = null;
  private _lastClickTime = 0;
  private static readonly CLICK_DELAY = 250; // ms window to detect double-click
  previewMode: 'original' | 'ft' = 'original';

  // Independent per-viewer region — never shared with other viewers
  region: RegionState = { cx: 0.5, cy: 0.5, w: 0.5, h: 0.5 };

  // B/C drag state
  private _isDragging          = false;
  private _dragStartX          = 0;
  private _dragStartY          = 0;
  private _dragStartBrightness = 0;
  private _dragStartContrast   = 100;

  // Region drag state
  private _regionDragMode: 'none' | 'move' | 'resize' = 'none';
  private _regionResizeHandle: 'corner' | 'top' | 'bottom' | 'left' | 'right' = 'corner';
  private _regionEdgeHover: 'top' | 'bottom' | 'left' | 'right' | null = null;
  private readonly EDGE_THRESHOLD = 8; // px — how close to an edge triggers resize-cursor
  private _regionDragStartX  = 0;
  private _regionDragStartY  = 0;
  private _regionDragStartCx = 0.5;
  private _regionDragStartCy = 0.5;
  private _regionDragStartW  = 0.5;
  private _regionDragStartH  = 0.5;
  private _regionEmitTimer:   ReturnType<typeof setTimeout> | null = null;
  private _pendingRegion:     RegionState | null = null;

  // Bound references for document-level drag (needed for removeEventListener)
  private _docMouseMove = (e: MouseEvent) => this._onDocRegionMove(e);
  private _docMouseUp   = (e: MouseEvent) => this._onDocRegionUp(e);

  private _ftSources: Record<FtComponent, string> = {
    magnitude: '', phase: '', real: '', imaginary: '',
  };
  private _originalB64    = '';
  private _bcAdjustedB64  = '';   // BC-adjusted working copy — used for overlay & FT display
  private _rawOriginalB64 = '';
  private _bcDebounce:      ReturnType<typeof setTimeout> | null = null;
  private _overlayDebounce: ReturnType<typeof setTimeout> | null = null;

  constructor(private svc: ImageSignalService) {}
  ngOnInit(): void {}
  ngOnDestroy(): void {
    if (this._bcDebounce)      clearTimeout(this._bcDebounce);
    if (this._overlayDebounce) clearTimeout(this._overlayDebounce);
    if (this._regionEmitTimer) clearTimeout(this._regionEmitTimer);
    if (this._clickTimer)      clearTimeout(this._clickTimer);
    document.removeEventListener('mousemove', this._docMouseMove);
    document.removeEventListener('mouseup',   this._docMouseUp);
  }

  // ── File handling ─────────────────────────────────────────────────────────

  /** Single unified click handler — distinguishes single vs double click by timing */
  onZoneClick(mode: 'original' | 'ft', event: MouseEvent): void {
    event.stopPropagation();
    const now = Date.now();
    const gap  = now - this._lastClickTime;
    this._lastClickTime = now;

    if (gap < ImageViewerComponent.CLICK_DELAY) {
      // Second click arrived within window → treat as double-click: upload
      if (this._clickTimer) { clearTimeout(this._clickTimer); this._clickTimer = null; }
      this.fileInputRef.nativeElement.click();
      this._lastClickTime = 0; // reset so a third click starts fresh
    } else {
      // First click — wait to see if a second arrives
      if (this._clickTimer) { clearTimeout(this._clickTimer); this._clickTimer = null; }
      this._clickTimer = setTimeout(() => {
        this._clickTimer = null;
        // Single click confirmed — open preview if image present
        if (mode === 'original' && this.hasImage) {
          this.previewMode = 'original';
          this.previewSrc  = this._originalB64 || '';
          if (this.previewSrc) this.previewOpen = true;
        } else if (mode === 'ft' && this.hasImage && !this.disableFtPreview) {
          this.previewMode = 'ft';
          this.previewSrc  = this._ftSources[this.ftComponent] || '';
          if (this.previewSrc) this.previewOpen = true;
        } else if (!this.hasImage) {
          // No image yet — single click also opens file picker
          this.fileInputRef.nativeElement.click();
        }
      }, ImageViewerComponent.CLICK_DELAY);
    }
  }

  onFileSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    const file  = input?.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => this._uploadImage(reader.result as string);
    reader.readAsDataURL(file);
    input.value = '';
  }

  private _uploadImage(b64: string): void {
    this.isLoading = true;
    this._rawOriginalB64 = b64;
    this.svc.uploadImage(b64).subscribe({
      next: (data) => {
        this._applyFtData(data);
        this.isLoading = false;
        this.imageLoaded.emit({ b64, index: this.index });
        this.ftDataChanged.emit({ data, index: this.index });
      },
      error: () => { this.isLoading = false; },
    });
  }

  // ── Apply FT data ─────────────────────────────────────────────────────────
  private _applyFtData(data: FtComponents): void {
    this.hasImage      = true;
    this.brightness    = 0;
    this.contrast      = 100;
    this._ftSources    = { magnitude: data.magnitude, phase: data.phase, real: data.real, imaginary: data.imaginary };
    this._originalB64  = data.original;
    this._bcAdjustedB64 = data.original;   // no BC applied yet — adjusted = original
    this._drawCanvas(this.originalRef.nativeElement, data.original);
    this._refreshFtCanvas();
  }

  private _applyFtDataExternal(data: FtComponents): void {
    this.hasImage     = true;
    this._originalB64 = data.original;

    // Re-apply existing B/C if the user has set non-default values,
    // so that uploading a new image into another slot doesn't reset this viewer's edits.
    const hasCustomBC = this.brightness !== 0 || this.contrast !== 100;
    if (hasCustomBC) {
      const brightNorm   = this.brightness / 100;
      const contrastNorm = this.contrast   / 100;
      this.svc.applyBrightnessContrast(data.original, brightNorm, contrastNorm).subscribe({
        next: (res) => {
          this._bcAdjustedB64 = res.image;
          this._drawCanvas(this.originalRef.nativeElement, res.image);
          this.svc.uploadImage(res.image).subscribe({
            next: (ftData) => {
              this._ftSources = { magnitude: ftData.magnitude, phase: ftData.phase, real: ftData.real, imaginary: ftData.imaginary };
              this._refreshFtCanvas();
              this.ftDataChanged.emit({ data: ftData, index: this.index });
            },
          });
        },
      });
    } else {
      this._ftSources    = { magnitude: data.magnitude, phase: data.phase, real: data.real, imaginary: data.imaginary };
      this._bcAdjustedB64 = data.original;
      this._drawCanvas(this.originalRef.nativeElement, data.original);
      this._refreshFtCanvas();
    }
  }

  // ── FT component switching ────────────────────────────────────────────────
  onFtComponentChange(): void { if (this.hasImage) this._refreshFtCanvas(); }

  private _refreshFtCanvas(): void {
    if (this.showRegionOverlay && this._originalB64) {
      this._scheduleOverlayUpdate();
    } else {
      const src = this._ftSources[this.ftComponent];
      if (src) this._drawFtWithBC(src);
    }
  }

  /** Draws the FT canvas applying independent FT brightness/contrast via Canvas2D filter */
  private _drawFtWithBC(b64: string): void {
    const canvas = this.ftRef.nativeElement;
    const ctx    = canvas.getContext('2d')!;
    const img    = new Image();
    img.onload = () => {
      canvas.width  = img.width;
      canvas.height = img.height;
      const cont   = this.ftContrast / 100;
      const bright = 1 + this.ftBrightness / 100;
      ctx.filter = `contrast(${cont}) brightness(${bright})`;
      ctx.drawImage(img, 0, 0);
      ctx.filter = 'none';
    };
    img.src = b64;
  }

  // ── Region overlay ────────────────────────────────────────────────────────
  private _scheduleOverlayUpdate(): void {
    if (this._overlayDebounce) clearTimeout(this._overlayDebounce);
    this._overlayDebounce = setTimeout(() => this._applyOverlay(), 80);
  }

  private _applyOverlay(): void {
    // Use the BC-adjusted image so the FT overlay reflects brightness/contrast edits
    const src = this._bcAdjustedB64 || this._originalB64;
    if (!src) return;
    this.svc.getRegionOverlay(
      src, this.ftComponent,
      this.region.w * 100, this.region.h * 100,
      this.region.cx, this.region.cy,
      this.regionType
    ).subscribe({
      next: (res) => this._drawCanvas(this.ftRef.nativeElement, res.image),
      error: () => {
        const ftSrc = this._ftSources[this.ftComponent];
        if (ftSrc) this._drawCanvas(this.ftRef.nativeElement, ftSrc);
      },
    });
  }

  refreshOverlay(): void { if (this.hasImage) this._refreshFtCanvas(); }

  // ── Canvas drawing ────────────────────────────────────────────────────────
  private _drawCanvas(canvas: HTMLCanvasElement, b64: string): void {
    const ctx = canvas.getContext('2d')!;
    const img = new Image();
    img.onload = () => { canvas.width = img.width; canvas.height = img.height; ctx.drawImage(img, 0, 0); };
    img.src = b64;
  }

  drawImage(canvas: HTMLCanvasElement, b64: string): void { this._drawCanvas(canvas, b64); }

  // ── Mouse drag B/C (whole viewer-wrapper) ────────────────────────────────
  onMouseDown(event: MouseEvent): void {
    if ((event.target as HTMLElement).tagName === 'INPUT') return;
    if (this._regionDragMode !== 'none') return;
    this._isDragging = true;
    this._dragStartX = event.clientX;
    this._dragStartY = event.clientY;
    this._dragStartBrightness = this.brightness;
    this._dragStartContrast   = this.contrast;
  }

  onMouseMove(event: MouseEvent): void {
    if (!this._isDragging || !this.hasImage) return;
    const dx = event.clientX - this._dragStartX;
    const dy = event.clientY - this._dragStartY;
    this.brightness = Math.max(-100, Math.min(100, this._dragStartBrightness + Math.round(dx / 3)));
    this.contrast   = Math.max(0,    Math.min(400, this._dragStartContrast   - Math.round(dy / 3)));
    this._scheduleBcUpdate();
  }

  onMouseUp(): void { this._isDragging = false; }

  // ── FT canvas region drag ─────────────────────────────────────────────────

  /** Detect which edge the pointer is near and update cursor accordingly. */
  onRegionBoxMouseMove(event: MouseEvent): void {
    if (!this.isRegionSelectMode || this._regionDragMode !== 'none') return;
    const el   = event.currentTarget as HTMLElement;
    const rect = el.getBoundingClientRect();
    const x    = event.clientX - rect.left;
    const y    = event.clientY - rect.top;
    const t    = this.EDGE_THRESHOLD;

    if      (y <= t)             this._regionEdgeHover = 'top';
    else if (y >= rect.height - t) this._regionEdgeHover = 'bottom';
    else if (x <= t)             this._regionEdgeHover = 'left';
    else if (x >= rect.width  - t) this._regionEdgeHover = 'right';
    else                          this._regionEdgeHover = null;

    const cursorMap: Record<string, string> = {
      top: 'ns-resize', bottom: 'ns-resize',
      left: 'ew-resize', right: 'ew-resize',
    };
    if (this._regionEdgeHover) {
      el.style.cursor = cursorMap[this._regionEdgeHover];
    } else {
      el.style.cursor = '';
    }
  }

  onRegionBoxMouseLeave(event: MouseEvent): void {
    if (this._regionDragMode !== 'none') return; // keep cursor while dragging
    this._regionEdgeHover = null;
    (event.currentTarget as HTMLElement).style.cursor = '';
  }

  onRegionMouseDown(event: MouseEvent, handle?: string): void {
    if (!this.hasImage || !this.isRegionSelectMode) return;
    event.preventDefault();
    event.stopPropagation();
    this._isDragging = false;

    // Explicit handle (from nub click) > edge hover detected by mousemove > move
    const effectiveHandle = handle ?? this._regionEdgeHover ?? null;
    this._regionDragMode     = effectiveHandle ? 'resize' : 'move';
    this._regionResizeHandle = (effectiveHandle as any) || 'corner';
    this._regionDragStartX  = event.clientX;
    this._regionDragStartY  = event.clientY;
    this._regionDragStartCx = this.region.cx;
    this._regionDragStartCy = this.region.cy;
    this._regionDragStartW  = this.region.w;
    this._regionDragStartH  = this.region.h;

    // Attach to document so drag keeps working when mouse leaves the element
    document.addEventListener('mousemove', this._docMouseMove);
    document.addEventListener('mouseup',   this._docMouseUp);
  }

  private _onDocRegionMove(event: MouseEvent): void {
    if (this._regionDragMode === 'none') return;
    event.preventDefault();
    const canvas = this.ftRef?.nativeElement;
    if (!canvas) return;
    const rect = canvas.getBoundingClientRect();
    const dx   = event.clientX - this._regionDragStartX;
    const dy   = event.clientY - this._regionDragStartY;

    if (this._regionDragMode === 'move') {
      const newCx = Math.max(0, Math.min(1, this._regionDragStartCx + dx / rect.width));
      const newCy = Math.max(0, Math.min(1, this._regionDragStartCy + dy / rect.height));
      this.region = { ...this.region, cx: newCx, cy: newCy };
    } else {
      const handle = this._regionResizeHandle;
      let { cx, cy, w, h } = this.region;

      if (handle === 'top' || handle === 'bottom' || handle === 'corner') {
        const deltaH = (handle === 'top' ? -dy : dy) / rect.height;
        h = Math.max(0.05, Math.min(1, this._regionDragStartH + deltaH));
        if (handle === 'top') {
          // Move cy so top edge stays anchored
          cy = Math.max(h / 2, Math.min(1 - h / 2,
            this._regionDragStartCy - (h - this._regionDragStartH) / 2));
        }
      }
      if (handle === 'left' || handle === 'right' || handle === 'corner') {
        const deltaW = (handle === 'left' ? -dx : dx) / rect.width;
        w = Math.max(0.05, Math.min(1, this._regionDragStartW + deltaW));
        if (handle === 'left') {
          cx = Math.max(w / 2, Math.min(1 - w / 2,
            this._regionDragStartCx - (w - this._regionDragStartW) / 2));
        }
      }
      // Clamp cx/cy so the box never leaves the canvas
      cx = Math.max(w / 2, Math.min(1 - w / 2, cx));
      cy = Math.max(h / 2, Math.min(1 - h / 2, cy));
      this.region = { cx, cy, w, h };
    }

    this._scheduleRegionEmit();
    this._scheduleOverlayUpdate();
  }

  private _onDocRegionUp(_event: MouseEvent): void {
    document.removeEventListener('mousemove', this._docMouseMove);
    document.removeEventListener('mouseup',   this._docMouseUp);
    this._regionDragMode = 'none';
    this._flushPendingRegion();
  }

  // Template still binds these — they are no-ops since document handles it
  onRegionMouseMove(_event: MouseEvent): void {}
  onRegionMouseUp(_event?: MouseEvent):  void {}

  toggleRegionSelectMode(): void {
    if (!this.hasImage) return;
    this.isRegionSelectMode = !this.isRegionSelectMode;
    this._regionDragMode = 'none';
  }

  onRegionWheel(event: WheelEvent): void {
    if (!this.hasImage || !this.isRegionSelectMode) return;
    event.preventDefault();
    event.stopPropagation();
    const step  = event.shiftKey ? 0.01 : 0.025;
    const delta = event.deltaY > 0 ? -step : step;
    const newW  = Math.max(0.05, Math.min(1, this.region.w + delta));
    const newH  = Math.max(0.05, Math.min(1, this.region.h + delta));
    this.region = { ...this.region, w: newW, h: newH };
    this._scheduleRegionEmit();
    this._scheduleOverlayUpdate();
  }

  onRegionKeyDown(event: KeyboardEvent): void {
    if (!this.hasImage || !this.isRegionSelectMode) return;
    const step = event.shiftKey ? 0.01 : 0.025;
    let { cx, cy, w, h } = this.region;
    let changed = false;
    if (event.key === 'ArrowRight') { cx = Math.min(1, cx + step); changed = true; }
    if (event.key === 'ArrowLeft')  { cx = Math.max(0, cx - step); changed = true; }
    if (event.key === 'ArrowDown')  { cy = Math.min(1, cy + step); changed = true; }
    if (event.key === 'ArrowUp')    { cy = Math.max(0, cy - step); changed = true; }
    if (event.key === '+')          { w = Math.min(1, w + step); h = Math.min(1, h + step); changed = true; }
    if (event.key === '-')          { w = Math.max(0.05, w - step); h = Math.max(0.05, h - step); changed = true; }
    if (event.key === 'Escape')     { this.isRegionSelectMode = false; return; }
    if (!changed) return;
    event.preventDefault();
    this.region = { cx, cy, w, h };
    this._scheduleRegionEmit();
    this._scheduleOverlayUpdate();
  }

  private _scheduleRegionEmit(): void {
    this._pendingRegion = { ...this.region };
    if (this._regionEmitTimer) return;
    this._regionEmitTimer = setTimeout(() => {
      this._regionEmitTimer = null;
      this._flushPendingRegion();
    }, 45);
  }

  private _flushPendingRegion(): void {
    if (!this._pendingRegion) return;
    const region = this._pendingRegion;
    this._pendingRegion = null;
    this.regionStateChanged.emit({ region, index: this.index });
  }

  // ── Region box CSS ────────────────────────────────────────────────────────
  get regionBoxStyle(): Record<string, string> {
    const canvas = this.ftRef?.nativeElement;
    if (!canvas) return { width: '0px', height: '0px', left: '0px', top: '0px' };
    const canvasRect = canvas.getBoundingClientRect();
    const zone       = canvas.closest('.canvas-zone') as HTMLElement | null;
    const zoneRect   = zone ? zone.getBoundingClientRect() : canvasRect;

    // Offset of the canvas inside the zone (zone is position:relative, overlay is inset:0)
    const offsetX = canvasRect.left - zoneRect.left;
    const offsetY = canvasRect.top  - zoneRect.top;

    const boxW = Math.max(4, Math.round(canvasRect.width  * this.region.w));
    const boxH = Math.max(4, Math.round(canvasRect.height * this.region.h));
    return {
      width:  `${boxW}px`,
      height: `${boxH}px`,
      left:   `${Math.round(offsetX + canvasRect.width  * this.region.cx - boxW / 2)}px`,
      top:    `${Math.round(offsetY + canvasRect.height * this.region.cy - boxH / 2)}px`,
    };
  }

  get regionWPct(): number { return Math.round(this.region.w * 100); }
  get regionHPct(): number { return Math.round(this.region.h * 100); }
  get isRegionDragging(): boolean { return this._regionDragMode !== 'none'; }

  // ── Slider B/C handlers ───────────────────────────────────────────────────
  onBrightnessChange(): void { this._scheduleBcUpdate(); }
  onContrastChange():   void { this._scheduleBcUpdate(); }

  private _scheduleBcUpdate(): void {
    if (this._bcDebounce) clearTimeout(this._bcDebounce);
    this._bcDebounce = setTimeout(() => this._applyBC(), 80);
  }

  private _applyBC(): void {
    if (!this._originalB64) return;
    const brightNorm   = this.brightness / 100;
    const contrastNorm = this.contrast   / 100;
    this.svc.applyBrightnessContrast(this._originalB64, brightNorm, contrastNorm).subscribe({
      next: (res) => {
        this._bcAdjustedB64 = res.image;
        this._drawCanvas(this.originalRef.nativeElement, res.image);

        // Fetch FT of the BC-adjusted image so _ftSources stay current
        // (used by the non-overlay path and by ftDataChanged consumers).
        this.svc.uploadImage(res.image).subscribe({
          next: (ftData) => {
            this._ftSources = {
              magnitude: ftData.magnitude,
              phase:     ftData.phase,
              real:      ftData.real,
              imaginary: ftData.imaginary,
            };
            // _refreshFtCanvas now uses _bcAdjustedB64 in _applyOverlay,
            // so the FT canvas correctly reflects the BC-adjusted image.
            this._refreshFtCanvas();
            this.ftDataChanged.emit({ data: ftData, index: this.index });
          },
        });
      },
    });
  }

  onResetBC(): void {
    this.brightness = 0;
    this.contrast   = 100;
    if (this._originalB64) {
      this._bcAdjustedB64 = this._originalB64;   // reset adjusted back to original
      this._drawCanvas(this.originalRef.nativeElement, this._originalB64);
      this._refreshFtCanvas();
      this.svc.uploadImage(this._originalB64).subscribe({
        next: (ftData) => {
          this._ftSources = { magnitude: ftData.magnitude, phase: ftData.phase, real: ftData.real, imaginary: ftData.imaginary };
          this._refreshFtCanvas();
          this.ftDataChanged.emit({ data: ftData, index: this.index });
        },
      });
    }
  }

  // ── FT B/C handlers ──────────────────────────────────────────────────────
  onFtBrightnessChange(): void { if (this.hasImage) this._refreshFtCanvas(); }
  onFtContrastChange():   void { if (this.hasImage) this._refreshFtCanvas(); }
  onResetFtBC(): void {
    this.ftBrightness = 0;
    this.ftContrast   = 100;
    if (this.hasImage) this._refreshFtCanvas();
  }

  // ── Public API ────────────────────────────────────────────────────────────
  syncRegionExternal(region: RegionState): void {
    this.region = { ...region };
    this._scheduleOverlayUpdate();
  }

  get originalBase64(): string { return this._rawOriginalB64 || this._originalB64; }
  get ftSources() { return this._ftSources; }
  applyExternalFtData(data: FtComponents): void { this._applyFtDataExternal(data); }

  // ── Preview modal ─────────────────────────────────────────────────────────
  openPreview(mode: 'original' | 'ft', _event?: MouseEvent): void {
    this.previewMode = mode;
    this.previewSrc  = mode === 'original'
      ? (this._originalB64 || '')
      : (this._ftSources[this.ftComponent] || '');
    if (this.previewSrc) this.previewOpen = true;
  }

  closePreview(): void {
    this.previewOpen = false;
    this.previewSrc  = '';
  }

  downloadPreview(): void {
    if (!this.previewSrc) return;
    const a    = document.createElement('a');
    const name = this.previewMode === 'original'
      ? `${this.label.replace(/\s+/g, '_')}_original.png`
      : `${this.label.replace(/\s+/g, '_')}_${this.ftComponent}.png`;
    a.href     = this.previewSrc;
    a.download = name;
    a.click();
  }
}