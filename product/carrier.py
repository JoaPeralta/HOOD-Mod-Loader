"""Read only the reserved top-level JSON member. No gameplay object, file access, or code execution."""
import json,re
KEY="hood_modular"
FORMAT="hood-modular.slot"
MAX_HEADER=24576
MAX_MODULES=128
ID=re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*\Z")
VERSION=re.compile(r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\Z")
LEX=re.compile(rb'[ \t\r\n]++|"(?:[^"\\\x00-\x1f]++|\\(?:["\\/bfnrt]|u[0-9A-Fa-f]{4}))*+"|[{}\[\],:]|[^\s{}\[\],:"]++')
def no_duplicates(pairs):
    d={}
    for k,v in pairs:
        if k in d: raise ValueError("Duplicate member")
        d[k]=v
    return d
def checked(v):
    if type(v)!=dict or set(v)!={"format","schema","modules"} or v["format"]!=FORMAT or type(v["schema"])!=int or v["schema"]!=1:raise ValueError("Foreign or unsupported slot namespace")
    rows=v["modules"];seen=set()
    if type(rows)!=list or len(rows)>MAX_MODULES:raise ValueError("Invalid roster length")
    for r in rows:
        if type(r)!=dict or set(r)!={"module_id","version"}:raise ValueError("Invalid roster record")
        k,ver=r["module_id"],r["version"]
        if not(type(k)==type(ver)==str and len(k)<=48 and len(ver)<=48 and ID.fullmatch(k) and VERSION.fullmatch(ver)) or k in seen:raise ValueError("Invalid module identity")
        seen.add(k)
    return sorted([[r["module_id"],r["version"]] for r in rows])

NUMBER=re.compile(rb'-?(?:0|[1-9][0-9]*+)(?:\.[0-9]++)?(?:[eE][+-]?[0-9]++)?')
def scan(raw):
    """Strict bounded grammar walk. Only the reserved member gets decoded to Python objects."""
    if not raw:return ("absent",[])
    if len(raw)>64*1024**2:return ("unreadable",[])
    # Validate UTF-8 incrementally; do not retain a second full plaintext slot.
    import codecs
    try:
        dec=codecs.getincrementaldecoder("utf8")()
        for n in range(0,len(raw),32768):dec.decode(raw[n:n+32768],False)
        dec.decode(b"",True)
        cursor=0;stack=[];root=False;done=False;wanted=False;start=None;val=None
        for m in LEX.finditer(raw):
            if m.start()!=cursor:raise ValueError()
            cursor=m.end();c=raw[m.start()]
            if c in (9,10,13,32):continue
            if done:raise ValueError()
            if not root:
                if c!=123:raise ValueError()
                stack.append(["o","first"]);root=True;continue
            if not stack:raise ValueError()
            kind,state=stack[-1];end=125 if kind=="o" else 93
            if c==end and state in ("first","comma"):
                stack.pop()
                if not stack:done=True
            elif state=="comma":
                if c!=44:raise ValueError()
                stack[-1][1]="next";continue
            elif kind=="o" and state in ("first","next"):
                if c!=34:raise ValueError()
                if len(stack)==1:
                    wanted=m.end()-m.start()<=96 and json.loads(m.group())==KEY
                    if wanted and val is not None:raise ValueError()
                stack[-1][1]="colon";continue
            elif state=="colon":
                if c!=58:raise ValueError()
                stack[-1][1]="value";continue
            elif state in ("value","first","next"):
                if len(stack)==1 and wanted:start=m.start();wanted=False
                stack[-1][1]="comma"
                if c in (123,91):
                    stack.append(["o" if c==123 else "a","first"])
                    if len(stack)>192:raise ValueError()
                elif c!=34 and not (cursor-m.start()<=5 and m.group() in (b"true",b"null",b"false")) and not NUMBER.fullmatch(raw,m.start(),cursor):raise ValueError()
            else:raise ValueError()
            if len(stack)==1 and start is not None:
                if cursor-start>MAX_HEADER:raise ValueError()
                val=raw[start:cursor];start=None
        if cursor!=len(raw) or not done or stack:raise ValueError()
        if val is None:return ("absent",[])
        # Older Godot writers emitted the owned integer schema as exactly 1.0.
        # No other float token can satisfy the reserved header's strict types.
        try:return ("known",checked(json.loads(val,object_pairs_hook=no_duplicates,parse_float=lambda token: 1 if token=="1.0" else None)))
        except (ValueError,UnicodeError,RecursionError):return ("protected",[])
    except (ValueError,RecursionError,UnicodeError):return ("unreadable",[])
