"""Abstract crash model. Single failure at boundaries of 4 KiB erase / 4 byte program.
Two data slots and two separate journal pages. No wear, torn operations or faults.
The journal has sequence, state and final validity word. No executable implementation."""
from dataclasses import dataclass
from pathlib import Path

checks = Path(__file__).resolve().parents[1]/'checks'
checks.mkdir(exist_ok=True)

@dataclass
class State:
 a:int=81920
 b:int=0
 key:int=1
 j0:tuple=(1,'A',True)
 j1:tuple=(0,'old',True)
 def current(self):
  return max(j for j in (self.j0,self.j1) if j[2])[1]
 def record(self,k,seq,state):
  for j in [(0,'',False),(seq,'',False),(seq,state,False),(seq,state,True)]:
   setattr(self,k,j)
   yield
 def run(self,kind):
  yield
  if kind=='wipe':
   yield from self.record('j1',2,'WIPE')
   for k in ('a','b','key'):
    for n in range(80 if k!='key' else 1):
     setattr(self,k,max(0,getattr(self,k)-1024))
     yield
   yield from self.record('j0',3,'EMPTY')
   self.key=2
   yield
   yield from self.record('j1',4,'ENROLL')
  else:
   for i in range(80):yield
   for self.b in range(1,81921):yield
   yield from self.record('j1',2,'TRIAL')
   yield from self.record('j0',3,'B' if kind=='confirm' else 'A')
summary=[]
for kind in ['confirm','rollback','wipe']:
 s=State(); counts={}
 for _ in s.run(kind):
  k=s.current()
  counts[k]=counts.get(k,0)+1
  if k=='A':assert s.a==81920 and s.key==1
  elif k in ['TRIAL','B']:assert s.b==81920 and s.key==1 and s.a==81920
  elif k=='WIPE':assert kind=='wipe' # resume erasure, no dispatch
  elif k in ['EMPTY','ENROLL']:assert s.a==s.b==0 and (s.key==2 if k=='ENROLL' else s.key!=1)
  else:raise ValueError(k)
 summary.append(f'{kind} {sum(counts.values())} {counts}')
report = '\n'.join(summary)
(checks/'cuts.txt').write_text(report+'\n')
print(report)
