"""Music detection (Windows media sessions) and the audio peak meter.

Both are optional: if winsdk / pycaw are missing or fail, the pet just never
auto-dances / the disco lights pulse on a timer instead of the beat.
"""
import asyncio
import threading


class MediaWatcher(threading.Thread):
    """Background thread: is any media session (Spotify, browser, ...) playing?

    WinRT calls run on this thread only. `playing` is read by the UI thread.
    """

    def __init__(self, interval):
        super().__init__(name="media-watcher", daemon=True)
        self.interval = interval
        self.playing = False
        self.available = None       # None = starting, then True / False
        self.paused = False
        self._stop_event = threading.Event()

    def stop(self):
        self._stop_event.set()

    def run(self):
        try:
            try:
                from winsdk.windows.media.control import (
                    GlobalSystemMediaTransportControlsSessionManager as Manager,
                    GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status)
            except ImportError:
                from winrt.windows.media.control import (  # newer split packages
                    GlobalSystemMediaTransportControlsSessionManager as Manager,
                    GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status)

            async def request():
                return await Manager.request_async()

            manager = asyncio.run(request())
        except Exception:  # noqa: BLE001 - any failure just disables the feature
            self.available = False
            return
        self.available = True
        while not self._stop_event.is_set():
            if not self.paused:
                try:
                    self.playing = any(
                        s.get_playback_info().playback_status == Status.PLAYING
                        for s in manager.get_sessions())
                except Exception:  # noqa: BLE001
                    self.playing = False
            self._stop_event.wait(self.interval)


class AudioPeak:
    """Current output peak level (0..1) of the default speakers via pycaw.

    Created lazily on the UI thread (Qt has already initialised COM there).
    """

    def __init__(self):
        self.meter = None
        self.failed = False

    def reset(self):
        self.meter = None   # re-open next time (default device may have changed)

    def get(self):
        if self.failed:
            return None
        try:
            if self.meter is None:
                from comtypes import CLSCTX_ALL
                from pycaw.pycaw import AudioUtilities, IAudioMeterInformation
                dev = AudioUtilities.GetSpeakers()
                dev = getattr(dev, "_dev", dev)   # newer pycaw wraps the IMMDevice
                self.meter = dev.Activate(IAudioMeterInformation._iid_, CLSCTX_ALL, None) \
                    .QueryInterface(IAudioMeterInformation)
            return float(self.meter.GetPeakValue())
        except Exception:  # noqa: BLE001
            self.failed = True
            return None
