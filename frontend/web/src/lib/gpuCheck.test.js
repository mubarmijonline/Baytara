/* @vitest-environment jsdom */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { gpuSettingsBrowser, isHardwareAccelerationEnabled } from './gpuCheck.js';
import { getCapabilities, resetBrowserSupport } from './browserSupport.js';
import { webapi } from './api.js';

function fakeDoc(gl) {
  return { createElement: () => ({ getContext: () => gl }) };
}
function fakeGl(renderer) {
  return {
    getExtension: () => (renderer == null ? null : { UNMASKED_RENDERER_WEBGL: 1 }),
    getParameter: () => renderer,
  };
}

describe('graphics acceleration', () => {
  afterEach(() => { vi.restoreAllMocks(); resetBrowserSupport(); });

  it('reads a refused WebGL context, or a software renderer, as off', () => {
    expect(isHardwareAccelerationEnabled(fakeDoc(null))).toBe(false);
    expect(isHardwareAccelerationEnabled(fakeDoc(fakeGl('ANGLE (Google, Vulkan, SwiftShader Device)')))).toBe(false);
    expect(isHardwareAccelerationEnabled(fakeDoc(fakeGl('Microsoft Basic Render Driver')))).toBe(false);
    expect(isHardwareAccelerationEnabled(fakeDoc(fakeGl('ANGLE (NVIDIA GeForce RTX 3060 Direct3D11)')))).toBe(true);
    // A masked renderer name: the failIfMajorPerformanceCaveat context already passed.
    expect(isHardwareAccelerationEnabled(fakeDoc(fakeGl(null)))).toBe(true);
  });

  it('points Edge and Chrome at their own settings', () => {
    expect(gpuSettingsBrowser('Mozilla/5.0 (Windows NT 10.0) Chrome/131.0 Safari/537.36 Edg/131.0')).toBe('edge');
    expect(gpuSettingsBrowser('Mozilla/5.0 (Windows NT 10.0) Chrome/131.0 Safari/537.36')).toBe('chrome');
  });

  it('blocks a computer with acceleration off, not a phone, and not over a server refusal', async () => {
    vi.spyOn(webapi, 'capabilities').mockResolvedValue({ blocked: null, platform: 'windows' });
    expect((await getCapabilities({ gpuOn: () => false })).blocked).toBe('gpu_off');
    resetBrowserSupport();
    vi.spyOn(webapi, 'capabilities').mockResolvedValue({ blocked: null, platform: 'android' });
    expect((await getCapabilities({ gpuOn: () => false })).blocked).toBeNull();
    resetBrowserSupport();
    vi.spyOn(webapi, 'capabilities').mockResolvedValue({ blocked: 'browser_not_supported', platform: 'windows' });
    expect((await getCapabilities({ gpuOn: () => false })).blocked).toBe('browser_not_supported');
    resetBrowserSupport();
    vi.spyOn(webapi, 'capabilities').mockResolvedValue({ blocked: null, platform: 'windows' });
    expect((await getCapabilities({ gpuOn: () => true })).blocked).toBeNull();
  });
});
