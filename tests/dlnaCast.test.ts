import fs from 'node:fs';
import path from 'node:path';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { createPinia, setActivePinia } from 'pinia';
import type { Song } from '@/types/music';

const mocks = vi.hoisted(() => ({
  isSupported: vi.fn().mockResolvedValue(true),
  getState: vi.fn().mockResolvedValue({ state: null }),
  addListener: vi.fn().mockResolvedValue(null),
  cast: vi.fn(),
  disconnect: vi.fn(),
  setVolume: vi.fn().mockResolvedValue({ ok: true }),
  resolvePlayableStream: vi.fn(),
  clearCachedResolvedStream: vi.fn(),
  echoPlay: vi.fn().mockResolvedValue(undefined),
  echoPause: vi.fn().mockResolvedValue(undefined),
}));

vi.mock('@/native/dlnaCast', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/native/dlnaCast')>();
  return {
    ...actual,
    dlnaCast: {
      isSupported: () => mocks.isSupported(),
      getState: () => mocks.getState(),
      addListener: () => mocks.addListener(),
      cast: (...args: any[]) => mocks.cast(...args),
      disconnect: (...args: any[]) => mocks.disconnect(...args),
      setVolume: (...args: any[]) => mocks.setVolume(...args),
      search: vi.fn().mockResolvedValue({ devices: [] }),
      control: vi.fn().mockResolvedValue({ ok: true }),
    },
  };
});

vi.mock('@/services/playback/urlResolver', async (importOriginal) => {
  const actual = await importOriginal<typeof import('@/services/playback/urlResolver')>();
  return {
    ...actual,
    resolvePlayableStream: (...args: any[]) => mocks.resolvePlayableStream(...args),
    clearCachedResolvedStream: (...args: any[]) => mocks.clearCachedResolvedStream(...args),
  };
});

vi.mock('@/native/echoPlayer', () => ({
  echoPlayer: {
    play: (...args: any[]) => mocks.echoPlay(...args),
    pause: (...args: any[]) => mocks.echoPause(...args),
    stop: vi.fn().mockResolvedValue(undefined),
    seek: vi.fn().mockResolvedValue(undefined),
    setVolume: vi.fn().mockResolvedValue(undefined),
    setRepeatOne: vi.fn().mockResolvedValue(undefined),
    setFavoriteState: vi.fn().mockResolvedValue(undefined),
    setPlayModeState: vi.fn().mockResolvedValue(undefined),
    setVolumeLeveling: vi.fn().mockResolvedValue(undefined),
    setEqPreset: vi.fn().mockResolvedValue(undefined),
    setEqBands: vi.fn().mockResolvedValue(undefined),
    setTransitionConfig: vi.fn().mockResolvedValue(undefined),
    setTransitionFadeMs: vi.fn().mockResolvedValue(undefined),
    setSpeed: vi.fn().mockResolvedValue(undefined),
    setDesktopLyricsLines: vi.fn().mockResolvedValue(undefined),
    setDesktopLyricsTimeline: vi.fn().mockResolvedValue(undefined),
    setNativeLiveLyricSyncEnabled: vi.fn().mockResolvedValue(undefined),
    setLiveLyric: vi.fn().mockResolvedValue(undefined),
    setBluetoothCarLyrics: vi.fn().mockResolvedValue(undefined),
    setLoudnessConfig: vi.fn().mockResolvedValue(undefined),
    setAudioCacheMaxMb: vi.fn().mockResolvedValue({ usedBytes: 0, maxBytes: 0, maxMb: 0 }),
    syncNativePlaybackContext: vi.fn().mockResolvedValue(undefined),
    syncFullQueueCatalog: vi.fn().mockResolvedValue(undefined),
    syncCarBrowseCollections: vi.fn().mockResolvedValue(undefined),
    load: vi.fn().mockResolvedValue(undefined),
    syncUpcomingTracks: vi.fn().mockResolvedValue(undefined),
  },
}));

import {
  dlnaCast,
  guessCastMimeType,
  hasCastBlockingHeaders,
  normalizeUnicastTarget,
} from '@/native/dlnaCast';
import { usePlayerStore } from '@/stores/player';

const ROOT = path.resolve(__dirname, '..');
const read = (rel: string) => fs.readFileSync(path.join(ROOT, rel), 'utf8');

const SONG: Song = {
  id: 'song-dlna-1',
  hash: 'HASH1234567890',
  title: '晴天',
  artist: '周杰伦',
  album: '叶惠美',
  duration: 214,
  coverUrl: 'https://example.com/cover.jpg',
};

const DEVICE = {
  id: 'http://192.168.23.5:8200/device/desc.xml',
  name: 'Redmi音箱Play',
  address: '192.168.23.5',
  isTv: false,
};

function castState(overrides: Record<string, unknown> = {}) {
  return {
    casting: true,
    device: DEVICE,
    phase: 'playing',
    title: SONG.title,
    artist: SONG.artist,
    album: SONG.album,
    coverUrl: SONG.coverUrl,
    positionMs: 0,
    durationMs: 214000,
    volume: 35,
    mimeType: 'audio/mpeg',
    isTrial: false,
    errorCode: '',
    errorMessage: '',
    ...overrides,
  };
}

describe('DLNA cast native bridge helpers (Phase 1)', () => {
  it('normalizes unicast SSDP targets and rejects malformed input', () => {
    expect(normalizeUnicastTarget('192.168.23.5')).toBe('192.168.23.5:1900');
    expect(normalizeUnicastTarget(' 192.168.23.5:1900 ')).toBe('192.168.23.5:1900');
    expect(normalizeUnicastTarget('http://192.168.1.50:8200/desc.xml')).toBe('192.168.1.50:8200');
    expect(normalizeUnicastTarget('')).toBe('');
    expect(normalizeUnicastTarget('not an ip')).toBe('');
    expect(normalizeUnicastTarget('192.168.1.50:99999')).toBe('');
  });

  it('guesses cast MIME from URL extension first and rejects unsupported formats', () => {
    expect(guessCastMimeType('http://cdn.example/a.mp3?token=1', 'flac')).toBe('audio/mpeg');
    expect(guessCastMimeType('http://cdn.example/a.flac#x', '320')).toBe('audio/flac');
    expect(guessCastMimeType('http://cdn.example/a.m4a', '320')).toBe('audio/mp4');
    expect(guessCastMimeType('http://cdn.example/a.aac', '128')).toBe('audio/aac');
    expect(guessCastMimeType('http://cdn.example/stream', 'flac')).toBe('audio/flac');
    expect(guessCastMimeType('http://cdn.example/stream', '128')).toBe('audio/mpeg');
    expect(guessCastMimeType('http://cdn.example/a.wav', '320')).toBe('');
    expect(guessCastMimeType('http://cdn.example/a.ape', 'flac')).toBe('');
  });

  it('detects blocking headers required for proxy forwarding', () => {
    expect(hasCastBlockingHeaders(undefined)).toBe(false);
    expect(hasCastBlockingHeaders({})).toBe(false);
    expect(hasCastBlockingHeaders({ Referer: '', 'User-Agent': '   ' })).toBe(false);
    expect(hasCastBlockingHeaders({ Referer: 'https://example.com' })).toBe(true);
    expect(hasCastBlockingHeaders({ 'X-Token': 'abc' })).toBe(true);
  });

  it('web fallback never claims DLNA support', async () => {
    const actual = await vi.importActual<typeof import('@/native/dlnaCast')>('@/native/dlnaCast');
    expect(await actual.dlnaCast.isSupported()).toBe(false);
    const search = await actual.dlnaCast.search({ timeoutMs: 1000 });
    expect(search.devices).toEqual([]);
    const cast = await actual.dlnaCast.cast({ device: DEVICE, url: 'http://cdn.example/a.mp3', title: 't' });
    expect(cast.ok).toBe(false);
    expect(cast.errorCode).toBe('UNSUPPORTED_PLATFORM');
    expect(await actual.dlnaCast.addListener(() => {})).toBeNull();
  });
});

describe('DLNA cast store dispatch (Phase 1)', () => {
  beforeEach(() => {
    setActivePinia(createPinia());
    vi.clearAllMocks();
    mocks.isSupported.mockResolvedValue(true);
    mocks.getState.mockResolvedValue({ state: null });
    mocks.addListener.mockResolvedValue(null);
    mocks.setVolume.mockResolvedValue({ ok: true });
    mocks.echoPlay.mockResolvedValue(undefined);
    mocks.echoPause.mockResolvedValue(undefined);
    mocks.clearCachedResolvedStream.mockReset();
  });

  it('resolves a fresh direct URL and casts MIME/headers to the native plugin', async () => {
    const player = usePlayerStore();
    player.queue = [SONG];
    player.currentIndex = 0;
    mocks.resolvePlayableStream.mockResolvedValue({
      url: 'http://fs.youthandroid2.kugou.com/202612241200/hash/track.mp3',
      quality: '320',
      sourceTag: '高品 320k',
      isUnblocked: false,
      headers: {},
    });
    mocks.cast.mockResolvedValue({ ok: true, state: castState() });

    const ok = await player.startCasting(DEVICE);

    expect(ok).toBe(true);
    expect(mocks.clearCachedResolvedStream).toHaveBeenCalledWith(SONG);
    expect(mocks.resolvePlayableStream).toHaveBeenCalledWith(
      SONG,
      expect.any(String),
      expect.objectContaining({ bypassCache: true }),
    );
    expect(mocks.cast).toHaveBeenCalledWith(
      expect.objectContaining({
        device: DEVICE,
        title: '晴天',
        url: 'http://fs.youthandroid2.kugou.com/202612241200/hash/track.mp3',
        mimeType: 'audio/mpeg',
        durationMs: 214000,
        headers: {},
        isTrial: false,
      }),
    );
    expect(player.isCasting).toBe(true);
    expect(player.castTarget?.name).toBe('Redmi音箱Play');
    expect(player.castPhase).toBe('playing');
    expect(player.castVolume).toBe(35);
    expect(player.isPlaying).toBe(true);
  });

  it('rejects local cache, header-bound and unsupported-format sources before native cast', async () => {
    const player = usePlayerStore();
    player.queue = [SONG];
    player.currentIndex = 0;

    mocks.resolvePlayableStream.mockResolvedValueOnce({
      url: 'https://melune.local.cache/v2%3Aabc',
      quality: '320',
      sourceTag: '本地缓存',
      isUnblocked: false,
    });
    expect(await player.startCasting(DEVICE)).toBe(false);
    expect(mocks.cast).not.toHaveBeenCalled();

    mocks.resolvePlayableStream.mockResolvedValueOnce({
      url: 'https://m801.music.126.net/track.mp3',
      quality: '320',
      sourceTag: '网易云',
      isUnblocked: false,
      headers: { Referer: 'https://music.163.com' },
    });
    expect(await player.startCasting(DEVICE)).toBe(false);
    expect(mocks.cast).not.toHaveBeenCalled();

    mocks.resolvePlayableStream.mockResolvedValueOnce({
      url: 'https://cdn.example/track.wav',
      quality: 'flac',
      sourceTag: '本地无损',
      isUnblocked: false,
    });
    expect(await player.startCasting(DEVICE)).toBe(false);
    expect(mocks.cast).not.toHaveBeenCalled();
  });

  it('marks trial streams and forwards the notice flag to native', async () => {
    const player = usePlayerStore();
    player.queue = [SONG];
    player.currentIndex = 0;
    mocks.resolvePlayableStream.mockResolvedValue({
      url: 'http://fs.youthandroid2.kugou.com/202612241200/hash/trial.mp3',
      quality: '128',
      sourceTag: '试听片段',
      isUnblocked: false,
    });
    mocks.cast.mockResolvedValue({ ok: true, state: castState({ isTrial: true }) });
    expect(await player.startCasting(DEVICE)).toBe(true);
    expect(mocks.cast).toHaveBeenCalledWith(expect.objectContaining({ isTrial: true }));
  });

  it('routes play/pause through echoPlayer while casting and blocks queue switching', async () => {
    const player = usePlayerStore();
    player.queue = [SONG, { ...SONG, id: 'song-2', title: '七里香' }];
    player.currentIndex = 0;
    mocks.cast.mockResolvedValue({ ok: true, state: castState() });
    mocks.resolvePlayableStream.mockResolvedValue({
      url: 'http://fs.youthandroid2.kugou.com/202612241200/hash/track.mp3',
      quality: '320',
      sourceTag: '高品 320k',
      isUnblocked: false,
    });
    expect(await player.startCasting(DEVICE)).toBe(true);
    player.isPlaying = false;

    await player.togglePlay(true);
    expect(mocks.echoPlay).toHaveBeenCalledTimes(1);
    expect(player.isPlaying).toBe(false); // actual state comes from native cast event

    await player.togglePlay(false);
    expect(mocks.echoPause).toHaveBeenCalledTimes(1);

    await player.next();
    expect(player.currentIndex).toBe(0);
    await player.previous();
    expect(player.currentIndex).toBe(0);

    mocks.disconnect.mockResolvedValue({
      ok: true,
      state: castState({ casting: false, device: null, phase: 'idle' }),
    });
    await player.stopCasting();
    expect(mocks.disconnect).toHaveBeenCalledTimes(1);
    expect(player.isCasting).toBe(false);
  });
});

describe('DLNA cast Phase 1 source contract guards', () => {
  it('ships API 24 gate, overrideLibrary, LAN cleartext and protocol fixes', () => {
    const manifest = read('android/app/src/main/AndroidManifest.xml');
    expect(manifest).toContain('tools:overrideLibrary="com.hchen.superlyricapi,com.yinnho.upnpcast"');

    const nsc = read('android/app/src/main/res/xml/network_security_config.xml');
    expect(nsc).toContain('<base-config cleartextTrafficPermitted="true">');

    const controller = read('android/app/src/main/java/com/xhd2005/puretone/player/DlnaCastController.kt');
    expect(controller).toContain('UNSUPPORTED_ANDROID');
    expect(controller).toContain('UNSUPPORTED_SOURCE');
    expect(controller).toContain('UNSUPPORTED_HEADERS');
    expect(controller).toContain('UNSUPPORTED_FORMAT');
    expect(controller).toContain('SOURCE_UNREACHABLE');
    expect(controller).toContain('DEVICE_LOST');

    const androidRuntime = read('android/app/src/main/java/com/xhd2005/puretone/player/DlnaCastAndroid.kt');
    expect(androidRuntime).toContain('Build.VERSION.SDK_INT >= Build.VERSION_CODES.N');

    const ssdp = read('android/upnpcast/src/main/java/com/yinnho/upnpcast/internal/discovery/SsdpDeviceDiscovery.kt');
    expect(ssdp).toContain('joinToString("\\r\\n")');
    expect(ssdp).toContain('unicastTargets');

    const http = read('android/upnpcast/src/main/java/com/yinnho/upnpcast/internal/core/UpnpHttp.kt');
    expect(http).toContain('""".trimIndent().trim()');
  });

  it('registers the plugin and thin playback-service branch without inline secrets', () => {
    const mainActivity = read('android/app/src/main/java/com/xhd2005/puretone/MainActivity.kt');
    expect(mainActivity).toContain('registerPlugin(DlnaCastPlugin::class.java)');

    const plugin = read('android/app/src/main/java/com/xhd2005/puretone/plugins/DlnaCastPlugin.kt');
    expect(plugin).toContain('@CapacitorPlugin(name = "DlnaCast")');
    expect(plugin).toContain('fun search(');
    expect(plugin).toContain('fun cast(');
    expect(plugin).toContain('fun control(');
    expect(plugin).toContain('fun disconnect(');

    const service = read('android/app/src/main/java/com/xhd2005/puretone/player/EchoPlaybackService.kt');
    expect(service).toContain('castModeActive');
    expect(service).toContain('handleDlnaCastStateChanged');
    expect(service).toContain('handleDlnaCastProgress');
    expect(service).toContain('DLNA_CAST_START');
    expect(service).toContain('DLNA_CAST_END');
  });

  it('keeps cast UI entry API-gated and Chromium 80 CSS-safe', () => {
    const sheet = read('src/components/DlnaCastSheet.vue');
    expect(sheet).toContain('lg-sheet-panel');
    expect(sheet).toContain('data-dlna-cast-sheet');
    expect(sheet).not.toContain('oklch(');
    expect(sheet).not.toContain('oklab(');
    expect(sheet).not.toContain(':where(');
    expect(sheet).not.toContain('@layer');

    const nowPlaying = read('src/components/NowPlayingSheet.vue');
    expect(nowPlaying).toContain('data-np-cast-btn');
    expect(nowPlaying).toContain('data-np-cast-badge');
    expect(nowPlaying).toContain('v-if="dlnaSupported"');
    expect(nowPlaying).toContain('ui.openCastSheet()');
  });
});
