"""Case and fit check. Case x is mirrored from the board (face view),
z=0 is the display side of the PCB, negative z is towards the wrist."""
import cadquery as c,csv,heapq,itertools,json,math,os
from pathlib import Path
from shapely import prepare as prep
from shapely.affinity import rotate,translate
from shapely.geometry import LineString,Polygon
from shapely.ops import unary_union
root=Path(__file__).resolve().parents[1]
if not all((root/'pcb'/n).is_file() for n in ('BOM.csv','outline.json','route.in')):raise SystemExit('Missing board data. Run bash W1C/src/rebuild.sh from the repository root first.')
layout=json.loads((root/'src/layout.json').read_text())
for d in ('checks','mechanical'):(root/d).mkdir(exist_ok=True)
os.chdir(root/'mechanical')
def box(w,h,z0,z1,x=0,y=0,r=0):
 s=c.Workplane('XY').box(w,h,z1-z0,centered=(True,True,False))
 if r:s=s.edges('|Z').fillet(r)
 return s.translate((x,y,z0))
def peg(x,y,z0,z1,r):return c.Workplane('XY').center(x,y).circle(r).extrude(z1-z0).translate((0,0,z0))
def rod(y,z,x0,x1,r):return c.Workplane('YZ').center(y,z).circle(r).extrude(x1-x0).translate((x0,0,0))
def poly(points,a,b):return c.Workplane('XY').polyline(points).close().extrude(b-a).translate((0,0,a))

W,H=layout['size'];w,h=W/2,H/2;at={r:(-x,-y,a) for r,(x,y,a) in layout['parts'].items()}
GAP=.35     # board edge to case, printed fit
WALL=1.2    # three 0.4 mm perimeters
SPACER=.30  # insulating film behind the glass
SEAT=.50    # soft foam in front of the glass, takes the panel's +-0.11 mm and about 0.2 mm of print error
GLASS=.745;LIP=.60;BOND=.15;LENS=.50;PROUD=.05
REST=.40    # compressible pad between the back's posts and the board
CLIP=4.1    # Keystone 3034 height, catalogue 0.160 in
COIL=.27;COILGAP=.25;LID=1.2
glass=(SPACER,SPACER+GLASS);lip=glass[1]+SEAT;lens0=lip+LIP+BOND;front=lens0+LENS+PROUD;deck=1.5
back=-.8-CLIP-COILGAP-COIL-.03;rear=back-LID
OW,OH=W+2*(GAP+WALL),H+2*(GAP+WALL)
gx=at['J1'][0];gb=-h+1.2;gy=gb+15.15;ay=gb+17.23   # glass centre x, bottom edge, centre y, active area centre y
cx,cy,_=at['BT1']

outer=lambda a,b:box(OW,OH,a,b,0,0,3)
frame=outer(back,deck).edges('>Z').fillet(.4)
lid=outer(rear,back).edges('<Z').fillet(.55)
frame=frame.cut(box(W+2*GAP,H+2*GAP,back-1,0,0,0,1.2)).cut(box(W-2.4,H-2.4,-.01,front,0,0,1)) # board stays visible round the display
for s in (-1,1):
 for y in (-9.5,9.5):frame=frame.union(box(5,2.4,.05,deck,s*(w-3),y))
frame=frame.union(box(31,33.6,0,front,gx,gy+.35,2)).intersect(outer(back-1,front+1))
frame=frame.cut(box(27.2,30.9,-1,lip,gx,gy)).cut(box(24.2,24.2,lip-.1,front+1,gx,ay,.65)).cut(box(28.6,28.6,lip+LIP,front+1,gx,ay,1.5))
start=gb-1.0;R=.58                                   # flex leaves the glass, bends 1.0 mm out
frame=frame.cut(box(10.4,6,back-1,lip,gx,start-R-.055-.25+3))
for s in (-1,1):
 x,y=s*(w-.8),-(h-.8)
 frame=frame.union(peg(x,y,back+.85,deck-.2,1.7)).cut(peg(x,y,back,.2,.64))
 lid=lid.union(peg(x,y,back-.01,back+.8,1.65).intersect(box(W+2*GAP-.4,H+2*GAP-.4,-9,0,0,0,1)))
 lid=lid.cut(peg(x,y,rear-1,0,.93)).cut(peg(x,y,rear-1,rear+1.0,1.7))
 for y in (1,-1):
  tip=y*(OH/2+5.6)
  frame=frame.union(box(3.4,6.8,back,.5,s*11.9,tip-y*3.4))
 for y in (1,-1):frame=frame.cut(rod(y*(OH/2+3.45),-2.6,s*10.9-1,s*10.9+1,.55))
 # hook on the twelve o'clock side, let into the lug root
 frame=frame.cut(box(2.9,3,back+.8,back+1.95,s*11.9,h+GAP+1.6-1.5))
 lid=lid.union(box(2.4,1.1,back-.01,back+1.75,s*11.9,h+GAP-.75)).union(box(2.4,2.6,back+1.10,back+1.75,s*11.9,h+GAP))
slot=(cy-10.65,cy+10.65)                             # the cell slides out sideways, the lid closes the slot
frame=frame.cut(box(6,21.3,back-1,-.75,-(w+GAP+2.9),cy))
lid=lid.union(box(WALL,20.9,back-.01,-1.0,-(w+GAP+WALL/2),cy))
for r in ('SW2','SW3','SW4'):
 x,y,_=at[r];frame=frame.cut(rod(y,-1.5,math.copysign(w,x)-2,math.copysign(w,x)+3,1.2))
x,y,_=at['SW1'];frame=frame.cut(c.Workplane('XZ').center(x,-1.5).circle(1.2).extrude(4).translate((0,-h+1,0)))
for r in ('D1','U7'):x,y,_=at[r];frame=frame.cut(rod(y,-1.35,w-.5,w+3,.8))
hole=next(tuple(map(float,l.split()[1:3])) for l in open('../pcb/route.in') if l.startswith('HOLE'));mx,my=-hole[0],-hole[1]
frame=frame.cut(box(3.0,1.0,-.1,1.2,mx+1.25,my))     # microphone port, a notch from the hole out through the side of the bezel
x,y,_=at['BZ1']
for dx,dy in ((-1.3,0),(1.3,0),(0,-1.3),(0,1.3)):lid=lid.cut(peg(x+dx,y+dy,rear-1,back+1,.5))
rests=[(15.7,-16.85,.55),(-13.4,-17.4,.8),(4.5,17,.9),(-17.2,16.9,.9)]
for x,y,r in rests:lid=lid.union(peg(x,y,back-.01,-.8-REST,r))

pcb=poly([(-x,-y) for x,y in json.load(open('../pcb/outline.json'))],-.8,0).cut(peg(mx,my,-1,1,.25))
items={'Shell':frame,'Back':lid,'Lens':box(28.2,28.2,lens0,lens0+LENS,gx,ay,1.35),'Board':pcb,'LCD':box(26.6,30.3,*glass,gx,gy)}
# Keystone 3034: 0.25 mm sheet over the cell with side walls and two tabs. Opens towards -x.
sheet=[(-8.2,-7.4),(-9,-9.6),(4.6-9.2,-10.8),(5.4,-10.8),(7.6,-8.6),(7.6,8.6),(5.4,10.8),(-4.6,10.8),(-9,9.6),(-8.2,7.4),(-6.3,0)]
clip=poly(sheet,-.8-CLIP,-.8-CLIP+.25)
for s in (-1,1):clip=clip.union(box(9,.25,-.8-CLIP,-1.6,.6,s*10.65)).union(box(5.1,.25,-1.7,-.8,0,s*10.65)).union(box(5.1,1,-1.05,-.8,0,s*11.05))
items['Clip']=clip.translate((cx,cy,0));items['Cell']=peg(cx,cy,-4.0,-.8,10)
# Molex 1462360151: 15 mm coil on the lid, 6.52 x 4.94 mm tail with two 2 x 3 mm pads, no ferrite on the tail
jx,jy=at['J2'][0],(at['J2'][1]+at['J3'][1])/2;pad=jx-1.5;coil=pad-10.84
items['Coil']=box(15,15,back+.03,back+.03+COIL,coil,jy-4.35).union(box(5.1,6.52,back+.03,back+.03+.17,coil+7.5+2.4,jy-4.35+4.24))
height=-.8-(back+.03+.17)
# Harwin S7051-42R at its working height, contact edge towards the cell
for r in ('J2','J3'):
 x,y,_=at[r];side=[(2,0),(2,-2.6),(-1.6,-height),(-2.0,-height),(-3.05,-2.6),(-2,-.1),(-2,0)]
 items[r]=c.Workplane('XZ').polyline(side).close().extrude(1.25,both=True).translate((x,y,-.8))
top=SPACER+.42;bot=-1.3 # the flex is bonded to the front of the rear glass
path=[(gb,top),(start,top)]
for i in range(1,17):a=i*math.pi/32;path.append((start-R*math.sin(a),top-R+R*math.cos(a)))
for i in range(17):a=i*math.pi/32;path.append((start-R*math.cos(a),bot+R-R*math.sin(a)))
bend=top-bot+(math.pi-2)*R+gb-start;tail=start+(13.63-bend);wide=start+(5.7-bend)
def ribbon(points,width):
 s=LineString(points).buffer(.055,cap_style=2);return c.Workplane('YZ').polyline(list(s.exterior.coords)[:-1]).close().extrude(width/2,both=True).translate((gx,0,0))
Path('flex.json').write_text(json.dumps([(-y,z) for y,z in path+[(tail,bot)]]))
items['Flex']=ribbon(path+[(wide,bot)],9.47).union(ribbon([(wide-.05,bot),(tail,bot)],5.5))
x,y,_=at['J1'];items['FPCsocket']=box(7,2.9,-1.8,-.8,x,y-.05);mouth=y-1.5
dims=dict(U1=(10.5,15.5,2.1),U2=(2.1,2.3,1.1),U3=(2.1,2.3,1.1),U4=(3,3,1),U5=(2,2,1),U6=(2,2,1),U7=(2,2,.7),M1=(2.65,3.5,1.1),D1=(2,1.3,.6),BZ1=(9,9,1.9),Y1=(3.2,1.5,1))
for r,_,fp,*_ in list(csv.reader(open('../pcb/BOM.csv')))[1:]:
 x,y,a=at[r];q=lambda u,v:(u,v) if a%180==0 else (v,u)
 if r.startswith('SW'):
  t=math.radians(a);ux,uy=-math.sin(t),-math.cos(t) # actuator direction in case axes
  items[r]=box(*q(3.5,2.9),-2.15,-.8,x,y).union(box(*q(1.7,.7),-1.95,-1.05,x+ux*1.75,y+uy*1.75))
 elif r in dims or r[0] in 'RC':
  bw,bh,t=dims.get(r,(3.2,1.6,1.8) if r=='C3' else (1.6,.8,1) if '0603' in fp else (1,.5,.55))
  items[r]=box(*q(bw,bh),-.8-t,-.8,x,y)
for k,v in items.items():
 assert v.val().isValid() and len(v.solids().vals())==1,k
 if k in ('Shell','Back','Lens','Board'):
  c.exporters.export(v,k+'.step');c.exporters.export(v,k+'.stl',tolerance=.015,angularTolerance=.08)
asm=c.Assembly();colour=dict(Shell=(.085,.19,.21),Back=(.085,.19,.21),Lens=(.75,.87,.93,.25),Board=(.21,.41,.32),LCD=(.79,.81,.72),Cell=(.8,.8,.8),Flex=(.8,.5,.1),Coil=(.15,.15,.15))
for k,v in items.items():asm.add(v,name=k,color=c.Color(*colour.get(k,(.45,.49,.51))))
asm.export('W1C.step')

def gap(a,b):return items[a].val().distance(items[b].val())
touch=[{'FPCsocket','Flex'}]
def lid_path(say):
 """Search tilt and shift for a way to unhook the back, on sections through its hooks, plug, bosses and coil."""
 def cut(v,x):
  face=v.val().intersect(c.Face.makePlane(200,200,(x,0,0),(1,0,0)));t=[]
  for q in face.Faces():
   vs,ts=q.tessellate(.02);t+=[Polygon([(vs[i].y,vs[i].z) for i in tri]) for tri in ts]
  return unary_union([q for q in t if q.area>1e-9])
 fixed=[k for k in items if k not in('Back','Coil','J2','J3')];moving=items['Back'].union(items['Coil']) # spring contacts give way
 pairs=[]
 for x in (0,-11.9,11.9,-18.5,18.5,-(w+GAP+WALL/2),coil,cx):
  still=unary_union([cut(items[k],x) for k in fixed]).buffer(-.01);prep(still);pairs.append((cut(moving,x),still))
 hinge=(h+GAP,back)
 def free(a,y,z):return not any(translate(rotate(m,a*.5,origin=hinge),y*.05,z*.05).intersects(o) for m,o in pairs)
 seen={(0,0,0)};heap=[(0,0,0,0)];assert free(0,0,0)
 while heap:
  _,a,y,z=heapq.heappop(heap)
  if y*.05<=-1.4 and all(free(a,y,z-i) for i in range(0,200,2)):
   say(f'Back unhooks: tilts {a*.5:.1f} degrees, then slides {-y*.05:.2f} mm towards six o\'clock and lifts off');return
  for n in ((a+1,y,z),(a-1,y,z),(a,y+1,z),(a,y-1,z),(a,y,z+1),(a,y,z-1)):
   if n not in seen and 0<=n[0]<=40 and abs(n[1])<60 and abs(n[2])<60:
    seen.add(n)
    if free(*n):heapq.heappush(heap,(n[1]-.2*n[0],*n))
 raise SystemExit('The back cannot be unhooked')
with open('../checks/fit.txt','w') as f:
 def say(*a):print(*a);print(*a,file=f)
 say(f'Body {OW:.1f} x {OH:.1f} x {front-rear:.2f} mm, lug to lug {OH+11.2:.1f} mm, board {W} x {H} mm')
 say(f'Flex: flat {gb-start:.2f} mm, inner bend radius {R-.055:.3f} mm, tail ends {tail-mouth:.2f} mm inside the connector mouth')
 say(f'Antenna contact height {height:.2f} mm (Harwin working height 4.5, minimum 4.0)')
 n=0
 for a,b in itertools.combinations(items,2):
  if {a,b} in touch:continue
  A,B=[items[k].val().BoundingBox() for k in (a,b)];n+=1
  if any(getattr(A,j+'max')<=getattr(B,j+'min')+1e-7 or getattr(B,j+'max')<=getattr(A,j+'min')+1e-7 for j in 'xyz'):continue
  v=items[a].val().intersect(items[b].val()).Volume()
  if v>1e-5:q=items[a].val().intersect(items[b].val()).BoundingBox();raise SystemExit(f'{a} and {b} overlap by {v:.4f} mm3 within x {q.xmin:.2f}..{q.xmax:.2f} y {q.ymin:.2f}..{q.ymax:.2f} z {q.zmin:.2f}..{q.zmax:.2f}')
 say(n,'pairs of solids checked, no overlap (the flex enters its connector by design)')
 say('Smallest clearances, mm')
 rows=[]
 for a,b in itertools.combinations(items,2):
  if {a,b} in touch or 'Board' in (a,b):continue
  if not({a,b}&{'Shell','Back','Lens','LCD','Clip','Cell','Coil','Flex','J2','J3','FPCsocket'}):continue
  A,B=[items[k].val().BoundingBox() for k in (a,b)]
  if max(max(getattr(A,j+'min')-getattr(B,j+'max'),getattr(B,j+'min')-getattr(A,j+'max')) for j in 'xyz')>.6:continue
  rows.append((gap(a,b),a,b))
 for d,a,b in sorted(rows)[:32]:say(f' {d:.3f}  {a} / {b}')
 say(f' {gap("Board","Shell"):.3f}  Board / Shell (seated on the front ledge)  {gap("Board","Back"):.3f}  Board / Back rests')
 port=box(2.9,.5,.005,1.0,mx+1.2,my).union(peg(mx,my,-.8,1.0,.25))
 shut=[k for k,v in items.items() if k not in ('Board','M1') and v.val().intersect(port.val()).Volume()>1e-5]
 say('Microphone hole to open air beside the bezel, 0.5 mm bore, blocked by:',shut or 'nothing');assert not shut
 lid_path(say)
 # The cell must come out sideways with the lid off: sweep it through the slot.
 sweep=box(30,20,-4.0,-.82,cx-15,cy).union(peg(cx,cy,-4.0,-.82,10))
 hit=[k for k,v in items.items() if k not in ('Cell','Back') and v.val().intersect(sweep.val()).Volume()>1e-5]
 say('Cell removal path with the back off, blocked by:',hit or 'nothing');assert not hit
g=pcb
for k,v in items.items():
 if k not in ('Shell','Back','Lens','Board','LCD','Coil','Flex','Cell','Clip'):g=g.union(v)
g=g.union(peg(cx,cy,-4.0,-.8,10)).union(box(8,21.8,-.8-CLIP,-.8,cx+2,cy))
c.exporters.export(g.rotate((0,0,0),(0,1,0),180),'FitDummy.stl');c.exporters.export(box(26.6,30.3,0,GLASS),'GlassDummy.stl')
