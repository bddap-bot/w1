"""Generate the W1 board. Units mm, origin at the board centre, x right and y down
seen from the parts (wrist) side. Placement and outline live in layout.json."""
import pcbnew as p,glob,os,csv,json,math,shutil
os.chdir(os.path.dirname(os.path.abspath(__file__))+'/../pcb')
layout=json.load(open('../src/layout.json'))
W,H=layout['size'];STRIP=layout['antenna_strip'];place=layout['parts'];boss=layout['boss_cut'];top=layout['top_cut']
b=p.BOARD();b.SetCopperLayerCount(4);mm=p.FromMM; F=p.F_Cu;B=p.B_Cu
b.GetDesignSettings().SetBoardThickness(mm(.8))
def pt(x,y):return p.VECTOR2I(mm(100+x),mm(100+y))
nets={}; bom=[];pins=[];pads=[];mapping={}
def net(n):
 if n not in nets:nets[n]=p.NETINFO_ITEM(b,n);b.Add(nets[n])
 return nets[n]

# Footprints drawn from the manufacturers' land patterns. Everything else is stock KiCad.
stock=lambda s:glob.glob(os.environ.get('KICAD10_FOOTPRINT_DIR','/usr/share/kicad/footprints')+'/*.pretty/'+s+'.kicad_mod')[0]
LIB='W1.pretty';shutil.rmtree(LIB,ignore_errors=True);os.makedirs(LIB)
def footprint(name,descr,padlist,body,courtyard):
 out=f'(footprint "{name}" (version 20241229) (generator "w1") (layer "F.Cu") (descr "{descr}") (attr smd)\n'
 for k,y in [('Reference',-2),('Value',2)]:out+=f'(property "{k}" "{"REF**" if k=="Reference" else name}" (at 0 {y} 0) (layer "F.Fab") (hide yes) (effects (font (size 1 1) (thickness 0.15))))\n'
 for poly,layer,w in [(body,'F.Fab',.1),(courtyard,'F.CrtYd',.05)]:
  for q,r in zip(poly,poly[1:]+poly[:1]):out+=f'(fp_line (start {q[0]} {q[1]}) (end {r[0]} {r[1]}) (stroke (width {w}) (type solid)) (layer "{layer}"))\n'
 for num,shape,x,y,w,h,layers in padlist:out+=f'(pad "{num}" smd {shape} (at {x} {y}) (size {w} {h}) (layers {" ".join(chr(34)+l+chr(34) for l in layers)}))\n'
 open(f'{LIB}/{name}.kicad_mod','w').write(out+')\n')
rect=lambda x0,y0,x1,y1:[(x0,y0),(x1,y0),(x1,y1),(x0,y1)]
cmp=['F.Cu','F.Paste','F.Mask']
# Hirose FH34 catalogue, FH34SRJ-10S: B 4.5, E 6.1, F 6.9, 3.3 over pads. Flex enters from +y.
footprint('FH34SRJ-10S-0.5SH','Hirose FH34SRJ-10S-0.5SH, 0.5 mm pitch, 1.0 mm high, top and bottom contact',
 [(i+1,'rect',round(-2.25+.5*i,2),-1.25,.3,.8,cmp) for i in range(10)]+[('MP','rect',s*3.25,1.25,.4,.8,cmp) for s in (-1,1)],
 rect(-3.5,-1.4,3.5,1.5),[(-3.4,-2.4),(3.4,-2.4),(3.4,-1.9),(3.75,-1.9),(3.75,1.9),(-3.75,1.9),(-3.75,-1.9),(-3.4,-1.9)])
# Harwin DRG-02319 S7051-42R: 4.0 x 2.9 pad, contact end at +x, up to 1.3 overhang when compressed.
footprint('Harwin_S7051-42R','Harwin S7051-42R spring contact, 6.0 mm free, 4.5 mm working height',
 [(1,'rect',0,0,4,2.9,cmp)],rect(-2,-1.25,2,1.25),rect(-2.1,-1.55,3.3,1.55))
# Keystone M65p9, 3034: tab pads 5.1 x 1.3 min on 23.1. Cell slides in from +y.
# The bare negative pad stops at 14 mm so mask, not copper, lies under the positive rim.
ring=[(round(10.4*math.cos(a*math.pi/24),3),round(10.4*math.sin(a*math.pi/24),3)) for a in range(48)]
clip=[(-10.8,-2.8),(-10.8,-5.4),(-8.6,-7.6),(8.6,-7.6),(10.8,-5.4),(10.8,-2.8),(11.9,-2.8),(11.9,2.8),(10.8,2.8),(10.8,4.6),(9.6,8.2),(7.4,9)]
clip+=[(-x,y) for x,y in reversed(clip[7:])]
from_ring=[(x,y) for x,y in ring if y>8.6];from_ring.sort(reverse=True)
back=sorted([(x,y) for x,y in ring if y<-7.7])
court=clip[:3]+back+clip[3:12]+from_ring+clip[12:]+[(-11.9,-2.8)]
footprint('Keystone_3034','Keystone 3034 CR2032 SMT retainer, 4.06 mm high, cell enters from +y',
 [(1,'rect',s*11,0,1.3,5.2,cmp) for s in (-1,1)]+[(2,'circle',0,0,14,14,['F.Cu','F.Mask'])],clip,court)

# Stock footprints whose silkscreen would run off this board or onto a neighbour's pads.
for s in layout['trim_silk']:
 f=stock(s);m=p.FootprintLoad(os.path.dirname(f),s)
 for g in list(m.GraphicalItems()):
  if g.GetLayer()==p.F_SilkS:m.Delete(g)
 p.FootprintSave(LIB,m)

def add(r,v,s,pinspec):
 x,y,a=place[r]
 local=os.path.exists(f'{LIB}/{s}.kicad_mod')
 f=os.path.abspath(f'{LIB}/{s}.kicad_mod') if local else stock(s)
 lib=f.split('/')[-2][:-7];m=p.FootprintLoad(os.path.dirname(f),s);m.SetFPID(p.LIB_ID(lib,s));b.Add(m);m.SetReference(r);m.SetValue(v);m.SetPosition(pt(x,y));m.SetOrientationDegrees(a)
 m.Reference().SetVisible(False);m.Value().SetVisible(False)
 if type(pinspec)==str:pinspec=dict(enumerate(pinspec.split(),1))
 mapping[r]={str(k):v for k,v in pinspec.items()}
 for pad in m.Pads():
  i=pad.GetNumber();n=pinspec.get(int(i) if i.isdigit() else i,'')
  px,py=[round(k/1e6-100,4) for k in pad.GetPosition()]
  if i=='MP':n='GND';mapping[r]['MP']=n
  if not i:pads.append(('HOLE',px,py,.5,.5));continue
  if n=='-':n='';mapping[r][i]=''
  if not n:
   pn='NC'+i if r!='U1' else 'GND GND P1.10 P1.11 P1.12 P1.13 P1.14 P1.15 P0.03 P0.29 P0.02 P0.31 P0.28 P0.30 GND P0.27 XL1 XL2 P0.26 P0.04 P0.05 P0.06 P0.07 P0.08 P1.08 P1.09 P0.11 VDD P0.12 VDDH DCCH VBUS GND D- D+ P0.14 P0.13 P0.16 P0.15 RESET P0.17 P0.19 P0.21 P0.20 P0.23 P0.22 P1.00 P0.24 P0.25 P1.02 SWDIO NFC1 SWCLK NFC2 GND P1.04 P1.06 P1.07 P1.05 P1.03 P1.01'.split()[int(i)-1]
   n=f'unconnected-({r}-{pn}-Pad{i})'
  pad.SetNet(net(n))
  width,height=[round(k/1e6,4) for k in pad.GetSize()]
  if round(pad.GetOrientationDegrees())%180:width,height=height,width
  pads.append((n,px,py,width,height))
  pins.append([r,i,n,px,py])
 bom.append([r,v,lib+':'+s,'F',x,y])
def tr(n,*pts,l=F,w=.15):
 for a,c in zip(pts,pts[1:]):
  if a==c:continue
  t=p.PCB_TRACK(b);t.SetLayer(l);t.SetStart(pt(*a));t.SetEnd(pt(*c));t.SetWidth(mm(w));t.SetNet(net(n));b.Add(t)
def via(n,x,y):
 v=p.PCB_VIA(b);v.SetPosition(pt(x,y));v.SetWidth(mm(.50));v.SetDrill(mm(.25));v.SetNet(net(n));b.Add(v)
def area(poly,layers,name,pads):
 z=p.ZONE(b);z.SetIsRuleArea(True);z.SetZoneName(name)
 s=p.LSET()
 for l in layers:s.AddLayer(l)
 z.SetLayerSet(s);z.SetDoNotAllowTracks(True);z.SetDoNotAllowVias(True);z.SetDoNotAllowPads(pads);z.SetDoNotAllowZoneFills(True);z.SetDoNotAllowFootprints(False)
 o=z.Outline();o.NewOutline()
 for xy in poly:o.Append(*pt(*xy))
 b.Add(z)

w,h=W/2,H/2
outline=[(-w+top,-h),(w-top,-h),(w,-h+top),(w,h-boss),(w-boss,h),(-w+boss,h),(-w,h-boss),(-w,-h+top)]
for a,c in zip(outline,outline[1:]+outline[:1]):
 e=p.PCB_SHAPE(b);e.SetShape(p.SHAPE_T_SEGMENT);e.SetLayer(p.Edge_Cuts);e.SetStart(pt(*a));e.SetEnd(pt(*c));e.SetWidth(mm(.05));b.Add(e)

u={**dict.fromkeys([1,2,15,33,55],'GND'),3:'UP',4:'KEY',6:'DOWN',8:'RED',10:'GREEN',12:'BLUE',14:'DISP',16:'BUZZ',17:'XL1',18:'XL2',20:'SCLK',22:'SI',24:'SCS',26:'VCOM',28:'BAT',30:'BAT',36:'SCL2',38:'SDA2',37:'SDA',39:'SCL',40:'RESET',41:'WS',44:'BCLK',46:'SD',48:'ENABLE',51:'SWDIO',53:'SWCLK',52:'NFC1',54:'NFC2',9:'WAKE',11:'AUX6',19:'AUX1',21:'AUX2',23:'AUX3',27:'AUX4',29:'AUX5'}
add('U1','MDBT50Q-1MV2','Raytac_MDBT50Q',u)
add('BT1','Keystone 3034','Keystone_3034','CELL GND')
add('J1','FH34SRJ-10S-0.5SH(50)','FH34SRJ-10S-0.5SH','SCLK SI SCS VCOM DISP BAT BAT BAT GND GND')
for i,n in enumerate(['RESET','KEY','UP','DOWN'],1):add('SW'+str(i),'EVQ-P7A01P','SW_SPST_EVQP7A',n+' GND')
for i,n in enumerate('SWCLK SWDIO GND RESET CELL'.split(),1):add('TP'+str(i),n,'TestPoint_Pad_D1.0mm',n)
for i,n in enumerate('GND AUX1 AUX2 AUX3 AUX4 AUX5 AUX6 EXT'.split(),1):add('X'+str(i),n,'TestPoint_Pad_D1.0mm',n)
add('Y1','ABS07-32.768KHZ-9-T','Crystal_SMD_3215-2Pin_3.2x1.5mm','XL1 XL2')
add('U2','LM66100DCKR','SOT-363_SC-70-6','CELL GND BAT - - BAT')
add('U3','TPS22919DCKR','SOT-363_SC-70-6','BAT GND ENABLE - SENS SENS')
add('U4','LIS3DHTR','LGA-16_3x3mm_P0.5mm_LayoutBorder3x5y','BAT - - SCL GND SDA GND BAT - GND WAKE GND GND BAT GND GND')
add('U5','LIS2MDLTR','LGA-12_2x2mm_P0.5mm','SCL2 - SENS SDA2 CREF GND - GND SENS SENS - -')
add('U6','LPS22HBTR','ST_HLGA-10_2x2mm_P0.5mm_LayoutBorder3x2y','SENS SCL2 GND SDA2 GND SENS - GND GND SENS')
add('U7','LTR-303ALS-01','Lite-On_LTR-303ALS-01','SENS - GND SCL2 - SDA2')
add('M1','ICS-43434','InvenSense_ICS-43434-6_3.5x2.65mm','WS GND GND BCLK SENS SD')
add('D1','SML-LXT0805SIUGUBW','LED_RGB_Lumex_SML-LXT0805SIUGUBW','LB BAT LR LG')
add('BZ1','PKMCS0909E4000-R1','Buzzer_Murata_PKMCS0909E','PIEZO GND')
for i in (1,2):add('J'+str(i+1),'S7051-42R','Harwin_S7051-42R','NFC'+str(i))
for i,(v,n) in enumerate([('10u','BAT'),('100n','BAT'),('47u','BAT'),('13p','XL1'),('13p','XL2'),('1u','BAT'),('1u','CELL'),('1u','BAT'),('1u','SENS'),('100n','BAT'),('100n','BAT'),('100n','SENS'),('220n','CREF'),('100n','SENS'),('100n','SENS'),('100n','SENS'),('120p','NFC1'),('120p','NFC2'),('1u','BAT'),('10u','BAT'),('100n','SENS'),('10u','SENS')],1):
 add('C'+str(i),v,('C_1206_3216Metric' if i==3 else 'C_0603_1608Metric' if i in (1,4,5,20,22) else 'C_0402_1005Metric'),n+' GND')
for i,(v,n) in enumerate([('1M','DISP GND'),('100k','SCS GND'),('1M','ENABLE GND'),('10k','RESET BAT'),('10k','SCL BAT'),('10k','SDA BAT'),('10k','SCL2 SENS'),('10k','SDA2 SENS'),('100k','SD GND'),('1k','BUZZ PIEZO'),('1k','RED LR'),('1k','GREEN LG'),('1k','BLUE LB'),('1k','BAT EXT')],1):
 add('R'+str(i),v,'R_0402_1005Metric',n)

copper=[p.F_Cu,p.In1_Cu,p.In2_Cu,p.B_Cu]
strip=[(-w,-h),(w,-h),(w,-h+STRIP),(-w,-h+STRIP)]
area(strip,copper,'Antenna strip',True)
cx,cy,_=place['BT1']
arc=lambda r,ks:[(round(cx+r*math.cos(k*math.pi/36),3),round(cy+r*math.sin(k*math.pi/36),3)) for k in ks]
rim=arc(10.5,range(73))+arc(7.1,range(72,-1,-1))
area(rim,[p.F_Cu],'Cell rim',False)
json.dump(mapping,open('pins.json','w'))
open('fp-lib-table','w').write('(fp_lib_table\n(version 7)\n'+''.join(f'(lib (name "{a}")(type "KiCad")(uri "'+('${KIPRJMOD}/W1.pretty' if a=='W1' else f'${{KICAD10_FOOTPRINT_DIR}}/{a}.pretty')+'")(options "")(descr ""))\n' for a in sorted(set(row[2].split(':')[0] for row in bom)))+')')
with open('route.in','w') as f:
 for line in pads:print(*line,file=f)
if os.path.exists('route.out'):
 for line in open('route.out'):
  n,l,*coords=line.split();x=list(map(float,coords))
  if l=='V':via(n,*x)
  else:tr(n,*list(zip(x[::2],x[1::2])),l=[F,B,p.In2_Cu][int(l)])
 for l in [F,B,p.In1_Cu]:
  z=p.ZONE(b);z.SetLayer(l);z.SetNet(net('GND'));z.SetLocalClearance(mm(.17));z.SetMinThickness(mm(.16));z.SetPadConnection(p.ZONE_CONNECTION_FULL)
  poly=z.Outline();poly.NewOutline()
  for xy in [(-w,-h+STRIP+.05),(w,-h+STRIP+.05),(w,h),(-w,h)]:poly.Append(*pt(*xy))
  b.Add(z)
p.SaveBoard('W1.kicad_pcb',b)
for file,header,rows in [('BOM','Ref,Value,Footprint,Side,X_mm,Y_mm',bom),('Pads','Ref,Pin,Net,X_mm,Y_mm',pins)]:
 with open(file+'.csv','w') as h_:h_.write(header+'\n');csv.writer(h_).writerows(rows)
json.dump(outline,open('outline.json','w'))
