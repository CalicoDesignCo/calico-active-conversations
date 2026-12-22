using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Map = System.Collections.Generic.Dictionary<string,object>;

sealed partial class Desktop {
    static readonly Dictionary<string,string> Assets = new Dictionary<string,string> {
        {"index.html","text/html"}, {"style.css","text/css"}, {"board.js","text/javascript"}, {"notepad.js","text/javascript"}, {"mark.svg","image/svg+xml"}
    };
    const string Headers = "Cache-Control: no-store\r\nX-Content-Type-Options: nosniff\r\nContent-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'\r\n";
    async void InitializeView() {
        initialized=true;
        try {
            var env=await CoreWebView2Environment.CreateAsync(null,Path.Combine(Folder,"Window"));
            if (quitting) return;
            await web.EnsureCoreWebView2Async(env);
            if (quitting) return;
            var core=web.CoreWebView2;
            var settings=core.Settings;
            settings.AreHostObjectsAllowed=false; settings.AreDevToolsEnabled=false;
            settings.AreDefaultContextMenusEnabled=false; settings.IsStatusBarEnabled=false;
            settings.AreBrowserAcceleratorKeysEnabled=false; settings.IsZoomControlEnabled=false;
            settings.IsPasswordAutosaveEnabled=false; settings.IsGeneralAutofillEnabled=false;
            settings.IsWebMessageEnabled=true;
            core.NavigationStarting+=(s,e)=>{ e.Cancel=e.Uri!=Page; if (!e.Cancel) ready=false; };
            core.NewWindowRequested+=(s,e)=>{ e.Handled=true; };
            core.PermissionRequested+=(s,e)=>{ e.State=CoreWebView2PermissionState.Deny; };
            core.DownloadStarting+=(s,e)=>{ e.Cancel=true; };
            core.AddWebResourceRequestedFilter("*",CoreWebView2WebResourceContext.All);
            core.WebResourceRequested+=delegate(object s,CoreWebView2WebResourceRequestedEventArgs e) {
                string url=e.Request.Uri;
                string file=url.StartsWith(Origin,StringComparison.Ordinal)?url.Substring(Origin.Length):"";
                string mime;
                if (e.Request.Method=="GET" && Assets.TryGetValue(file,out mime)) {
                    try {
                        var stream=new MemoryStream(File.ReadAllBytes(Path.Combine(Here,file)));
                        e.Response=env.CreateWebResourceResponse(stream,200,"OK",Headers+"Content-Type: "+mime+"; charset=utf-8\r\n");
                        return;
                    } catch (IOException) { }
                }
                e.Response=env.CreateWebResourceResponse(null,404,"Not Found",Headers);
            };
            core.WebMessageReceived+=delegate(object sender,CoreWebView2WebMessageReceivedEventArgs e) {
                if (quitting || e.Source!=Page || core.Source!=Page) return;
                try {
                    string message=e.TryGetWebMessageAsString();
                    if (message==null) return;
                    if (message.StartsWith("pad:",StringComparison.Ordinal)) {
                        if (ready && message.Length<=210000) NoteMessage(message.Substring(4));
                        return;
                    }
                    if (message.Length>2048) return;
                    if (message=="ready") {
                        ready=true; loading.Visible=false; web.Visible=true;
                        Options(); Dispatch(null); return;
                    }
                    if (!ready) return;
                    if (message=="dark" || message=="light") {
                        int dark=message=="dark"?1:0;
                        DwmSetWindowAttribute(Handle,20,ref dark,4);
                        return;
                    }
                    if (message.StartsWith("{")) Dispatch(Json.Deserialize<Map>(message));
                    else Change(message);
                } catch (Exception) { Notice("Please try that action again."); }
            };
            core.ProcessFailed+=delegate(object s,CoreWebView2ProcessFailedEventArgs e) {
                if (!quitting && e.ProcessFailedKind==CoreWebView2ProcessFailedKind.RenderProcessExited) {
                    notesBusy=false; Shield(false);
                    ready=false; core.Reload();
                }
            };
            core.Navigate(Page);
        } catch {
            if (quitting) return;
            initialized=false;
            loading.Text="The window could not start. Check Microsoft Edge WebView2 Runtime.\r\nYour tray monitor is still available.";
        }
    }

    void Send(object value) {
        if (quitting || !ready) return;
        try { if (web.CoreWebView2.Source==Page) web.CoreWebView2.PostWebMessageAsJson(Json.Serialize(value)); }
        catch (InvalidOperationException) { }
    }
    void Notice(string message) { Send(new {notice=message}); }

    void StartWorker() {
        var info=new ProcessStartInfo(Path.Combine(Here,"python.exe"),"-I -B -u board.py --desktop") {
            WorkingDirectory=Here, UseShellExecute=false, CreateNoWindow=true,
            RedirectStandardInput=true, RedirectStandardOutput=true,
            StandardOutputEncoding=Encoding.ASCII
        };
#if SMOKE
        info.Arguments="-I -B -u test_reader.py";
        info.EnvironmentVariables["LOCALAPPDATA"]=Path.Combine(Here,"qa");
        info.EnvironmentVariables["CODEX_HOME"]=Path.Combine(Here,"qa","fixtures");
#endif
        child=Process.Start(info);
    }
    void StopWorker() {
        var old=child; child=null;
        if (old==null) return;
        try { old.StandardInput.Close(); } catch (Exception) { }
        old.Dispose();
    }
    void UpdateNotice(Map info) {
        string version=info["available"] as string;
        bool available=!String.IsNullOrEmpty(version);
        updateItem.Visible=available;
        if (!available) return;
        updateItem.Text="Update available · v"+version;
        if (!prefs.Notifications || prefs.Announced==version || DateTime.UtcNow<nextUpdateNotice ||
                (bool)info["installing"]) return;
        string body=Title+" v"+version+" is available. "+
            ((bool)info["automatic"]?"Automatic installation is on.":"Open Settings to install.");
        string title="Update available";
        updateBalloon=true;
#if SMOKE
        testUpdateNotifications++;
        if (testUpdateNotifications==1 && File.Exists(Path.Combine(Here,"test-update-alert"))) {
            title="Calico · Update notification test";
            body="Test only. No update will be installed.";
            tray.ShowBalloonTip(8000,title,body,ToolTipIcon.Info);
        }
#else
        tray.ShowBalloonTip(8000,title,body,ToolTipIcon.Info);
#endif
        prefs.Announced=version;
        Save();
    }
    void TrayState(Map response) {
        online=response.ContainsKey("pending");
        if (!online) {
            tray.Text="Calico · Unable to read Codex";
            status.Text="Unable to read Codex";
            status.Enabled=false;
            Icon=tray.Icon=normal;
            waiting=running=0;
            return;
        }
        var keys=((IEnumerable)response["pending"]).Cast<string>().ToArray();
        bool reliable=!((IEnumerable)response["warnings"]).Cast<string>().Any(s=>s.Contains("indicators"));
        bool fresh=alerts.Update(keys,reliable);
        waiting=keys.Length; running=(int)response["running"];
        int checks=keys.Count(k=>k.EndsWith("/check",StringComparison.Ordinal));
        int prompts=waiting-checks;
        string counts=prompts+" waiting · "+(checks>0?checks+" to check · ":"")+running+" working";
        string tip="Calico · "+counts+(reliable?"":" · Limited");
        if (tray.Text!=tip) {
            tray.Text=tip;
            status.Text=waiting>0?"View alerts ("+waiting+")":counts;
            status.Enabled=waiting>0;
            Icon=tray.Icon=prompts>0?red:checks>0?amber:normal;
        }
        if (fresh && prefs.Notifications) {
            updateBalloon=false;
            nextUpdateNotice=DateTime.UtcNow.AddSeconds(10);
            string body=checks==0 ?
                (waiting==1?"One conversation may need your response.":waiting+" conversations may need your response.") :
                prompts>0 ? prompts+" waiting. "+checks+" with no recent activity." :
                checks==1 ? "One conversation has gone quiet. Check Codex for a prompt." :
                checks+" conversations have gone quiet. Check Codex for prompts.";
#if SMOKE
            testNotifications++;
            if (testNotifications>1 || !File.Exists(Path.Combine(Here,"test-alert"))) return;
            body="Notification test complete. No action is needed.";
#else
            body+=" Open the board to review.";
#endif
            tray.ShowBalloonTip(6000,Title,body,ToolTipIcon.Info);
        }
    }
    // Both manual actions and the timer use the same ordered pipe. Never replay
    // a write on disconnect. An idle hidden window receives only status counts.
    async void Dispatch(Map request) {
        if (quitting) return;
        if (request==null && gate.CurrentCount==0) return;
        await gate.WaitAsync();
        try {
            if (quitting) return;
            int seq=0;
            if (request!=null) {
                if (!request.ContainsKey("seq") || !(request["seq"] is int)) return;
                seq=(int)request["seq"];
                if (seq<1) return;
            }
            var command=request ?? new Map { {"action",Visible && ready ? "poll":"status"} };
            try {
                if (child==null || child.HasExited) { StopWorker(); StartWorker(); }
                // Keep names lossless on Windows machines with a non-UTF-8 pipe encoding.
                string json=System.Text.RegularExpressions.Regex.Replace(Json.Serialize(command),
                    @"[^\x00-\x7f]",m=>"\\u"+((int)m.Value[0]).ToString("x4"));
                await child.StandardInput.WriteLineAsync(json);
                var read=child.StandardOutput.ReadLineAsync();
                if (await Task.WhenAny(read,Task.Delay(12000))!=read) throw new TimeoutException();
                string line=await read;
                if (quitting) return;
                if (line==null) throw new EndOfStreamException();
                var result=Json.Deserialize<Map>(line);
                updating=(bool)result["updating"];
                if (seq==0 || result.ContainsKey("pending")) TrayState(result);
                if (result.ContainsKey("updates")) UpdateNotice((Map)result["updates"]);
                if (result.ContainsKey("rows") || result.ContainsKey("error")) {
                    Send(new {seq=seq, result=result, focusWaiting=showWaiting && waiting>0,
                        focusUpdate=showUpdate, news=Visible && !deferNews && prefs.NewsRead!=Version});
                    if (seq==0 && ready && result.ContainsKey("rows")) showWaiting=showUpdate=false;
                }
            } catch (Exception) {
                if (quitting) return;
                StopWorker();
                updating=false;
                TrayState(new Map());
                Send(new {seq=seq, result=new {error="Local reader unavailable. Retrying automatically."}});
            }
        } finally { gate.Release(); }
    }
}
