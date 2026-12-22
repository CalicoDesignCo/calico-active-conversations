using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Win32;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;
using Map = System.Collections.Generic.Dictionary<string,object>;

sealed class Preferences {
    public bool Notifications = true, Pinned, Compact;
    public string NewsRead="", Announced="";
    public int X = int.MinValue, Y, Width = 1080, Height = 750, CompactHeight = 625;
}

sealed class Alerts {
    readonly HashSet<string> observed = new HashSet<string>();
    readonly HashSet<string> missing = new HashSet<string>();
    // Retire an alert after two clean samples, so one busy read cannot repeat it.
    public bool Update(string[] pending, bool reliable) {
        bool fresh = false;
        foreach (string key in pending) {
            if (observed.Add(key)) fresh = true;
            missing.Remove(key);
        }
        if (reliable) foreach (string key in observed.Except(pending).ToArray()) {
            if (!missing.Add(key)) { missing.Remove(key); observed.Remove(key); }
        }
        return fresh;
    }
}

sealed partial class Desktop : Form {
    const string Title = "Calico Active Conversations";
    const string App = "CalicoActiveConversations.exe";
    const string RunKey = @"Software\Microsoft\Windows\CurrentVersion\Run";
    const string Origin = "https://calico.invalid/";
    const string Page = Origin + "index.html";
    static readonly string Here = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
    static readonly string Version = File.ReadAllText(Path.Combine(Here,"VERSION")).Trim();
#if SMOKE
    static readonly string Folder = Path.Combine(Here, "qa", Title);
#else
    static readonly string Folder = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), Title);
#endif
    static readonly string Config = Path.Combine(Folder,"desktop.json");
    static readonly JavaScriptSerializer Json = new JavaScriptSerializer { MaxJsonLength = 16777216 };
    readonly NotifyIcon tray = new NotifyIcon();
    readonly ContextMenuStrip menu = new ContextMenuStrip();
    readonly ToolStripMenuItem status = new ToolStripMenuItem("Connecting…");
    readonly ToolStripMenuItem updateItem = new ToolStripMenuItem("Software updates");
    bool updateBalloon, showUpdate, deferNews;
    DateTime nextUpdateNotice=DateTime.MinValue;
    readonly Dictionary<string,ToolStripMenuItem> choices = new Dictionary<string,ToolStripMenuItem>();
    readonly Alerts alerts = new Alerts();
    readonly System.Windows.Forms.Timer clock = new System.Windows.Forms.Timer { Interval = 1000 };
    readonly SemaphoreSlim gate = new SemaphoreSlim(1,1);
    readonly EventWaitHandle restore;
    readonly WebView2 web = new WebView2();
    readonly Icon normal, red, amber;
    readonly Label loading = new Label();
    Preferences prefs = new Preferences();
    Process child;
    bool quitting, resizing, ready, updating, initialized, relocating, showWaiting;
    bool online;
    int waiting, running;
    string relaunch;
    [DllImport("user32.dll")] static extern bool DestroyIcon(IntPtr icon);
    [DllImport("user32.dll")] static extern bool SetProcessDPIAware();
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr hwnd);
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr hwnd,int command);
    const int SW_RESTORE=9;
    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr h,int attribute,ref int value,int size);
    [DllImport("shell32.dll")] static extern int SetCurrentProcessExplicitAppUserModelID(string id);

    static Icon WaitingIcon(bool check=false) {
        using (var image = new Bitmap(48,48))
        using (Graphics g = Graphics.FromImage(image))
        using (var fill = new SolidBrush(check?Color.FromArgb(255,185,54):Color.FromArgb(212,31,61)))
        using (var font = new Font("Segoe UI",36,FontStyle.Bold,GraphicsUnit.Pixel))
        using (var format = new StringFormat { Alignment=StringAlignment.Center, LineAlignment=StringAlignment.Center }) {
            g.SmoothingMode=SmoothingMode.AntiAlias;
            g.TextRenderingHint=TextRenderingHint.AntiAliasGridFit;
            g.FillEllipse(fill,0,0,47,47);
            g.DrawString(check?"!":"?",font,check?Brushes.Black:Brushes.White,new RectangleF(0,-2,47,48),format);
            IntPtr handle=image.GetHicon();
            try { using (Icon raw=Icon.FromHandle(handle)) return (Icon)raw.Clone(); }
            finally { DestroyIcon(handle); }
        }
    }

    [STAThread]
    static int Main(string[] args) {
        try {
            SetProcessDPIAware();
            SetCurrentProcessExplicitAppUserModelID("CalicoDesignCo.ActiveConversations");
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            if (args.Contains("--self-test")) {
                if (String.IsNullOrEmpty(CoreWebView2Environment.GetAvailableBrowserVersionString())) return 2;
                using (var i=WaitingIcon()) return i.Width>0 ? 0 : 2;
            }
            string name = @"Local\CalicoActiveConversations." + Version;
#if SMOKE
            name += ".QA";
#endif
            bool first;
            using (var mutex = new Mutex(true,name,out first))
            using (var signal = new EventWaitHandle(false,EventResetMode.AutoReset,name+".Show")) {
                if (!first) { if (!args.Contains("--startup")) signal.Set(); return 0; }
                try {
                    Directory.CreateDirectory(Folder);
                    using (var form = new Desktop(signal)) {
                        form.Begin(args.Contains("--startup"));
                        Application.Run();
                        if (form.relaunch!=null) Process.Start(form.relaunch,form.relocating?"--startup":"");
                    }
                } finally { mutex.ReleaseMutex(); }
            }
            return 0;
        } catch (Exception) {
            if (!args.Contains("--self-test") && !args.Contains("--startup"))
                MessageBox.Show("Calico could not start. Check that Microsoft Edge WebView2 Runtime is installed and reopen the board.",Title,MessageBoxButtons.OK,MessageBoxIcon.Error);
            return 2;
        }
    }

    Desktop(EventWaitHandle signal) {
        restore=signal;
        try { prefs=Json.Deserialize<Preferences>(File.ReadAllText(Config)) ?? new Preferences(); } catch { }
        normal = new Icon(Path.Combine(Here,"board.ico"));
        red = WaitingIcon();
        amber = WaitingIcon(true);
        Text=Title; Icon=normal; BackColor=Color.FromArgb(16,22,27);
        AutoScaleMode=AutoScaleMode.None;
        MinimumSize=new Size(Px(376),Px(370));
        StartPosition=FormStartPosition.Manual;
        SetLayout(true);
        TopMost=prefs.Pinned;
        web.Dock=DockStyle.Fill;
        web.DefaultBackgroundColor=BackColor;
        web.Visible=false;
        web.AllowExternalDrop=false;
        loading.Dock=DockStyle.Fill; loading.TextAlign=ContentAlignment.MiddleCenter;
        loading.ForeColor=Color.WhiteSmoke; loading.Text="Opening your board…";
        Controls.Add(web); Controls.Add(loading);
        copyExpiry.Tick+=delegate { ExpireCopy(); };
        Deactivate+=delegate { Send(new {lockNotes=true}); };
        menu.Items.Add(status);
        status.Click+=delegate { Reveal(true); };
        menu.Items.Add("Open board",null,delegate { Reveal(false); });
        updateItem.Click+=delegate { Reveal(false,true); };
        updateItem.Visible=false;
        menu.Items.Add(updateItem);
        menu.Items.Add(new ToolStripSeparator());
        AddOption("compact","Compact view");
        AddOption("pin","Always on top");
        AddOption("notifications","Windows notifications");
        AddOption("startup","Start at sign-in");
        menu.Items.Add(new ToolStripSeparator());
        menu.Items.Add("Exit Calico",null,delegate { Quit(null); });
        menu.Opening+=delegate { Options(); };
        tray.ContextMenuStrip=menu;
        tray.Icon=normal; tray.Text=Title;
        tray.MouseClick+=delegate(object sender,MouseEventArgs e) { if (e.Button==MouseButtons.Left) Reveal(false); };
        tray.BalloonTipClicked+=delegate { OpenBalloon(); };
        Resize+=delegate {
            if (resizing || quitting || !Visible) return;
            if (WindowState==FormWindowState.Minimized) ToTray();
        };
        ResizeEnd+=delegate { Save(); };
        FormClosing+=delegate(object sender,FormClosingEventArgs e) {
            if (quitting) return;
            if (e.CloseReason==CloseReason.UserClosing) { e.Cancel=true; ToTray(); }
            else Cleanup();
        };
        clock.Tick+=delegate {
            if (restore.WaitOne(0)) Reveal(false);
            if (!CheckVersion() && gate.CurrentCount>0) Dispatch(null);
        };
    }

    int Px(int value) { using (var g=Graphics.FromHwnd(IntPtr.Zero)) return (int)Math.Round(value*g.DpiX/96); }
    void SetLayout(bool initial) {
        resizing=true;
        if (WindowState!=FormWindowState.Normal) WindowState=FormWindowState.Normal;
        Rectangle area = initial && prefs.X==int.MinValue ? Screen.FromPoint(Cursor.Position).WorkingArea :
            Screen.FromPoint(initial?new Point(prefs.X,prefs.Y):Location).WorkingArea;
        int w=Math.Min(area.Width,Math.Max(MinimumSize.Width,prefs.Compact?Px(430):prefs.Width));
        int h=Math.Min(area.Height,Math.Max(MinimumSize.Height,prefs.Compact?prefs.CompactHeight:prefs.Height));
        int x=initial ? (prefs.X==int.MinValue?area.Left+(area.Width-w)/2:prefs.X):Right-w;
        int y=initial ? (prefs.X==int.MinValue?area.Top+(area.Height-h)/2:prefs.Y):Top;
        Bounds=new Rectangle(Math.Max(area.Left,Math.Min(x,area.Right-w)),Math.Max(area.Top,Math.Min(y,area.Bottom-h)),w,h);
        resizing=false;
    }
    void Save() {
        // A hidden WinForms window can report Normal while its native bounds
        // still describe the minimized icon. Keep the last usable placement.
        if (Visible && !resizing && WindowState==FormWindowState.Normal &&
            !IsIconic(Handle) && Width>=MinimumSize.Width && Height>=MinimumSize.Height &&
            Screen.AllScreens.Any(screen=>screen.WorkingArea.IntersectsWith(Bounds))) {
            prefs.X=Left; prefs.Y=Top;
            if (prefs.Compact) prefs.CompactHeight=Height;
            else { prefs.Width=Width; prefs.Height=Height; }
        }
        try {
            string tmp=Config+".tmp";
            File.WriteAllText(tmp,Json.Serialize(prefs));
            if (File.Exists(Config)) File.Replace(tmp,Config,null); else File.Move(tmp,Config);
        } catch { Notice("Windows could not save these desktop settings."); }
    }
    bool Startup() {
#if SMOKE
        return testStartup;
#else
        using (var k=Registry.CurrentUser.OpenSubKey(RunKey)) return k!=null && k.GetValue(Title) as string=="\""+Application.ExecutablePath+"\" --startup";
#endif
    }
    void StartAtLogin(bool value) {
#if SMOKE
        testStartup=value;
#else
        using (var k=Registry.CurrentUser.CreateSubKey(RunKey)) {
            if (value) k.SetValue(Title,"\""+Application.ExecutablePath+"\" --startup");
            else k.DeleteValue(Title,false);
        }
#endif
    }
    void AddOption(string action,string label) {
        var item=new ToolStripMenuItem(label);
        item.Click+=delegate { Change(action); };
        choices.Add(action,item);menu.Items.Add(item);
    }
    void Options() {
        bool start=false;
        try { start=Startup(); } catch { }
        choices["pin"].Checked=prefs.Pinned;
        choices["compact"].Checked=prefs.Compact;
        choices["notifications"].Checked=prefs.Notifications;
        choices["startup"].Checked=start;
        Send(new { options=new {pin=prefs.Pinned,compact=prefs.Compact,notifications=prefs.Notifications,startup=start} });
    }
    void Change(string action) {
        switch(action) {
            case "readNews": prefs.NewsRead=Version; Save(); return;
            case "compact": Save(); prefs.Compact=!prefs.Compact; SetLayout(false); break;
            case "pin": prefs.Pinned=!prefs.Pinned; TopMost=prefs.Pinned; break;
            case "notifications": prefs.Notifications=!prefs.Notifications; break;
            case "startup":
                try { StartAtLogin(!Startup()); } catch { Notice("Windows could not change startup for this account."); }
                break;
            case "tray": ToTray(); return;
            case "quit": Quit(null); return;
            default: return;
        }
        Save(); Options();
    }
    void ToTray() {
        Send(new {lockNotes=true});
        Save(); Hide(); ShowInTaskbar=false;
        if (WindowState==FormWindowState.Minimized) WindowState=FormWindowState.Normal;
    }
    void OpenBalloon() {
        Reveal(!updateBalloon,updateBalloon);
    }
    void Reveal(bool pending,bool updates=false) {
        if (quitting) return;
        showWaiting=pending;
        showUpdate=updates;
        deferNews=pending || updates;
        ShowInTaskbar=true;
        if (WindowState==FormWindowState.Minimized) WindowState=FormWindowState.Normal;
        Show();
        // Recreating the taskbar handle can leave Windows minimized even when
        // WinForms already reports Normal. Restore only an iconic window.
        if (IsIconic(Handle)) ShowWindow(Handle,SW_RESTORE);
        Activate(); BringToFront();
        if (!initialized) InitializeView();
        else { Options(); Dispatch(null); }
    }
    void Begin(bool hidden) {
        var hwnd=Handle;
        tray.Visible=true;
        clock.Start();
        if (!hidden) Reveal(false);
        else Dispatch(null);
#if SMOKE
        BeginInvoke(new Action(RunSmoke));
#endif
    }
    bool CheckVersion() {
        if (quitting) return true;
        if (Path.GetFileName(Here)!="app-"+Version) return false;
        try {
            string version=File.ReadAllText(Path.Combine(Here,"..","current.txt")).Trim();
            if (version=="remove") { updating=false; Quit(null); return true; }
            System.Version next;
            if (!updating && System.Version.TryParse(version,out next) && next>new System.Version(Version)) {
                string path=Path.GetFullPath(Path.Combine(Here,"..","app-"+version,App));
                if (File.Exists(path)) { Quit(path); return true; }
            }
        } catch (IOException) { } catch (UnauthorizedAccessException) { }
        return false;
    }
    void Quit(string next) {
        if (quitting) return;
        if (notesBusy) {
            if (Visible) Notice("Finishing a private note. Please try again in a moment.");
            return;
        }
        if (updating && next==null) {
            if (Visible) Notice("Please wait for the current update check to finish.");
            else Reveal(false);
            return;
        }
        relaunch=next; relocating=!Visible;
        Cleanup(); Close(); Application.ExitThread();
    }
    void Cleanup() {
        if (quitting) return;
        quitting=true; clock.Stop(); Save();
        ExpireCopy(); copyExpiry.Dispose();
        tray.Visible=false; tray.Dispose(); menu.Dispose();
        StopWorker();
        web.Dispose(); red.Dispose(); amber.Dispose(); normal.Dispose(); clock.Dispose();
    }
}
