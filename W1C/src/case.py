import cadquery as c,math,json,os,itertools
from pathlib import Path

root = Path(__file__).resolve().parents[1]
if not all((root/'pcb'/name).is_file() for name in ['BOM.csv', 'outline.json']):
 raise SystemExit('Missing board data. Run bash W1C/src/rebuild.sh from the repository root first.')
(root/'checks').mkdir(exist_ok=True)
(root/'mechanical').mkdir(exist_ok=True)
os.chdir(root/'mechanical')

def box(w,h,z0,z1,x=0,y=0,r=0):
 s=c.Workplane('XY').box(w,h,z1-z0,centered=(True,True,False))
 if r:s=s.edges('|Z').fillet(r)
 return s.translate((x,y,z0))
def peg(x,y,z0,z1,r):return c.Workplane('XY').center(x,y).circle(r).extrude(z1-z0).translate((0,0,z0))
def rod(y,z,x0,x1,r):return c.Workplane('YZ').center(y,z).circle(r).extrude(x1-x0).translate((x0,0,0))
def poly(points,a,b):return c.Workplane('XY').polyline(points).close().extrude(b-a).translate((0,0,a))
outer=lambda a,b:box(54,51.5,a,b,0,1.25,4)
frame=outer(-7.3,1.55).edges('>Z').fillet(.45)
lid=outer(-9.3,-7.3).edges('<Z').fillet(.65)
frame=frame.cut(box(50.2,47.8,-8,0,0,1.5,2.5)).cut(box(45.5,42.5,-.01,4,0,1.5,1))
for sign in [-1,1]:
 x=sign*24.3
 for y in [24.35,-21.45]:
  frame=frame.union(peg(x,y,-7.3,1.55,2.05)).cut(peg(x,y,-8,-1,.64))
  lid=lid.cut(peg(x,y,-10,-7,.93)).cut(peg(x,y,-10,-8.15,1.7))
 for y in [20,-19.7]:lid=lid.union(peg(sign*21.75,y,-7.5,-.92,.86))
 for y in [30.5,-28]:
  frame=frame.union(box(3.4,7.6,-7.3,.5,sign*11.9,y-(1.7 if y>0 else -1.7),1.15)).cut(rod(y,-3,sign*10.9-1,sign*10.9+1,.55))
 for y in [-12,2 if sign==1 else 12]:frame=frame.cut(rod(y,-1.63,sign*26-2,sign*26+2,1.1))
 frame=frame.cut(rod(-5 if sign==1 else -4,-2.35,sign*26-2,sign*26+2,1.48))
 for y in [-12,6]: frame=frame.union(box(9,2.6,.05,1.55,sign*19,y))
frame=frame.union(box(31,34,0,3.3,0,-5.4,2)).cut(box(27.25,31.4,-1,1.55,0,-5.4))
frame=frame.cut(box(24.2,24.2,1.4,4,0,-3.32,.65)).cut(box(28.6,28.6,2.3,4,0,-3.32,1.5))
frame=frame.cut(box(11,5,-8,1.55,0,-21.2))
for x in [-15,11,13,15]:lid=lid.cut(peg(x,-14.4,-10,-7,.55))
lens=box(28.2,28.2,2.45,3.25,0,-3.32,1.35)
pcb=poly([(11-x,-y) for x,y in json.load(open('../pcb/outline.json'))],-.8,0).cut(peg(20.25,7.29,-1,1,.25))
items={'Shell':frame,'Back':lid,'Lens':lens,'Board':pcb,'LCD':box(26.6,30.3,.60,1.341,0,-5.4),'Holder':box(16,22,-6.31,-.8,-9.8,3.3).union(box(8,28.4,-6.31,-.8,-9.8,3.3)),'CellCenter':peg(-9.8,3.3,-5.8,-2.6,10),'FPCsocket':box(10.1,5.6,-2.8,-.8,0,-17.05),'Antenna':box(15,15,-7.3,-7.03,-10,3)}
R=.58;top=.85;bot=-1.65;start=22.80;off=20.55
path=[(off,top),(start,top)]
for i in range(1,17):
 a=i*math.pi/32;path.append((start+R*math.sin(a),top-R+R*math.cos(a)))
for i in range(17):
 a=i*math.pi/32;path.append((start+R*math.cos(a),bot+R-R*math.sin(a)))
bend=top-bot+(math.pi-2)*R+start-off
path.append((start-(13.63-bend),bot))
from shapely.geometry import LineString
import csv
dims=dict(U1=(10.5,15.5,2.1),U2=(2.1,2.3,1.1),U3=(2.1,2.3,1.1),U4=(3,3,1),U5=(2,2,1),U6=(2,2,1),U7=(2,2,.7),M1=(2.65,3.5,1.1),D1=(2,1.3,.6),J2=(5,4,3.2),BZ1=(9,9,1.9),Y1=(3.2,1.5,1))
for r,_,fp,side,x,y in list(csv.reader(open('../pcb/BOM.csv')))[1:]:
 x,y=11-float(x),-float(y)
 if r.startswith('SW'):
  items[r]=box(3.5,4.7,-2.45,-.8,x,y).union(box(1,2.6,-2.2,-1.05,x+math.copysign(2.25,x),y))
 elif r in dims or r[0] in 'RC':
  w,h,t=dims.get(r,(3.2,1.6,1.8) if r=='C3' else (1.6,.8,1) if '0603' in fp else (1,.5,.55))
  if r in 'C4 C5 C8 C11 C12 C16 C17 C18'.split():w,h=h,w
  items[r]=box(w,h,-.8-t,-.8,x,y)
Path('flex.json').write_text(json.dumps(path))
wire=LineString([(-y,z) for y,z in path]).buffer(.055,cap_style=2)
items['Flex']=c.Workplane('YZ').polyline(list(wire.exterior.coords)[:-1]).close().extrude(4.74,both=True).translate((0,0,0))
for k,v in items.items():
 assert v.val().isValid() and len(v.solids().vals())==1,k
 if k in ['Shell','Back','Lens','Board']:
  c.exporters.export(v,k+'.step');c.exporters.export(v,k+'.stl',tolerance=.015,angularTolerance=.08)
asm=c.Assembly()
for k,v in items.items():asm.add(v,name=k,color=c.Color(*((.085,.19,.21) if k in ['Shell','Back'] else (.75,.87,.93,.25) if k=='Lens' else (.21,.41,.32) if k=='Board' else (.79,.81,.72) if k=='LCD' else (.45,.49,.51))))
asm.export('W1C.step')
with open('../checks/fit.txt','w') as h:
 print('Estimated flex bend end %.3f mm, tail end %.3f mm from PCB datum'%(bend,path[-1][0]),file=h)
 for a,b in itertools.combinations(items,2):
  if {a,b} in [{'Holder','CellCenter'},{'FPCsocket','Flex'}]:continue
  A,B=[items[k].val().BoundingBox() for k in (a,b)]
  v=0 if any(getattr(A,j+'max')<=getattr(B,j+'min')+1e-7 or getattr(B,j+'max')<=getattr(A,j+'min')+1e-7 for j in 'xyz') else items[a].val().intersect(items[b].val()).Volume()
  print(a,b,round(v,6),'mm^3',file=h)
  if v>1e-5:raise ValueError((a,b,v))
g=pcb
for k,v in items.items():
 if k not in ['Shell','Back','Lens','Board','LCD','Antenna','Flex']:g=g.union(v)
assert g.val().isValid() and len(g.solids().vals())==1
c.exporters.export(g.rotate((0,0,0),(0,1,0),180),'FitDummy.stl')
c.exporters.export(box(26.6,30.3,0,.741),'GlassDummy.stl')
