"""Opaque native slot exchange. No JSON gameplay inspection; bytes and module fingerprints only."""
import ctypes,datetime,hashlib,json,os,re,shutil,tempfile,uuid
from pathlib import Path
import guard as g,carrier
from engine import canon,digest,req,sha
SLOTS=range(1,5);MAX=64*1024*1024
def context(nonce=None,create=False):
    if nonce:
        req(isinstance(nonce,str) and re.fullmatch(r"[a-z0-9][a-z0-9-]{7,55}",nonce),"Invalid QA case")
        root=g.safe(g.DATA/"qa-shared"/nonce);mark=root/"fixture.json"
        if create and not root.exists():
            root.mkdir(parents=True);g.atomic(mark,canon({"schema":1,"nonce":nonce}));(root/"stock/roaming/Godot/app_userdata/HOOD/saves").mkdir(parents=True)
        req(g.read(mark)=={"schema":1,"nonce":nonce},"Unknown dedicated QA fixture");source=root/"stock/roaming/Godot/app_userdata/HOOD/saves"
    else:
        root=g.safe(g.DATA/"shared-slots");root.mkdir(exist_ok=True)
        source=Path(os.environ["APPDATA"])/"Godot/app_userdata/HOOD/saves"
    g.check_anchor(source);return root,source
def native(source,i):req(i in SLOTS,"Invalid slot");p=source/f"slot_{i}.json";g.check_anchor(p);return p
def stable(path):
    g.check_anchor(path)
    req(not os.path.lexists(path.with_suffix(".json.tmp")),"Native slot has an in-progress save; finish syncing and close HOOD")
    if not path.exists():return None
    st=path.stat();req(path.is_file() and 0<st.st_size<=MAX,"Unsupported slot size")
    raw=path.read_bytes();req(len(raw)==st.st_size and digest(raw)==sha(path) and path.stat().st_mtime_ns==st.st_mtime_ns,"Slot changed while being copied");return raw
def fingerprint(raw):return digest(raw) if raw is not None else None
def archive(root,i,raw,rows,reason):
    if raw is None:return None
    h=digest(raw);folder=g.safe(root/"blobs");folder.mkdir(exist_ok=True);p=folder/(h+".bin")
    if not p.exists():g.atomic(p,raw)
    req(sha(p)==h,"Backup verification failed; no load or write authorized")
    key=uuid.uuid4().hex;record=root/"backups"/(key+".json");g.atomic(record,canon({"slot":i,"sha":h,"modules":rows,"reason":reason,"utc":__import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat()}));req(g.read(record)["sha"]==h,"Backup receipt did not verify");return key
def backup_details(root,key,verify=True):
    """Resolve an actual restore receipt and its content-addressed payload."""
    req(isinstance(key,str) and re.fullmatch("[a-f0-9]{32}",key),"Unknown backup")
    record_path=g.safe(root/"backups"/(key+".json"));record=g.read(record_path)
    req(isinstance(record,dict) and type(record.get("slot")) is int and record["slot"] in SLOTS
        and isinstance(record.get("sha"),str) and re.fullmatch("[a-f0-9]{64}",record["sha"])
        and isinstance(record.get("utc"),str) and isinstance(record.get("reason"),str),"Invalid backup entry")
    blob=g.safe(root/"blobs"/(record["sha"]+".bin"))
    if verify:
        req(blob.is_file() and 0<blob.stat().st_size<=MAX and sha(blob)==record["sha"],"Backup verification failed; no load or write authorized")
    try:
        stamp=datetime.datetime.fromisoformat(record["utc"])
        local_time=stamp.astimezone().isoformat(sep=" ",timespec="minutes")[:16] if stamp.utcoffset() is not None else ""
    except (ValueError,OSError,OverflowError):
        local_time=""  # An older receipt is not invalidated by a display-only field.
    return {"id":key,"slot":record["slot"],"sha":record["sha"],"utc":record["utc"],
            "reason":record["reason"],"manual":record["reason"]=="manual","path":str(blob),"local_time":local_time,
            "location":str(blob.parent),"filename":blob.name,"record_path":str(record_path)}

def automatic_backup(root,i,raw,rows,reason):
    h=digest(raw);pointer=root/"provenance"/f"auto-{i}.json"
    previous=g.read(pointer,{})
    if previous.get("sha")==h and previous.get("reason")==reason:
        try:
            info=backup_details(root,previous.get("id"))
            if info["slot"]==i and info["sha"]==h and info["reason"]==reason:return info
        except (ValueError,OSError):
            pass
    key=archive(root,i,raw,rows,reason)
    info=backup_details(root,key)
    req(info["slot"]==i and info["sha"]==h and info["reason"]==reason,"Backup receipt does not match the native slot")
    g.atomic(pointer,canon({"id":key,"sha":h,"reason":reason}))
    return info

def earlier_header(root,previous):
    """Require positive evidence, not a guess based on the current absence or the previous graph."""
    h=previous.get("header_seen_sha")
    if isinstance(h,str) and re.fullmatch("[a-f0-9]{64}",h):return h
    h=previous.get("sha")
    if not isinstance(h,str) or not re.fullmatch("[a-f0-9]{64}",h):return None
    # For older provenance, only the digest-bound bytes can prove that a header existed.
    try:
        raw=stable(g.safe(root/"blobs"/(h+".bin")))
    except (ValueError,OSError):
        return None
    return h if fingerprint(raw)==h and carrier.scan(raw)[0]=="known" else None

def slot_display(status,prior,rows,warnings):
    """Summarize only a verifiable header; never infer vanilla from its absence."""
    if status!="known":return {"count":None,"missing":0,"different":False}
    active={r[0] for r in rows};saved=dict(prior)
    return {"count":len(saved),"missing":len(saved.keys()-active),
            "different":any(w.get("module_version")==saved.get(w["id"]) and w["id"] in saved for w in warnings)}

def slot_risk(root,i,raw,status,prior,rows,warnings):
    path=root/"provenance"/f"{i}.json";previous=g.read(path,{})
    h=digest(raw);seen=earlier_header(root,previous) if status=="absent" else previous.get("header_seen_sha")
    if status=="known" and seen!=h:
        # Persist an observation, including a valid explicitly empty roster.
        g.atomic(path,canon({**previous,"header_seen_sha":h}))
    history_lost=status=="absent" and bool(seen)
    unknown=history_lost or status in {"protected","unreadable"}
    first=(status=="absent" and not history_lost) or (status=="known" and bool(rows) and not prior)
    missing=[row[0] for row in prior if row[0] not in {r[0] for r in rows}]
    reason=("missing-modules" if missing else "lost-module-history" if history_lost else
        "unknown-provenance" if unknown else "first-use" if first and status=="absent" else
        "first-modded-use" if first else "authored-version-difference" if warnings else None)
    info=automatic_backup(root,i,raw,prior,reason) if reason else None
    return {"missing":missing,"names":[(previous.get("names",{}) if previous.get("sha")==h else {}).get(mid,mid) for mid in missing],
            "unknown":unknown,"history_lost":history_lost,"header_status":status,"backup":info["id"] if info else None,
            "backup_info":info,"first":first,"version_warnings":warnings,"display":slot_display(status,prior,rows,warnings)}

def header_proof(root,i,raw,old=None):
    if carrier.scan(raw)[0]=="known":return digest(raw)
    if carrier.scan(old)[0]=="known":return digest(old)
    return earlier_header(root,g.read(root/"provenance"/f"{i}.json",{}))

def known(root,i,h):
    prev=g.read(root/"provenance"/f"{i}.json",{})
    return (prev.get("modules",[]) if prev.get("sha")==h else []),bool(prev and prev.get("sha")!=h)
def mismatch_rows(prior,rows,found):
    if not found:return []
    import schema
    result=[]
    for mid in sorted({x[0] for x in [*prior,*rows]}):
        module=found.get(mid)
        if module is None:continue  # Missing, no local author's claim to infer.
        info=schema.version_info(module)
        if info["relation"]!="exact":result.append({"id":mid,"name":module["name"],"module_version":module.get("version"),**info})
    return result

def prepare(case,graph,nonce=None,found=None):
    root,source=context(nonce);rows=graph["modules"]; dest=g.safe(case/"roaming/HoodPublicSolo/saves");dest.mkdir(exist_ok=True,parents=True)
    req(not any(dest.iterdir()),"Shared session requires a fresh private workspace")
    legacy=source/"household.json";g.check_anchor(legacy)
    legacy_raw=stable(legacy) if legacy.exists() and not native(source,1).exists() else None
    legacy_h=fingerprint(legacy_raw)
    if legacy_raw is not None:
        archive(root,1,legacy_raw,[],"before-native-legacy-conversion")
        g.atomic(dest/"household.json",legacy_raw)
    recover_transaction(root,source);reconcile(root,source)
    session=uuid.uuid4().hex;receipt={"id":session,"original":{},"risk":{},"modules":rows,"case":str(case),"nonce":nonce,"active_version_warnings":mismatch_rows([],rows,found),"declared_version_warnings":mismatch_rows([],[(mid,) for mid in (found or {})],found)}
    for i in SLOTS:
        p=native(source,i);raw=stable(p);h=fingerprint(raw);status,prior=carrier.scan(raw)
        receipt["original"][str(i)]=h
        if raw is not None:
            risk=slot_risk(root,i,raw,status,prior,rows,mismatch_rows(prior,[],found))
            receipt["risk"][str(i)]=risk
            req(not risk["backup"] or fingerprint(stable(p))==h,"Native slot changed during backup; no load authorized")
        else:
            # An observed empty slot separates save lineages. Keep the vault, not old warnings.
            index=root/"provenance"/f"{i}.json"
            if g.read(index):g.atomic(index,canon({}))
    receipt["legacy"]=legacy_h;receipt["source"]=str(source);g.atomic(case/"slot-session.json",canon(receipt));g.atomic(root/"last-session.json",canon({"case":str(case),"id":session}));return receipt
def publish(root,source,i,raw,expected,rows,why):
    dst=native(source,i);old=stable(dst);req(fingerprint(old)==expected,"Native slot changed outside this session. New and old data retained; nothing overwritten.")
    _,prior=carrier.scan(old);archive(root,i,old,prior,"before-"+why)
    source.mkdir(parents=True,exist_ok=True);g.check_anchor(source)
    name=".hood-transaction-"+uuid.uuid4().hex;tmp=source/(name+".new");oldpath=source/(name+".old")
    if raw is None:raise ValueError("Native writeback requires a positive committed save; no silent deletion")
    try:
        with tmp.open("xb") as f:f.write(raw);f.flush();os.fsync(f.fileno())
        req(sha(tmp)==digest(raw),"Temporary write did not verify")
        if expected is None:os.rename(tmp,dst) # Windows fails on existing files, including a racing creator.
        else:
            import slot_tx
            st=dst.stat();journal=root/"restore-transaction.json"
            g.atomic(journal,canon({"slot":i,"old":oldpath.name,"identity":[st.st_dev,st.st_ino],"expected":expected,"new":digest(raw),"modules":rows}))
            try:slot_tx.swap(dst,tmp,oldpath,expected)
            finally:
                if not os.path.lexists(oldpath):g.safe(journal).unlink(missing_ok=True)
        req(sha(dst)==digest(raw),"Committed native slot failed readback")
        g.atomic(root/"provenance"/f"{i}.json",canon({"sha":digest(raw),"modules":rows,"used_mods":bool(rows),"operation":why,"header_seen_sha":header_proof(root,i,raw,old)}))
    finally:
        if tmp.is_file() and sha(tmp)==digest(raw):tmp.unlink()
def observe(case,receipt,force=False):
    root,source=context(receipt["nonce"]);committed=[]
    for i in SLOTS:
        try:marker=g.read(case/f"slot-write-{i}.json")
        except (ValueError,OSError):
            if force:raise
            continue
        if not marker or marker.get("session")!=receipt["id"] or marker.get("slot")!=i:continue
        h=marker.get("sha");req(type(h)==str and re.fullmatch("[0-9a-f]{64}",h),"Malformed native writer receipt")
        current=g.read(root/"provenance"/f"{i}.json",{})
        verified=current.get("sha")==h and current.get("modules")==receipt["modules"] and "header_seen_sha" in current
        view=case/f"slot-display-{i}.json"
        try:view_current=g.read(view,{}).get("sha")==h
        except (ValueError,OSError,AttributeError):view_current=False
        if verified and view_current:committed.append(i);continue
        # The native engine performs its own temp/rename. A partial newer write never borrows an old graph.
        try:raw=stable(native(source,i))
        except (ValueError,OSError):
            if verified:committed.append(i)
            elif force:raise
            continue
        if fingerprint(raw)!=h:
            if verified:committed.append(i)
            continue
        if not verified:
            g.atomic(root/"provenance"/f"{i}.json",canon({"sha":h,"modules":receipt["modules"],"used_mods":bool(receipt["modules"]),"names":receipt.get("names",{}),"operation":"native-save","header_seen_sha":header_proof(root,i,raw)}))
        committed.append(i)
        # Presentation only: a missing/stale record must not affect publication or continuation.
        try:
            status,prior=carrier.scan(raw)
            display=slot_display(status,prior,receipt["modules"],receipt.get("declared_version_warnings",[]))
            g.atomic(view,canon({"session":receipt["id"],"slot":i,"sha":h,"display":display}))
        except (ValueError,OSError,TypeError,KeyError):pass
    return committed
def promote_legacy(case,receipt):
    if not receipt.get("legacy") or g.read(case/"legacy-published.json"):return
    root,source=context(receipt["nonce"]);marker=g.read(case/"legacy-auth.json",{})
    if marker!={"session":receipt["id"]}:return
    req(fingerprint(stable(source/"household.json"))==receipt["legacy"] and not native(source,1).exists(),"Native household or destination changed; conversion not published")
    converted=stable(g.safe(case/"roaming/HoodPublicSolo/saves/slot_1.json"));req(converted,"Native converter did not produce a complete private slot")
    status,prior=carrier.scan(converted)
    relevant={r[0] for r in prior}
    warnings=[w for w in receipt.get("declared_version_warnings",[]) if w["id"] in relevant]
    h=digest(converted);risk=slot_risk(root,1,converted,status,prior,receipt["modules"],warnings)
    if not risk["backup"]:
        info=automatic_backup(root,1,converted,prior,"first-modded-use")
        risk.update(backup=info["id"],backup_info=info)
    publish(root,source,1,converted,None,prior,"native-legacy-copy")
    receipt["original"]["1"]=h;receipt["risk"]["1"]=risk
    g.atomic(case/"slot-session.json",canon(receipt));g.atomic(case/"legacy-published.json",canon({"session":receipt["id"],"sha":h}))
def reconcile(root,source):
    last=g.read(root/"last-session.json",{})
    if not last:return
    case=g.safe(Path(last["case"]));receipt=g.read(case/"slot-session.json",{})
    if receipt.get("id")==last.get("id") and receipt.get("source")==str(source):observe(case,receipt)
def finish(case,receipt):
    committed=observe(case,receipt,True);g.atomic(case/"slot-commit.json",canon({"session":receipt["id"],"committed":committed}));return committed
def create_backup(i,nonce=None):
    """Manually snapshot the native game's exact bytes, without touching the live slot."""
    root,source=context(nonce);p=native(source,i);raw=stable(p)
    req(raw is not None,"There is no save in that slot")
    _,rows=carrier.scan(raw);key=archive(root,i,raw,rows,"manual")
    req(fingerprint(stable(p))==fingerprint(raw),"Save changed while creating the backup; reopen the list")
    return key

def backups(nonce=None, *, unavailable=None):
    root,_=context(nonce);folder=g.safe(root/"backups");out=[];checked={}
    if folder.is_dir():
        for p in folder.glob("*.json"):
            try:
                row=backup_details(root,p.stem,verify=False)
                h=row["sha"]
                if h not in checked:
                    blob=Path(row["path"])
                    checked[h]=blob.is_file() and 0<blob.stat().st_size<=MAX and sha(blob)==h
                req(checked[h],"Backup data is missing or damaged")
            except (OSError, ValueError):
                if unavailable is not None:unavailable.append(p.name)
                continue
            out.append({**row,"label":f"Slot {row['slot']} | {row['utc'][:19]} UTC | {row['reason']}"})
    return sorted(out,key=lambda b:b["utc"],reverse=True)
def recover_transaction(root,source):
    journal=root/"restore-transaction.json";j=g.read(journal)
    if not j:return
    req(re.fullmatch(r"\.hood-transaction-[a-f0-9]{32}\.old",j["old"]),"Invalid restore journal")
    old=source/j["old"];dst=native(source,j["slot"])
    if os.path.lexists(old):
        import slot_tx
        raw=stable(old);req(fingerprint(raw)==j["expected"],"Unrecognized interrupted-transaction bytes")
        previous,_=known(root,j["slot"],j["expected"]);backup=archive(root,j["slot"],raw,previous,"recover-interrupted-restore")
        status,actual=slot_tx.recover_old(old,dst,j["expected"],j["identity"],j["new"])
        if status=="publication-completed" and "modules" in j:
            g.atomic(root/"provenance"/f"{j['slot']}.json",canon({"sha":actual,"modules":j["modules"],"used_mods":bool(j["modules"]),"operation":"completed-restore","header_seen_sha":header_proof(root,j["slot"],stable(dst),raw)}))
        g.atomic(root/"recovery-result.json",canon({"status":status,"slot":j["slot"],"live":actual,"backup":backup}))
    g.safe(journal).unlink(missing_ok=True)
def restore(key,nonce=None):
    req(re.fullmatch("[a-f0-9]{32}",key or ""),"Unknown backup");root,source=context(nonce);recover_transaction(root,source);record=g.read(root/"backups"/(key+".json"));req(record and record["slot"] in SLOTS and re.fullmatch("[a-f0-9]{64}",record["sha"]),"Invalid backup entry")
    raw=g.safe(root/"blobs"/(record["sha"]+".bin")).read_bytes();req(digest(raw)==record["sha"],"Damaged backup")
    i=record["slot"];publish(root,source,i,raw,fingerprint(stable(native(source,i))),record["modules"],"restore")

