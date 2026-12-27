// Which browsers can protect a paid video, asked of the server rather than guessed here.
//
// The rules live in one place, backend/app/utils.py, and GET /video/capabilities runs
// them on this request's User-Agent exactly as the mint will. The page uses the answer
// to show guidance *before* a failed player, not to grant anything: the server still
// refuses the OTP on its own, so a spoofed answer here changes nothing that matters.
import { useEffect, useState } from 'react';
import { webapi } from './api.js';
import { DESKTOP_PLATFORMS, gpuSettingsBrowser, isHardwareAccelerationEnabled } from './gpuCheck.js';

// Fail open. If the check itself cannot be reached the mint still enforces policy, and a
// learner on a good browser must not be told otherwise because a request timed out.
const OPEN = { protected: true, blocked: null, platform: 'other' };

// An iPad asks for desktop sites by default, so its User-Agent says Mac and the server
// refuses it as one, advising Chrome. Chrome on an iPad is refused too. Only touch tells the
// two apart, and only the page can see it, so the advice is corrected here. The refusal
// itself is the server's and is the same either way.
function correctForIpad(caps) {
  const touchMac = caps.platform === 'mac' && (globalThis.navigator?.maxTouchPoints || 0) > 1;
  if (!touchMac || caps.blocked !== 'mac_needs_chrome') return caps;
  return { ...caps, platform: 'ios', blocked: 'browser_not_supported', recommend: 'computer_edge' };
}

let cached;

// The answer is per browser, so one request serves the whole visit. Tests stub a
// different answer per case and need the cache gone between them.
export function resetBrowserSupport() {
  cached = undefined;
}

// A computer whose browser has graphics acceleration off would let a screen recorder see a
// paid lesson (lib/gpuCheck.js). Only the page can tell, so it is added to the server's answer
// here, after the server's own refusals, which take precedence.
function checkGraphics(caps, gpuOn) {
  if (caps.blocked || !DESKTOP_PLATFORMS.has(caps.platform) || gpuOn()) return caps;
  return { ...caps, blocked: 'gpu_off', gpuBrowser: gpuSettingsBrowser() };
}

export function getCapabilities({ gpuOn = isHardwareAccelerationEnabled } = {}) {
  if (!cached) {
    cached = webapi.capabilities()
      .then((r) => checkGraphics(correctForIpad({ ...OPEN, ...(r || {}) }), gpuOn))
      .catch(() => OPEN);
  }
  return cached;
}

export function useBrowserSupport() {
  const [caps, setCaps] = useState(null);
  useEffect(() => {
    let alive = true;
    getCapabilities().then((r) => alive && setCaps(r));
    return () => { alive = false; };
  }, []);
  return caps;
}

// Mirrors capture_protected() in backend/app/services/catalog_access.py: paid tiers
// always, free ones only when an admin ticked the flag.
export function captureProtected(video) {
  if (!video) return false;
  return video.access_type === 'baytarian' || video.access_type === 'general' || !!video.is_protected;
}
