"""Eigenes App-Fenster für den Tracker (pywebview mit Microsofts WebView2, in Windows 10/11 enthalten).

Das Fenster zeigt die Oberfläche des lokalen Tracker-Dienstes. Wird es geschlossen, endet die App.
"""
import base64
import ctypes
import subprocess
import sys
from xml.sax.saxutils import escape

TITLE = "Great One Tracker"


def available():
    try:
        import webview  # noqa: F401
        return True
    except Exception as ex:
        print("App-Fenster nicht verfügbar:", ex)
        return False


def focus_existing():
    """Holt ein schon offenes Tracker-Fenster nach vorne. True, wenn es eins gab."""
    if sys.platform != "win32":
        return False
    user32 = ctypes.windll.user32
    hwnd = user32.FindWindowW(None, TITLE)
    if not hwnd:
        return False
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)   # SW_RESTORE
    user32.SetForegroundWindow(hwnd)
    return True


def run(url, geometry=None, on_close=None):
    """Öffnet das Fenster und blockiert, bis es geschlossen wird.
    geometry: [x, y, breite, höhe] vom letzten Mal; on_close(geometry) wird beim Schließen aufgerufen."""
    import webview
    webview.settings["ALLOW_DOWNLOADS"] = True              # Backup-Export
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
    x = y = None
    w, h = 1200, 900
    if geometry and len(geometry) == 4 and _on_screen(*geometry):
        x, y, w, h = geometry
    win = webview.create_window(TITLE, url, x=x, y=y, width=w, height=h, min_size=(360, 300),
                                background_color="#14161a", text_select=True)

    def closing():
        try:
            if on_close and win.x > -10000 and win.y > -10000:   # minimiert: Position -32000
                on_close([win.x, win.y, win.width, win.height])
        except Exception:
            pass

    win.events.closing += closing
    webview.start(gui="edgechromium", private_mode=False)


def _on_screen(x, y, w, h):
    """Prüft, ob die gespeicherte Position noch auf einem Bildschirm liegt (z. B. nach Monitorwechsel)."""
    if sys.platform != "win32":
        return True
    try:
        class POINT(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
        MONITOR_DEFAULTTONULL = 0
        return bool(ctypes.windll.user32.MonitorFromPoint(POINT(int(x + w / 2), int(y + 20)), MONITOR_DEFAULTTONULL))
    except Exception:
        return True


def toast(title, body):
    """Windows-Benachrichtigung (über die Windows-Benachrichtigungen von PowerShell, ohne Zusatzpakete)."""
    if sys.platform != "win32":
        return
    xml = (f'<toast duration="long"><visual><binding template="ToastGeneric"><text>{escape(title)}</text>'
           f'<text>{escape(body)}</text></binding></visual><audio silent="true"/></toast>')
    ps = ("[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType=WindowsRuntime] > $null;"
          "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType=WindowsRuntime] > $null;"
          "$x = New-Object Windows.Data.Xml.Dom.XmlDocument; $x.LoadXml('" + xml.replace("'", "''") + "');"
          "$app = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe';"
          "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app).Show("
          "[Windows.UI.Notifications.ToastNotification]::new($x))")
    enc = base64.b64encode(ps.encode("utf-16-le")).decode()
    subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-EncodedCommand", enc],
                     creationflags=0x08000000, close_fds=True)   # CREATE_NO_WINDOW
