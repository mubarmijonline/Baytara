/* @vitest-environment jsdom */

import { afterEach, describe, expect, it, vi } from 'vitest';
import { getDeviceScreen } from './api';

function onDevice(ua, width, height) {
  vi.spyOn(navigator, 'userAgent', 'get').mockReturnValue(ua);
  vi.spyOn(window.screen, 'width', 'get').mockReturnValue(width);
  vi.spyOn(window.screen, 'height', 'get').mockReturnValue(height);
}

describe('getDeviceScreen', () => {
  afterEach(() => vi.restoreAllMocks());

  it('reports a phone as platform and screen, the reading the app sends too', () => {
    onDevice('Mozilla/5.0 (Linux; Android 14; SM-A546E) Chrome/131.0 Mobile Safari/537.36', 412, 892);
    expect(getDeviceScreen()).toBe('android 412x892');
    onDevice('Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Safari/604.1', 393, 852);
    expect(getDeviceScreen()).toBe('ios 393x852');
  });

  it('sends nothing from a desktop, where the machine signature already does the job', () => {
    onDevice('Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/158.0 Safari/537.36', 1920, 1080);
    expect(getDeviceScreen()).toBe('');
  });
});
