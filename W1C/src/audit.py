"""Checks KiCad does not make. Needs the built board and Shapely 2."""
import csv,json,math,os,re
from collections import defaultdict
from pathlib import Path
from shapely.geometry import LineString,Point,Polygon,box
from shapely.ops import unary_union
os.chdir(Path(__file__).resolve().parent.parent)
bom={r['Ref']:r for r in csv.DictReader(open('pcb/BOM.csv')) if not r['Ref'].startswith(('TP','X'))}
pos=list(csv.DictReader(open('pcb/Placement.csv')))
assert set(bom)=={p['Ref'] for p in pos} and len(bom)==len(pos)==55
for p in pos:
 b=bom[p['Ref']]
 assert abs(float(p['PosX'])-100-float(b['X_mm']))<.001 and abs(-float(p['PosY'])-100-float(b['Y_mm']))<.001 and p['Side']=='top'
layout=json.loads(Path('src/layout.json').read_text());W,H=layout['size'];w,h=W/2,H/2
tracks=[];vias=[]
for line in open('pcb/route.out'):
 n,l,*v=line.split();v=list(map(float,v))
 if l=='V':vias.append((n,Point(*v)))
 else:tracks.append((n,'F.Cu B.Cu In2.Cu'.split()[int(l)],LineString(zip(v[::2],v[1::2]))))
pads=[]
for line in open('pcb/route.in'):
 n,*v=line.split();x,y,pw,ph=map(float,v)
 if n=='HOLE':hole=Point(x,y)
 else:pads.append((n,Point(x,y).buffer(7) if pw>10 else box(x-pw/2,y-ph/2,x+pw/2,y+ph/2)))
planes=defaultdict(list)
for body in Path('pcb/W1.kicad_pcb').read_text().split('(filled_polygon')[1:]:
 pts=re.findall(r'\(xy ([.\d-]+) ([-.\d]+)\)',body.split('\n\t\t)')[0])
 planes[re.search(r'\(layer "(.*?)"\)',body)[1]].append(Polygon([(float(x)-100,float(y)-100) for x,y in pts]).buffer(0))
planes={k:unary_union(v) for k,v in planes.items()}
drill=Path('fab/W1.drl').read_text();npth=re.search(r'\nT2\nX([\d.]+)Y-([\d.]+)\nM30',drill)
assert 'T2C0.500' in drill and math.dist([float(v)-100 for v in npth.groups()],hole.coords[0])<.001
assert len(vias)==len(re.findall('^X',drill,re.M))-1
print('55 top placements, position and origin consistent. One 0.50 mm NPTH at M1. Through vias',len(vias))
bare=min(v.distance(q)-.25 for _,v in vias for _,q in pads if q.area<100);assert bare>0
print(f'Via land to solder pad minimum {bare:.3f} mm')
copper=[t.buffer(.075) for *_,t in tracks]+[v.buffer(.25) for _,v in vias]+[q for _,q in pads]+list(planes.values())
strip=box(-w,-h,w,-h+layout['antenna_strip']);inside=sum(strip.intersection(c).area for c in copper);assert inside<1e-6
print(f'Antenna strip {W} x {layout["antenna_strip"]} mm, copper inside on any layer {inside:.6f} mm2')
ux,uy,turn=layout['parts']['U1'];assert turn==0
cx,cy,_=layout['parts']['BT1'];cell=Point(cx,cy)
print(f'Cell can to module antenna {cell.distance(box(ux-5.25,-h,ux+5.25,-h+layout["antenna_strip"]))-10:.1f} mm')
assert not [n for n,l,t in tracks if l=='F.Cu' and n not in('CELL','GND') and t.buffer(.075).distance(cell)<10.25]
assert not [n for n,v in vias if n!='GND' and v.distance(cell)<10.5]
assert not [n for n,q in pads if n not in('CELL','GND') and q.distance(cell)<10.25]
mic=min([v.distance(hole)-.25 for _,v in vias]+[t.distance(hole)-.075 for *_,t in tracks])-.25;assert mic>=.2
print(f'No other net on the parts face under the cell. Microphone port to via or track copper {mic:.3f} mm')
print('Share of each line over the In1 ground plane')
for net in 'SCLK SI BCLK WS SD NFC1 NFC2'.split():
 t=[t for n,_,t in tracks if n==net];L=sum(q.length for q in t)
 print(f' {net:5}{L:6.1f} mm {100*sum(q.intersection(planes["In1.Cu"]).length for q in t)/L:3.0f}%')
pins={(p['Ref'],p['Pin']):p['Net'] for p in csv.DictReader(open('pcb/Pads.csv'))}
for r,s in [('U2','CELL GND BAT - - BAT'),('U3','BAT GND ENABLE - SENS SENS'),('J1','SCLK SI SCS VCOM DISP BAT BAT BAT GND GND'),('J2','NFC1'),('J3','NFC2'),('BT1','CELL GND')]:
 for i,n in enumerate(s.split(),1):
  if n!='-':assert pins[r,str(i)]==n
for i,n in enumerate('SWCLK SWDIO GND RESET CELL'.split(),1):assert pins['TP'+str(i),'1']==n
print('Selected polarity, supply, display, NFC and fixture net assertions passed')
xy={(p['Ref'],p['Pin']):(float(p['X_mm']),float(p['Y_mm'])) for p in csv.DictReader(open('pcb/Pads.csv'))}
print('Bypass capacitor to supply pin, mm')
for c,u in [('C1','U1.28'),('C2','U1.30'),('C3','U1.30'),('C7','U2.1'),('C8','U2.6'),('C9','U3.6'),('C10','U4.1'),('C11','U4.14'),('C12','U5.9'),('C13','U5.5'),('C14','U6.10'),('C15','U7.1'),('C16','M1.5'),('C6','J1.6'),('C4','Y1.1'),('C5','Y1.2')]:
 print(f' {c:4}{u:6}{math.dist(xy[c,"1"],xy[tuple(u.split("."))]):5.1f}')
