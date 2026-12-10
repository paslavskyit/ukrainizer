// ЇҐЄ Studio window: the same page (studio/index.html from the Python server) in WebView2, on the Windows 11 acrylic
// backdrop, with translation progress on the taskbar icon. setup.ps1 builds it with the C# compiler that ships with
// Windows (.NET Framework 4, C# 5: no $"" strings, no ?.). Without this window Studio opens in Edge, as before.
//   StudioShell.exe <url>
using System;
using System.Diagnostics;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Runtime.InteropServices;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

static class StudioShell {
    [STAThread]
    static void Main(string[] args) {
        if (args.Length < 1) return;
        Application.EnableVisualStyles();
        Application.Run(new ShellForm(args[0]));
    }
}

class ShellForm : Form {
    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int value, int size);
    [DllImport("dwmapi.dll")] static extern int DwmExtendFrameIntoClientArea(IntPtr hwnd, ref Margins m);
    [StructLayout(LayoutKind.Sequential)] struct Margins { public int Left, Right, Top, Bottom; }
    const int DWMWA_USE_IMMERSIVE_DARK_MODE = 20, DWMWA_CAPTION_COLOR = 35, DWMWA_SYSTEMBACKDROP_TYPE = 38, DWMSBT_TRANSIENTWINDOW = 3;  // 3 = acrylic
    const int CAPTION = 0x00191514;  // RGB(20,21,25): dark title bar in tune with the page's dark glass (COLORREF is 0x00BBGGRR)

    readonly WebView2 web = new WebView2();
    readonly string url;
    ITaskbarList3 taskbar;
    bool leaving;
    readonly Timer askTimer = new Timer { Interval = 2000 };  // the page did not answer "close?" (still loading, or broken): close anyway

    public ShellForm(string url) {
        this.url = url;
        Text = "ЇҐЄ Studio";
        BackColor = Color.Black;  // black + the frame extended over the whole window = the backdrop shows through
        try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch (Exception) { }
        float k = DeviceDpi / 96f;
        Rectangle area = Screen.FromPoint(Cursor.Position).WorkingArea;
        // default size: the owner's choice on a 2560x1440 screen (same as WINDOW in studio.py), at most 95% of the work area
        Size = new Size(Math.Min((int)(1415 * k), area.Width * 95 / 100), Math.Min((int)(1311 * k), area.Height * 95 / 100));
        MinimumSize = new Size((int)(760 * k), (int)(480 * k));
        StartPosition = FormStartPosition.CenterScreen;
        askTimer.Tick += (s, e) => Leave();
        web.Dock = DockStyle.Fill;
        web.DefaultBackgroundColor = Color.Transparent;
        web.CreationProperties = new CoreWebView2CreationProperties {
            UserDataFolder = Path.Combine(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "ЇҐЄ Studio"), "WebView2")
        };
        Controls.Add(web);
        Load += async (s, e) => {
            try { await web.EnsureCoreWebView2Async(null); }
            catch (Exception) { FallBackToEdge(); return; }
            CoreWebView2 cw = web.CoreWebView2;
            cw.Settings.IsStatusBarEnabled = false;
            cw.DocumentTitleChanged += (s2, e2) => { Text = cw.DocumentTitle; };
            cw.WebMessageReceived += (s2, e2) => {
                try {
                    string m = e2.TryGetWebMessageAsString();
                    if (m == "close") Leave(); else if (m == "asking") askTimer.Stop(); else Progress(m);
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

    // The window asks the page first ("close?"): the page closes at once, or shows Studio's own dialog when Claude runs
    // or an edit is unsaved and answers "asking", then "close" if the user confirms.
    protected override void OnFormClosing(FormClosingEventArgs e) {
        bool system = e.CloseReason == CloseReason.WindowsShutDown || e.CloseReason == CloseReason.TaskManagerClosing;
        if (!leaving && !system && web.CoreWebView2 != null && web.CoreWebView2.Source != "about:blank") {
            e.Cancel = true; web.CoreWebView2.PostWebMessageAsString("close?"); askTimer.Start(); return;
        }
        base.OnFormClosing(e);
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
