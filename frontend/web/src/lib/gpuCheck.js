// Is the browser drawing with the graphics card? (client's test, 2026-12-27)
//
// With "Use graphics acceleration" switched off, Edge and Chrome decode protected video in
// software, and a screen recorder (Snipping Tool, OBS) captures the picture instead of the
// black frame hardware DRM gives. So a computer without acceleration is not shown a paid
// lesson. A context created with failIfMajorPerformanceCaveat is refused when WebGL would
// fall back to the CPU; the renderer name catches the software rasterisers that slip past.
//
// This runs in the page, so it is guidance, not enforcement: someone who edits the page can
// skip it. The watermark is what still identifies them.
const SOFTWARE_RENDERERS = ['swiftshader', 'basic render', 'llvmpipe', 'softpipe', 'software', 'subzero'];

export function isHardwareAccelerationEnabled(doc = globalThis.document) {
  try {
    const canvas = doc.createElement('canvas');
    const gl = canvas.getContext('webgl2', { failIfMajorPerformanceCaveat: true })
      || canvas.getContext('webgl', { failIfMajorPerformanceCaveat: true });
    if (!gl) return false;
    const debugInfo = gl.getExtension('WEBGL_debug_renderer_info');
    if (debugInfo) {
      const renderer = String(gl.getParameter(debugInfo.UNMASKED_RENDERER_WEBGL) || '').toLowerCase();
      if (SOFTWARE_RENDERERS.some((name) => renderer.includes(name))) return false;
    }
    return true;
  } catch {
    return false;
  }
}

/** Which browser's settings to point at: 'edge', 'chrome', or 'other'. */
export function gpuSettingsBrowser(ua = globalThis.navigator?.userAgent || '') {
  if (/Edg\//.test(ua)) return 'edge';
  if (/Chrome\//.test(ua)) return 'chrome';
  return 'other';
}

/** Computers only: phones and tablets play paid lessons in the app or under hardware DRM. */
export const DESKTOP_PLATFORMS = new Set(['windows', 'mac', 'linux']);
