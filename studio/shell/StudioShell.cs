// ЇҐЄ Studio window: the same page (studio/index.html from the Python server) in WebView2, on the Windows 11 acrylic
// backdrop, with translation progress on the taskbar icon. setup.ps1 builds it with the C# compiler that ships with
// Windows (.NET Framework 4, C# 5: no $"" strings, no ?.). Without this window Studio opens in Edge, as before.
//   StudioShell.exe <url> [--zoom 1.25] [--default-size]
// The page talks to the window with short text messages (chrome.webview.postMessage): "close", "asking", "zoom 1.1", "full 1" / "full 0",
// "notify\n<title>\n<text>\n<1 = blink on the taskbar>", else taskbar progress. The page knows what this window can do from
// "StudioShell/<n>" at the end of the user agent: raise the number when a new message appears.
using System;
using System.Diagnostics;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Runtime.InteropServices;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

[assembly: System.Reflection.AssemblyTitle("ЇҐЄ Studio")]  // the name Windows shows on notifications
[assembly: System.Reflection.AssemblyProduct("ЇҐЄ Studio")]

static class StudioShell {
    [STAThread]
    static void Main(string[] args) {
        if (args.Length < 1) return;
        double zoom = 1; bool restore = true;
        for (int i = 1; i < args.Length; i++) {
            if (args[i] == "--default-size") restore = false;
            else if (args[i] == "--zoom" && i + 1 < args.Length) double.TryParse(args[++i], NumberStyles.Float, CultureInfo.InvariantCulture, out zoom);
        }
        Application.EnableVisualStyles();
        Application.Run(new ShellForm(args[0], zoom, restore));
    }
}

class ShellForm : Form {
    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int value, int size);
    [DllImport("dwmapi.dll")] static extern int DwmExtendFrameIntoClientArea(IntPtr hwnd, ref Margins m);
    [StructLayout(LayoutKind.Sequential)] struct Margins { public int Left, Right, Top, Bottom; }
    [DllImport("user32.dll")] static extern bool FlashWindowEx(ref FlashInfo f);
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr hwnd, int cmd);
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr hwnd);
    [StructLayout(LayoutKind.Sequential)] struct FlashInfo { public uint Size; public IntPtr Hwnd; public uint Flags, Count, Timeout; }
    const int DWMWA_USE_IMMERSIVE_DARK_MODE = 20, DWMWA_CAPTION_COLOR = 35, DWMWA_SYSTEMBACKDROP_TYPE = 38, DWMSBT_TRANSIENTWINDOW = 3;  // 3 = acrylic
    const int CAPTION = 0x00191514;  // RGB(20,21,25): dark title bar in tune with the page's dark glass (COLORREF is 0x00BBGGRR)

    readonly WebView2 web = new WebView2();
    readonly string url, placeFile;
    readonly bool remember;
    NotifyIcon tray;  // lives only while a notification waits for the user: Windows shows them through a tray icon
    ITaskbarList3 taskbar;
    bool leaving, full;
    Rectangle fullBounds; FormWindowState fullState;  // where the window was before the whole screen
    readonly Timer askTimer = new Timer { Interval = 2000 };  // the page did not answer "close?" (still loading, or broken): close anyway

    public ShellForm(string url, double zoom, bool remember) {
        this.url = url; this.remember = remember;
        Text = "ЇҐЄ Studio";
        BackColor = Color.Black;  // black + the frame extended over the whole window = the backdrop shows through
        try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch (Exception) { }
        float k = DeviceDpi / 96f;
        Rectangle area = Screen.FromPoint(Cursor.Position).WorkingArea;
        // default size: the owner's choice on a 2560x1440 screen (same as WINDOW in studio.py), at most 95% of the work area
        Size = new Size(Math.Min((int)(1415 * k), area.Width * 95 / 100), Math.Min((int)(1311 * k), area.Height * 95 / 100));
        MinimumSize = new Size((int)(760 * k), (int)(480 * k));
        StartPosition = FormStartPosition.CenterScreen;
        // next to Studio's settings (the same folder studio.py uses, so a test may point both elsewhere)
        placeFile = Path.Combine(Path.Combine(Environment.GetEnvironmentVariable("LOCALAPPDATA") ?? Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "YiGeYe"), "window.txt");
        if (remember) RestorePlace();
        Activated += (s, e) => { if (tray != null) tray.Visible = false; };  // the user is back: the notification has done its work
        askTimer.Tick += (s, e) => Leave();
        web.Dock = DockStyle.Fill;
        web.DefaultBackgroundColor = Color.Transparent;
        web.CreationProperties = new CoreWebView2CreationProperties {
// for tests: the WebView2 runtime itself does not always read these two variables
            UserDataFolder = Environment.GetEnvironmentVariable("WEBVIEW2_USER_DATA_FOLDER") ?? Path.Combine(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "ЇҐЄ Studio"), "WebView2"),
            AdditionalBrowserArguments = Environment.GetEnvironmentVariable("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS")
        };
        Controls.Add(web);
        Load += async (s, e) => {
            try { await web.EnsureCoreWebView2Async(null); }
            catch (Exception) { FallBackToEdge(); return; }
            CoreWebView2 cw = web.CoreWebView2;
            cw.Settings.IsStatusBarEnabled = false;
            cw.Settings.UserAgent = cw.Settings.UserAgent + " StudioShell/2";
            web.ZoomFactor = Math.Max(0.5, Math.Min(2, zoom));
            cw.DocumentTitleChanged += (s2, e2) => { Text = cw.DocumentTitle; };
            cw.WebMessageReceived += (s2, e2) => {
                try {
                    string m = e2.TryGetWebMessageAsString();
                    if (m == null) return;
                    if (m == "close") Leave(); else if (m == "asking") askTimer.Stop();
                    else if (m.StartsWith("zoom ")) {
                        double z;
                        if (double.TryParse(m.Substring(5), NumberStyles.Float, CultureInfo.InvariantCulture, out z)) web.ZoomFactor = Math.Max(0.5, Math.Min(2, z));
                    }
                    else if (m == "full 1") Full(true); else if (m == "full 0") Full(false);
                    else if (m.StartsWith("notify\n")) { string[] p = m.Split('\n'); if (p.Length > 2) Notify(p[1], p[2], p.Length > 3 && p[3] == "1"); }
                    else Progress(m);
                } catch (Exception) { }
            };
            cw.NewWindowRequested += (s2, e2) => { e2.Handled = true; OpenOutside(e2.Uri); };
            cw.NavigationCompleted += (s2, e2) => {
                if (!leaving) return;
                if (cw.Source == "about:blank") Close();
                else leaving = false;  // the page asked to stay (unsaved edit, running Claude) and the user agreed
            };
            web.Source = new Uri(url);
        };
    }

    protected override void OnHandleCreated(EventArgs e) {
        base.OnHandleCreated(e);
        int on = 1, backdrop = DWMSBT_TRANSIENTWINDOW, caption = CAPTION;
        DwmSetWindowAttribute(Handle, DWMWA_USE_IMMERSIVE_DARK_MODE, ref on, 4);
        DwmSetWindowAttribute(Handle, DWMWA_CAPTION_COLOR, ref caption, 4);  // also overrides accent-coloured title bars
        DwmSetWindowAttribute(Handle, DWMWA_SYSTEMBACKDROP_TYPE, ref backdrop, 4);
        Margins m = new Margins { Left = -1, Right = -1, Top = -1, Bottom = -1 };
        DwmExtendFrameIntoClientArea(Handle, ref m);
    }

    // Maximized, Windows hides the top of the frame beyond the screen but keeps the buttons _ [] X as tall as they were,
    // so the page would cover their lower part. The title bar grows by 3/4 of what is hidden (6 of 8 px, measured at 100% scale): the page starts there.
    protected override void OnSizeChanged(EventArgs e) {
        int hidden = WindowState == FormWindowState.Maximized ? Math.Max(0, Screen.FromHandle(Handle).WorkingArea.Top - Top) * 3 / 4 : 0;
        if (Padding.Top != hidden) Padding = new Padding(0, hidden, 0, 0);
        base.OnSizeChanged(e);
    }

    // The window asks the page first ("close?"): the page closes at once, or shows Studio's own dialog when Claude runs
    // or an edit is unsaved and answers "asking", then "close" if the user confirms.
    protected override void OnFormClosing(FormClosingEventArgs e) {
        bool system = e.CloseReason == CloseReason.WindowsShutDown || e.CloseReason == CloseReason.TaskManagerClosing;
        if (!leaving && !system && web.CoreWebView2 != null && web.CoreWebView2.Source != "about:blank") {
            e.Cancel = true; web.CoreWebView2.PostWebMessageAsString("close?"); askTimer.Start(); return;
        }
        base.OnFormClosing(e);
    }

    // "x y width height maximized" of the last session; a place that is no longer on any screen (a monitor was unplugged) is ignored
    void RestorePlace() {
        try {
            string[] p = File.ReadAllText(placeFile).Trim().Split(' ');
            Rectangle r = new Rectangle(int.Parse(p[0], CultureInfo.InvariantCulture), int.Parse(p[1], CultureInfo.InvariantCulture), int.Parse(p[2], CultureInfo.InvariantCulture), int.Parse(p[3], CultureInfo.InvariantCulture));
            if (r.Width < MinimumSize.Width || r.Height < MinimumSize.Height) return;
            bool seen = false;
            foreach (Screen s in Screen.AllScreens) { Rectangle v = Rectangle.Intersect(s.WorkingArea, r); if (v.Width >= 200 && v.Height >= 120) seen = true; }
            if (!seen) return;
            StartPosition = FormStartPosition.Manual; Bounds = r;
            if (p.Length > 4 && p[4] == "1") WindowState = FormWindowState.Maximized;
        } catch (Exception) { }  // no file yet, or not ours: the default size
    }

    protected override void OnFormClosed(FormClosedEventArgs e) {
        if (tray != null) { tray.Visible = false; tray.Dispose(); }
        if (remember) try {
            Rectangle r = full ? fullBounds : WindowState == FormWindowState.Normal ? Bounds : RestoreBounds;
            Directory.CreateDirectory(Path.GetDirectoryName(placeFile));
            File.WriteAllText(placeFile, string.Format(CultureInfo.InvariantCulture, "{0} {1} {2} {3} {4}", r.X, r.Y, r.Width, r.Height, (full ? fullState : WindowState) == FormWindowState.Maximized ? 1 : 0));
        } catch (Exception) { }
        base.OnFormClosed(e);
    }

    // Focus mode: no title bar, the whole screen the window is on; back to the same place and state
    void Full(bool on) {
        if (on == full) return;
        if (on) {
            fullState = WindowState == FormWindowState.Maximized ? FormWindowState.Maximized : FormWindowState.Normal;
            fullBounds = WindowState == FormWindowState.Normal ? Bounds : RestoreBounds;
            Rectangle screen = Screen.FromHandle(Handle).Bounds;
            full = true; WindowState = FormWindowState.Normal; FormBorderStyle = FormBorderStyle.None; Bounds = screen;
        } else {
            full = false; FormBorderStyle = FormBorderStyle.Sizable; WindowState = FormWindowState.Normal; Bounds = fullBounds; WindowState = fullState;
        }
    }

    // A Windows notification (the page sends it only while the window is not in front) and, if asked, the blinking taskbar button
    void Notify(string title, string text, bool flash) {
        if (title.Length == 0 || text.Length == 0) return;
        if (tray == null) {
            tray = new NotifyIcon { Icon = Icon ?? SystemIcons.Application, Text = "ЇҐЄ Studio" };
            tray.BalloonTipClicked += (s, e) => ShowUp();
            tray.MouseClick += (s, e) => { if (e.Button == MouseButtons.Left) ShowUp(); };
        }
        tray.Visible = true;
        tray.ShowBalloonTip(10000, title, text, ToolTipIcon.None);
        if (flash && ActiveForm != this) {
            FlashInfo f = new FlashInfo { Hwnd = Handle, Flags = 2 | 12, Count = uint.MaxValue };  // FLASHW_TRAY | FLASHW_TIMERNOFG: until the window comes to the front
            f.Size = (uint)Marshal.SizeOf(f); FlashWindowEx(ref f);
        }
    }

    void ShowUp() {
        if (WindowState == FormWindowState.Minimized) ShowWindow(Handle, 9);  // SW_RESTORE: back to the size it had, maximized included
        Activate(); SetForegroundWindow(Handle);
    }

    // Leaving the page lets it say goodbye to the server (which then stops); about:blank loaded = close the window.
    void Leave() {
        askTimer.Stop();
        if (leaving || web.CoreWebView2 == null) return;
        leaving = true; web.CoreWebView2.Navigate("about:blank");
    }

    // "normal 0.42" | "paused 1" (Claude waits for you) | "indeterminate 0" | "none 0"
    void Progress(string msg) {
        if (msg == null) return;
        string[] p = msg.Split(' ');
        int state = p[0] == "normal" ? 2 : p[0] == "paused" ? 8 : p[0] == "indeterminate" ? 1 : 0;
        if (taskbar == null) { taskbar = (ITaskbarList3)new TaskbarList(); taskbar.HrInit(); }
        taskbar.SetProgressState(Handle, state);
        double v;
        if ((state == 2 || state == 8) && p.Length > 1 && double.TryParse(p[1], NumberStyles.Float, CultureInfo.InvariantCulture, out v))
            taskbar.SetProgressValue(Handle, (ulong)Math.Round(Math.Max(0.02, Math.Min(1, v)) * 1000), 1000);
    }

    void FallBackToEdge() {
        foreach (string edge in new[] { @"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", @"C:\Program Files\Microsoft\Edge\Application\msedge.exe" })
            if (File.Exists(edge)) { Process.Start(edge, "--app=" + url + " --window-size=1440,920"); break; }
        Close();
    }

    static void OpenOutside(string uri) {
        if (uri.StartsWith("http://", StringComparison.OrdinalIgnoreCase) || uri.StartsWith("https://", StringComparison.OrdinalIgnoreCase))
            Process.Start(new ProcessStartInfo(uri) { UseShellExecute = true });
    }
}

[ComImport, Guid("ea1afb91-9e28-4b86-90e9-9e9f8a5eefaf"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface ITaskbarList3 {
    void HrInit();
    void AddTab(IntPtr hwnd);
    void DeleteTab(IntPtr hwnd);
    void ActivateTab(IntPtr hwnd);
    void SetActiveAlt(IntPtr hwnd);
    void MarkFullscreenWindow(IntPtr hwnd, [MarshalAs(UnmanagedType.Bool)] bool fullscreen);
    void SetProgressValue(IntPtr hwnd, ulong completed, ulong total);
    void SetProgressState(IntPtr hwnd, int flags);
}

[ComImport, Guid("56FDF344-FD6D-11d0-958A-006097C9A090"), ClassInterface(ClassInterfaceType.None)]
class TaskbarList { }
