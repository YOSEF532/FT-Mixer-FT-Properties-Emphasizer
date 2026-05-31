// image-signal.service.ts

import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';

export interface FtComponents {
  original:  string;
  magnitude: string;
  phase:     string;
  real:      string;
  imaginary: string;
  width:     number;
  height:    number;
}

export interface ResizeRequest {
  images:          string[];
  policy:          'smallest' | 'largest' | 'fixed';
  fixedWidth?:     number;
  fixedHeight?:    number;
  keepAspectRatio: boolean;
}

export interface RegionState {
  cx: number;
  cy: number;
  w:  number;
  h:  number;
}

export interface MixRequest {
  images:               string[];
  weightsA:             number[];
  weightsB:             number[];
  mode:                 'magnitude_phase' | 'real_imaginary';
  regions:              RegionState[];
  regionTypes:          ('inner' | 'outer')[];
  simulateBottleneck:   boolean;
}

@Injectable({ providedIn: 'root' })
export class ImageSignalService {
  private readonly api = 'http://localhost:8000/api';

  constructor(private http: HttpClient) {}

  uploadImage(base64: string): Observable<FtComponents> {
    return this.http.post<FtComponents>(`${this.api}/image/upload/`, { image: base64 });
  }

  applyBrightnessContrast(base64: string, brightness: number, contrast: number): Observable<{ image: string }> {
    return this.http.post<{ image: string }>(
      `${this.api}/image/brightness-contrast/`,
      { image: base64, brightness, contrast },
    );
  }

  resizeImages(req: ResizeRequest): Observable<{ images: FtComponents[] }> {
    return this.http.post<{ images: FtComponents[] }>(`${this.api}/image/resize/`, req);
  }

  mixImages(req: MixRequest): Observable<{ result: string }> {
    return this.http.post<{ result: string }>(`${this.api}/image/mix/`, req);
  }

  getRegionOverlay(image: string, component: string, regionPercentW: number, regionPercentH: number, cx: number, cy: number, regionType: 'inner' | 'outer'): Observable<{ image: string }> {
    return this.http.post<{ image: string }>(`${this.api}/image/region-overlay/`, {
      image, component, regionPercentW, regionPercentH, cx, cy, regionType,
    });
  }

  // ── FT Emphasizer operations ──────────────────────────────────────────────

  applyShift(req: {
    image: string;
    shiftX: number;
    shiftY: number;
    cyclic: boolean;
    flip: boolean;
    fill: 'black' | 'white' | 'mirror';
    targets: { spatial: boolean; ft: boolean };
  }): Observable<{ spatial?: string; ft_magnitude?: string; ft_phase?: string; ft_real?: string; ft_imaginary?: string }> {
    return this.http.post<any>(`${this.api}/image/shift/`, req);
  }

  applyWindow(req: {
    image: string;
    mode: 'single' | 'conv';
    window_type: 'rectangular' | 'gaussian' | 'hamming' | 'hanning' | 'blackman' | 'bartlett';
    params: Record<string, number>;
    // single mode
    // conv mode
    kernel_height?: number;
    kernel_width?: number;
    overlap_pct?: number;
    targets: { spatial: boolean; ft: boolean };
  }): Observable<{ spatial?: string; window_image?: string; kernel_image?: string; ft_magnitude?: string; ft_phase?: string; ft_real?: string; ft_imaginary?: string }> {
    return this.http.post<any>(`${this.api}/image/window/`, req);
  }

  applyStretch(req: {
    image: string;
    factorX: number;
    factorY: number;
    targets: { spatial: boolean; ft: boolean };
  }): Observable<{ spatial?: string; ft_magnitude?: string; ft_phase?: string; ft_real?: string; ft_imaginary?: string }> {
    return this.http.post<any>(`${this.api}/image/stretch/`, req);
  }

  applyDifferentiate(req: {
    image: string;
    axes: 'x' | 'y' | 'xy';
    targets: { spatial: boolean; ft: boolean };
  }): Observable<{ spatial?: string; ft_magnitude?: string; ft_phase?: string; ft_real?: string; ft_imaginary?: string }> {
    return this.http.post<any>(`${this.api}/image/differentiate/`, req);
  }

  applyIntegrate(req: {
    image: string;
    axes: 'x' | 'y' | 'xy';
    targets: { spatial: boolean; ft: boolean };
  }): Observable<{ spatial?: string; ft_magnitude?: string; ft_phase?: string; ft_real?: string; ft_imaginary?: string }> {
    return this.http.post<any>(`${this.api}/image/integrate/`, req);
  }

  applyMirror(req: {
    image: string;
    axis: 'x' | 'y' | 'origin';
    duplicate: boolean;
    targets: { spatial: boolean; ft: boolean };
  }): Observable<{ spatial?: string; ft_magnitude?: string; ft_phase?: string; ft_real?: string; ft_imaginary?: string }> {
    return this.http.post<any>(`${this.api}/image/mirror/`, req);
  }

  applyMakeEven(req: {
    image: string;
    targets: { spatial: boolean; ft: boolean };
  }): Observable<{ spatial?: string; ft_magnitude?: string; ft_phase?: string; ft_real?: string; ft_imaginary?: string }> {
    return this.http.post<any>(`${this.api}/image/make-even/`, req);
  }

  applyMakeOdd(req: {
    image: string;
    targets: { spatial: boolean; ft: boolean };
  }): Observable<{ spatial?: string; ft_magnitude?: string; ft_phase?: string; ft_real?: string; ft_imaginary?: string }> {
    return this.http.post<any>(`${this.api}/image/make-odd/`, req);
  }
  applyRotate(req: {
    image: string;
    angle: number;
    expand: boolean;
    targets: { spatial: boolean; ft: boolean };
  }): Observable<{ spatial?: string; ft_magnitude?: string; ft_phase?: string; ft_real?: string; ft_imaginary?: string }> {
    return this.http.post<any>(`${this.api}/image/rotate/`, req);
  }
  applyComplexExp(req: {
    image: string;
    magnitude: number;
    freqX: number;
    freqY: number;
    targets: { spatial: boolean; ft: boolean };
  }): Observable<{ spatial?: string; ft_magnitude?: string; ft_phase?: string; ft_real?: string; ft_imaginary?: string }> {
    return this.http.post<any>(`${this.api}/image/complex-exp/`, req);
  }

  applyMultiFt(req: {
    image: string;
    n: number;
  }): Observable<{
    is_spatial: boolean;
    image?: string;
    ft_magnitude?: string;
    ft_phase?: string;
    ft_real?: string;
    ft_imaginary?: string;
  }> {
    return this.http.post<any>(`${this.api}/image/multi-ft/`, req);
  }
}