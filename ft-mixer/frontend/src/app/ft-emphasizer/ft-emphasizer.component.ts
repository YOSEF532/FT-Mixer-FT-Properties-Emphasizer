// ft-emphasizer.component.ts

import {
  Component, ElementRef, ViewChild, OnDestroy,
} from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { ImageSignalService, FtComponents } from '../image-viewer/image-signal.service';

type FtComponent = 'magnitude' | 'phase' | 'real' | 'imaginary';
type ApplyTarget = 'spatial' | 'ft';

@Component({
  selector: 'app-ft-emphasizer',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './ft-emphasizer.component.html',
  styleUrls: ['./ft-emphasizer.component.scss'],
})
export class FtEmphasizerComponent implements OnDestroy {

  // ── Canvas refs ────────────────────────────────────────────────────────────
  @ViewChild('inputSpatialCanvas')  inputSpatialRef!:  ElementRef<HTMLCanvasElement>;
  @ViewChild('inputFtCanvas')       inputFtRef!:       ElementRef<HTMLCanvasElement>;
  @ViewChild('outputSpatialCanvas') outputSpatialRef!: ElementRef<HTMLCanvasElement>;
  @ViewChild('outputFtCanvas')      outputFtRef!:      ElementRef<HTMLCanvasElement>;
  @ViewChild('fileInput')           fileInputRef!:     ElementRef<HTMLInputElement>;

  // ── State ──────────────────────────────────────────────────────────────────
  isLoadingInput  = false;
  hasInputImage   = false;
  hasOutputImage  = false;
  isApplying      = false;

  // ── Emphasizer preview modal state ─────────────────────────────────────
  empPreviewOpen       = false;
  empPreviewSrc        = '';
  empPreviewTitle      = '';
  empPreviewColorClass = '';

  // ── Click vs double-click disambiguation ──────────────────────────────────
  private _clickTimer: ReturnType<typeof setTimeout> | null = null;
  private _lastClickTime = 0;
  private static readonly CLICK_DELAY = 250;

  opStatusMessage = '';
  opStatusIsError = false;

  // FT component selectors — input and output independently
  inputFtComponent:  FtComponent = 'magnitude';
  outputFtComponent: FtComponent = 'magnitude';

  // Raw data kept in memory
  private _ftData:        FtComponents | null = null;
  private _inputImageB64: string | null       = null;
  // Last full FT result for re-rendering when the component selector changes
  private _lastFtResult: Record<string, string> | null = null;

  // ── Operations sidebar ────────────────────────────────────────────────────

  // ── User mode ──────────────────────────────────────────────────────────────
  userMode: 'technical' | 'simple' = 'technical';

  selectedOperation: 'shift' | 'window' | 'stretch' | 'differentiate' | 'integrate' | 'mirror' | 'make_even' | 'make_odd' | 'rotate' | 'complex_exp' = 'shift';

  operationOptions = [
    { value: 'shift',         label: 'Shift'              },
    { value: 'window',        label: '2D Window Multiply'  },
    { value: 'stretch',       label: 'Stretch / Scale'     },
    { value: 'differentiate', label: 'Differentiate'       },
    { value: 'integrate',     label: 'Integrate'           },
    { value: 'mirror',        label: 'Mirror / Symmetry'   },
    { value: 'make_even',     label: 'Make Even'           },
    { value: 'make_odd',      label: 'Make Odd'            },
    { value: 'rotate',        label: 'Rotate'              },
    { value: 'complex_exp',   label: 'Complex Exponential' },
  ];

  simpleOperationOptions = [
    { value: 'shift',         label: 'Move Image'          },
    { value: 'window',        label: 'Blur / Soften'       },
    { value: 'stretch',       label: 'Zoom In / Out'       },
    { value: 'differentiate', label: 'Find Edges'          },
    { value: 'integrate',     label: 'Smooth Tones'        },
    { value: 'mirror',        label: 'Flip'                },
    { value: 'make_even',     label: 'Symmetrize'          },
    { value: 'make_odd',      label: 'Extract Contrast'    },
    { value: 'rotate',        label: 'Spin'                },
    { value: 'complex_exp',   label: 'Add Wave Pattern'    },
  ];

  get activeOperationOptions() {
    return this.userMode === 'simple' ? this.simpleOperationOptions : this.operationOptions;
  }

  // ── Per-operation "Apply on" — single mutually exclusive choice ────────────
  shiftTarget:   ApplyTarget = 'spatial';
  windowTarget:  ApplyTarget = 'spatial';
  stretchTarget: ApplyTarget = 'spatial';
  diffTarget:    ApplyTarget = 'spatial';

  // ── Shift parameters ───────────────────────────────────────────────────────
  shiftX    = 0;
  shiftY    = 0;
  shiftXMin = -512;
  shiftXMax =  512;
  shiftYMin = -512;
  shiftYMax =  512;
  cyclicShift = true;
  flipImage   = false;
  shiftFill: 'black' | 'white' | 'mirror' = 'black';

  // ── Window parameters ──────────────────────────────────────────────────────
  windowMode: 'single' | 'conv' = 'single';

  windowType: 'rectangular' | 'gaussian' | 'hamming' | 'hanning' | 'blackman' | 'bartlett' = 'hanning';

  windowTypeOptions = [
    { value: 'rectangular', label: 'Rectangular' },
    { value: 'gaussian',    label: 'Gaussian'    },
    { value: 'hamming',     label: 'Hamming'     },
    { value: 'hanning',     label: 'Hanning'     },

  ];

  // Single-window params
  winHeight = 100;
  winWidth  = 100;
  sigmaY    = 25;
  sigmaX    = 25;

  // Conv-mode params (shared across all window types)
  convKernelH  = 15;
  convKernelW  = 15;
  convOverlap  = 50;
  // Conv gaussian-specific
  convSigmaY   = 33;
  convSigmaX   = 33;

  // ── Stretch parameters ─────────────────────────────────────────────────────
  stretchFactorX  = 1.0;
  stretchFactorY  = 1.0;
  stretchLinkAxes = true;

  // ── Differentiate / Integrate shared parameters ────────────────────────────
  diffIntAxes: 'x' | 'y' | 'xy' = 'xy';

  // ── Mirror parameters ──────────────────────────────────────────────────────
  mirrorAxis:      'x' | 'y' | 'origin' = 'y';
  mirrorDuplicate  = false;
  mirrorTarget: ApplyTarget = 'spatial';
  makeEvenTarget: ApplyTarget = 'spatial';
  makeOddTarget:  ApplyTarget = 'spatial';
  // ── Rotate parameters ──────────────────────────────────────────────────────
  rotateAngle   = 0;
  rotateExpand  = false;
  rotateTarget: ApplyTarget = 'spatial';
  // ── Complex Exponential parameters ─────────────────────────────────────────
  cexpMagnitude = 1.0;
  cexpFreqX     = 0;
  cexpFreqY     = 0;
  cexpFreqXMin  = -256;
  cexpFreqXMax  =  256;
  cexpFreqYMin  = -256;
  cexpFreqYMax  =  256;
  cexpTarget: ApplyTarget = 'spatial';

  // ── Multi-FT state ──────────────────────────────────────────────────────
  multiFtN: number = 1;
  multiFtResultIsSpatial: boolean = false;


  constructor(private svc: ImageSignalService) {}

  ngOnDestroy(): void {
    if (this._clickTimer) clearTimeout(this._clickTimer);
  }

  // ── File loading ───────────────────────────────────────────────────────────

  onInputSpatialCanvasClick(event: MouseEvent): void {
    event.stopPropagation();
    const now = Date.now();
    const gap = now - this._lastClickTime;
    this._lastClickTime = now;

    if (gap < FtEmphasizerComponent.CLICK_DELAY) {
      // Double-click: open file picker
      if (this._clickTimer) { clearTimeout(this._clickTimer); this._clickTimer = null; }
      this.fileInputRef.nativeElement.click();
      this._lastClickTime = 0;
    } else {
      // First click: wait to confirm single, then open preview
      if (this._clickTimer) { clearTimeout(this._clickTimer); this._clickTimer = null; }
      this._clickTimer = setTimeout(() => {
        this._clickTimer = null;
        if (this.hasInputImage) {
          this._doOpenEmpPreview('input-spatial');
        } else {
          this.fileInputRef.nativeElement.click();
        }
      }, FtEmphasizerComponent.CLICK_DELAY);
    }
  }

  onFileSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    const file  = input?.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => this._loadImage(reader.result as string);
    reader.readAsDataURL(file);
    input.value = '';
  }

  private _loadImage(b64: string): void {
    this.isLoadingInput   = true;
    this._inputImageB64   = b64;
    this.hasOutputImage   = false;
    this.opStatusMessage  = '';
    this._lastFtResult    = null;

    const img = new Image();
    img.onload = () => {
      const hw = Math.round(img.width  / 2);
      const hh = Math.round(img.height / 2);
      this.shiftXMin = -hw; this.shiftXMax = hw;
      this.shiftYMin = -hh; this.shiftYMax = hh;
      this.shiftX = Math.max(this.shiftXMin, Math.min(this.shiftXMax, this.shiftX));
      this.shiftY = Math.max(this.shiftYMin, Math.min(this.shiftYMax, this.shiftY));
      this.cexpFreqXMin = -hw; this.cexpFreqXMax = hw;
      this.cexpFreqYMin = -hh; this.cexpFreqYMax = hh;
      this.cexpFreqX = Math.max(this.cexpFreqXMin, Math.min(this.cexpFreqXMax, this.cexpFreqX));
      this.cexpFreqY = Math.max(this.cexpFreqYMin, Math.min(this.cexpFreqYMax, this.cexpFreqY));
    };
    img.src = b64;

    this._drawToCanvas(this.inputSpatialRef.nativeElement, b64);

    this.svc.uploadImage(b64).subscribe({
      next: (data) => {
        this._ftData        = data;
        this.hasInputImage  = true;
        this.isLoadingInput = false;
        this._refreshInputFt();
      },
      error: () => { this.isLoadingInput = false; },
    });
  }

  // ── FT component selectors ─────────────────────────────────────────────────

  onInputFtComponentChange(): void {
    if (!this._ftData) return;
    this._refreshInputFt();
  }

  onOutputFtComponentChange(): void {
    if (this.multiFtResultIsSpatial) {
      return; // spatial result from FTⁿ — no component switching
    }
    this._refreshOutputFt();
  }

  private _refreshInputFt(): void {
    if (!this._ftData) return;
    const src = this._ftData[this.inputFtComponent];
    if (src) this._drawToCanvas(this.inputFtRef.nativeElement, src);
  }

  private _refreshOutputFt(): void {
    if (!this._lastFtResult) return;
    const key = `ft_${this.outputFtComponent}`;
    const src = this._lastFtResult[key];
    if (src) this._drawToCanvas(this.outputFtRef.nativeElement, src);
  }

  // ── Apply operation ────────────────────────────────────────────────────────

  onApply(): void {
    if (!this.hasInputImage || !this._inputImageB64) return;
    this.isApplying      = true;
    this.opStatusMessage = '';

    if      (this.selectedOperation === 'shift')         this._applyShift();
    else if (this.selectedOperation === 'window')        this._applyWindow();
    else if (this.selectedOperation === 'stretch')       this._applyStretch();
    else if (this.selectedOperation === 'differentiate') this._applyDifferentiate();
    else if (this.selectedOperation === 'integrate')     this._applyIntegrate();
    else if (this.selectedOperation === 'mirror')        this._applyMirror();
    else if (this.selectedOperation === 'make_even')     this._applyMakeEven();
    else if (this.selectedOperation === 'make_odd')      this._applyMakeOdd();
    else if (this.selectedOperation === 'rotate')        this._applyRotate();
    else if (this.selectedOperation === 'complex_exp')   this._applyComplexExp();
  }

  private _handleResult(result: Record<string, string>): void {
    this.isApplying     = false;
    this.hasOutputImage = true;

    if (result['spatial'])     this._drawToCanvas(this.outputSpatialRef.nativeElement, result['spatial']);

    // Finalize the Output FT panel — chain through multi-ft if n≠1 in technical mode
    const spatialB64 = result['spatial'] || this._inputImageB64 || '';
    const operationFt = {
      magnitude: result['ft_magnitude'] || '',
      phase:     result['ft_phase']     || '',
      real:      result['ft_real']      || '',
      imaginary: result['ft_imaginary'] || '',
    };
    this._finalizeOutputFt(spatialB64, operationFt);
    this._setStatus('Done ✓', false);
  }

  private _handleError(err: any): void {
    this.isApplying = false;
    this._setStatus('Error: ' + (err?.error?.error ?? 'Request failed'), true);
  }

  private _targets(target: ApplyTarget): { spatial: boolean; ft: boolean } {
    return { spatial: target === 'spatial', ft: target === 'ft' };
  }

  private _applyShift(): void {
    this.svc.applyShift({
      image:   this._inputImageB64!,
      shiftX:  this.shiftX,
      shiftY:  this.shiftY,
      cyclic:  this.cyclicShift,
      flip:    this.flipImage,
      fill:    this.shiftFill,
      targets: this._targets(this.shiftTarget),
    }).subscribe({ next: r => this._handleResult(r as any), error: e => this._handleError(e) });
  }

  private _applyWindow(): void {
    if (this.windowMode === 'conv') {
      const params: Record<string, number> = this.windowType === 'gaussian'
        ? { sigma_y: this.convSigmaY, sigma_x: this.convSigmaX }
        : {};

      this.svc.applyWindow({
        image:         this._inputImageB64!,
        mode:          'conv',
        window_type:   this.windowType,
        kernel_height: this.convKernelH,
        kernel_width:  this.convKernelW,
        overlap_pct:   this.convOverlap,
        params,
        targets:       this._targets(this.windowTarget),
      }).subscribe({ next: r => this._handleResult(r as any), error: e => this._handleError(e) });
    } else {
      const params: Record<string, number> = this.windowType === 'gaussian'
        ? { sigma_y: this.sigmaY, sigma_x: this.sigmaX }
        : { win_height: this.winHeight, win_width: this.winWidth };

      this.svc.applyWindow({
        image:       this._inputImageB64!,
        mode:        'single',
        window_type: this.windowType,
        params,
        targets:     this._targets(this.windowTarget),
      }).subscribe({ next: r => this._handleResult(r as any), error: e => this._handleError(e) });
    }
  }

  private _applyStretch(): void {
    this.svc.applyStretch({
      image:   this._inputImageB64!,
      factorX: this.stretchFactorX,
      factorY: this.stretchFactorY,
      targets: this._targets(this.stretchTarget),
    }).subscribe({ next: r => this._handleResult(r as any), error: e => this._handleError(e) });
  }

  private _applyDifferentiate(): void {
    this.svc.applyDifferentiate({
      image:   this._inputImageB64!,
      axes:    this.diffIntAxes,
      targets: this._targets(this.diffTarget),
    }).subscribe({ next: r => this._handleResult(r as any), error: e => this._handleError(e) });
  }

  private _applyIntegrate(): void {
    this.svc.applyIntegrate({
      image:   this._inputImageB64!,
      axes:    this.diffIntAxes,
      targets: this._targets(this.diffTarget),
    }).subscribe({ next: r => this._handleResult(r as any), error: e => this._handleError(e) });
  }

  private _applyMirror(): void {
    this.svc.applyMirror({
      image:     this._inputImageB64!,
      axis:      this.mirrorAxis,
      duplicate: this.mirrorDuplicate,
      targets:   this._targets(this.mirrorTarget),
    }).subscribe({ next: r => this._handleResult(r as any), error: e => this._handleError(e) });
  }

  private _applyMakeEven(): void {
    this.svc.applyMakeEven({
      image:   this._inputImageB64!,
      targets: this._targets(this.makeEvenTarget),
    }).subscribe({ next: r => this._handleResult(r as any), error: e => this._handleError(e) });
  }

  private _applyMakeOdd(): void {
    this.svc.applyMakeOdd({
      image:   this._inputImageB64!,
      targets: this._targets(this.makeOddTarget),
    }).subscribe({ next: r => this._handleResult(r as any), error: e => this._handleError(e) });
  }
  private _applyRotate(): void {
    this.svc.applyRotate({
      image:   this._inputImageB64!,
      angle:   this.rotateAngle,
      expand:  this.rotateExpand,
      targets: this._targets(this.rotateTarget),
    }).subscribe({ next: r => this._handleResult(r as any), error: e => this._handleError(e) });
  }

  private _applyComplexExp(): void {
    this.svc.applyComplexExp({
      image:     this._inputImageB64!,
      magnitude: this.cexpMagnitude,
      freqX:     this.cexpFreqX,
      freqY:     this.cexpFreqY,
      targets:   this._targets(this.cexpTarget),
    }).subscribe({ next: r => this._handleResult(r as any), error: e => this._handleError(e) });
  }

  /**
   * After an operation finishes and the Output Spatial canvas is drawn,
   * call this to handle the Output FT panel — either using the operation's
   * own FT results (when n=1) or chaining through the multi-ft endpoint.
   */
  private _finalizeOutputFt(
    spatialBase64: string,
    operationFt: { magnitude: string; phase: string; real: string; imaginary: string }
  ): void {
    // n=1 in technical mode (or any n in simple mode) → use operation's own FT results
    if (this.userMode !== 'technical' || this.multiFtN === 1) {
      this.multiFtResultIsSpatial = false;
      this._lastFtResult = {
        ft_magnitude: operationFt.magnitude,
        ft_phase:     operationFt.phase,
        ft_real:      operationFt.real,
        ft_imaginary: operationFt.imaginary,
      };
      this._refreshOutputFt();
      return;
    }

    // n ≠ 1 in technical mode → chain through multi-ft endpoint
    this.svc.applyMultiFt({
      image: spatialBase64,
      n: this.multiFtN,
    }).subscribe({
      next: (res) => {
        this.multiFtResultIsSpatial = res.is_spatial;

        if (res.is_spatial && res.image) {
          // Even n → spatial result displayed in FT panel as a single image
          this._lastFtResult = {
            ft_magnitude: res.image,
            ft_phase:     res.image,
            ft_real:      res.image,
            ft_imaginary: res.image,
          };
          this._drawToCanvas(this.outputFtRef.nativeElement, res.image);
        } else {
          // Odd n → frequency result with components
          this._lastFtResult = {
            ft_magnitude: res.ft_magnitude || '',
            ft_phase:     res.ft_phase     || '',
            ft_real:      res.ft_real      || '',
            ft_imaginary: res.ft_imaginary || '',
          };
          this._refreshOutputFt();
        }
      },
      error: () => {
        // Fallback: use operation's own FT results
        this.multiFtResultIsSpatial = false;
        this._lastFtResult = {
          ft_magnitude: operationFt.magnitude,
          ft_phase:     operationFt.phase,
          ft_real:      operationFt.real,
          ft_imaginary: operationFt.imaginary,
        };
        this._refreshOutputFt();
      },
    });
  }

  // ── Stretch axis linking ───────────────────────────────────────────────────

  onStretchXChange(): void {
    if (this.stretchLinkAxes) this.stretchFactorY = this.stretchFactorX;
  }

  onStretchYChange(): void {
    if (this.stretchLinkAxes) this.stretchFactorX = this.stretchFactorY;
  }

  // ── Helpers ────────────────────────────────────────────────────────────────

  private _setStatus(msg: string, isError: boolean): void {
    this.opStatusMessage = msg;
    this.opStatusIsError = isError;
    if (!isError) {
      setTimeout(() => {
        if (this.opStatusMessage === msg) this.opStatusMessage = '';
      }, 3000);
    }
  }

  private _drawToCanvas(canvas: HTMLCanvasElement, b64: string): void {
    const ctx = canvas.getContext('2d')!;
    const img = new Image();
    img.onload = () => {
      canvas.width  = img.width;
      canvas.height = img.height;
      ctx.drawImage(img, 0, 0);
    };
    img.src = b64;
  }

  private _clearCanvas(canvasRef: ElementRef<HTMLCanvasElement>): void {
    const canvas = canvasRef?.nativeElement;
    if (canvas) {
      const ctx = canvas.getContext('2d');
      if (ctx) {
        ctx.clearRect(0, 0, canvas.width, canvas.height);
      }
    }
  }

  // ── Getters ────────────────────────────────────────────────────────────────

  get ftComponentOptions(): { value: string; label: string }[] {
    return [
      { value: 'magnitude', label: 'Magnitude' },
      { value: 'phase',     label: 'Phase'     },
      { value: 'real',      label: 'Real'      },
      { value: 'imaginary', label: 'Imaginary' },
    ];
  }

  get outputSpatialLabel(): string {
    if (this.selectedOperation === 'window') {
      if (this.windowMode === 'conv') {
        return this.windowTarget === 'ft' ? 'Conv-Filtered Image (IFFT)' : 'Convolved Image';
      }
      return this.windowTarget === 'ft' ? 'Filtered Image (IFFT)' : 'Windowed Image';
    }
    if (this.selectedOperation === 'differentiate') return 'Gradient / Derivative';
    if (this.selectedOperation === 'integrate')     return 'Integral / Antiderivative';
    if (this.selectedOperation === 'mirror')        return this.mirrorDuplicate ? 'Mirrored (Duplicated)' : 'Mirrored Image';
    if (this.selectedOperation === 'make_even') return 'Even-Symmetric Image';
    if (this.selectedOperation === 'make_odd')  return 'Odd-Symmetric Image';
    if (this.selectedOperation === 'rotate') return this.rotateExpand ? 'Rotated (Expanded)' : 'Rotated (Cropped)';
    if (this.selectedOperation === 'complex_exp') return this.cexpTarget === 'ft' ? 'Spatially Shifted (via Phase Ramp)' : 'Modulated Image (Re)';
    return 'Output Spatial';
  }

  // ── Preview modal ──────────────────────────────────────────────────────────

  openEmpPreview(viewport: 'input-spatial' | 'input-ft' | 'output-spatial' | 'output-ft', event: MouseEvent): void {
    event.stopPropagation();
    this._doOpenEmpPreview(viewport);
  }

  private _doOpenEmpPreview(viewport: 'input-spatial' | 'input-ft' | 'output-spatial' | 'output-ft'): void {
    let src = '';
    let title = '';
    let colorClass = '';

    switch (viewport) {
      case 'input-spatial':
        src        = this._inputImageB64 ?? '';
        title      = 'Input Spatial';
        colorClass = '';                   // default green border
        break;
      case 'input-ft':
        src        = (this._ftData ? this._ftData[this.inputFtComponent] : '') ?? '';
        title      = `Input FT — ${this.inputFtComponent}`;
        colorClass = 'emp-border-blue';
        break;
      case 'output-spatial':
        src        = this._getCanvasDataUrl(this.outputSpatialRef?.nativeElement);
        title      = this.outputSpatialLabel;
        colorClass = 'emp-border-orange';
        break;
      case 'output-ft':
        src        = (this._lastFtResult ? this._lastFtResult[this.outputFtComponent] : '') ?? '';
        title      = `Output FT — ${this.outputFtComponent}`;
        colorClass = 'emp-border-purple';
        break;
    }

    if (!src) return;
    this.empPreviewSrc        = src;
    this.empPreviewTitle      = title;
    this.empPreviewColorClass = colorClass;
    this.empPreviewOpen       = true;
  }

  closeEmpPreview(): void {
    this.empPreviewOpen = false;
    this.empPreviewSrc  = '';
  }

  downloadEmpPreview(): void {
    if (!this.empPreviewSrc) return;
    const a      = document.createElement('a');
    a.href       = this.empPreviewSrc;
    a.download   = this.empPreviewTitle.replace(/[^a-z0-9]/gi, '_').toLowerCase() + '.png';
    a.click();
  }

  private _getCanvasDataUrl(canvas: HTMLCanvasElement | undefined): string {
    if (!canvas || canvas.width === 0) return '';
    try { return canvas.toDataURL('image/png'); } catch { return ''; }
  }
}
