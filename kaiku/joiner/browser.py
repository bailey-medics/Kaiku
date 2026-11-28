"""Join the room in headless Chrome and record every stream to disk.

The room link should be a view-only scene link, such as
https://vdo.ninja/?scene=0&room=<room>, so the bot sends no camera or
microphone of its own. Every person and every screen share arrives as its
own video element, and each gets its own MediaRecorder, whose chunks are
handed to Python as they are made.
"""

import asyncio
from collections.abc import Callable
from pathlib import Path

from playwright.async_api import async_playwright

from kaiku.joiner.store import MeetingStore

NO_SHOW = 45 * 60  # leave with nothing recorded if nobody joins within this
EVERYONE_LEFT = 2 * 60  # once people have come, finish when no stream is live for this
POLL = 2

# Start a recorder for every live stream not yet being recorded, and say how
# many streams are still live.
RECORD_NEW_STREAMS = """
() => {
  window.__kaiku = window.__kaiku || {};
  for (const video of document.querySelectorAll('video')) {
    const id = video.dataset.sid;
    if (!id || !video.srcObject || window.__kaiku[id]) continue;
    const tracks = video.srcObject.getTracks().filter(t => t.readyState === 'live');
    if (!tracks.length) continue;
    const name = video.dataset.label || video.title || '';
    const recorder = new MediaRecorder(new MediaStream(tracks), {
      mimeType: 'video/webm;codecs=vp8,opus', videoBitsPerSecond: 4000000});
    window.__kaiku[id] = recorder;
    recorder.onstart = () => window.kaikuStart(id, name, new Date().toISOString());
    recorder.ondataavailable = async event => {
      if (!event.data.size) return;
      const bytes = new Uint8Array(await event.data.arrayBuffer());
      let text = '';
      for (let i = 0; i < bytes.length; i += 0x8000)
        text += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
      window.kaikuChunk(id, btoa(text));
    };
    recorder.start(1000);
  }
  return Object.values(window.__kaiku).filter(r => r.state === 'recording'
    && r.stream.getTracks().some(t => t.readyState === 'live')).length;
}
"""

STOP_ALL = (
    "() => Object.values(window.__kaiku || {}).forEach(r => r.state !== 'inactive' && r.stop())"
)


async def record(
    link: str,
    store: MeetingStore,
    *,
    finished: Callable[[int, int, float], bool],
) -> int:
    """Record until finished(live, seen, seconds) says so. Returns the streams seen."""
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(
            channel="chrome",
            headless=True,
            args=["--autoplay-policy=no-user-gesture-required"],
        )
        page = await browser.new_page(viewport={"width": 1920, "height": 1080})

        await page.expose_binding(
            "kaikuStart", lambda _source, stream, name, at: store.start(stream, name, at)
        )
        await page.expose_binding(
            "kaikuChunk", lambda _source, stream, data: store.chunk(stream, data)
        )
        await page.goto(link)

        loop = asyncio.get_running_loop()
        began = loop.time()
        while True:
            live = int(await page.evaluate(RECORD_NEW_STREAMS))
            if finished(live, len(store.streams), loop.time() - began):
                break
            await asyncio.sleep(POLL)

        await page.evaluate(STOP_ALL)
        await asyncio.sleep(3)
        await browser.close()

    return len(store.streams)


def until_stopped(stop_file: Path, limit: float) -> Callable[[int, int, float], bool]:
    """Finish at the stop file or the limit; when nobody came by NO_SHOW; or once
    everyone who came has left, with no stream live for EVERYONE_LEFT, so a
    dropped connection that comes straight back does not end the meeting."""
    last_live = 0.0

    def finished(live: int, seen: int, seconds: float) -> bool:
        nonlocal last_live

        if stop_file.exists() or seconds >= limit:
            return True

        if live > 0:
            last_live = seconds
            return False

        if seen == 0:
            return seconds >= NO_SHOW

        return seconds - last_live >= EVERYONE_LEFT

    return finished
