import os,csv,re,math
from pathlib import Path
os.chdir(Path(__file__).resolve().parent.parent)
bom={r['Ref']:r for r in csv.DictReader(open('pcb/BOM.csv')) if not r['Ref'].startswith(('TP','X'))}
pos=list(csv.DictReader(open('pcb/Placement.csv')))
assert set(bom)=={p['Ref'] for p in pos} and len(bom)==len(pos)==54
for p in pos:
 b=bom[p['Ref']]
 assert abs(float(p['PosX'])-100-float(b['X_mm']))<.001 and abs(-float(p['PosY'])-100-float(b['Y_mm']))<.001 and p['Side']=='top'
drill=Path('fab/W1.drl').read_text()
assert 'T2C0.500' in drill and 'T2\nX90.75Y-92.71\nM30' in drill
vias=[tuple(map(float,l.split()[2:])) for l in open('pcb/route.out') if l.split()[1]=='V']
assert len(vias)==len(re.findall('^X',drill,re.M))-1
pads=[l.split() for l in open('pcb/route.in')]
dist,n,x,y=min((math.hypot(max(0,abs(x-float(a))-float(w)/2),max(0,abs(y-float(b))-float(h)/2))-.125,n,x,y) for x,y in vias for n,a,b,w,h in pads)
print('54 top placements, position and origin consistent. One 0.50 mm NPTH at M1. Through vias',len(vias))
print('Smallest drill edge to router pad rectangle gap (approximate, simplified mic ring and pad shapes)',round(dist,3),'mm',n,x,y)
pins={(p['Ref'],p['Pin']):p['Net'] for p in csv.DictReader(open('pcb/Pads.csv'))}
for r,s in [('U2','CELL GND BAT - - BAT'),('U3','BAT GND ENABLE - SENS SENS'),('J1','SCLK SI SCS VCOM DISP BAT BAT BAT GND GND'),('J2','NFC1 NFC2')]:
 for i,n in enumerate(s.split(),1):
  if n!='-':assert pins[r,str(i)]==n
for i,n in enumerate('SWCLK SWDIO GND RESET CELL'.split(),1):assert pins['TP'+str(i),'1']==n
print('Selected polarity, supply, display, NFC and fixture net assertions passed')
