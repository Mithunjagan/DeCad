'use client';
import {useCallback, useEffect, useState} from 'react';

// A draggable splitter. axis 'x' resizes widths (drag left/right), 'y' heights (drag up/down).
// Arrow keys move it in 12 px steps (Shift: 40 px); double-click restores the default size.
export default function ResizeHandle({axis, onDrag, onReset, label, className = ''}) {
  const start = e => {
    if (e.button !== 0) return;
    e.preventDefault();
    const handle = e.currentTarget;
    handle.setPointerCapture(e.pointerId);
    let last = axis === 'x' ? e.clientX : e.clientY;
    const move = event => {
      const now = axis === 'x' ? event.clientX : event.clientY;
      if (now !== last) onDrag(now - last);
      last = now;
    };
    const end = () => {
      handle.removeEventListener('pointermove', move);
      handle.removeEventListener('pointerup', end);
      handle.removeEventListener('pointercancel', end);
      document.body.classList.remove('is-resizing');
    };
    handle.addEventListener('pointermove', move);
    handle.addEventListener('pointerup', end);
    handle.addEventListener('pointercancel', end);
    document.body.classList.add('is-resizing');
  };
  const key = e => {
    const step = e.shiftKey ? 40 : 12;
    const keys = axis === 'x' ? {ArrowLeft: -step, ArrowRight: step} : {ArrowUp: -step, ArrowDown: step};
    if (!(e.key in keys)) return;
    e.preventDefault();
    onDrag(keys[e.key]);
  };
  return <div role="separator" tabIndex={0} aria-label={label} title={`${label}. Drag to resize; double-click to reset.`}
    aria-orientation={axis === 'x' ? 'vertical' : 'horizontal'}
    className={`resize-handle resize-${axis} ${className}`} onPointerDown={start} onDoubleClick={onReset} onKeyDown={key}/>;
}

// A size in pixels kept between min and max and remembered in this browser.
export function useStoredSize(key, initial, min, max) {
  const [size, setSize] = useState(initial);
  useEffect(() => {
    try {
      const saved = Number(localStorage.getItem(key));
      if (saved >= min && saved <= max) setSize(saved);
    } catch {}
  }, [key, min, max]);
  const change = useCallback(delta => setSize(current => {
    const next = Math.round(Math.min(max, Math.max(min, current + delta)));
    try { localStorage.setItem(key, String(next)); } catch {}
    return next;
  }), [key, min, max]);
  const reset = useCallback(() => {
    setSize(initial);
    try { localStorage.removeItem(key); } catch {}
  }, [key, initial]);
  return [size, change, reset];
}
