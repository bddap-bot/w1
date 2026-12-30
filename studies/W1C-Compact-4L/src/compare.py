"""Run with the original four-layer W1C folder as sole argument. Requires Shapely 2."""
from pathlib import Path
import re,sys
from shapely.geometry import LineString, box, Point, Polygon
from shapely.ops import unary_union
from collections import defaultdict
here=Path(__file__).resolve().parent.parent
ref=Path(sys.argv[1])
import csv
for f in ['pins.json']:
 assert (ref/'pcb'/f).read_bytes()==(here/'pcb'/f).read_bytes(),f
def bom(root):
 return {r['Ref']:(r['Value'],r['Footprint'],r['Side']) for r in csv.DictReader(open(root/'pcb/BOM.csv'))}
assert bom(here)==bom(ref)
assert len(bom(here))==67
print('Matched original 67 references including 54 soldered parts, model, footprint, side and pin assignments. Placement changed.')
for root,layers in [(ref,4),(here,4)]:
 pcb=root/'pcb'
 text=(pcb/'W1.kicad_pcb').read_text()
 keep=box(-6.2,-23.25,6.2,-19.5)
 mic=Point(-9.25,-7.29) if root==ref else Point(10.2,-12.54)
 region=defaultdict(list)
 for body in text.split('(filled_polygon')[1:]:
  lr=re.search(r'\(layer "(.*?)"\)',body)[1]
  pts=re.findall(r'\(xy ([.\d-]+) ([.\d-]+)\)',body.split('\n\t\t)')[0])
  poly=Polygon([(float(x)-100,float(y)-100) for x,y in pts]).buffer(0)
  region[lr].append(poly)
 planes={lr:unary_union(v) for lr,v in region.items()}
 print('\n',layers,'layers, GND zone fill areas alone, in square mm:',{k:round(v.area,2) for k,v in planes.items()})
 traces=[]; vias=[]
 for line in (pcb/'route.out').read_text().splitlines():
  net,lr,*coords=line.split();x=list(map(float,coords))
  if lr=='V':vias.append((net,Point(*x)))
  else:traces.append((net,['F.Cu','B.Cu','In2.Cu'][int(lr)],LineString(zip(x[::2],x[1::2]))))
 pads=[]
 for line in (pcb/'route.in').read_text().splitlines():
  n,*values=line.split();x,y,w,h=map(float,values)
  if n=='HOLE':continue
  if abs(x-mic.x-.67)<.001 and abs(y-mic.y)<.001:pads.append(mic.buffer(.8125))
  else:pads.append(box(x-w/2,y-h/2,x+w/2,y+h/2))
 padUnion=unary_union(pads)
 def dist(a,b):return min(obj.distance(a) for obj in b)
 minGap=dist(padUnion,[v for _,v in vias])-.25
 keepGap=min(dist(keep,[v for _,v in vias])-.25,dist(keep,[t for _,_,t in traces])-.075,dist(keep,planes.values()),keep.distance(padUnion))
 micGap=min(dist(mic,[v for _,v in vias])-.25,dist(mic,[t for _,_,t in traces])-.075)-.25
 print('Vias',len(vias),', explicit signal trace length excluding GND, mm',round(sum(t.length for n,l,t in traces if n!='GND'),2))
 print('Via land to modeled pad edge min mm',round(minGap,4))
 print('Mic port edge to trace/via land min mm',round(micGap,4))
 print('RF footprint keepout to modeled copper min mm',round(keepGap,4))
 assert minGap>0 and micGap>=.2 and keepGap>0
 print('Projected centerline overlap with opposite ground zone fill (2L) or In1 zone (4L). Excludes ground pads/tracks and all field effects.')
 print('Net  Length_mm  Covered_percent')
 for selected in ['SCLK','SI','BCLK','WS','SD','NFC1','NFC2']:
  a=b=0
  for n,l,t in traces:
   if n!=selected:continue
   a+=t.length
   g=planes['In1.Cu' if layers==4 else 'F.Cu' if l=='B.Cu' else 'B.Cu']
   b+=t.intersection(g).length
  print(selected,round(a,2),round(100*b/a,1))
