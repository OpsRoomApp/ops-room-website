"""Local mock of the TTS provider HTTP endpoints for the OPS ROOM load test.

Routes:
  POST /f0/tts      Azure Speech on the free F0 key: 20 requests per rolling 60 s,
                    then HTTP 429 with Retry-After: 60 (what F0 does in real life)
  POST /s0/tts      Azure Speech on the paid S0 key: no per-minute limit
  POST /eleven/<voice_id>  ElevenLabs text-to-speech: raw pcm_24000 mono 16-bit

Every route answers after `latency_ms` and returns real audio bytes (a short WAV for
Azure, raw PCM for ElevenLabs). No real network, no real keys.
"""
from __future__ import annotations

import asyncio
import io
import threading
import time
import wave
from collections import deque
from typing import Any, Optional

from aiohttp import web

AZURE_F0_PER_MINUTE = 20


def _wav(seconds: float = 0.10, rate: int = 24000) -> bytes:
    buf = io.BytesIO()
    writer = wave.open(buf, "wb")
    writer.setnchannels(1)
    writer.setsampwidth(2)
    writer.setframerate(rate)
    writer.writeframes(b"\x01\x00" * int(rate * seconds))
    writer.close()
    return buf.getvalue()


WAV_BYTES = _wav()
PCM_BYTES = b"\x01\x00" * 2400  # 0.1 s at 24 kHz mono 16-bit


class MockTTS:
    def __init__(self, latency_ms: float = 40.0, f0_per_minute: int = AZURE_F0_PER_MINUTE):
        self.latency_ms = latency_ms
        self.f0_per_minute = f0_per_minute
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._thread: Optional[threading.Thread] = None
        self._runner: Optional[web.AppRunner] = None
        self.port = 0
        self.lock = threading.Lock()
        self._f0_hits: deque[float] = deque()
        self.reset()

    def reset(self) -> None:
        with self.lock:
            self._f0_hits.clear()
            self.stats: dict[str, Any] = {
                "f0_requests": 0, "f0_allowed": 0, "f0_rate_limited": 0,
                "s0_requests": 0, "eleven_requests": 0,
                "in_flight": 0, "peak_in_flight": 0, "latency_ms": self.latency_ms,
            }

    def start(self) -> "MockTTS":
        ready = threading.Event()

        def run() -> None:
            loop = asyncio.new_event_loop()
            self._loop = loop
            asyncio.set_event_loop(loop)

            async def boot() -> None:
                app = web.Application(client_max_size=1024 * 1024)
                app.router.add_post("/f0/tts", self._f0)
                app.router.add_post("/s0/tts", self._s0)
                app.router.add_post("/eleven/{voice}", self._eleven)
                self._runner = web.AppRunner(app)
                await self._runner.setup()
                site = web.TCPSite(self._runner, "127.0.0.1", 0)
                await site.start()
                self.port = site._server.sockets[0].getsockname()[1]
                ready.set()

            loop.run_until_complete(boot())
            loop.run_forever()

        self._thread = threading.Thread(target=run, name="mock-tts", daemon=True)
        self._thread.start()
        ready.wait(timeout=10)
        return self

    def stop(self) -> None:
        loop = self._loop
        if loop is None:
            return

        async def shutdown() -> None:
            if self._runner is not None:
                await self._runner.cleanup()

        try:
            asyncio.run_coroutine_threadsafe(shutdown(), loop).result(timeout=5)
        except Exception:
            pass
        loop.call_soon_threadsafe(loop.stop)
        if self._thread is not None:
            self._thread.join(timeout=5)

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def _enter(self) -> None:
        with self.lock:
            self.stats["in_flight"] += 1
            self.stats["peak_in_flight"] = max(self.stats["peak_in_flight"], self.stats["in_flight"])

    def _leave(self) -> None:
        with self.lock:
            self.stats["in_flight"] = max(0, self.stats["in_flight"] - 1)

    async def _delay(self) -> None:
        self._enter()
        try:
            if self.latency_ms > 0:
                await asyncio.sleep(self.latency_ms / 1000.0)
        finally:
            self._leave()

    async def _f0(self, request: web.Request) -> web.Response:
        _ = await request.read()
        now = time.monotonic()
        with self.lock:
            self.stats["f0_requests"] += 1
            while self._f0_hits and now - self._f0_hits[0] > 60.0:
                self._f0_hits.popleft()
            if len(self._f0_hits) >= self.f0_per_minute:
                self.stats["f0_rate_limited"] += 1
                limited = True
            else:
                self._f0_hits.append(now)
                self.stats["f0_allowed"] += 1
                limited = False
        if limited:
            return web.Response(status=429, headers={"Retry-After": "60"}, text="F0 quota exceeded")
        await self._delay()
        return web.Response(status=200, body=WAV_BYTES, content_type="audio/wav")

    async def _s0(self, request: web.Request) -> web.Response:
        _ = await request.read()
        with self.lock:
            self.stats["s0_requests"] += 1
        await self._delay()
        return web.Response(status=200, body=WAV_BYTES, content_type="audio/wav")

    async def _eleven(self, request: web.Request) -> web.Response:
        _ = await request.read()
        with self.lock:
            self.stats["eleven_requests"] += 1
        await self._delay()
        return web.Response(status=200, body=PCM_BYTES, content_type="application/octet-stream")


if __name__ == "__main__":
    server = MockTTS().start()
    print("mock TTS on", server.base_url)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        server.stop()
