"""HOOD Loader — private local runtime, public manifest-v1 module SDK."""
import argparse,contextlib,hashlib,json,os,re,subprocess,sys,tempfile,uuid,zipfile
from pathlib import Path
import direct,menu,shared,discovery,inbox
import engine as e, guard as g, schema as s, packages, migration
from engine import req,digest,canon,sha
from local_paths import require_local
ROOT=g.ROOT
CORE_PIN="ea65fe3647b240ee3d714d336a3ddc4121518c767eabf320ad8bfa6725a5571c"
def integrity():
    contract=ROOT/"core/integrity.json";s.plain(contract);req(sha(contract)==CORE_PIN,"Loader integrity manifest changed")
    for n,h in json.loads(contract.read_bytes()).items():
        p=ROOT/n;g.check_anchor(p);req(sha(p)==h,"Loader component changed: "+n)
    expected=set(json.loads(contract.read_bytes()))
    actual={p.relative_to(ROOT).as_posix() for p in (ROOT/"core/recipes").iterdir()};req(actual=={x for x in expected if x.startswith("core/recipes/")},"Unrecognized platform recipe")
    return CORE_PIN
def selection(profile):
    req(re.fullmatch(s.ID,profile) and len(profile)<=40,"Invalid profile name");folder=g.safe(g.DATA/"profiles"/profile)
    return folder,g.read(folder/"enabled.json",[])
def snapshot():
    found,errors=packages.registry()
    for error in errors:print("Rejected module: "+error,file=sys.stderr)
    return found
def assemble(found,roots,trust):
    version=integrity();order=s.resolve(found,roots,trust)
    import carrier
    carrier.checked({"format":carrier.FORMAT,"schema":1,"modules":[{"module_id":m["id"],"version":m["version"]} for m in order]})
    stock=e.Pack(g.STEAM/"HOOD.pck")
    compatibility_base=e.multiplayer_base(order,version,s.GAME_VERSION)
    data,foot=e.render(ROOT,stock,order,{"hood_loader/"+n:(ROOT/"core"/n).read_bytes() for n in e.OVERLAY_ASSETS},compatibility_base)
    graph={"schema":1,"build":e.BUILD,"platform":version,"modules":[[m["id"],m["version"],m["_digest"]] for m in order]}
    rid=digest(canon(graph));cache=g.safe(g.DATA/"cache");cache.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        p=Path(tmp)/"overlay.zip";e.write_zip(p,data);h=sha(p);dest=g.safe(cache/(rid+".zip"))
        if dest.exists():req(sha(dest)==h,"Existing generated overlay damaged; no automatic overwrite")
        else:p.rename(dest)
    return graph,rid,dest,h,json.loads(data["hood_loader/session.json"])["native"]
def compatible(folder,rid):
    lock=g.read(folder/"save-lock.json");save=g.safe(folder/"roaming/HoodPublicSolo")
    if lock is None and save.exists():req(not any(save.iterdir()),"Untracked user data: choose a fresh profile")
    if lock is not None:req(lock.get("resolution")==rid,"Profile is locked to a different mod set/version/build; restore it or choose a fresh --profile")
def bundle_profile(args,mode,found):
    folder,roots=selection(args.profile);trust=g.read(g.DATA/"trust.json",{})
    if mode in ("enable","disable"):
        mid=args.module;req(mid in found or mode=="disable","Module not discovered: "+str(mid))
        if mode=="enable":roots=sorted(set([*roots,mid]))
        else:req(mid in roots,"Not an enabled root module (dependencies are automatic)");roots=[n for n in roots if n!=mid]
    g.verify_steam();graph,rid,pack,h,targets=assemble(found,roots,trust)
    if mode in ("migrate","import"):compatible(folder,rid)
    if mode=="disable":req(args.module not in [r[0] for r in graph["modules"]],"Still required by another enabled module")
    if mode in ("enable","disable"):g.atomic(folder/"enabled.json",canon(roots))
    if mode in ("enable","disable","compose"):print("Resolution",rid,"modules",[m[0] for m in graph["modules"]]);return
    if mode=="migrate":
        req(args.legacy_profile,"Select --legacy-profile PATH to a .26 managed profile")
        migration.old_profile(args.legacy_profile,folder,graph,rid,args.slot);return
    if mode=="import":
        req(args.source_profile and args.source_profile!=args.profile,"Select another managed source profile")
        src,_=selection(args.source_profile);src_lock=g.read(src/"save-lock.json");req(src_lock and src_lock["resolution"]==rid,"Untracked or incompatible source profile")
        srcdir=g.safe(src/"roaming/HoodPublicSolo/saves");g.tree(srcdir)
        req(args.slot in (1,2,3,4),"Select slot 1–4")
        source=g.safe(srcdir/f"slot_{args.slot}.json");req(source.is_file() and not source.with_suffix(".json.tmp").exists() and source.stat().st_size<=64*1024**2,"Missing, busy or oversized save")
        data=source.read_bytes();obj=json.loads(data);req(isinstance(obj,dict) and obj.get("version")==1 and all(isinstance(obj.get(k),dict) for k in ("household","players")) and sha(source)==digest(data),"Invalid or changing native slot")
        dest=g.safe(folder/"roaming/HoodPublicSolo/saves");req(not dest.exists() or not any(dest.iterdir()),"Import target is not empty")
        g.atomic(folder/"save-lock.json",canon({"resolution":rid,"graph":graph}));g.atomic(dest/"slot_1.json",data);print("Copied snapshot to a new managed slot");return
    return launch(args,mode,folder,graph,rid,pack,h,targets,roots,found)
def launch(args,mode,folder,graph,rid,pack,h,targets,roots,found):
    g.quiet();is_direct=args.install_mode in ("direct","steam-client");extra=direct.stock_inventory() if is_direct else None
    if is_direct:runtime=direct.check();exe=g.STEAM/"HOOD.exe"
    else:
        g.inventory();g.verify_files(g.GAME);runtime=g.GAME;exe=runtime/"HOOD.exe"
    conf=None if is_direct else g.safe(runtime/"override.cfg");req(conf is None or conf.read_bytes()==g.cfg(),"Missing protected configuration")
    session=g.session(args.confirm_sync_settled,mode=="inspect")
    test=mode!="play"
    if args.cold_case or args.cold_phase:
        req(mode=="verify-world" and re.fullmatch(r"[a-z0-9][a-z0-9-]{7,47}",args.cold_case or "") and args.cold_phase in ("seed","reload","migrate"),"Invalid test-only cold case")
        case=g.safe(g.DATA/"qa"/args.cold_case)
        if args.cold_phase in ("seed","migrate"):req(not case.exists(),"Cold seed/migration must use a new QA case")
        else:
            marker=g.read(case/"seed.json");req(marker=={"profile":args.profile,"resolution":rid},"Cold case lacks a successful compatible seed")
    else:case=g.safe(g.DATA/("qa" if test else "sessions")/uuid.uuid4().hex)
    case.mkdir(parents=True,exist_ok=True);g.tree(case);env=g.environment(case)
    if args.cold_phase=="migrate":
        origin,source_hash,raw=migration.qa_origin(args,graph)
        slot=g.safe(case/"roaming/HoodPublicSolo/saves/slot_1.json");req(not slot.exists(),"Migration target is occupied")
        g.atomic(slot,raw);req(sha(slot)==source_hash,"QA snapshot copy mismatch")
        env.update(HOOD_LOADER_ORIGIN_CASE=origin,HOOD_LOADER_ORIGIN_SLOT_SHA256=source_hash)
        g.atomic(case/"migration.json",canon({"source_case":origin,"slot_sha256":source_hash,"resolution":rid}))
    slot_session=None
    if mode=="play" or getattr(args,"ux_case",None):
        req(mode=="play" or (mode=="verify-world" and args.ux_phase and not args.cold_phase),"Invalid shared-slot test")
        slot_session=shared.prepare(case,graph,args.ux_case)
        slot_session["names"]={mid:m["name"] for mid,m in found.items()}
        for risk in slot_session["risk"].values():risk["names"]=[slot_session["names"].get(mid,mid) for mid in risk["missing"]]
        g.atomic(case/"slot-session.json",canon(slot_session))
        env.update(HOOD_NATIVE_LEGACY="1" if slot_session.get("legacy") else "",HOOD_SLOT_SESSION=slot_session["id"],HOOD_NATIVE_SLOTS=str(slot_session["source"]).replace("\\","/"),HOOD_LOADER_UX_PHASE=args.ux_phase or "")
    env["HOOD_QA_RENDER"]="1" if args.qa_render else "0"
    env.update(HOOD_LOADER_OVERLAY=str(pack),HOOD_LOADER_HASH=h,HOOD_LOADER_PROFILE=args.profile,HOOD_LOADER_RESOLUTION=rid,HOOD_LOADER_MODE=mode,HOOD_LOADER_CASE=str(case),HOOD_LOADER_PHASE=args.cold_phase or "",HOOD_LOADER_TARGETS="|".join("res://"+x for x in targets))
    menu.write_state(case,args.profile,rid,graph,roots,found,env)
    env.update(HOOD_QA_RENDER="1" if args.qa_render else "0",HOOD_QA_MENU_SECOND="1" if getattr(args,"menu_second",False) else "0",HOOD_QA_MODULE=args.qa_module or "")
    phase="-"+args.cold_phase if args.cold_phase else ""
    log=g.safe(case/("engine"+phase+".log"));console=g.safe(case/("console"+phase+".log"))
    cmd=[str(exe)]+["--log-file",str(log)]
    env.update(HOOD_LOADER_INSTALL_MODE="direct" if is_direct else "isolated",HOOD_LOADER_STOCK=str(g.STEAM/"HOOD.pck"),HOOD_LOADER_STOCK_SHA=e.FILES["HOOD.pck"])
    g.atomic(case/("launch"+phase+".json"),canon({"exe":str(exe),"cwd":str(g.STEAM if is_direct else runtime),"transport":args.install_mode,"stock":e.FILES,"resolution":rid,"sidecar":"exclusive-early-release" if is_direct else "private-locked","foreign_override":extra,"case":str(case)}))
    if test:
        req(not args.qa_render or mode in ("verify-menu","verify-world"),"Rendering only available in isolated QA")
        cmd+=(["--windowed","--resolution",args.qa_size] if args.qa_render else ["--headless"])+["--rendering-method","gl_compatibility","--audio-driver","Dummy"]
    if mode=="inspect" and session is not None:cmd+=["--quit-after","50"]
    if test and mode!="verify-menu" and not args.ux_case:cmd+=["--","--solo"]+([] if args.cold_phase in ("migrate","reload") else ["--no-save"])
    print("CASE",case,flush=True)
    if not is_direct:g.atomic(conf,g.cfg(True))
    try:
        g.tree(case);g.quiet();req(g.session(args.confirm_sync_settled,mode=="inspect")==session,"Steam session changed")
        if args.install_mode=="steam-client":
            req(mode=="play" and not args.ux_case,"Steam-client dispatch is only for an explicitly requested player session");code=__import__("steamlaunch").run(env,case,console,log)
        elif is_direct:code=direct.run(cmd,env,console,case,220 if test else None)
        else:
            with console.open("wb") as f:
                with subprocess.Popen(cmd,cwd=runtime,env=env,stdout=f,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW) as p:code=menu.wait(p,case,220 if test else None)
    finally:
        if not is_direct:g.atomic(conf,g.cfg())
    if is_direct:req(direct.stock_inventory()==extra,"Stock sidecars changed during play")
    else:g.verify_files(g.GAME)
    logs=console.read_text(errors="replace")
    for line in logs.splitlines():
        if line.startswith(("[HoodLoader]","[HoodLoaderQA]")):print(line)
    if slot_session and "[HoodLoader] NATIVE BOOT entitled=true" in logs:shared.finish(case,g.read(case/"slot-session.json"))
    if mode=="play":
        if code==42:
            req("[HoodLoader] NATIVE BOOT entitled=true" in logs and "[HoodLoader] MODS RESTART approved by host" in logs,"Unapproved early exit")
            menu.complete(case,folder);return 42
        req(code==0,"Game exited with code "+str(code));return
    req("[HoodLoader] MOUNTED "+h in logs and "[HoodLoader] EFFECTIVE" in logs and "SCRIPT ERROR" not in logs and "Parse Error" not in logs,"Effective resource verification failed: "+str(log))
    if mode=="inspect":
        denied=code==23 and "[HoodLoader] NATIVE BOOT entitled=false" in logs and ("verify access" in logs or "verificar el acceso" in logs)
        req(denied or (code==0 and "[HoodLoader] NATIVE BOOT entitled=true" in logs),"Missing native boot/entitlement evidence (exit "+str(code)+")")
        print("Inspect passed; gameplay not certified.");return
    if mode=="verify-menu":
        if getattr(args,"menu_second",False):
            req(code==0 and "[HoodLoader] NATIVE BOOT entitled=true" in logs and "[HoodLoader] MODS RESTART VERIFIED" in logs,"No post-restart native receipt");return
        req(code==42 and "[HoodLoader] MODS MENU PASS" in logs and "[HoodLoader] MODS RESTART approved by host" in logs,"Missing first-level menu/approved restart witness")
        menu.complete(case,folder);return 42
    req(code==0 and "[HoodLoader] NATIVE BOOT entitled=true" in logs and "[HoodLoaderQA] RESULT 0" in logs and "[HoodLoaderQA] FAIL" not in logs,"No positive authorized gameplay receipt")
    if args.cold_phase=="seed":g.atomic(case/"seed.json",canon({"profile":args.profile,"resolution":rid}))
def main(argv=None):
    cli=argparse.ArgumentParser();cli.add_argument("action",choices=("list","install","status","trust","enable","disable","compose","inspect","play","verify-world","verify-menu","preview-menu","apply-menu","vanilla","verify-vanilla","recover","import","migrate","uninstall","install-package","remove-package","restore-package"))
    cli.add_argument("module",nargs="?");cli.add_argument("--profile",default="default");cli.add_argument("--digest");cli.add_argument("--game-dir");cli.add_argument("--bundle",type=Path)
    cli.add_argument("--confirm-sync-settled","--confirm-cloud-off",dest="confirm_sync_settled",action="store_true");cli.add_argument("--source-profile");cli.add_argument("--slot",type=int,default=1);cli.add_argument("--cold-case");cli.add_argument("--cold-phase",choices=("seed","reload","migrate"));cli.add_argument("--legacy-profile",type=Path);cli.add_argument("--qa-slot",type=Path);cli.add_argument("--qa-receipt",type=Path);cli.add_argument("--qa-receipt-sha")
    cli.add_argument("--qa-module");cli.add_argument("--ux-case");cli.add_argument("--ux-phase",choices=("add","cancel","continue","vanilla"));cli.add_argument("--qa-render",action="store_true");cli.add_argument("--qa-size",choices=("1280x720","1440x900"),default="1280x720")
    cli.add_argument("--install-mode",choices=("direct","isolated","steam-client"),default="direct");args=cli.parse_args(argv);action=args.action
    if args.game_dir and action=="recover":
        # An owned interrupted lease must remain recoverable even if the stock
        # executable/manifest is now missing. Do not skip the local path gate.
        g.STEAM=require_local(args.game_dir)
        g.check_anchor(g.STEAM)
    elif args.game_dir:discovery.locate(args.game_dir)
    elif action not in ("list","trust","install-package","remove-package","restore-package","status"):discovery.locate()
    integrity();found=snapshot()
    if action=="list":
        for mid,m in sorted(found.items()):print(mid,m["version"],m["_digest"],m["name"])
        return
    with g.lock():
        g.quiet()
        if action=="install":
            (direct.install if args.install_mode=="direct" else g.install)()
            inbox.catalog();inbox.sync()
            print("Installed one verified runtime; new module packages are disabled and untrusted.");return
        if action=="install-package":req(args.bundle,"Provide --bundle FILE.zip");packages.install(args.bundle);return
        if action=="remove-package":packages.remove(args.module);return
        if action=="restore-package":packages.restore(args.module,args.digest);return
        if action in ("apply-menu","preview-menu"):raise ValueError("Use the native MODS screen; no external confirmation is needed")
        if action in ("vanilla","verify-vanilla"):direct.vanilla(action=="verify-vanilla",args.confirm_sync_settled);return
        if action=="uninstall":(direct.uninstall if args.install_mode=="direct" else g.uninstall)();return
        if action=="recover":
            if args.install_mode=="direct":direct.recover();return
            g.inventory(True);g.verify_files(g.GAME);c=g.safe(g.GAME/"override.cfg");req(c.is_file(),"Missing managed config");g.atomic(c,g.cfg());print("Restored managed lock");return
        if action=="trust":
            req(args.module in found and args.digest==found[args.module]["_digest"],"Supply the current complete fingerprint after reviewing all package contents")
            trust=g.read(g.DATA/"trust.json",{});trust[args.module]=args.digest;g.atomic(g.DATA/"trust.json",canon(trust));print("Trusted only the specified content");return
        if action=="status":
            folder,roots=selection(args.profile);print("Profile:",args.profile,"roots:",roots,"save lock:",g.read(folder/"save-lock.json"));return
        if action=="play":
            for restart in range(30):
                inbox.sync();found=snapshot();folder,roots=selection(args.profile);clean,removed=inbox.evaluate(found,roots,g.read(g.DATA/"trust.json",{}))
                if clean!=roots:g.atomic(folder/"enabled.json",canon(clean))
                if bundle_profile(args,action,found)!=42:return
            raise ValueError("Restart limit reached; reopen normally")
        result=bundle_profile(args,action,found)
        if action=="verify-menu" and result==42:
            args.menu_second=True
            bundle_profile(args,action,snapshot())
if __name__=="__main__":
    try:main()
    except (ValueError,RuntimeError,KeyError,IndexError,TypeError,AssertionError,UnicodeError,OSError,zipfile.BadZipFile,subprocess.TimeoutExpired) as err:print("Stopped:",err,file=sys.stderr);sys.exit(2)

