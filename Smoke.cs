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
    async Task Script(string script,string label) {
        string result=await web.CoreWebView2.ExecuteScriptAsync(script);
        Assert(result=="true",label+": "+result);
    }
    async Task Mouse(string type,int x,int y) {
        await web.CoreWebView2.CallDevToolsProtocolMethodAsync("Input.dispatchMouseEvent",
            Json.Serialize(new {type=type,x=x,y=y,button="left",buttons=type=="mouseReleased"?0:1,clickCount=1}));
    }
    async Task Drag(string from,string to) {
        string cmd="(function(){const r=s=>document.querySelector(s).getBoundingClientRect();"+
            "const a=r("+Json.Serialize(from)+"),b=r("+Json.Serialize(to)+");"+
            "return [a.left+a.width/2,a.top+a.height/2,b.left+b.width/2,b.top+b.height/2].map(Math.round)})()";
        int[] pos=Json.Deserialize<int[]>(await web.CoreWebView2.ExecuteScriptAsync(cmd));
        await Mouse("mousePressed",pos[0],pos[1]);
        for(int i=1;i<=10;i++) {
            await Mouse("mouseMoved",pos[0]+(pos[2]-pos[0])*i/10,pos[1]+(pos[3]-pos[1])*i/10);
            await Task.Delay(22);
        }
        await Mouse("mouseReleased",pos[2],pos[3]);
        await Task.Delay(450);
    }
    async Task NameSection(string name) {
        await Script("document.querySelector('#sectionName').value="+Json.Serialize(name)+";true","name input");
        await Click("#sectionForm .primary");
    }
    async Task SectionsSmoke() {
        await Click("#newSection");await NameSection("Top of mind");
        await Click("#newSection");await NameSection("Later");
        await Script("document.querySelectorAll('.group').length===3","two custom sections");
        await Script("document.querySelector('.group.fixed').scrollIntoView();true","scroll to groups");
        await Drag(".fixed li:first-child .chatGrip",".group:nth-child(2) .groupHead");
        await Script("document.querySelectorAll('.group:nth-child(2) .status.waiting').length===1 && !document.querySelector('dialog[open]')","moved live chat into empty section");
        await Click(".group:nth-child(2) .toggle");
        await Task.Delay(1100);
        await Script("document.querySelector('.group:nth-child(2) .groupBody').hidden && !!document.querySelector('.group:nth-child(2) .mini.waiting')","collapsed badge");
        Assert(waiting==1 && tray.Icon==red,"collapsed alert still active");
        await Click("#waiting");
        await Script("!!document.querySelector('#rows .waiting')&&!document.querySelector('#rows .group')","reveal collapsed alerts");
        await Click("#waiting");
        await Script("document.querySelector('.group.fixed').scrollIntoView();true","scroll for section reorder");
        await Drag(".group:nth-child(3) .orderGrip",".group:nth-child(2) .groupHead");
        await Script("document.querySelector('.group:nth-child(2) h2').textContent==='Later'","section drag reorder");
        await Click(".group:nth-child(2) .settings");
        await NameSection("For later ✨");
        await Script("document.querySelector('.group:nth-child(2) h2').textContent==='For later ✨'","Unicode rename");
        await Click(".group:nth-child(3) .toggle");
        await Click(".fixed .chatGrip");
        await Click("#destinations button:nth-child(2)");
        await Script("!!document.querySelector('.group:nth-child(2) li')","click-to-move");
        await Click(".group:nth-child(3) .settings");
        await Capture("section-settings");
        await Click("#removeSection");await Capture("remove-warning");
        await Click("#sectionForm .cancel");
        await Script("document.querySelectorAll('.group').length===3 && !document.querySelector('#sectionFields').hidden","cancel removal");
        await Click("#sectionDialog .dismiss");
        await Click("#newSection");await NameSection("for LATER ✨");
        await Script("!!document.querySelector('#sectionDialog[open] .failure:not([hidden])')","duplicate feedback");
        await Click("#sectionDialog .dismiss");
        await Click(".group:nth-child(2) .toggle");
        await Script("window.scrollTo(0,0);true","reset position");
        await Capture("sections");
        await Click("#compact");await Task.Delay(450);
        await Capture("sections-compact");
        await Script("document.documentElement.scrollWidth<=document.documentElement.clientWidth","compact width");
        await Click("#theme");await Capture("sections-light");await Click("#theme");
        await Click("#compact");await Task.Delay(400);
        await Script("document.querySelector('.fixed').scrollIntoView();true","reset drag space");
        await Drag(".group:nth-child(3) .chatGrip",".group:nth-child(2) .groupHead");
        await Script("document.querySelector('.group:nth-child(2) .groupBody').hidden && !!document.querySelector('.group:nth-child(2) .mini.waiting')","drop into a collapsed section");
        await Click(".group:nth-child(2) .toggle");
        await Script("document.querySelector('.fixed').scrollIntoView();true","return to first section");
        await Drag(".group:nth-child(2) .chatGrip",".fixed .groupHead");
        await Script("!!document.querySelector('.fixed .status.waiting')","drag back to Active");
        await Click(".fixed .chatGrip");await Click("#destinations button:nth-child(3)");
        await Click(".group:nth-child(3) .action.close");
        await WaitFor(()=>waiting==0,"close section chat");
        await Click(".toast button");
        await WaitFor(()=>waiting==1,"undo inside section");
        await Script("!!document.querySelector('.group:nth-child(3) .status.waiting')","undo restored section");
        await Click(".group:nth-child(3) .settings");await Click("#removeSection");await Click("#sectionForm .primary");
        await Script("!!document.querySelector('.fixed .status.waiting') && document.querySelectorAll('.group').length===2","remove returns conversation");
        await Click(".group:nth-child(2) .settings");await Click("#removeSection");await Click("#sectionForm .primary");
        await Script("!document.querySelector('.group')&&document.querySelectorAll('#rows li').length===4","original active list preserved");
    }
    async void RunSmoke() {
        string log=Path.Combine(Here,"test.log");
        Action<string> record=s=>File.AppendAllText(log,s+Environment.NewLine);
        tray.BalloonTipShown+=delegate { record("Windows signaled BalloonTipShown"); };
        try {
            await WaitFor(()=>online && running==1,"hidden monitor");
            Assert(!Visible && tray.Visible && !initialized,"starts silently");
            record("Tray only at startup, one working");
            File.WriteAllText(Path.Combine(Here,"quiet"),"1");
            await WaitFor(()=>waiting==1 && tray.Icon==amber,"unresolved wait in tray");
            await Task.Delay(2200);
            Assert(testNotifications==1 && running==0,"quiet task notified once");
            Reveal(true);
            await WaitFor(()=>ready,"WebView2");
            await Task.Delay(1600);
            Assert(await web.CoreWebView2.ExecuteScriptAsync("document.querySelectorAll('#rows .checking').length")=="1","quiet status filter");
            await Click("#check");await Capture("check");
            record("Amber icon, one notification, status filter and full board passed");
            ToTray();
            File.WriteAllText(Path.Combine(Here,"question"),"1");
            await WaitFor(()=>waiting==1 && tray.Icon==red,"question in tray");
            Assert(testNotifications==2 && tray.Icon==red,"red and one additional alert");
            await Task.Delay(2300);
            Assert(testNotifications==2,"repeat alert");
            record("One red alert while hidden, no repeat");
            Reveal(true);
            await WaitFor(()=>ready,"WebView2");
            await Task.Delay(1600);
            Assert(await web.CoreWebView2.ExecuteScriptAsync("document.querySelectorAll('#rows .waiting').length")== "1","notification focus");
            await Click("#waiting");await Capture("full");
            await SectionsSmoke();
            record("Sections, pointer moves, order, collapse, alert filters, rename and safe removal passed");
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
            Assert(testNotifications==2,"notifications disabled");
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
