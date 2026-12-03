using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Text;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace HoodShell {
internal static class InstallCore {
    static void CreatedParent(string p,List<string> dirs){
        string d=Path.GetDirectoryName(p);if(Directory.Exists(d))return;
        CreatedParent(d,dirs);Common.Anchors(d);Directory.CreateDirectory(d);dirs.Add(d);
    }
    static void EmptyDirs(List<string> dirs){
        foreach(string d in dirs.Distinct().OrderByDescending(x=>x.Length)){Common.Anchors(d);if(Directory.Exists(d) && !Directory.EnumerateFileSystemEntries(d).Any())Directory.Delete(d,false);}
    }
    internal static string Install(string target,string game) {
        return InstallWithProgress(target,game,null);
    }
    static string Preflight(string target,string game,out Installed old){
        old=Ownership.Read(target);game=NativeSetup.Check(target,game,old);
        if(old==null && Directory.Exists(target))Common.Require(!Directory.EnumerateFileSystemEntries(target).Any(),"This folder contains files not registered to HOOD Mod Loader. Select a new, empty location; nothing was changed.");
        return game;
    }
    internal static string InstallWithProgress(string target,string game,Action<int> progress) {
        target=Common.Target(target);Installed old;game=Preflight(target,game,out old);
        using(var payload=VerifiedPayload.OpenForInstall(target,progress)) {
        // Steam can update and a game or installer can start while the download is in progress.
        game=Preflight(target,game,out old);
        var files=new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);var created=new List<string>();var tempFiles=new List<string>();var workDirs=new List<string>();
        var rollback=new List<Tuple<string,string,string>>();string parent=Path.GetDirectoryName(target);Common.Anchors(parent);Directory.CreateDirectory(parent);
        string stage=Path.Combine(parent,".hood-setup-"+Guid.NewGuid().ToString("N"));Directory.CreateDirectory(stage);workDirs.Add(stage);
        string next=Path.Combine(stage,"incoming"),prior=Path.Combine(stage,"previous");Directory.CreateDirectory(next);Directory.CreateDirectory(prior);workDirs.Add(next);workDirs.Add(prior);
        bool commit=false, recovered=true, attached=false;
        try {
          foreach(var entry in payload.Members){
            string n=entry.Name,dest=Common.Join(next,n);CreatedParent(dest,workDirs);
            using(var input=entry.Open())using(var output=new FileStream(dest,FileMode.CreateNew,FileAccess.Write,FileShare.None)){tempFiles.Add(dest);input.CopyTo(output);}
            files.Add(n,Common.Hash(dest));
          }
          var integrations=new[]{"achievements","boot","hud_observer","main_menu","menu_play_window","net_manager","save-commit","slot-picker"};
          Common.Require(integrations.All(name=>files.ContainsKey("core/recipes/"+name+".json")),
                         "Native integration is incomplete. No files were installed.");
          Common.Require(files.ContainsKey("core/early_bootstrap.gd") && files.ContainsKey("backup_tool.py") && files.ContainsKey("runtime/python.exe") && !files.Keys.Any(n=>n.StartsWith("catalog/",StringComparison.OrdinalIgnoreCase)||n.StartsWith("mods/",StringComparison.OrdinalIgnoreCase)||n.EndsWith(".zip",StringComparison.OrdinalIgnoreCase)&&n!="runtime/python314.zip"),"Incomplete HOOD Mod Loader application payload.");
          foreach(var f in files){string d=Common.Join(target,f.Key);Common.Require(!Directory.Exists(d),"A directory occupies an expected file: "+f.Key);
            string oldHash;if(File.Exists(d))Common.Require(old!=null && old.files.TryGetValue(f.Key,out oldHash) && Common.Hash(d)==oldHash,"A file was changed outside the manager: "+f.Key+". Nothing was overwritten.");}
          Directory.CreateDirectory(target);Common.Anchors(target);
          var changes=new List<string>(files.Keys);if(old!=null)changes.AddRange(old.files.Keys.Where(x=>!files.ContainsKey(x)));
          foreach(var n in changes){
            string dest=Common.Join(target,n),back=Common.Join(prior,n);bool exists=files.ContainsKey(n);string want=exists?files[n]:null;
            if(File.Exists(dest)){
                string actual=Common.Hash(dest);
                if(old==null || !old.files.ContainsKey(n) || actual!=old.files[n]){if(!exists)continue;throw new IOException("Changed during setup: "+n);}
                if(exists && actual==want)continue;
                CreatedParent(back,workDirs);Common.Anchors(dest);File.Move(dest,back);
                if(Common.Hash(back)!=actual){if(!File.Exists(dest))File.Move(back,dest);else recovered=false;throw new IOException("File changed during setup: "+n);}
                tempFiles.Add(back);
            } else back=null;
            rollback.Add(Tuple.Create(dest,back,want));
            if(exists){CreatedParent(dest,created);Common.Anchors(dest);File.Move(Common.Join(next,n),dest);}
          }
          attached=NativeSetup.Attach(target,game);
          var stamp=new Installed{product=Ownership.Id,version=ReleaseInfo.Version,files=files,game=game};
          string receipt=Path.Combine(target,Common.Stamp),candidate=Path.Combine(stage,"new-receipt.json");File.WriteAllText(candidate,Common.Json.Serialize(stamp),new UTF8Encoding(false));tempFiles.Add(candidate);
          Common.Anchors(receipt);string prev=null;if(File.Exists(receipt)){prev=Path.Combine(prior,"old-receipt.json");File.Move(receipt,prev);tempFiles.Add(prev);}
          rollback.Add(Tuple.Create(receipt,prev,Common.Hash(candidate)));File.Move(candidate,receipt);commit=true;return target;
        } catch {
          if(attached)try{NativeSetup.Recover(target,game);}catch{recovered=false;}
          foreach(var op in rollback.AsEnumerable().Reverse())try{
            Common.Anchors(op.Item1);
            if(File.Exists(op.Item1)){if(op.Item3==null||Common.Hash(op.Item1)!=op.Item3){recovered=false;continue;}File.Delete(op.Item1);}
            if(op.Item2!=null&&File.Exists(op.Item2))File.Move(op.Item2,op.Item1);
          }catch{recovered=false;}
          if(recovered)EmptyDirs(created);else throw new IOException("Setup stopped. No modified files were overwritten. Rollback files were retained for recovery at "+stage);throw;
        } finally {
          if(commit||recovered){foreach(var f in tempFiles){Common.Anchors(f);if(File.Exists(f))File.Delete(f);}EmptyDirs(workDirs);}
        }
        }
    }
}
internal sealed class SetupForm:Form {
    readonly TextBox game=new TextBox();readonly Label state=new Label();readonly FlowLayoutPanel buttons=new FlowLayoutPanel();
    readonly ProgressBar runtimeProgress=new ProgressBar{Name="runtimeDownload",AccessibleName="Python runtime download progress",Dock=DockStyle.Fill,Visible=false};
    readonly Button install,remove,recover,choose,backups;readonly ToolTip hints=new ToolTip();bool busy=false;readonly string root;
    internal SetupForm():this(Common.DefaultRoot,null){}
    internal SetupForm(string rootPath,string fixtureGame){
        root=Common.Target(rootPath);Text=Common.Product+" Setup";Font=new Font("Segoe UI",10);StartPosition=FormStartPosition.CenterScreen;ClientSize=new Size(675,345);MinimumSize=SizeFromClientSize(ClientSize);AutoScaleMode=AutoScaleMode.Dpi;
        var l=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=1,RowCount=6,Padding=new Padding(22)};foreach(int n in new[]{54,58,39,52,0,24})l.RowStyles.Add(new RowStyle(n==0?SizeType.Percent:SizeType.Absolute,n==0?100:n));Controls.Add(l);
        l.Controls.Add(new Label{Text="Install "+Common.Product,Dock=DockStyle.Fill,Font=new Font("Segoe UI Semibold",21,FontStyle.Bold)},0,0);
        l.Controls.Add(new Label{Text="Install once. Start HOOD from Steam and manage modules inside the game. This installer does not contain any mods.",Dock=DockStyle.Fill},0,1);
        var path=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=2};path.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100));path.ColumnStyles.Add(new ColumnStyle(SizeType.Absolute,132));l.Controls.Add(path,0,2);
        game.Name="gamePath";game.AccessibleName="Installed Steam HOOD folder";game.Dock=DockStyle.Fill;game.ReadOnly=true;path.Controls.Add(game,0,0);
        choose=new Button{Name="locate",Text="Locate HOOD…",AccessibleName="Locate installed Steam HOOD",Dock=DockStyle.Fill};path.Controls.Add(choose,1,0);
        buttons.Dock=DockStyle.Fill;l.Controls.Add(buttons,0,3);
        install=Make("Install / Update","install");install.BackColor=Color.FromArgb(22,100,77);install.ForeColor=Color.White;install.FlatStyle=FlatStyle.Flat;remove=Make("Uninstall…","remove");recover=Make("Recover original…","recover");backups=Make("Backups…","backups");
        remove.AccessibleDescription="Disable the startup hook and remove the verified loader files. Keep mods, saves and backups.";
        recover.AccessibleDescription="Disable only the startup hook to recover the original game. Use this if HOOD cannot start or uninstall cannot verify the loader.";
        backups.AccessibleDescription="View, create or restore local save backups, even if HOOD Mod Loader is not installed.";
        foreach(var button in new[]{remove,recover,backups})hints.SetToolTip(button,button.AccessibleDescription);
        FormClosed+=(s,e)=>hints.Dispose();
        var statusArea=new TableLayoutPanel{Dock=DockStyle.Fill,ColumnCount=1,RowCount=2,Margin=new Padding(0)};
        statusArea.RowStyles.Add(new RowStyle(SizeType.Percent,100));statusArea.RowStyles.Add(new RowStyle(SizeType.Absolute,0));
        state.Name="setupStatus";state.Dock=DockStyle.Fill;state.ForeColor=Color.FromArgb(36,76,66);
        statusArea.Controls.Add(state,0,0);statusArea.Controls.Add(runtimeProgress,0,1);l.Controls.Add(statusArea,0,4);
        Action<bool> showProgress=show=>{statusArea.RowStyles[1].Height=show?20:0;runtimeProgress.Visible=show;};
        l.Controls.Add(new Label{Text=ReleaseInfo.ExternalRuntime
            ?"Internet is needed only to download the private runtime when no verified local copy exists."
            :"No changes to the original game binaries  •  No system Python required",Dock=DockStyle.Fill,AutoEllipsis=true},0,5);
        string detected=fixtureGame;
        if(detected==null){try{var old=Ownership.Read(root);detected=old==null?null:old.game;}catch(IOException){}catch(InvalidOperationException){}catch(ArgumentException){}}
        if(detected==null)try{detected=NativeSetup.Detect();}catch(Exception){}
        game.Text=detected??"";state.Text=game.Text.Length==0?"Choose the installed Steam HOOD folder.":"Ready to install version "+ReleaseInfo.Version+".";
        choose.Click+=(s,e)=>{using(var d=new FolderBrowserDialog{Description="Choose Steam's steamapps/common/HOOD folder.",ShowNewFolderButton=false}){
            if(d.ShowDialog(this)!=DialogResult.OK)return;try{game.Text=NativeSetup.Registered(d.SelectedPath);state.Text="Steam HOOD found.";}catch(Exception error){ShowError(error.Message);}}};
        game.TextChanged+=(s,e)=>Buttons();
        install.Click+=async(s,e)=>{if(busy)return;string path2=game.Text;busy=true;Buttons();state.Text="Verifying HOOD and preparing the private runtime…";
            bool reporting=true;runtimeProgress.Value=0;
            IProgress<int> progress=new Progress<int>(value=>{
                if(!reporting)return;
                showProgress(value>=0);
                if(value>=0){runtimeProgress.Value=value;state.Text="Downloading the official Python runtime… "+value+"%";}
                else state.Text="Verifying the Python runtime and installing the startup hook…";
            });
            try{await Task.Run(()=>InstallCore.InstallWithProgress(root,path2,progress.Report));state.Text="Installed. Start HOOD with Play in Steam. Put independent mod ZIPs in the game's mods folder.";}
            catch(UnauthorizedAccessException){reporting=false;showProgress(false);ShowError("Windows did not allow setup to write here. No permissions were changed. Use Steam to move HOOD to a library writable by your account, then retry.");}
            catch(Exception x){reporting=false;showProgress(false);ShowError(x.Message);}finally{reporting=false;showProgress(false);busy=false;Buttons();}};
        remove.Click+=async(s,e)=>{if(busy || !Confirm("Remove verified files from HOOD Mod Loader? Downloaded mods, saves and backups will stay."))return;
            string path2=game.Text;busy=true;Buttons();try{await Task.Run(()=>NativeSetup.Uninstall(root,path2));state.Text="Uninstalled. Start the original HOOD from Steam. Downloaded mods and backups were kept.";}catch(Exception x){ShowError(x.Message);}finally{busy=false;Buttons();}};
        recover.Click+=async(s,e)=>{if(busy || !Confirm("Recover the original game by disabling only the verified HOOD Mod Loader startup hook? This does not remove saves, backups, mods or the runtime."))return;
            string path2=game.Text;busy=true;Buttons();try{bool changed=await Task.Run(()=>NativeSetup.Recover(root,path2));state.Text=changed?"Startup hook removed. Start the original HOOD from Steam.":"No startup hook was present.";}catch(Exception x){ShowError(x.Message);}finally{busy=false;Buttons();}};
        backups.Click+=(s,e)=>{try{using(var form=new BackupForm(root))form.ShowDialog(this);}catch(Exception x){ShowError(x.Message);}};
        FormClosing+=(s,e)=>{if(busy)e.Cancel=true;};AcceptButton=install;Buttons();
    }
    bool Confirm(string value){return MessageBox.Show(this,value,Common.Product+" Setup",MessageBoxButtons.YesNo,MessageBoxIcon.Question,MessageBoxDefaultButton.Button2)==DialogResult.Yes;}
    Button Make(string t,string id){var b=new Button{Name=id,AccessibleName=t,Text=t,AutoSize=true,MinimumSize=new Size(100,35),Padding=new Padding(7,2,7,2),Margin=new Padding(0,4,8,4)};buttons.Controls.Add(b);return b;}
    void Buttons(){bool owned=false;try{owned=Ownership.Read(root)!=null;}catch{}choose.Enabled=backups.Enabled=!busy;install.Enabled=recover.Enabled=!busy&&game.Text.Length!=0;remove.Enabled=!busy&&owned;}
    void ShowError(string s){state.Text=s;MessageBox.Show(this,s,Common.Product+" Setup",MessageBoxButtons.OK,MessageBoxIcon.Warning);}
}
internal static class SetupProgram { [STAThread] static void Main(){System.Threading.Thread.CurrentThread.CurrentUICulture=System.Globalization.CultureInfo.GetCultureInfo("en-US");Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);Application.Run(new SetupForm());} }
}
