"""
Text from a small picture. Anything with read(image) and close() can stand in for WindowsOcr.

read returns the text ("" when there is none) or None when OCR could not run. lines is the same for a
tall panel: each line with its place, as (left, top, height, text) in the picture's pixels. WindowsOcr keeps one
PowerShell process that uses the OCR engine built into Windows; pictures go to it through a pipe,
never through a file. The process starts at the first read, not before.
"""

from __future__ import annotations

import base64
import io
import os
import queue
import subprocess
import threading

START_SECONDS = 20.0
READ_SECONDS = 5.0
MAX_FAILURES = 3            # after this many in a row, stop starting workers

_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Foundation, ContentType = WindowsRuntime]
$null = [Windows.Globalization.Language, Windows.Foundation, ContentType = WindowsRuntime]
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($op, $type) {
    $task = $asTask.MakeGenericMethod($type).Invoke($null, @($op))
    $null = $task.Wait(-1)
    $task.Result
}
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage(
    (New-Object Windows.Globalization.Language 'en-US'))
if ($null -eq $engine) { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages() }
if ($null -eq $engine) { exit 2 }
[Console]::Out.WriteLine('READY')
while ($null -ne ($line = [Console]::In.ReadLine())) {
    try {
        $places = $line.StartsWith('L ')
        if ($places) { $line = $line.Substring(2) }
        $bytes = [Convert]::FromBase64String($line)
        $memory = New-Object System.IO.MemoryStream(, $bytes)
        $stream = [System.IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($memory)
        $decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) (
            [Windows.Graphics.Imaging.BitmapDecoder])
        $bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
        $result = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
        $text = $result.Text
        if ($places) {
            $text = (@($result.Lines) | ForEach-Object {
                $boxes = @($_.Words | ForEach-Object { $_.BoundingRect })
                $left = ($boxes | ForEach-Object { $_.X } | Measure-Object -Minimum).Minimum
                $top = ($boxes | ForEach-Object { $_.Y } | Measure-Object -Minimum).Minimum
                $bottom = ($boxes | ForEach-Object { $_.Y + $_.Height } | Measure-Object -Maximum).Maximum
                "$([int]$left)`t$([int]$top)`t$([int]($bottom - $top))`t$($_.Text)"
            }) -join "`n"
        }
        [Console]::Out.WriteLine('OK ' + [Convert]::ToBase64String(
            [Text.Encoding]::UTF8.GetBytes([string]$text)))
        $bitmap.Dispose()
        $memory.Dispose()
    } catch {
        [Console]::Out.WriteLine('ERR')
    }
}
"""


BORDER = 24                 # padding round a prepared picture
PANEL_SIDE = 2400           # the engine takes pictures up to 2600 pixels a side


def prepare(image, scale: float = 0.0) -> bytes:
    """Grey, enlarged (the engine misses small text) and padded, as PNG bytes."""
    from PIL import Image, ImageOps

    grey = image.convert("L")
    scale = scale or max(1.0, min(4.0, 120 / grey.height, 2000 / grey.width))
    if scale != 1:
        grey = grey.resize((round(grey.width * scale), round(grey.height * scale)),
                           Image.Resampling.BICUBIC)
    grey = ImageOps.expand(grey, border=BORDER, fill=grey.getpixel((0, 0)))
    out = io.BytesIO()
    grey.save(out, "PNG", compress_level=1)
    return out.getvalue()


class WindowsOcr:
    def __init__(self):
        self._process = None
        self._lines: queue.Queue = queue.Queue()
        self.failures = 0
        self.cancelled = None
        self._pump = None

    @property
    def running(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def _start(self) -> bool:
        exe = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                           "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
        script = base64.b64encode(_SCRIPT.encode("utf-16-le")).decode("ascii")
        try:
            process = subprocess.Popen(
                [exe, "-NoProfile", "-NonInteractive", "-EncodedCommand", script],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError:
            return False
        self._process, self._lines = process, queue.Queue()

        def pump(lines):
            for line in process.stdout:
                lines.put(line.decode("ascii", "replace").strip())
            lines.put(None)

        self._pump = threading.Thread(target=pump, args=(self._lines,), name="master-duel-ocr", daemon=True)
        self._pump.start()
        return self._line(START_SECONDS) == "READY"

    def _line(self, seconds: float):
        if not self.cancelled:
            try:
                return self._lines.get(timeout=seconds)
            except queue.Empty:
                return None
        import time
        end = time.monotonic() + seconds
        while not self.cancelled() and time.monotonic() < end:
            try:
                return self._lines.get(timeout=0.05)
            except queue.Empty:
                continue
        return None

    def read(self, image):
        if self.failures >= MAX_FAILURES:
            return None
        return self._ask(base64.b64encode(prepare(image)))

    def lines(self, image):
        if self.failures >= MAX_FAILURES:
            return None
        scale = min(3.0, PANEL_SIDE / max(image.size))
        text = self._ask(b"L " + base64.b64encode(prepare(image, scale)))
        if text is None:
            return None
        found = []
        for row in text.split("\n"):
            left, top, height, words = row.split("\t", 3) if row.count("\t") >= 3 else ("", "", "", "")
            if words:
                found.append(((int(left) - BORDER) / scale, (int(top) - BORDER) / scale,
                              int(height) / scale, words.strip()))
        return found

    def _ask(self, payload: bytes):
        reply = None
        if self.running or self._start():
            try:
                self._process.stdin.write(payload + b"\n")
                self._process.stdin.flush()
                reply = self._line(READ_SECONDS)
            except OSError:
                pass
        if reply and reply.startswith("OK"):
            self.failures = 0
            return base64.b64decode(reply[2:].strip()).decode("utf-8", "replace")
        if not self.cancelled or not self.cancelled():
            self.failures += 1
        if reply != "ERR":
            self.close()        # dead or hung: a late answer must not be read as the next one
        return None

    def close(self) -> None:
        process, self._process = self._process, None
        if process is None:
            return
        try:
            process.stdin.close()
            process.wait(timeout=2)
        except (OSError, subprocess.TimeoutExpired):
            process.kill()
            process.wait(timeout=2)
        if self._pump:
            self._pump.join(timeout=2)
            self._pump = None
        process.stdout.close()
