// Desktop-only note bridge. Never route these messages to the Codex reader.
using System;
using System.IO;
using System.Security.Cryptography;
using System.Runtime.InteropServices;
using System.Windows.Forms;
using Map = System.Collections.Generic.Dictionary<string,object>;

sealed partial class Desktop {
    [DllImport("user32.dll")] static extern bool SetWindowDisplayAffinity(IntPtr handle, uint affinity);
    [DllImport("user32.dll")] static extern uint GetClipboardSequenceNumber();
    readonly Timer copyExpiry = new Timer { Interval=30000 };
    uint copiedSequence;
    string copiedNote;
#if SMOKE
    bool simulatedCopy;
#endif

    void NoteCopy(string id,string text) {
        if (String.IsNullOrEmpty(text) || text.Length>32768 || text.IndexOf('\0')>=0)
            throw new ArgumentException();
        var data=new DataObject();
        data.SetText(text,TextDataFormat.UnicodeText);
        data.SetData("ExcludeClipboardContentFromMonitorProcessing",false,new MemoryStream(new byte[]{1}));
#if SMOKE
        // The test process must never change a person's clipboard.
        simulatedCopy=data.GetDataPresent("ExcludeClipboardContentFromMonitorProcessing");
        copiedSequence=1;
#else
        Clipboard.SetDataObject(data,true,3,30);
        copiedSequence=GetClipboardSequenceNumber();
#endif
        copiedNote=id;
        copyExpiry.Stop(); copyExpiry.Start();
    }
    void ExpireCopy() {
        copyExpiry.Stop();
#if SMOKE
        if (copiedSequence!=0) simulatedCopy=false;
#else
        try {
            if (copiedSequence!=0 && copiedSequence==GetClipboardSequenceNumber()) Clipboard.Clear();
        } catch (ExternalException) { /* Another application owns the clipboard. */ }
#endif
        copiedSequence=0; copiedNote=null;
    }
    void Shield(bool enabled) {
        // Windows supports exclusion for compatible screen capture APIs only.
        if (IsHandleCreated) SetWindowDisplayAffinity(Handle,enabled?0x11u:0u);
    }

    static readonly string NoteDir=Path.Combine(Folder,"PrivateNotes");
    bool notesBusy;
    const int MaxBlob=110000;
    // DPAPI binds every note to this Windows account and its conversation.
    // Passphrase-protected records contain only the additional sealed payload.
    static byte[] Context(string id) {
        return System.Text.Encoding.ASCII.GetBytes("Calico/notes/v1/"+id.ToLowerInvariant());
    }
    static object ReadRecord(string path,string id) {
        byte[] encrypted;
        try {
            if (new FileInfo(path).Length>MaxBlob) throw new InvalidDataException();
            encrypted=File.ReadAllBytes(path);
        } catch(FileNotFoundException) { return null; }
          catch(DirectoryNotFoundException) { return null; }
        var data=ProtectedData.Unprotect(encrypted,Context(id),DataProtectionScope.CurrentUser);
        try {
            if (data.Length<2 || data[0]>1 || (data[0]==1 && data.Length<=45))throw new InvalidDataException();
            return new {locked=data[0]==1,blob=Convert.ToBase64String(data,1,data.Length-1)};
        } finally { Array.Clear(data,0,data.Length); }
    }
    static void WriteRecord(string path,string id,string blob,bool locked) {
        if (String.IsNullOrEmpty(blob) || blob.Length>140000)throw new InvalidDataException();
        var content=Convert.FromBase64String(blob);
        if (content.Length<1 || content.Length>100000 || (locked && content.Length<=44))throw new InvalidDataException();
        byte[] data=new byte[1+content.Length],sealedData;
        data[0]=(byte)(locked?1:0);
        Array.Copy(content,0,data,1,content.Length);
        Array.Clear(content,0,content.Length);
        try {sealedData=ProtectedData.Protect(data,Context(id),DataProtectionScope.CurrentUser);}
        finally {Array.Clear(data,0,data.Length);}
        Directory.CreateDirectory(NoteDir);
        string temp=path+".tmp";
        try {
            using (var output=new FileStream(temp,FileMode.Create,FileAccess.Write,FileShare.None)) {
                output.Write(sealedData,0,sealedData.Length);
                output.Flush(true);
            }
            if (File.Exists(path)) File.Replace(temp,path,null);
            else File.Move(temp,path);
        } finally { if (File.Exists(temp)) File.Delete(temp); }
    }
    static string NotePath(string id) {
        Guid guid;
        if (!Guid.TryParseExact(id,"D",out guid)) throw new ArgumentException();
        return Path.Combine(NoteDir,guid.ToString("D")+".sealed");
    }
    object NotesRequest(Map args) {
        string op=(string)args["op"];
        switch (op) {
            case "shield": Shield((bool)args["enabled"]); return true;
            case "busy": notesBusy=(bool)args["enabled"]; return true;
            case "index":
                if (!Directory.Exists(NoteDir)) return new string[0];
                var ids=new System.Collections.Generic.List<string>();
                foreach (string file in Directory.EnumerateFiles(NoteDir,"*.sealed")) {
                    Guid key;
                    if(Guid.TryParseExact(Path.GetFileNameWithoutExtension(file),"D",out key))ids.Add(key.ToString("D"));
                }
                return ids;
        }
        string id=(string)args["id"];
        string path=NotePath(id);
        switch(op) {
            case "read": return ReadRecord(path,id);
            case "write":
                WriteRecord(path,id,(string)args["blob"],(bool)args["locked"]);
                return true;
            case "clear":
                try {
                    File.Delete(path+".tmp");
                    File.Delete(path);
                } catch(DirectoryNotFoundException) { /* A draft was cleared before its first write. */ }
                if (copiedNote==id) ExpireCopy();
                return true;
            case "copy":
                NoteCopy(id,(string)args["text"]);
                return true;
            default: throw new ArgumentException();
        }
    }
    void NoteMessage(string message) {
        int request=0;
        try {
            var args=Json.Deserialize<Map>(message);
            request=(int)args["request"];
            var result=NotesRequest(args);
            if(request>0)Send(new {pad=request,value=result});
        } catch(Exception) {
            if(request>0)Send(new {pad=request,failed=true});
        }
    }
}
