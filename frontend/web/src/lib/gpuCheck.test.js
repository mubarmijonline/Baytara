/* @vitest-environment jsdom */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { gpuSettingsBrowser, graphicsCardName, isHardwareAccelerationEnabled } from './gpuCheck.js';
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

describe('the graphics card as part of what a computer is', () => {
  const name = (renderer) => graphicsCardName(fakeDoc(fakeGl(renderer)));

  it('reads the same card the same way across browser versions', () => {
    const card = 'intel(r) uhd graphics 620';
    expect(name('ANGLE (Intel, Intel(R) UHD Graphics 620 (0x00005917) Direct3D11 vs_5_0 ps_5_0, D3D11)')).toBe(card);
    expect(name('ANGLE (Intel, Intel(R) UHD Graphics 620 Direct3D11 vs_5_0 ps_5_0, D3D11-27.20.100.8681)')).toBe(card);
    expect(name('ANGLE (NVIDIA, NVIDIA GeForce RTX 3060 (0x2504) Direct3D11 vs_5_0 ps_5_0, D3D11)')).toBe('nvidia geforce rtx 3060');
    expect(name('ANGLE (Apple, ANGLE Metal Renderer: Apple M1, Unspecified Version)')).toBe('angle metal renderer: apple m1');
  });

  it('says nothing when the browser hides the card or draws in software', () => {
    expect(name('Apple GPU')).toBe('');
    expect(name('ANGLE (Intel, Intel(R) HD Graphics Direct3D11 vs_5_0 ps_5_0), or similar')).toBe('');
    expect(name('ANGLE (Google, Vulkan 1.3.0 (SwiftShader Device), SwiftShader driver)')).toBe('');
    expect(name(null)).toBe('');
  });
});
