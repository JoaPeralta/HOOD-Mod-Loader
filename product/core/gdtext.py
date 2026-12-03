"""Local decoder for the pinned Godot GDSC v101 export. No game content."""
import json, struct
from compression import zstd

SYMS='EMPTY ANNOTATION IDENTIFIER LITERAL < <= > >= == != and or not && || ! & | ~ ^ << >> + - * ** / % = += -= *= **= /= %= <<= >>= &= |= ^= if elif else for while break continue pass return match when as assert await breakpoint class class_name const enum extends func in is namespace preload self signal static super trait var void yield [ ] { } ( ) , ; . .. ... : $ -> _ NEWLINE INDENT DEDENT PI TAU INF NAN VCS BACKTICK ? ERROR EOF'.split()
class Reader:
 def __init__(self,b): self.b,self.k=b,0
 def take(self,n):
  assert 0<=n<=len(self.b)-self.k
  out=self.b[self.k:self.k+n]; self.k+=n
  return out
 def num(self,t='I'): return struct.unpack('<'+t,self.take(struct.calcsize('<'+t)))[0]
 def string(self):
  n=self.num(); s=self.take(n).decode(); self.take((-n)%4); return s
 def variant(self):
  hd=self.num(); tag=hd&255; wide=bool(hd&0x10000)
  if tag==0:return 'null'
  if tag==1:return 'true' if self.num() else 'false'
  if tag==2:return str(self.num('q' if wide else 'i'))
  if tag==3:return repr(self.num('d' if wide else 'f'))
  if tag in (4,21):return ('&' if tag==21 else '')+json.dumps(self.string(),ensure_ascii=False)
  if tag==22:
   n=self.num(); assert n&0x80000000; n&=0x7fffffff; s=self.num(); flags=self.num(); assert not flags&~1
   name=('/' if flags&1 else '')+'/'.join(self.string() for _ in range(n)); tail=[':'+self.string() for _ in range(s)]
   return '^'+json.dumps(name+''.join(tail),ensure_ascii=False)
  raise ValueError(f'unexpected variant type {hd}')

def decode(b, *, with_kinds=False, with_layout=False):
 r=Reader(b); ni,nc,nl,nt=[r.num() for _ in range(4)]
 ids=[bytes(c^0xb6 for c in r.take(r.num()*4)).decode('utf-32le') for _ in range(ni)]
 vals=[r.variant() for _ in range(nc)]
 lines=dict((r.num(),r.num()) for _ in range(nl))
 cols=dict((r.num(),r.num()) for _ in range(nl))
 assert len(lines)==nl and lines.keys()==cols.keys() and (not lines or max(lines)<nt)
 out=[]; words=[]; prev=''; lim=-1; physical=0
 pad='\t' if any(c==2 for c in cols.values()) else ' '
 for ix in range(nt):
  long=r.b[r.k]&128; t=r.num() if long else r.num('B'); orig_line=r.num()
  typ,k=t&127,t>>8
  v=ids[k] if typ in (1,2) else vals[k] if typ==3 else SYMS[typ]
  assert typ not in (0,94,95,96) or v not in ('EMPTY','NEWLINE','INDENT','DEDENT')
  words.append((typ,v) if with_kinds else v)
  if ix==0 or ix in lines:
   ln=lines.get(ix,orig_line); assert ln==orig_line and ln>=physical
   out.append('\n'*(ln-physical)+pad*(cols.get(ix,1)-1) if physical else '\n'*(max(1,ln)-1)+pad*(cols.get(ix,1)-1))
   prev=''; physical=max(1,ln)
  inferred_assignment=(prev==':' and v=='=')
  if prev and not inferred_assignment and v not in (')',']','}',',',';',':','.') and prev not in ('(', '[','{','.','$') and not (v=='(' and (prev[-1:].isalnum() or prev in (')',']','_')) and prev not in ('if','for','while','in','and','or','not','return','match','as','is','else')) and not (v=='[' and (prev in (')',']') or prev[-1:].isalnum()) and prev not in ('return','in','and','or','else')):out.append(' ')
  out.append(v); prev=v
 assert r.k==len(b)
 if with_layout:
  return ''.join(out)+'\n',words,sorted((ix,cols[ix]) for ix in lines)
 return ''.join(out)+'\n',words


def to_source(raw):
 magic,ver,n=struct.unpack_from("<4sII",raw)
 if magic!=b"GDSC" or ver!=101: raise ValueError("Unexpected GDSC format")
 b=zstd.decompress(raw[12:]) if n else raw[12:]
 if n and len(b)!=n: raise ValueError("Unexpected token size")
 return decode(b)[0]
