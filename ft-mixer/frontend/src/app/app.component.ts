// app.component.ts — Part A: FT Magnitude/Phase Mixer

import { Component, ViewChildren, QueryList, OnDestroy } from '@angular/core';
import { CommonModule, TitleCasePipe } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { HttpClientModule } from '@angular/common/http';
import { Subject, Subscription, EMPTY, forkJoin, of } from 'rxjs';
import { catchError, debounceTime, finalize, switchMap, takeUntil } from 'rxjs/operators';

import { ImageViewerComponent } from './image-viewer/image-viewer.component';
import { ImageSignalService, FtComponents } from './image-viewer/image-signal.service';
import { FtEmphasizerComponent } from './ft-emphasizer/ft-emphasizer.component';
import { RegionState } from './image-viewer/image-viewer.component'; // still used by ViewerState.region

export type MixMode    = 'magnitude_phase' | 'real_imaginary';
export type RegionType = 'inner' | 'outer';
export type SizePolicy = 'smallest' | 'largest' | 'fixed';
export type FtComponent = 'magnitude' | 'phase' | 'real' | 'imaginary';

interface ViewerState {
  hasImage:    boolean;
  b64:         string;         // current (possibly resized) working copy — used for mixing
  originalB64: string;         // raw image as loaded — resize always starts from here
  ftData:      FtComponents | null;
  weightA:     number;
  weightB:     number;
  regionType:  RegionType;
  region:      RegionState;    // independent per-viewer region (cx, cy, w, h)
  includeOut1: boolean;
  includeOut2: boolean;
}

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [CommonModule, FormsModule, HttpClientModule, TitleCasePipe, ImageViewerComponent, FtEmphasizerComponent],
  templateUrl: './app.component.html',
  styleUrls: ['./app.component.scss'],
})
export class AppComponent implements OnDestroy {

  @ViewChildren(ImageViewerComponent) viewers!: QueryList<ImageViewerComponent>;

  viewerStates: ViewerState[] = Array.from({ length: 4 }, (_, i) => ({
    hasImage: false, b64: '', originalB64: '', ftData: null,
    weightA: 50, weightB: 50,
    regionType: 'inner' as RegionType,
    region: { cx: 0.5, cy: 0.5, w: 0.5, h: 0.5 },
    includeOut1: i < 2, includeOut2: i >= 2,
  }));

  // ── Tab state ─────────────────────────────────────────────────────────────
  activeTab: 'mixer' | 'emphasizer' = 'mixer';
  switchTab(tab: 'mixer' | 'emphasizer'): void { this.activeTab = tab; }

  // ── Theme toggle ───────────────────────────────────────────────────────────
  isDarkMode = true;
  toggleTheme(): void {
    this.isDarkMode = !this.isDarkMode;
    document.documentElement.setAttribute('data-theme', this.isDarkMode ? 'dark' : 'light');
  }

  // ── Mixer settings ────────────────────────────────────────────────────────
  mixMode:      MixMode = 'magnitude_phase';
  outputImage1  = '';
  outputImage2  = '';

  // ── Output FT viewer state ─────────────────────────────────────────────────
  outputFt1:          FtComponents | null = null;
  outputFt2:          FtComponents | null = null;
  outputFtComponent1: FtComponent = 'magnitude';
  outputFtComponent2: FtComponent = 'magnitude';
  isLoadingOutputFt1  = false;
  isLoadingOutputFt2  = false;

  // ── Output preview modal state ─────────────────────────────────────────
  outputPreviewOpen  = false;
  outputPreviewSrc   = '';
  outputPreviewLabel = '';

  // ── Resize settings ───────────────────────────────────────────────────────
  sizePolicy:     SizePolicy = 'smallest';
  keepAspectRatio = false;

  // ── Region sync ───────────────────────────────────────────────────────────
  syncRegion = false;
  fixedWidth      = 256;
  fixedHeight     = 256;

  // ── Progress / thread control ─────────────────────────────────────────────
  isMixing           = false;
  mixProgress        = 0;
  mixError           = '';
  simulateBottleneck = false;

  private _mixCancelToken = 0;
  private _progressTimer: ReturnType<typeof setInterval> | null = null;
  private _mixSub: Subscription | null = null;
  private readonly _destroy$    = new Subject<void>();
  private readonly _mixTrigger$ = new Subject<void>();
  private readonly _cancelMix$  = new Subject<void>();

  constructor(private svc: ImageSignalService) {}

  ngOnDestroy(): void {
    this._cancelPendingMix();
    this._cancelMix$.next();
    this._destroy$.next();
    this._destroy$.complete();
  }

  ngAfterViewInit(): void {
    this._mixTrigger$
      .pipe(
        debounceTime(120),
        switchMap(() => {
          const loaded1 = this.viewerStates.filter(vs => vs.hasImage && vs.b64 && vs.includeOut1);
          const loaded2 = this.viewerStates.filter(vs => vs.hasImage && vs.b64 && vs.includeOut2);

          if (loaded1.length === 0 && loaded2.length === 0) {
            this.isMixing = false; this.mixProgress = 0;
            this.mixError = 'Pick at least one image for Output 1 or Output 2.';
            this.outputImage1 = ''; this.outputImage2 = '';
            this.outputFt1 = null; this.outputFt2 = null;
            return EMPTY;
          }

          this._cancelPendingMix();
          const myToken = ++this._mixCancelToken;
          this.isMixing = true; this.mixError = ''; this.mixProgress = 0;
          this._startProgressSimulation();

          const out1$ = loaded1.length
            ? this.svc.mixImages({
                images:             loaded1.map(vs => vs.b64),
                weightsA:           loaded1.map(vs => vs.weightA),
                weightsB:           loaded1.map(vs => vs.weightB),
                mode:               this.mixMode,
                regions:            loaded1.map(vs => vs.region),
                regionTypes:        loaded1.map(vs => vs.regionType),
                simulateBottleneck: this.simulateBottleneck,
              }).pipe(catchError(() => of(null)))
            : of(null);

          const out2$ = loaded2.length
            ? this.svc.mixImages({
                images:             loaded2.map(vs => vs.b64),
                weightsA:           loaded2.map(vs => vs.weightA),
                weightsB:           loaded2.map(vs => vs.weightB),
                mode:               this.mixMode,
                regions:            loaded2.map(vs => vs.region),
                regionTypes:        loaded2.map(vs => vs.regionType),
                simulateBottleneck: this.simulateBottleneck,
              }).pipe(catchError(() => of(null)))
            : of(null);

          return forkJoin({ out1: out1$, out2: out2$ }).pipe(
            takeUntil(this._cancelMix$),
            finalize(() => {
              if (myToken !== this._mixCancelToken) return;
              this._stopProgressSimulation(100);
              this.isMixing = false;
            }),
          );
        }),
        takeUntil(this._destroy$),
      )
      .subscribe((res: { out1: { result: string } | null; out2: { result: string } | null }) => {
        this.outputImage1 = res.out1?.result ?? '';
        this.outputImage2 = res.out2?.result ?? '';
        this.mixError = (!res.out1 && !res.out2) ? 'Mix failed — is the backend running?' : '';

        // ── Fetch FT components for each output ───────────────────────────────
        if (this.outputImage1) {
          this.isLoadingOutputFt1 = true;
          this.svc.uploadImage(this.outputImage1).subscribe({
            next: (ft) => { this.outputFt1 = ft; this.isLoadingOutputFt1 = false; },
            error: ()  => { this.isLoadingOutputFt1 = false; },
          });
        } else {
          this.outputFt1 = null;
        }

        if (this.outputImage2) {
          this.isLoadingOutputFt2 = true;
          this.svc.uploadImage(this.outputImage2).subscribe({
            next: (ft) => { this.outputFt2 = ft; this.isLoadingOutputFt2 = false; },
            error: ()  => { this.isLoadingOutputFt2 = false; },
          });
        } else {
          this.outputFt2 = null;
        }
      });
  }

  // ── Helper: get FT image src for an output ────────────────────────────────
  getOutputFtSrc(ft: FtComponents | null, component: FtComponent): string {
    if (!ft) return '';
    return ft[component] ?? '';
  }

  // ── Image load callback ───────────────────────────────────────────────────
  onImageLoaded(event: { b64: string; index: number }): void {
    const vs = this.viewerStates[event.index];
    vs.hasImage    = true;
    vs.b64         = event.b64;
    vs.originalB64 = event.b64;  // lock in the original — never overwritten
    // Do NOT call requestMix() here — _applyUnifiedResize will do it after
    // the backend responds, ensuring all images are unified before mixing.
    this._applyUnifiedResize();
  }

  onFtDataChanged(event: { data: FtComponents; index: number }): void {
    const vs  = this.viewerStates[event.index];
    vs.ftData = event.data;
    // Sync vs.b64 with BC-adjusted image so the mixer uses the right pixels
    if (event.data.original) vs.b64 = event.data.original;
    this.requestMix();
  }

  onRegionStateChanged(event: { region: RegionState; index: number }): void {
    if (this.syncRegion) {
      this.viewerStates.forEach(vs => vs.region = { ...event.region });
      this.viewers.toArray().forEach(v => v?.syncRegionExternal({ ...event.region }));
    } else {
      this.viewerStates[event.index].region = event.region;
    }
    this.requestMix();
  }

  onSyncRegionChange(): void {
    if (!this.syncRegion) return;
    const first = this.viewerStates.find(vs => vs.hasImage);
    if (!first) return;
    const unified = { ...first.region };
    this.viewerStates.forEach(vs => vs.region = { ...unified });
    this.viewers.toArray().forEach(v => v?.syncRegionExternal({ ...unified }));
    this.requestMix();
  }

  // ── Resize all loaded images ──────────────────────────────────────────────
  private _applyUnifiedResize(): void {
    const loaded = this.viewerStates.filter(vs => vs.hasImage && vs.originalB64);
    if (loaded.length < 2) { this.requestMix(); return; }

    this.svc.resizeImages({
      images:          loaded.map(vs => vs.originalB64),
      policy:          this.sizePolicy,
      fixedWidth:      this.fixedWidth,
      fixedHeight:     this.fixedHeight,
      keepAspectRatio: this.keepAspectRatio,
    }).subscribe({
      next: (res) => {
        let ri = 0;
        const viewerArr = this.viewers.toArray();
        this.viewerStates.forEach((vs, i) => {
          if (vs.hasImage && vs.originalB64 && res.images[ri]) {
            vs.ftData = res.images[ri];
            vs.b64    = res.images[ri].original;
            viewerArr[i]?.applyExternalFtData(res.images[ri]);
            ri++;
          }
        });
        this.requestMix();
      },
    });
  }

  onResizePolicyChange(): void { this._applyUnifiedResize(); }

  onRegionChange(): void {
    const viewerArr = this.viewers.toArray();
    this.viewerStates.forEach((vs, i) => { if (vs.hasImage) viewerArr[i]?.refreshOverlay(); });
    this.requestMix();
  }

  requestMix(): void { this._mixTrigger$.next(); }

  cancelMix(): void {
    this._cancelMix$.next();
    this._cancelPendingMix();
  }

  private _cancelPendingMix(): void {
    this._mixCancelToken++;
    if (this._mixSub) { this._mixSub.unsubscribe(); this._mixSub = null; }
    this._stopProgressSimulation(0);
    this.isMixing = false;
  }

  private _startProgressSimulation(): void {
    this.mixProgress = 5;
    this._progressTimer = setInterval(() => {
      if (this.mixProgress < 85) {
        this.mixProgress += Math.random() * 8;
        if (this.mixProgress > 85) this.mixProgress = 85;
      }
    }, 300);
  }

  private _stopProgressSimulation(finalValue: number): void {
    if (this._progressTimer) { clearInterval(this._progressTimer); this._progressTimer = null; }
    this.mixProgress = finalValue;
  }

  get loadedCount(): number { return this.viewerStates.filter(vs => vs.hasImage).length; }
  trackByIndex(index: number): number { return index; }

  // ── Output preview & download ──────────────────────────────────────────
  openOutputPreview(src: string, label: string): void {
    this.outputPreviewSrc   = src;
    this.outputPreviewLabel = label;
    this.outputPreviewOpen  = true;
  }

  closeOutputPreview(): void {
    this.outputPreviewOpen = false;
    this.outputPreviewSrc  = '';
  }

  downloadOutput(src: string, filename: string): void {
    if (!src) return;
    const a = document.createElement('a');
    a.href     = src;
    a.download = filename;
    a.click();
  }

  // Add this new helper method
  getTitleCase(str: string): string {
    if (!str) return '';
    return str.charAt(0).toUpperCase() + str.slice(1);
  }
}