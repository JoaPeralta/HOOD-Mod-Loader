using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace HoodShell {
internal sealed class BackupRunner : IDisposable {
    readonly string home, state;
    readonly List<string> entries=new List<string>();
    readonly object lifetime=new object();
    bool usable;
    internal BackupRunner(string target) {
        target=Common.Target(target);
        state=target+" - Private";
        // The existing verified private runtime cache works after uninstall or damage.
        // Never download any prerequisites while opening Backups.
        using(var payload=VerifiedPayload.OpenForBackups(target)){
            string parent=Path.GetDirectoryName(target);
            Common.Anchors(parent);Directory.CreateDirectory(parent);
            home=Path.Combine(parent,".hood-backup-tools-"+Guid.NewGuid().ToString("N"));
            Common.Anchors(home);Directory.CreateDirectory(home);
            try {
                var helpers=new HashSet<string>(StringComparer.Ordinal){"backup_tool.py","guard.py","shared.py","carrier.py","schema.py","engine.py","slot_tx.py","local_paths.py","core/gdtext.py","core/finish.py"};
                foreach(var member in payload.Members){
                    if(!member.Name.StartsWith("runtime/",StringComparison.Ordinal)&&!helpers.Contains(member.Name))continue;
                    var path=Common.Join(home,member.Name);Directory.CreateDirectory(Path.GetDirectoryName(path));Common.Anchors(path);
                    using(var src=member.Open())using(var f=new FileStream(path,FileMode.CreateNew,FileAccess.Write,FileShare.None)){entries.Add(path);src.CopyTo(f);}
                }
                Common.Require(helpers.All(n=>File.Exists(Common.Join(home,n)))&&File.Exists(Common.Join(home,"runtime/python.exe")),"Backup tool inputs are incomplete.");
                usable=true;
            }catch{Dispose();throw;}
        }
    }
    internal Dictionary<string,object> Run(string action,params string[] tail){
        lock(lifetime)return RunWorker(action,tail);
    }
    Dictionary<string,object> RunWorker(string action,string[] tail){
        Common.Require(usable,"Backup tools could not be loaded.");
        Common.Anchors(home);Common.Anchors(state);NativeSetup.Quiet();
        string exe=Common.Join(home,"runtime/python.exe"), worker=Common.Join(home,"backup_tool.py");
        string args="-I -B "+String.Join(" ",new[]{worker,action,"--state",state}.Concat(tail).Select(Common.Arg));
        var info=new ProcessStartInfo(exe,args){WorkingDirectory=home,UseShellExecute=false,CreateNoWindow=true,RedirectStandardOutput=true,RedirectStandardError=true,StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8};
        using(var p=Process.Start(info)){
            var output=p.StandardOutput.ReadToEndAsync();var error=p.StandardError.ReadToEndAsync();
            // A timed wait is not ownership of the transaction. Keep both capture streams,
            // scratch files and the UI's busy state until the child has actually exited.
            p.WaitForExit();
            Task.WaitAll(output,error);
            var line=output.Result.Split(new[]{'\r','\n'},StringSplitOptions.RemoveEmptyEntries).LastOrDefault()??"";
            Common.Require(line.StartsWith("{"),"Backup tools returned no readable result: "+error.Result.Trim());
            var r=Common.Json.Deserialize<Dictionary<string,object>>(line);
            if(p.ExitCode!=0 || !Common.Flag(r,"ok"))throw new IOException(Common.Str(r,"message","Backup operation stopped."));
            return r;
        }
    }
    internal string BackupDirectory { get { return Path.Combine(state,"shared-slots","blobs"); } }
    internal void OpenBackupDirectory(){
        Common.Anchors(BackupDirectory);
        Common.Require(Directory.Exists(BackupDirectory),"No backup folder exists yet.");
        Process.Start(new ProcessStartInfo(BackupDirectory){UseShellExecute=true});
    }
    public void Dispose(){
        lock(lifetime)DisposeFiles();
    }
    void DisposeFiles(){
        usable=false;
        if(home==null)return;
        var parents=new HashSet<string>(StringComparer.OrdinalIgnoreCase){home};
        foreach(var f in entries){
            Common.Anchors(f);if(File.Exists(f))File.Delete(f);
            for(string p=Path.GetDirectoryName(f);p!=home;p=Path.GetDirectoryName(p))parents.Add(p);
        }
        foreach(var p in parents.OrderByDescending(n=>n.Length))if(Directory.Exists(p)&&!Directory.EnumerateFileSystemEntries(p).Any()){Common.Anchors(p);Directory.Delete(p,false);}
    }
}
internal sealed class BackupForm : Form {
    readonly BackupRunner tool;
    readonly ListView copies=new ListView();
    readonly ComboBox slots=new ComboBox();
    readonly TextBox details=new TextBox();
    readonly Label status=new Label();
    readonly Button create=new Button(),restore=new Button(),refresh=new Button(),open=new Button();
    bool working,folderAvailable;

    internal BackupForm(string target){
        tool=new BackupRunner(target);
        Text="HOOD Mod Loader — Save backups";Font=new Font("Segoe UI",10);
        ClientSize=new Size(795,490);MinimumSize=new Size(695,470);StartPosition=FormStartPosition.CenterParent;AutoScaleMode=AutoScaleMode.Dpi;
        var grid=new TableLayoutPanel{Dock=DockStyle.Fill,Padding=new Padding(20),RowCount=5,ColumnCount=1};
        grid.RowStyles.Add(new RowStyle(SizeType.Absolute,60));
        grid.RowStyles.Add(new RowStyle(SizeType.Percent,100));
        grid.RowStyles.Add(new RowStyle(SizeType.Absolute,106));
        grid.RowStyles.Add(new RowStyle(SizeType.Absolute,48));
        grid.RowStyles.Add(new RowStyle(SizeType.Absolute,35));
        Controls.Add(grid);
        grid.Controls.Add(new Label{Text="Local save backups\nTo create or restore a backup, close HOOD and let Steam finish syncing. Steam Cloud settings are not changed.",
            Dock=DockStyle.Fill},0,0);

        copies.Dock=DockStyle.Fill;copies.Name="backupList";copies.AccessibleName="Save backups";
        copies.View=View.Details;copies.FullRowSelect=true;copies.HideSelection=false;copies.MultiSelect=false;copies.HeaderStyle=ColumnHeaderStyle.Nonclickable;
        copies.Columns.Add("Date and time",173);
        copies.Columns.Add("Save slot",80);
        copies.Columns.Add("Type",105);
        copies.Columns.Add("Reason",330);
        grid.Controls.Add(copies,0,1);

        details.Name="backupDetails";details.AccessibleName="Selected backup details";
        details.Dock=DockStyle.Fill;details.Multiline=true;details.ReadOnly=true;details.ScrollBars=ScrollBars.Vertical;
        grid.Controls.Add(details,0,2);

        var buttons=new FlowLayoutPanel{Dock=DockStyle.Fill,WrapContents=false};grid.Controls.Add(buttons,0,3);
        slots.DropDownStyle=ComboBoxStyle.DropDownList;slots.Width=95;slots.Margin=new Padding(3,7,8,3);
        slots.Name="nativeSlot";slots.AccessibleName="Slot to back up";buttons.Controls.Add(slots);
        foreach(var item in new[]{
            Tuple.Create(create,"Create backup","createBackup"),
            Tuple.Create(restore,"Restore selected…","restoreBackup"),
            Tuple.Create(refresh,"Refresh","refreshBackups"),
            Tuple.Create(open,"Open backup folder","openBackupFolder")}){
            item.Item1.Text=item.Item2;item.Item1.Name=item.Item3;item.Item1.AutoSize=true;item.Item1.MinimumSize=new Size(94,32);buttons.Controls.Add(item.Item1);
        }
        status.Dock=DockStyle.Fill;status.Name="backupStatus";grid.Controls.Add(status,0,4);
        Shown+=async(s,e)=>await Action("list");
        refresh.Click+=async(s,e)=>await Action("list");
        open.Click+=(s,e)=>{try{tool.OpenBackupDirectory();}catch(Exception ex){status.Text=ex.Message;}};
        create.Click+=async(s,e)=>{
            var slot=slots.SelectedItem as Slot;if(slot==null)return;
            if(!Confirm("Create a local backup of "+slot+"? This does not write or upload a save."))return;
            await Action("create","--slot",slot.Number.ToString(CultureInfo.InvariantCulture),"--sync-settled");
        };
        restore.Click+=async(s,e)=>{
            var row=Selected();if(row==null)return;
            if(!Confirm("Restore this backup?"+"\n\n"+row.Summary+"\n\n"+
                "If this slot contains a save, it will be backed up first. Steam may upload the restored save at the next regular sync."))return;
            await Action("restore","--backup",row.Id,"--sync-settled");
        };
        copies.SelectedIndexChanged+=(s,e)=>{ShowDetails();Buttons();};
        slots.SelectedIndexChanged+=(s,e)=>Buttons();
        FormClosing+=(s,e)=>{if(working)e.Cancel=true;};FormClosed+=(s,e)=>tool.Dispose();
        Buttons();ShowDetails();
    }

    sealed class Slot {
        internal readonly int Number;
        internal Slot(int number){Number=number;}
        public override string ToString(){return "Slot "+Number.ToString(CultureInfo.CurrentCulture);}
    }
    sealed class Record {
        internal string Id,File,Location,Reason,Type;
        internal Slot Slot;
        internal DateTimeOffset? Timestamp;
        internal string Date {get {return Timestamp.HasValue?Timestamp.Value.ToLocalTime().ToString("g",CultureInfo.CurrentCulture):"Date unavailable";}}
        internal string Summary {get {return Date+" · "+Slot+" · "+Type+" · "+Reason;}}
    }

    static string Reason(string key){
        switch(key){
        case "manual":return "Created by the player";
        case "missing-modules":return "Required mods missing";
        case "inactive-modules":return "Required mods inactive";
        case "unknown-provenance":
        case "unverified-history":return "Mod history could not be verified";
        case "lost-module-history":return "Previously recorded mod history is missing";
        case "authored-version-difference":return "Mod authored for a different HOOD version";
        case "first-modded-use":
        case "first-mod-use":return "Before first use with mods";
        case "first-use":return "Before first use with HOOD Mod Loader";
        case "before-native-legacy-conversion":return "Before converting an older save";
        case "before-restore":
        case "before-manual-restore":return "Before restoring a backup";
        default:return "Automatic recovery point";
        }
    }
    Record ReadRecord(Dictionary<string,object> data){
        string id=Common.Str(data,"id"),file=Common.Str(data,"filename"),location=Common.Str(data,"location");
        if(!Regex.IsMatch(id,@"\A[0-9a-f]{32}\z")||!Regex.IsMatch(file,@"\A[0-9a-f]{64}\.bin\z")||
           !String.Equals(location,tool.BackupDirectory,StringComparison.OrdinalIgnoreCase))return null;
        object raw;int slot=0;
        if(!data.TryGetValue("slot",out raw)||!Int32.TryParse(Convert.ToString(raw,CultureInfo.InvariantCulture),out slot)||slot<1||slot>4)return null;
        string code=Common.Str(data,"reason");bool manual=Common.Flag(data,"manual")||code=="manual";
        DateTimeOffset instant;
        DateTimeOffset? stamp=DateTimeOffset.TryParse(Common.Str(data,"utc"),CultureInfo.InvariantCulture,
            DateTimeStyles.AssumeUniversal|DateTimeStyles.AdjustToUniversal,out instant)?(DateTimeOffset?)instant:null;
        return new Record{Id=id,File=file,Location=location,Reason=Reason(code),Slot=new Slot(slot),Timestamp=stamp,
                          Type=manual?"Manual":"Automatic"};
    }
    Record Selected(){return copies.SelectedItems.Count==1?copies.SelectedItems[0].Tag as Record:null;}
    bool Confirm(string question){
        return MessageBox.Show(this,question+"\n\n"+"Proceed only with HOOD closed, Steam fully up to date, no Steam Cloud conflict and no other device playing.",
            "Confirm local save operation",
            MessageBoxButtons.YesNo,MessageBoxIcon.Warning,MessageBoxDefaultButton.Button2)==DialogResult.Yes;
    }
    void Buttons(){
        slots.Enabled=copies.Enabled=refresh.Enabled=!working;
        create.Enabled=!working&&slots.SelectedItem!=null;
        restore.Enabled=!working&&Selected()!=null;
        open.Enabled=!working&&folderAvailable;
    }
    void ShowDetails(){
        var row=Selected();
        if(row==null){details.Text="Select a backup to see its details.";return;}
        details.Text=String.Join(Environment.NewLine,new[]{
            "Created: "+row.Date+"  ·  "+row.Slot+"  ·  "+row.Type,
            "Reason: "+row.Reason,
            "File: "+row.File,
            "Folder: "+row.Location});
    }
    async Task Action(string command,params string[] args){
        if(working)return;
        var oldRecord=Selected();var oldSlot=slots.SelectedItem as Slot;
        working=true;Buttons();status.Text="Checking local saves…";
        try {
            var answer=await RunWhileBusy(command,args);
            var list=command=="list"?answer:await RunWhileBusy("list");
            string preferred=command=="create"?Common.Str(answer,"id"):(oldRecord==null?"":oldRecord.Id);
            folderAvailable=String.Equals(Common.Str(list,"backup_directory"),tool.BackupDirectory,StringComparison.OrdinalIgnoreCase)&&Directory.Exists(tool.BackupDirectory);
            copies.BeginUpdate();
            try{
                copies.Items.Clear();
                foreach(var record in Common.Rows(list,"backups").Select(ReadRecord).Where(r=>r!=null)
                    .OrderByDescending(r=>r.Timestamp??DateTimeOffset.MinValue).ThenBy(r=>r.Id,StringComparer.Ordinal)){
                    var item=new ListViewItem(new[]{record.Date,record.Slot.ToString(),record.Type,record.Reason}){Tag=record};
                    copies.Items.Add(item);if(record.Id==preferred)item.Selected=true;
                }
            }finally{copies.EndUpdate();}
            slots.Items.Clear();object values;
            if(list.TryGetValue("slots",out values)&&values is System.Collections.IEnumerable)
                foreach(var value in (System.Collections.IEnumerable)values){
                    int slot;
                    if(Int32.TryParse(Convert.ToString(value,CultureInfo.InvariantCulture),out slot)&&slot>=1&&slot<=4){
                        int added=slots.Items.Add(new Slot(slot));if(oldSlot!=null&&oldSlot.Number==slot)slots.SelectedIndex=added;
                    }
                }
            if(slots.Items.Count>0&&slots.SelectedIndex<0)slots.SelectedIndex=0;
            status.Text=command=="create"?"Local backup created and verified.":
                         command=="restore"?"Restored locally. Let Steam sync normally.":
                         copies.Items.Count==0?"No backups found yet.":
                         "Newest backups first.";
            int unavailable;
            if(Int32.TryParse(Common.Str(list,"unavailable"),NumberStyles.None,CultureInfo.InvariantCulture,out unavailable)&&unavailable>0)
                status.Text+=" "+"Some backups could not be verified.";
        }catch(Exception ex){status.Text=ex.Message;}finally{working=false;Buttons();ShowDetails();}
    }
    async Task<Dictionary<string,object>> RunWhileBusy(string command,params string[] args){
        var worker=Task.Run(()=>tool.Run(command,args));
        if(await Task.WhenAny(worker,Task.Delay(TimeSpan.FromMinutes(2)))!=worker && !worker.IsCompleted)
            status.Text="The backup worker is still running. Please wait.";
        return await worker;
    }
}
}
