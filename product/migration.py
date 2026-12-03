"""Narrow, copy-only certified prior-edition bridge. No account ID rewrite or native save transformation."""
import json,os,re,tempfile
from pathlib import Path
import guard as g
from engine import canon,digest,req,sha
def read_stable(p,limit):
    g.check_anchor(p);req(p.is_file() and 0<p.stat().st_size<=limit,"Missing or oversized migration input")
    stamp=p.stat();raw=p.read_bytes()
    req(stamp.st_mtime_ns==p.stat().st_mtime_ns and digest(raw)==sha(p),"Migration input changed")
    return raw
def parse(p,limit=1024*1024):return json.loads(read_stable(p,limit))
def slot_bytes(p):
    req(p.name in {f"slot_{i}.json" for i in range(1,5)} and not p.with_suffix(".json.tmp").exists(),"Not a stable native save slot")
    raw=read_stable(p,64*1024**2);d=json.loads(raw)
    req(isinstance(d,dict) and d.get("version")==1 and isinstance(d.get("household"),dict) and isinstance(d.get("players"),dict) and isinstance(d.get("worlds"),dict),"Unrecognized source save format")
    return raw
def modules(graph,policy,side):
    rows=graph["modules"];catalog=policy[side+"_modules"]
    req(isinstance(rows,list) and all(isinstance(r,list) and len(r)==3 and catalog.get(r[0])==r[1:] for r in rows),"Unknown source or target module content")
    ids=sorted(row[0] for row in rows)
    req(ids in policy["allowed_sets"],"This module combination has no approved migration")
    return ids
def old_profile(source,target,target_graph,rid,slot):
    source=Path(source).absolute();g.check_anchor(source);policy=json.loads((g.ROOT/"core/migration.json").read_bytes())
    req(slot in range(1,5) and source.parent.name=="profiles" and not source.is_relative_to(g.DATA) and source.parent.parent!=g.DATA,"Select a previous edition's managed profile")
    req(read_stable(source.parent.parent/"owner.txt",128)==g.MARK,"Missing older loader ownership marker")
    prev=parse(source/"save-lock.json");graph=prev["graph"]
    if graph.get("build")==27046040:policy=json.loads((g.ROOT/"core/migration-1.0.1.json").read_bytes())
    req(prev["resolution"]==digest(canon(graph)) and graph.get("schema")==1 and graph["build"]==policy["source_build"] and graph["platform"]==policy["source_platform"],"Uncertified previous loader/build/graph")
    req(target_graph["build"]==policy["target_build"] and modules(graph,policy,"source")==modules(target_graph,policy,"target"),"Enable exactly the same certified modules on the new profile")
    req(not (target/"save-lock.json").exists() and not (target/"roaming").exists(),"Migration requires a never-played target profile")
    raw=slot_bytes(source/"roaming/HoodPublicSolo/saves"/f"slot_{slot}.json")
    target=g.safe(target);target.mkdir(exist_ok=True,parents=True);dst=target/"roaming/HoodPublicSolo/saves/slot_1.json"
    # A failure can leave a fresh, locked but unused destination; it cannot contaminate an existing save.
    g.atomic(target/"save-lock.json",canon({"graph":target_graph,"resolution":rid}))
    g.atomic(dst,raw);req(sha(dst)==digest(raw),"Destination differs from the original slot")
    g.atomic(target/"migration-receipt.json",canon({"schema":1,"from_build":graph["build"],"from_graph":prev["resolution"],"to_graph":rid,"source_slot":slot,"slot_sha256":digest(raw)}))
    print("Copied unchanged slot into a fresh profile:",dst)
def qa_origin(args,target_graph):
    req(args.qa_slot and args.qa_receipt and re.fullmatch(r"[0-9a-f]{64}",args.qa_receipt_sha or ""),"Provide the previous signed-in acceptance receipt, exact hash and disposable slot")
    source=args.qa_slot.absolute();case=source.parents[3];old_data=case.parent.parent
    req(case.parent.name=="qa" and source==case/"roaming/HoodPublicSolo/saves/slot_1.json" and not case.is_relative_to(g.DATA),"Only an isolated predecessor QA case is accepted")
    req(read_stable(old_data/"owner.txt",128)==g.MARK,"Old QA runtime lacks ownership marker");seed=parse(case/"seed.json")
    rb=read_stable(args.qa_receipt.absolute(),8*1024**2);req(digest(rb)==args.qa_receipt_sha,"Old matrix receipt differs")
    policy=json.loads((g.ROOT/"core/migration.json").read_bytes())
    req(old_data.name.endswith(" - Private"),"Not a previous loader QA directory")
    old_core=old_data.with_name(old_data.name.removesuffix(" - Private"))/"core/integrity.json"
    prior_platform=digest(read_stable(old_core,1024*1024))
    if prior_platform!=policy["source_platform"]:policy=json.loads((g.ROOT/"core/migration-1.0.1.json").read_bytes())
    req(prior_platform==policy["source_platform"],"Old QA runtime not from certified predecessor")
    data=json.loads(rb);req(data.get("status")=="PASS" and data.get("compose_only") is False,"Expected genuine native acceptance evidence")
    raw=slot_bytes(source);h=digest(raw);rows=[c for c in data["cases"] if c.get("status")=="PASS" and c.get("mode")=="cold" and c.get("slot_sha256")==h and len(c.get("phases",[]))==2 and all(x.get("case")==case.name and x.get("profile")==seed["profile"] and x.get("resolution")==seed["resolution"] for x in c["phases"])]
    req(len(rows)==1,"No matching successful predecessor cold seed/reload for these slot bytes")
    paths={Path(phase["engine_log"]).name for phase in rows[0]["phases"]};req(paths=={"engine-seed.log","engine-reload.log"},"Expected distinct positive cold seed/reload logs")
    for phase in rows[0]["phases"]:
        log=Path(phase["engine_log"]);req(log.parent==case,"Log is not from selected predecessor case");msg=read_stable(log,32*1024**2);req(digest(msg)==phase["log_sha256"] and b"[HoodLoader] NATIVE BOOT entitled=true" in msg and b"[HoodLoaderQA] RESULT 0" in msg,"Previous native evidence did not validate")
    prior=data["compositions"][seed["profile"]]
    req(prior["resolution"]==seed["resolution"] and sorted(prior["ids"])==sorted(r[0] for r in target_graph["modules"]),"QA fixture and target have different modules")
    req(re.fullmatch(r"[0-9a-f]{64}",seed["resolution"]) and digest(read_stable(old_data/"cache"/(seed["resolution"]+".zip"),32*1024**2))==prior["overlay_sha256"],"Old QA overlay mismatch")
    return case.name,h,raw

