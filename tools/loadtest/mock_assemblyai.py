"""Local mock of the AssemblyAI streaming v3 websocket for the OPS ROOM load test.

No real network: aiohttp server on 127.0.0.1. Speaks the same wire protocol as the
real service for the relay: Begin on connect, Turn (partial while audio arrives,
final on Terminate) with word timings, Termination after Terminate.

Optional knobs:
  max_concurrent   refuse (close 1013) more simultaneous sessions than this
  first_delay_ms   delay before the Begin message (connection set-up latency)
  partial_every_s  emit a partial Turn after this much audio arrived
  final_delay_ms   delay before the final Turn + Termination
"""
from __future__ import annotations

import asyncio
import json
import threading
import time
from typing import Any, Optional

from aiohttp import WSMsgType, web

DEFAULT_TEXT = "cockpit to ground request fuel truck and catering"
CHUNK_WORDS = DEFAULT_TEXT.split()


class MockAssemblyAI:
    def __init__(self, expected_key: str, max_concurrent: Optional[int] = None,
                 first_delay_ms: float = 5.0, partial_every_s: float = 0.5,
                 final_delay_ms: float = 10.0):
        self.expected_key = expected_key
        self.max_concurrent = max_concurrent
        self.first_delay_ms = first_delay_ms
        self.partial_every_s = partial_every_s
        self.final_delay_ms = final_delay_ms
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._thread: Optional[threading.Thread] = None
        self._runner: Optional[web.AppRunner] = None
        self.port = 0
        self.lock = threading.Lock()
        self.stats: dict[str, Any] = {}
        self.reset()

    def reset(self) -> None:
        with self.lock:
            self.stats = {
                "ws_connections": 0, "ws_rejected_max_concurrent": 0,
                "ws_unauthorized": 0, "ws_active": 0, "ws_peak_active": 0,
                "turns_partial": 0, "turns_final": 0, "audio_seconds": 0.0,
                "terminations": 0, "ws_closed_by_client": 0,
            }

    # -- lifecycle ---------------------------------------------------------------

    def start(self) -> "MockAssemblyAI":
        ready = threading.Event()

        def run() -> None:
            loop = asyncio.new_event_loop()
            self._loop = loop
            asyncio.set_event_loop(loop)

            async def boot() -> None:
                app = web.Application()
                app.router.add_get("/v3/ws", self._ws)
                self._runner = web.AppRunner(app)
                await self._runner.setup()
                site = web.TCPSite(self._runner, "127.0.0.1", 0)
                await site.start()
                self.port = site._server.sockets[0].getsockname()[1]
                ready.set()

            loop.run_until_complete(boot())
            loop.run_forever()

        self._thread = threading.Thread(target=run, name="mock-assemblyai", daemon=True)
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
    def ws_url(self) -> str:
        return f"ws://127.0.0.1:{self.port}/v3/ws"

    @property
    def http_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def _bump(self, key: str, delta: float = 1) -> None:
        with self.lock:
            self.stats[key] = self.stats.get(key, 0) + delta

    def _words(self, upto: int) -> list[dict[str, Any]]:
        words = []
        for index in range(max(0, upto)):
            word = CHUNK_WORDS[index % len(CHUNK_WORDS)]
            step = int(self.partial_every_s * 1000)
            words.append({
                "text": word, "start": index * step, "end": index * step + step - 40,
                "confidence": 0.96, "word_is_final": True,
            })
        return words

    async def _ws(self, request: web.Request) -> web.WebSocketResponse:
        if request.headers.get("authorization", "") != self.expected_key:
            self._bump("ws_unauthorized")
            return web.Response(status=401, text="unauthorized")
        ws = web.WebSocketResponse(max_msg_size=4 * 1024 * 1024)
        await ws.prepare(request)
        with self.lock:
            self.stats["ws_connections"] += 1
            if self.max_concurrent is not None and self.stats["ws_active"] >= self.max_concurrent:
                self.stats["ws_rejected_max_concurrent"] += 1
                await ws.close(code=1013, message=b"too many concurrent streams")
                return ws
            self.stats["ws_active"] += 1
            self.stats["ws_peak_active"] = max(self.stats["ws_peak_active"], self.stats["ws_active"])
        session_id = f"mock-{int(time.time() * 1000)}-{self.stats['ws_connections']}"
        if self.first_delay_ms:
            await asyncio.sleep(self.first_delay_ms / 1000.0)
        await ws.send_str(json.dumps({
            "type": "Begin", "id": session_id,
            "configuration": {"model": "assemblyai-stt-3-7-realtime", "sample_rate": 16000},
        }))
        audio_s = 0.0
        emitted = 0
        turn = 0
        pending = 0.0
        try:
            async for msg in ws:
                if msg.type == WSMsgType.BINARY:
                    chunk_s = len(msg.data) / 32000.0
                    audio_s += chunk_s
                    pending += chunk_s
                    self._bump("audio_seconds", chunk_s)
                    if pending >= self.partial_every_s:
                        pending = 0.0
                        emitted = min(len(CHUNK_WORDS), emitted + 1)
                        turn += 1
                        self._bump("turns_partial")
                        await ws.send_str(json.dumps({
                            "type": "Turn", "turn_order": turn, "end_of_turn": False,
                            "transcript": " ".join(CHUNK_WORDS[:emitted]),
                            "words": self._words(emitted),
                        }))
                elif msg.type == WSMsgType.TEXT:
                    try:
                        payload = json.loads(msg.data)
                    except Exception:
                        continue
                    kind = str((payload or {}).get("type") or "")
                    if kind in ("Terminate", "end", "stop"):
                        self._bump("terminations")
                        if self.final_delay_ms:
                            await asyncio.sleep(self.final_delay_ms / 1000.0)
                        emitted = min(len(CHUNK_WORDS), max(1, emitted))
                        self._bump("turns_final")
                        await ws.send_str(json.dumps({
                            "type": "Turn", "turn_order": turn + 1, "end_of_turn": True,
                            "transcript": " ".join(CHUNK_WORDS[:emitted]),
                            "words": self._words(emitted),
                        }))
                        await ws.send_str(json.dumps({"type": "Termination"}))
                        break
                    if kind in ("ForceEndpoint", "Finalize", "finalize"):
                        emitted = min(len(CHUNK_WORDS), max(1, emitted + 1))
                        self._bump("turns_final")
                        await ws.send_str(json.dumps({
                            "type": "Turn", "turn_order": turn + 1, "end_of_turn": True,
                            "transcript": " ".join(CHUNK_WORDS[:emitted]),
                            "words": self._words(emitted),
                        }))
                elif msg.type in (WSMsgType.CLOSE, WSMsgType.CLOSED, WSMsgType.ERROR):
                    self._bump("ws_closed_by_client")
                    break
        finally:
            with self.lock:
                self.stats["ws_active"] = max(0, self.stats["ws_active"] - 1)
            try:
                await ws.close()
            except Exception:
                pass
        return ws


if __name__ == "__main__":
    server = MockAssemblyAI("aai-loadtest-key").start()
    print("mock AssemblyAI on", server.ws_url)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        server.stop()
