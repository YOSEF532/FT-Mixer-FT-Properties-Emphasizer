// resize-panel.component.ts
// Global resize-policy control — dynamic, no Apply button.
// Emits config immediately on any change; debounces fixed-size inputs.

import { Component, Output, EventEmitter, OnDestroy } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';

export interface ResizePolicyConfig {
  policy:          'smallest' | 'largest' | 'fixed';
  keepAspectRatio: boolean;
  fixedWidth?:     number;
  fixedHeight?:    number;
}

@Component({
  selector: 'app-resize-panel',
  standalone: true,
  imports: [CommonModule, FormsModule],
  templateUrl: './resize-panel.component.html',
  styleUrls: ['./resize-panel.component.scss'],
})
export class ResizePanelComponent implements OnDestroy {

  @Output() policyChange = new EventEmitter<ResizePolicyConfig>();

  policy: 'smallest' | 'largest' | 'fixed' = 'smallest';
  keepAspectRatio = true;
  fixedWidth  = 512;
  fixedHeight = 512;

  private _debounce: ReturnType<typeof setTimeout> | null = null;

  get isFixed(): boolean { return this.policy === 'fixed'; }

  /** Returns current config snapshot — used by parent on image load */
  get currentConfig(): ResizePolicyConfig {
    return {
      policy:          this.policy,
      keepAspectRatio: this.keepAspectRatio,
      fixedWidth:      this.isFixed ? this.fixedWidth  : undefined,
      fixedHeight:     this.isFixed ? this.fixedHeight : undefined,
    };
  }

  // Called instantly when policy or keepAspectRatio changes
  onInstantChange(): void {
    this._emit();
  }

  // Called for fixed-size number inputs — debounced so we don't fire on every keystroke
  onFixedSizeChange(): void {
    if (this._debounce) clearTimeout(this._debounce);
    this._debounce = setTimeout(() => this._emit(), 400);
  }

  private _emit(): void {
    if (this.isFixed && (!(this.fixedWidth > 0) || !(this.fixedHeight > 0))) return;
    this.policyChange.emit(this.currentConfig);
  }

  ngOnDestroy(): void {
    if (this._debounce) clearTimeout(this._debounce);
  }
}