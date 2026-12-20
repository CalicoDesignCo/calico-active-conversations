// Compiled only with -Smoke. The UI and child use isolated, generated fixtures.
using System;
using System.Diagnostics;
using System.IO;
using System.Drawing;
using System.Threading.Tasks;
using Microsoft.Web.WebView2.Core;

sealed partial class Desktop {
    bool testStartup=true;
    int testNotifications=0;
    static void Assert(bool pass,string label) { if (!pass) throw new Exception(label); }
    static async Task WaitFor(Func<bool> test,string label) {
        var watch=Stopwatch.StartNew();
        while(!test()) {
            if (watch.ElapsedMilliseconds>18000) throw new Exception("Timed out: "+label);
            await Task.Delay(100);
        }
    }
    new async Task Click(string selector) {
        string ok=await web.CoreWebView2.ExecuteScriptAsync("document.querySelector("+Json.Serialize(selector)+").click();true");
        Assert(ok=="true","Missing "+selector);await Task.Delay(300);
    }
    new async Task Capture(string name) {
        await Task.Delay(350);
        using (var file=File.Create(Path.Combine(Here,name+".png")))
            await web.CoreWebView2.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png,file);
    }
    async void RunSmoke() {
        string log=Path.Combine(Here,"test.log");
        Action<string> record=s=>File.AppendAllText(log,s+Environment.NewLine);
        tray.BalloonTipShown+=delegate { record("Windows signaled BalloonTipShown"); };
        try {
            await WaitFor(()=>online && running==1,"hidden monitor");
            Assert(!Visible && tray.Visible && !initialized,"starts silently");
            record("Tray only at startup, one working");
            File.WriteAllText(Path.Combine(Here,"question"),"1");
            await WaitFor(()=>waiting==1,"question in tray");
            Assert(testNotifications==1 && tray.Icon==red,"red and one alert");
            await Task.Delay(2300);
            Assert(testNotifications==1,"repeat alert");
            record("One red alert while hidden, no repeat");
            Reveal(true);
            await WaitFor(()=>ready,"WebView2");
            await Task.Delay(1600);
            Assert(await web.CoreWebView2.ExecuteScriptAsync("document.querySelectorAll('#rows .waiting').length")== "1","notification focus");
            await Click("#waiting");await Capture("full");
            await Click("#pin");await Click("#compact");
            Assert(TopMost && prefs.Pinned && prefs.Compact,"compact and pinned");
            await Capture("compact");
            await Click("#help");await Capture("settings");
            await Click("#notifications"); await Click("#startup");
            Assert(!prefs.Notifications && !testStartup,"settings to host");
            await Click("#done");await Click("#theme");await Capture("light");
            await Click("#rows .action.close");
            await WaitFor(()=>waiting==0,"closed task");
            await Click(".toast button");
            await WaitFor(()=>waiting==1,"undo");
            Assert(testNotifications==1,"notifications disabled");
            record("Compact, topmost, theme, preferences, close and undo");
            WindowState=System.Windows.Forms.FormWindowState.Minimized;await Task.Delay(400);
            Assert(!Visible && tray.Visible,"minimized to tray");
            File.WriteAllText(Path.Combine(Here,"answer"),"1");
            await WaitFor(()=>waiting==0 && running==1,"waiting cleared in tray");
            Assert(tray.Icon==normal,"normal tray icon on response");
            restore.Set();
            await WaitFor(()=>Visible && ready,"restore via instance signal");
            await Task.Delay(900);
            Assert(await web.CoreWebView2.ExecuteScriptAsync("document.querySelectorAll('#rows .status.on').length")=="1","working after restore");
            await Click("#compact"); await Click("#pin");
            Assert(!TopMost && !prefs.Compact,"unpin");
            Close();await Task.Delay(400);
            Assert(!Visible && tray.Visible,"close to tray");
            record("PASS: minimize, status change, restore, full size, close to tray and exit");
        } catch (Exception e) {
            record("FAIL "+e.ToString());
        } finally { updating=false; Quit(null); }
    }
}
