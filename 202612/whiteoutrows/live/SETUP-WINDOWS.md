# Live stream setup (Windows laptop)

The race runs on the race box. Its relay copies the race's events into the
`aicc-live` folder in this shared folder. On the laptop, a small viewer turns
those events into a live page, and OBS Studio streams that page to YouTube.
OBS is free, open-source streaming software.

## One-time setup

1. **YouTube:** in YouTube Studio, click **Create → Go live**. If the channel
   has never streamed, YouTube makes you verify it and can take **up to 24
   hours** to turn live streaming on, so do this first.
2. **Python:** open PowerShell and run
   `winget install Python.Python.3.12`
   (or install it from python.org and tick "Add python.exe to PATH").
3. **OBS Studio:** `winget install OBSProject.OBSStudio`, or download it from
   obsproject.com. On first start, skip the auto-configuration wizard.
4. **Connect OBS to YouTube:** in OBS, open **Settings → Stream**, set
   Service to **YouTube - RTMPS**, then click **Connect Account** and sign in.
   (Or paste the stream key from YouTube Studio. Keep that key to yourself:
   anyone who has it can stream to your channel.)
5. **Video and encoder:** go to **Settings → Video**, set Base and Output
   resolution to 1920x1080 and FPS to 30. In **Settings → Output**, set the
   Encoder to **NVIDIA NVENC H.264** and the Bitrate to 6000 Kbps.
6. **The scene:** under **Sources**, click **+**, choose **Browser**, name it
   "WhiteoutRows", and set the URL to `http://127.0.0.1:8765/`, Width 1920,
   Height 1080. Tick "Refresh browser when scene becomes active". Make it fill
   the canvas (right-click → Transform → Fit to screen).

## Race day

1. On the laptop, double-click `start_viewer.bat` in this folder and leave
   the window open. It should say `watching ...\aicc-live`.
2. The race box starts its relay, then the race (Claude does this).
3. In OBS, check that the preview shows "Connecting…", then "Waiting for the
   race to start", then the boards. When you're ready, click **Start Streaming**
   (or schedule the stream in YouTube Studio first and pick it in OBS).
4. When the standings say **FINAL**, wait a few seconds, then click **Stop
   Streaming**.

If the page shows **OFFLINE**, the viewer window was closed: start it again
and the page reconnects by itself. If it stays on **WAITING** during the race,
the feed isn't arriving: check that `aicc-live` has a file updated in the
last minute.

The viewer only accepts connections from the laptop itself (127.0.0.1).
