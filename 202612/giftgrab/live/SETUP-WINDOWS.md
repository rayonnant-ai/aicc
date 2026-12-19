# GiftGrab live stream (Windows laptop)

The race runs on the race box. Its relay copies the race's events into the
`aicc-live` folder in the shared folder. On the laptop, a small viewer turns
those events into a live page, and OBS Studio streams that page to YouTube.
Python and OBS are already installed from Day 7.

## Before the race (from about 17:30 Vancouver time)

1. **Viewer:** double-click `start_viewer.bat` in the `aicc-live-viewer`
   folder and leave the window open. It should say `watching ...\aicc-live`.
2. **OBS scene:** under **Sources**, click **+**, choose **Browser**, name it
   "GiftGrab", URL `http://127.0.0.1:8765/`, Width 1920, Height 1080. Tick
   "Refresh browser when scene becomes active". Right-click it → Transform →
   Fit to screen. (If the Day 7 "WhiteoutRows" source is still there, delete
   it or hide it; the new page is served at the same address.)
3. **Settings check:** Settings → Video: 1920x1080, 30 FPS. Settings →
   Output: Encoder **NVIDIA NVENC H.264**, Bitrate 6000 Kbps.
4. **Recording (for the Day 10 video):** Settings → Output → Recording:
   format mp4 (or mkv, which survives a crash), a folder with ~10 GB free.
5. **Pick the event:** click **Manage Broadcast** → select the scheduled
   GiftGrab event. (Or paste that event's stream key under Settings → Stream.)
6. Click **Start Streaming** a few minutes before 18:00 Vancouver time. The page
   shows "Waiting for the race to start" until the race begins. YouTube's
   Live Control Room shows the preview; click **Go live** there if the event
   doesn't start by itself. Also click **Start Recording** in OBS.

## During the race

The race takes 2 to 3 hours. Keep the laptop plugged in and awake.

- **OFFLINE** on the page: the viewer window was closed. Start it again; the
  page reconnects and catches up by itself.
- **WAITING** for more than a minute during the race: the feed isn't
  arriving. Check that `aicc-live` has a file updated in the last minute.

## After the race

When the standings panel says **Final standings**, wait a minute, then click
**Stop Streaming** and **Stop Recording**.

The viewer only accepts connections from the laptop itself (127.0.0.1).
