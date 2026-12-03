"""Native menu broker: review against current inert ZIPs, then apply on an approved restart."""
import json,re,time
import guard as g,schema as s
from engine import canon,req,digest

def describe(found,roots,trust,running=None):
    rows=[];running={} if running is None else running
    for mid,m in sorted(found.items()):
        issues=[]
        for dep,v in sorted(m["dependencies"].items()):
            if dep not in found or found[dep]["version"]!=v:issues.append("Requires "+dep+" "+v)
        h=m["_digest"]
        rows.append({"id":mid,"name":m["name"],"version":m["version"],"author":m.get("author","Not supplied"),
                     "description":m.get("description","No description supplied."),"dependencies":m["dependencies"],
                     "has_author":"author" in m,"has_description":"description" in m,
                     "game":s.version_info(m),"sha":h,"trusted":trust.get(mid)==h,"active":running.get(mid)==h,
                     "root":mid in roots,"issues":issues})
    return rows

def alerts(found,desired,trust,warnings):
    import inbox
    pending=inbox.activation(found,desired,trust)[1]
    rows=[*warnings,*pending,*g.read(g.DATA/"inbox-issues.json",[])]
    return list({(row["name"],row["message"]):row for row in rows}.values())

def write_state(case,profile,rid,graph,roots,found,env,warnings=None):
    import inbox
    trust=g.read(g.DATA/"trust.json",{})
    active={r[0]:r[2] for r in graph["modules"]};desired=list(roots);warnings=list(warnings or [])
    rows=describe(found,desired,trust,active)
    state={"schema":2,"profile":profile,"resolution":rid,"entries":rows,"desired":desired,
           "running":active,"startup_notices":warnings,"alerts":alerts(found,desired,trust,warnings)}
    g.atomic(case/"menu-state.json",canon(state))
    env.update(HOOD_LOADER_MENU=str(case/"menu-state.json"),HOOD_LOADER_INTENT=str(case/"ux-request.json"),
               HOOD_LOADER_INBOX=str(inbox.inbox()))

def refresh_state(case):
    import inbox
    inbox.sync()
    state=g.read(case/"menu-state.json");found=inbox.snapshot();trust=g.read(g.DATA/"trust.json",{})
    desired=state.get("desired",[]);active=state.get("running",{})
    state["entries"]=describe(found,desired,trust,active)
    state["alerts"]=alerts(found,desired,trust,state.get("startup_notices",[]))
    g.atomic(case/"menu-state.json",canon(state))
    return state

def envelope(case,doc,actions):
    req(type(doc)==dict and set(doc)=={"schema","uid","action","from","roots","approve"} and doc["schema"]==2
        and doc["action"] in actions and type(doc["uid"])==str and re.fullmatch("[a-f0-9]{16,32}",doc["uid"]),"Invalid menu request")
    state=g.read(case/"menu-state.json")
    req(state["resolution"]==doc["from"],"The running mod set changed")
    return state

def validate(case,doc):
    import inbox,loader as l
    state=envelope(case,doc,("preview","apply"))
    known={x["id"]:x["sha"] for x in state["entries"]}
    inbox.sync();found=inbox.snapshot();trust=g.read(g.DATA/"trust.json",{});new=dict(trust)
    for field in ("roots","approve"):
        rows=doc[field]
        req(type(rows)==list and len(rows)<=100 and all(type(x)==list and len(x)==2 and type(x[0])==str for x in rows),"Invalid list from menu")
        req(len({x[0] for x in rows})==len(rows),"Duplicate selection")
        for mid,h in rows:
            req(mid in found and known.get(mid)==h==found[mid]["_digest"],"A package changed since review. Refresh MODS and review the selection again.")
            if field=="approve":new[mid]=h
    roots=sorted(row[0] for row in doc["roots"]);graph,rid,*_=l.assemble(found,roots,new)
    req(all(row[0] in {m[0] for m in graph["modules"]} for row in doc["approve"]),"Cannot grant trust to an unselected module")
    return {"roots":roots,"trust":new,"resolution":rid,"graph":graph}

def pump(case,store):
    reqfile=g.safe(case/"ux-request.json")
    if not reqfile.is_file() or reqfile.stat().st_size>64*1024:return
    try:doc=s.readjson(reqfile.read_bytes())
    except (ValueError,OSError,RecursionError):return  # Native writer may not yet have closed.
    if type(doc)!=dict:return
    key=digest(canon(doc))
    if key==store.get("seen"):return
    store["seen"]=key
    try:
        if doc.get("action")=="refresh":
            envelope(case,doc,("refresh",));req(doc["roots"]==[] and doc["approve"]==[],"Refresh must not change approval or selection")
            refresh_state(case);response={"ok":True,"message":"Mods list refreshed."}
        else:
            choice=validate(case,doc)
            response={"ok":True,"message":"Selection validated.","resolution":choice["resolution"]}
            if doc["action"]=="apply":g.atomic(case/"ux-approved.json",canon({"request":doc,"resolution":choice["resolution"]}))
    except (KeyError,OSError,ValueError,TypeError,RuntimeError,RecursionError) as err:
        msg=str(err)
        if msg.startswith("Explicit content trust required: "):msg="Approval required: "+msg.split()[4]
        response={"ok":False,"message":msg}
    response["uid"]=doc.get("uid","");g.atomic(case/"ux-reply.json",canon(response))

def complete(case,folder):
    approved=g.read(case/"ux-approved.json")
    req(approved and approved["request"].get("action")=="apply","No reviewed restart proposal")
    choice=validate(case,approved["request"])
    req(choice["resolution"]==approved["resolution"],"Packages changed after approval")
    # Trust alone never executes anything. Only publish desired roots last.
    g.atomic(g.DATA/"trust.json",canon(choice["trust"]))
    g.atomic(folder/"enabled.json",canon(choice["roots"]))

def tick(case,state):
    now=time.monotonic()
    if now-state.get("catalog_tick",0)>2.5:
        state["catalog_tick"]=now
        import inbox
        try:
            signature=[(p.name,(st:=p.lstat()).st_size,st.st_mtime_ns) for p in inbox.zip_paths()]
            if "signature" in state and signature!=state["signature"]:refresh_state(case)
            state["signature"]=signature
        except (KeyError,OSError,ValueError,TypeError,RuntimeError):
            # A file in the middle of copy/removal will be rechecked on manual Refresh or next tick.
            pass
    pump(case,state)
    if now-state.get("slot_tick",0)>1:
        state["slot_tick"]=now
        try:
            receipt=g.read(case/"slot-session.json")
            if receipt:
                import shared
                shared.promote_legacy(case,receipt);shared.observe(case,receipt)
        except (KeyError,OSError,ValueError,TypeError,RuntimeError):
            # Do not put a broken receipt or concurrent write on the critical menu pathway.
            pass

def wait(p,case,timeout=None):
    start=time.monotonic();state={}
    while p.poll() is None:
        tick(case,state)
        if timeout and time.monotonic()-start>timeout:p.kill();p.wait();raise TimeoutError("Native QA timed out")
        time.sleep(.18)
    return p.returncode
