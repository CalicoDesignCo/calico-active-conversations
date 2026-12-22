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
    int testUpdateNotifications=0;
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
        await Click(".group:nth-child(3) .action.close");
        await WaitFor(()=>waiting==0,"close before manual reopen");
        await Click("[data-view=closed]");
        await Script("document.querySelector('.reopen').title==='Reopen in Top of mind'","saved destination");
        await Click(".reopen");await Click("[data-view=active]");
        await WaitFor(()=>waiting==1,"reopen in section");
        await Script("!!document.querySelector('.group:nth-child(3) .status.waiting')","reopened in section");
        await Click(".group:nth-child(3) .action.close");
        await WaitFor(()=>waiting==0,"close before automatic reactivation");
        await Click(".group:nth-child(3) .toggle");
        File.WriteAllText(Path.Combine(Here,"reactivate"),"1");
        await WaitFor(()=>waiting==1,"reactivation after activity");
        await Task.Delay(450);
        await Script("!!document.querySelector('.group:nth-child(3) .mini.waiting') && document.querySelector('.group:nth-child(3) .groupBody').hidden && !document.querySelector('.fixed .status.waiting')","reactivated in original collapsed section");
        await Capture("reactivated");
        await Click(".group:nth-child(3) .toggle");
        await Script("!!document.querySelector('.group:nth-child(3) .status.waiting') && document.querySelectorAll('#rows li').length===4","no duplicate in Active");
        await Click(".group:nth-child(3) .settings");await Click("#removeSection");await Click("#sectionForm .primary");
        await Script("!!document.querySelector('.fixed .status.waiting') && document.querySelectorAll('.group').length===2","remove returns conversation");
        await Click(".group:nth-child(2) .settings");await Click("#removeSection");await Click("#sectionForm .primary");
        await Script("!document.querySelector('.group')&&document.querySelectorAll('#rows li').length===4","original active list preserved");
    }
    async Task UntilScript(string expr,string label) {
        for(int n=0;n<75;n++) {
            if (await web.CoreWebView2.ExecuteScriptAsync(expr)=="true") return;
            await Task.Delay(100);
        }
        await Capture("ui-failed");
        throw new Exception("UI timeout: "+label+" "+await web.CoreWebView2.ExecuteScriptAsync("JSON.stringify({state:document.querySelector('.padState')?.textContent,focus:document.hasFocus(),crypto:!!crypto.subtle,exception:window.fixtureError})"));
    }
    async Task TypeTestNote(string value) {
        await Script("(()=>{const f=document.querySelector('.padEditor textarea');f.value="+Json.Serialize(value)+";f.dispatchEvent(new Event('input',{bubbles:true}));return true})()","enter fixture");
    }
    async Task NotePass(string value) {
        await Script("document.querySelectorAll('.padGate input').forEach(i=>{if(!i.disabled)i.value="+Json.Serialize(value)+"});true","enter sample passphrase");
        await Click(".padSubmit");
    }
    async Task TestNotes(Action<string> record) {
        const string first="#rows li:first-child .noteButton", second="#rows li:nth-child(2) .noteButton";
        const string sample="Sample checklist / review launch 📋\nOnly synthetic text";
        const string samplePass="sample only for this test";
        const string saved="document.querySelector('.padState')?.textContent.startsWith('Saved')";
        const string shown="!!document.querySelector('.padBody:not([hidden]) textarea')";
        const string padValue="document.querySelector('.padEditor textarea')?.value";
        const string fileId="00000000-0000-0000-0000-000000000000";
        string file=NotePath(fileId);
        Assert(!Directory.Exists(NoteDir),"private test folder");
        await Script("window.onunhandledrejection=e=>window.fixtureError=String(e.reason);window.onerror=m=>window.fixtureError=String(m);true","test diagnostics");
        await Click(first);
        await UntilScript(shown,"empty note");
        await Script("document.querySelectorAll('.noteButton').length===4 && document.querySelector('.noteButton').nextElementSibling.classList.contains('tag')","icon before project");
        await TypeTestNote(sample);
        await UntilScript(saved,"autosave");
        Assert(File.Exists(file) && !notesBusy,"file saved");
        byte[] protectedBytes=File.ReadAllBytes(file);
        Assert(!System.Text.Encoding.UTF8.GetString(protectedBytes).Contains("Sample checklist"),"no plain text");
        bool rejected=false;
        try { ReadRecord(file,"00000000-0000-0000-0000-000000000004"); } catch(System.Security.Cryptography.CryptographicException){rejected=true;}
        Assert(rejected,"conversation binding");
        await Script("document.querySelector('#sort').value='name';document.querySelector('#sort').dispatchEvent(new Event('change'));true","poll redraw");
        await Task.Delay(1200);
        await Script(padValue+"==="+Json.Serialize(sample)+" && document.activeElement===document.querySelector('.padEditor textarea')","redraw kept note and focus");
        await Script("document.querySelector('#sort').value='latest';document.querySelector('#sort').dispatchEvent(new Event('change'));true","restore order");
        await Capture("private-note");
        await Click(".padCopy");
        Assert(simulatedCopy && copiedNote==fileId,"copy requests clipboard exclusions");
        ExpireCopy(); Assert(!simulatedCopy,"clipboard expiry");
        await Click(second);await UntilScript(shown,"second conversation");
        await Script(padValue+"===''","per-conversation isolation");
        await Click(first);await UntilScript(shown,"reopen Windows note");
        await Script(padValue+"==="+Json.Serialize(sample),"Windows round trip");
        await Click(".padProtect");await Capture("passphrase");
        await NotePass(samplePass);await UntilScript("document.querySelector('.padState')?.textContent==='Saved · Passphrase'","extra lock");
        var payload=Json.Deserialize<System.Collections.Generic.Dictionary<string,object>>(Json.Serialize(ReadRecord(file,fileId)));
        Assert((bool)payload["locked"] && !System.Text.Encoding.UTF8.GetString(Convert.FromBase64String((string)payload["blob"])).Contains("Sample checklist"),"inner encryption");
        await Click(".padLock");
        await Script("!document.querySelector('.notepad')","lock removes editor");
        web.CoreWebView2.Reload();await Task.Delay(1000);
        await UntilScript("!!document.querySelector('.noteButton.hasNote')","note marker after reload");
        await Click(first);
        await UntilScript("!!document.querySelector('.padGate:not([hidden])')","unlock gate");
        await NotePass("other test passphrase");
        await UntilScript("!!document.querySelector('.padError:not([hidden])') && !document.querySelector('.padEditor textarea')","wrong passphrase cannot show note");
        await NotePass(samplePass);
        await UntilScript(shown,"right passphrase");
        await Script(padValue+"==="+Json.Serialize(sample),"protected round trip");
        await Click(".padProtect");await Click(".padCancel");
        await Script("document.querySelector('.padProtect').textContent==='Remove passphrase'","cancel preserves protection");
        await Click(".padProtect");await Click(".padSubmit");
        await UntilScript("document.querySelector('.padState')?.textContent==='Saved · Windows'","remove extra lock");
        ToTray();await Task.Delay(400);Reveal(false);await Task.Delay(850);
        await Script("!document.querySelector('.notepad')","tray closes editor");
        await Click("#compact");await Click(first);await UntilScript(shown,"compact note");
        await Script(padValue+"==="+Json.Serialize(sample)+" && document.documentElement.scrollWidth<=document.documentElement.clientWidth","compact restore");
        await Capture("compact-note");
        await TypeTestNote("Final edit");
        await TypeTestNote("");
        await UntilScript("document.querySelector('.padState')?.textContent==='Deleted'","delete on empty");
        await Task.Delay(1150);
        Assert(!File.Exists(file)&&Directory.GetFiles(NoteDir).Length==0,"no note or temporary file after clear");
        await Script("!document.querySelector('.hasNote') && "+padValue+"===''","saved marker cleared");
        await Click(".padProtect");
        await NotePass(samplePass);
        await UntilScript("document.querySelector('.padState')?.textContent==='Passphrase ready'","set protection before typing");
        await TypeTestNote("Example prompt / do not render <b>markup</b>");
        await UntilScript("document.querySelector('.padState')?.textContent==='Saved · Passphrase'","first save protected");
        await Click(".padCopy");
        Assert(simulatedCopy,"copy before deleting");
        await Script("window.dispatchEvent(new Event('blur'));true","switch away");
        await Script("!document.querySelector('.notepad')","focus loss locks protected note");
        await Click(first);
        await UntilScript("!!document.querySelector('.padGate:not([hidden])')","reopen protected first save");
        await NotePass(samplePass);
        await UntilScript(shown,"unlock first save");
        await Script(padValue+".includes('<b>markup</b>') && !document.querySelector('.notepad b')","literal note");
        await TypeTestNote("");
        await UntilScript("document.querySelector('.padState')?.textContent==='Deleted'","protected deletion");
        Assert(!simulatedCopy && !File.Exists(file),"deleted note cleared the simulated copy");
        record("Protected before typing, locked on focus loss and cleared protected note plus simulated clipboard copy");
        await Click(first);await Click("#compact");
        Assert(!prefs.Compact,"restored layout");
        record("Notes passed: binding, redraw, copy flags, independent notes, Windows encryption, optional passphrase, wrong passphrase, reload, tray, compact and deletion");
    }
    async Task TestUpdates(Action<string> record) {
        Assert(prefs.NewsRead!=Version,"previous version pending in tray");
        Reveal(false);
        await WaitFor(()=>ready,"initial WebView2");
        await UntilScript("document.querySelector('#newsDialog').open && document.querySelector('#automatic').checked","automatic update news");
        await Capture("news");
        await Click("#dismissNews");
        await WaitFor(()=>prefs.NewsRead==Version,"dismissal recorded");
        Assert(Json.Deserialize<Preferences>(File.ReadAllText(Config)).NewsRead==Version,"persisted news dismissal");
        web.CoreWebView2.Reload();
        await Task.Delay(1350);
        await UntilScript("!!document.querySelector('#rows .chat')","visible after restart");
        await Script("!document.querySelector('dialog[open]') && document.querySelector('#updateBadge').hidden","no repeat news or phantom badge");
        await Click("#help");await Click("#showNews");
        await Script("document.querySelector('#newsDialog').open","news reopened from Help");
        await Click("#closeNews");
        await Click("#checkUpdates");
        await UntilScript("document.querySelector('#updatePlan').textContent.includes('Automatic installation')","automatic countdown");
        await WaitFor(()=>testUpdateNotifications==1,"Windows update notice");
        await Capture("auto-update");
        await Click("#automatic");
        await UntilScript("!document.querySelector('#automatic').checked && document.querySelector('#updatePlan').textContent.includes('ready')","manual preference preserved");
        await Click("#done");await Capture("badge");
        await Click("#updateBadge");
        await Script("document.querySelector('#helpDialog').open && !document.querySelector('#installUpdate').disabled","badge targets install controls");
        await Capture("manual-update");await Click("#done");
        ToTray();await Task.Delay(1250);
        Assert(updateBalloon && prefs.Announced==File.ReadAllText(Path.Combine(Here,"offer")),"persisted notification version");
        OpenBalloon();
        await UntilScript("document.querySelector('#helpDialog').open","notification click opened updates");
        await Click("#checkUpdates");await Task.Delay(1100);
        Assert(testUpdateNotifications==1,"no duplicate update alert");
        await Click("#notifications");
        var nextOffer=File.ReadAllText(Path.Combine(Here,"next-offer"));
        File.WriteAllText(Path.Combine(Here,"offer"),nextOffer);
        await Click("#checkUpdates");
        await UntilScript("document.querySelector('#offerVersion').textContent.includes("+Json.Serialize(nextOffer)+")","new offer while muted");
        Assert(testUpdateNotifications==1,"mute setting respected");
        await Click("#notifications");
        await WaitFor(()=>testUpdateNotifications==2,"new version notified once");
        await Click("#done");await Click("#compact");await Capture("badge-compact");
        await Script("document.documentElement.scrollWidth<=document.documentElement.clientWidth","compact update badge");
        await Click("#theme");await Click("#help");await Click("#showNews");
        await Capture("news-compact");await Click("#dismissNews");
        File.WriteAllText(Path.Combine(Here,"offer"),Version);
        await Click("#checkUpdates");
        await UntilScript("document.querySelector('#updateBadge').hidden && document.querySelector('#offer').hidden","offer cleared when current");
        await Click("#done");await Click("#theme");await Click("#compact");
        ToTray();
        record("PASS updates: automatic install in tray, first reveal, saved dismissal, replay, badge, manual and automatic modes, notification routing, muted and repeated checks");
    }
    async Task TestTaskbarRestore() {
        int readerId=child.Id;
        Save();
        var placement=Bounds;
        for (int i=0;i<5;i++) {
            // Exercise the window's native minimize command, including the
            // handle recreation that a direct ToTray() test would skip.
            const int WM_SYSCOMMAND=0x0112, SC_MINIMIZE=0xf020;
            var msg=System.Windows.Forms.Message.Create(Handle,WM_SYSCOMMAND,new IntPtr(SC_MINIMIZE),IntPtr.Zero);
            WndProc(ref msg);
            await Task.Delay(300);
            Assert(!Visible && !ShowInTaskbar && tray.Visible,"minimize to tray");
            // Exercise the settings write used by shutdown and background updates.
            Save();
            var saved=Json.Deserialize<Preferences>(File.ReadAllText(Config));
            Assert(saved.X==placement.X && saved.Y==placement.Y && saved.Width==placement.Width &&
                saved.Height==placement.Height,"preserve bounds while minimized");
            if (i==2) Reveal(false);
            else restore.Set();
            await WaitFor(()=>Visible && ShowInTaskbar && ready,"reopen board");
            await Task.Delay(350);
            Assert(!IsIconic(Handle) && WindowState!=System.Windows.Forms.FormWindowState.Minimized,"Windows restored the board");
            Assert(Bounds==placement,"restore original board size and position");
            Assert(!child.HasExited && child.Id==readerId,"same background reader");
            await Script("!!document.querySelector('#rows .chat')","board visible after restore");
        }
    }
    async void RunSmoke() {
        string log=Path.Combine(Here,"test.log");
        Action<string> record=s=>File.AppendAllText(log,s+Environment.NewLine);
        tray.BalloonTipShown+=delegate { record("Windows signaled BalloonTipShown"); };
        try {
            await WaitFor(()=>online && running==1,"hidden monitor");
            Assert(!Visible && tray.Visible && !initialized,"starts silently");
            record("Tray only at startup, one working");
            await TestUpdates(record);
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
            await TestNotes(record);
            await SectionsSmoke();
            record("Manual reopen and automatic reactivation stayed in the saved section, with alerts and no duplicates");
            record("Sections, pointer moves, order, collapse, alert filters, rename and safe removal passed");
            await Click("#pin");await Click("#compact");
            Assert(TopMost && prefs.Pinned && prefs.Compact,"compact and pinned");
            await Capture("compact");
            await Click("#help");await Capture("settings");
            await Click("#notifications"); await Click("#startup");
            Assert(!prefs.Notifications && !testStartup,"settings to host");
            int beforeMutedActions=testNotifications;
            record("Alerts before muted actions: "+beforeMutedActions);
            await Click("#done");await Click("#theme");await Capture("light");
            await Click("#rows .action.close");
            await WaitFor(()=>waiting==0,"closed task");
            await Click(".toast button");
            await WaitFor(()=>waiting==1,"undo");
            Assert(testNotifications==beforeMutedActions,"notifications disabled");
            record("Compact, topmost, theme, preferences, close and undo");
            WindowState=System.Windows.Forms.FormWindowState.Minimized;await Task.Delay(400);
            Assert(!Visible && tray.Visible,"minimized to tray");
            File.WriteAllText(Path.Combine(Here,"answer"),"1");
            await WaitFor(()=>waiting==0 && running==1,"waiting cleared in tray");
            Assert(tray.Icon==normal,"normal tray icon on response");
            restore.Set();
            await WaitFor(()=>Visible && ready,"restore via instance signal");
            await Task.Delay(900);
            Assert(!IsIconic(Handle) && ShowInTaskbar,"compact window restored on screen");
            Assert(await web.CoreWebView2.ExecuteScriptAsync("document.querySelectorAll('#rows .status.on').length")=="1","working after restore");
            await Click("#compact"); await Click("#pin");
            Assert(!TopMost && !prefs.Compact,"unpin");
            await TestTaskbarRestore();
            record("Five native minimize and restore cycles passed, including taskbar activation and tray reopen");
            Close();await Task.Delay(400);
            Assert(!Visible && tray.Visible,"close to tray");
            record("PASS: minimize, status change, restore, full size, close to tray and exit");
        } catch (Exception e) {
            record("FAIL "+e.ToString());
        } finally { updating=false; Quit(null); }
    }
}
