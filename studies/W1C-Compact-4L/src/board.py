import pcbnew as p,glob,os,csv,json
os.chdir(os.path.dirname(os.path.abspath(__file__))+'/../pcb')
b=p.BOARD();b.SetCopperLayerCount(4);mm=p.FromMM; F=p.F_Cu;B=p.B_Cu
b.GetDesignSettings().SetBoardThickness(mm(.8))
def pt(x,y):return p.VECTOR2I(mm(100+x),mm(100+y))
nets={}; parts={};bom=[];pins=[];pads=[];mapping={};halos={}
def net(n):
 if n not in nets:nets[n]=p.NETINFO_ITEM(b,n);b.Add(nets[n])
 return nets[n]
def add(r,v,s,x,y,a,pinspec,back=False):
 f=glob.glob(os.environ.get('KICAD10_FOOTPRINT_DIR','/usr/share/kicad/footprints')+'/*.pretty/'+s+'.kicad_mod')[0]
 lib=f.split('/')[-2][:-7];m=p.FootprintLoad(os.path.dirname(f),s);m.SetFPID(p.LIB_ID(lib,s));b.Add(m);m.SetReference(r);m.SetValue(v);m.SetPosition(pt(x,y));m.SetOrientationDegrees(a)
 if back:m.Flip(pt(x,y),p.FLIP_DIRECTION_LEFT_RIGHT)
 m.Reference().SetVisible(False);m.Value().SetVisible(False)
 if r=="D1":
  for a in m.GraphicalItems():
   if isinstance(a,p.PCB_TEXT) and a.GetText()=="1":a.SetPosition(pt(-11,-10.4))
 if type(pinspec)==str:pinspec=dict(enumerate(pinspec.split(),1))
 mapping[r]={str(k):v for k,v in pinspec.items()}
 for pad in m.Pads():
  i=pad.GetNumber();n=pinspec.get(int(i) if i.isdigit() else i,'')
  if i=='MP':n='GND';mapping[r]['MP']=n
  if not i:pads.append(('HOLE',x,y+.71,1.95,1.95));continue
  if n=='-':n='';mapping[r][i]=''
  if not n:
   pn='NC'+i if r!='U1' else ('SHIELD' if r=='J1' else 'GND GND P1.10 P1.11 P1.12 P1.13 P1.14 P1.15 P0.03 P0.29 P0.02 P0.31 P0.28 P0.30 GND P0.27 XL1 XL2 P0.26 P0.04 P0.05 P0.06 P0.07 P0.08 P1.08 P1.09 P0.11 VDD P0.12 VDDH DCCH VBUS GND D- D+ P0.14 P0.13 P0.16 P0.15 RESET P0.17 P0.19 P0.21 P0.20 P0.23 P0.22 P1.00 P0.24 P0.25 P1.02 SWDIO NFC1 SWCLK NFC2 GND P1.04 P1.06 P1.07 P1.05 P1.03 P1.01'.split()[int(i)-1])
   n=f'unconnected-({r}-{pn}-Pad{i})'
  if n:pad.SetNet(net(n))
  width,height=[round(k/1e6,4) for k in pad.GetSize()]
  if round(pad.GetOrientationDegrees())%180:width,height=height,width
  px,py=[round(k/1e6-100,4) for k in pad.GetPosition()]
  if not (r=='M1' and i=='3'):pads.append((n,px,py,width,height))
  else:pads.append((n,x+.67,y+.71,.3,.3))
  pins.append([r,i,n or 'NC',*[round(k/1e6-100,4) for k in pad.GetPosition()]])
 bom.append([r,v,lib+':'+s,'B' if back else 'F',x,y]);parts[r]=m
def tr(n,*pts,l=F,w=.16):
 for a,c in zip(pts,pts[1:]):
  if a==c:continue
  t=p.PCB_TRACK(b);t.SetLayer(l);t.SetStart(pt(*a));t.SetEnd(pt(*c));t.SetWidth(mm(w));t.SetNet(net(n));b.Add(t)
def via(n,x,y):
 v=p.PCB_VIA(b);v.SetPosition(pt(x,y));v.SetWidth(mm(.50));v.SetDrill(mm(.25));v.SetNet(net(n));b.Add(v)
outline=[(-10,-24),(30,-24),(31,-23),(31,17),(30,18),(-11,18),(-13,16),(-13,-21)]
for a,c in zip(outline,outline[1:]+outline[:1]):
 e=p.PCB_SHAPE(b);e.SetShape(p.SHAPE_T_SEGMENT);e.SetLayer(p.Edge_Cuts);e.SetStart(pt(*a));e.SetEnd(pt(*c));e.SetWidth(mm(.05));b.Add(e)
u={**dict.fromkeys([1,2,15,33,55],'GND'),3:'UP',4:'KEY',6:'DOWN',8:'RED',10:'GREEN',12:'BLUE',14:'DISP',16:'BUZZ',17:'XL1',18:'XL2',20:'SCLK',22:'SI',24:'SCS',26:'VCOM',28:'BAT',30:'BAT',36:'SCL2',38:'SDA2',37:'SDA',39:'SCL',40:'RESET',41:'WS',44:'BCLK',46:'SD',48:'ENABLE',51:'SWDIO',53:'SWCLK',52:'NFC1',54:'NFC2',9:'WAKE',11:'AUX6',19:'AUX1',21:'AUX2',23:'AUX3',27:'AUX4',29:'AUX5'}
add('U1','MDBT50Q-1MV2','Raytac_MDBT50Q',0,-15.5,0,u)
add('BT1','Keystone 1060','BatteryHolder_Keystone_1060_1x2032',20.8,-3.3,-90,'CELL GND')
add('J1','FH12-10S-0.5SH(55)','Hirose_FH12-10S-0.5SH_1x10-1MP_P0.50mm_Horizontal',8.0,12.45,0,'SCLK SI SCS VCOM DISP BAT BAT BAT GND GND')
for i,(x,y,n) in enumerate([(28.96,12.2,'RESET'),(-10.96,11.7,'KEY'),(-10.96,-2,'UP'),(28.96,-18.8,'DOWN')],1):add('SW'+str(i),'EVQ-PUJ02K','Panasonic_EVQPUJ_EVQPUA',x,y,(-90 if x>0 else 90),n+' GND')
for i,n in enumerate('SWCLK SWDIO GND RESET CELL'.split(),1):add('TP'+str(i),n,'TestPoint_Pad_D1.0mm',7,-18+2*(i-1),0,n)
for i,n in enumerate('GND AUX1 AUX2 AUX3 AUX4 AUX5 AUX6 EXT'.split(),1):add('X'+str(i),n,'TestPoint_Pad_D1.0mm',-1.25+2*((i-1)%4),4.7+2*((i-1)//4),0,n)
add('Y1','ABS07-32.768KHZ-9-T','Crystal_SMD_3215-2Pin_3.2x1.5mm',-3.3,-5.91,180,'XL1 XL2')
add('U2','LM66100DCKR','SOT-363_SC-70-6',15.6,-20.8,0,'CELL GND BAT - - BAT')
add('U3','TPS22919DCKR','SOT-363_SC-70-6',8.5,-5,0,'BAT GND ENABLE - SENS SENS')
add('U4','LIS3DHTR','LGA-16_3x3mm_P0.5mm_LayoutBorder3x5y',-4,2,0,'BAT - - SCL GND SDA GND BAT - GND WAKE GND GND BAT GND GND')
add('U5','LIS2MDLTR','LGA-12_2x2mm_P0.5mm',-9,-15,0,'SCL2 - SENS SDA2 CREF GND - GND SENS SENS - -')
add('U6','LPS22HBTR','ST_HLGA-10_2x2mm_P0.5mm_LayoutBorder3x2y',-7.3,-3.3,0,'SENS SCL2 GND SDA2 GND SENS - GND GND SENS')
add('U7','LTR-303ALS-01','Lite-On_LTR-303ALS-01',-10,5,0,'SENS - GND SCL2 - SDA2')
add('M1','ICS-43434','InvenSense_ICS-43434-6_3.5x2.65mm',10.2,-13.25,0,'WS GND GND BCLK SENS SD')
add('D1','SML-LXT0805SIUGUBW','LED_RGB_Lumex_SML-LXT0805SIUGUBW',-10,-8.15,0,'LB BAT LR LG')
add('BZ1','PKMCS0909E4000-R1','Buzzer_Murata_PKMCS0909E',-3.3,13.0,0,'PIEZO GND')
add('J2','BM02B-SRSS-TB','JST_SH_BM02B-SRSS-TB_1x02-1MP_P1.00mm_Vertical',11,-19.5,0,'NFC1 NFC2')
for i,(x,y,v,n,a) in enumerate([(2.5,-6.4,'10u','BAT',0),(5.7,-6.4,'100n','BAT',0),(3.5,-3.85,'47u','BAT',0),(-4.55,-2.7,'13p','XL1',-90),(-2.05,-2.7,'13p','XL2',-90),(8.7,7.7,'1u','BAT',0),(15,-23,'1u','CELL',0),(18.1,-21.5,'1u','BAT',90),(9.1,-7.6,'1u','SENS',0),(-3.9,-.6,'100n','BAT',0),(-6.5,2,'100n','BAT',90),(-11,-15,'100n','SENS',90),(-9,-12.95,'220n','CREF',0),(-7.3,-5.15,'100n','SENS',0),(-10,7,'100n','SENS',0),(9.1,-9.65,'100n','SENS',90),(8.6,-16.2,'100p','NFC1',-90),(12.7,-15.8,'100p','NFC2',-90),(6.8,-7.6,'1u','BAT',0),(-4,5,'10u','BAT',0),(-7.3,-1.45,'100n','SENS',0),(-9,-17.65,'10u','SENS',0)],1):
 add('C'+str(i),v,('C_1206_3216Metric' if i==3 else 'C_0603_1608Metric' if i in (1,4,5,20,22) else 'C_0402_1005Metric'),x,y,a,n+' GND')
for i,(x,y,v,n) in enumerate([(-4.9,7,'1M','DISP GND'),(6.7,6.2,'100k','SCS GND'),(8,-2.8,'1M','ENABLE GND'),(4,-1.3,'10k','RESET BAT'),(1,0,'10k','SCL BAT'),(1,1.6,'10k','SDA BAT'),(5,1,'10k','SCL2 SENS'),(5,2.6,'10k','SDA2 SENS'),(10.3,-16,'100k','SD GND'),(-7.2,6.4,'1k','BUZZ PIEZO'),(-7,-7,'1k','RED LR'),(-7,-8.5,'1k','GREEN LG'),(-7,-10,'1k','BLUE LB'),(4.75,8.3,'1k','BAT EXT')],1):
 add('R'+str(i),v,'R_0402_1005Metric',x,y,0,n)
import subprocess
json.dump(mapping,open('pins.json','w'))
open('fp-lib-table','w').write('(fp_lib_table\n(version 7)\n'+''.join(f'(lib (name "{a}")(type "KiCad")(uri "${{KICAD10_FOOTPRINT_DIR}}/{a}.pretty")(options "")(descr ""))\n' for a in sorted(set(row[2].split(':')[0] for row in bom)))+')')
with open('route.in','w') as h:
 for line in pads:print(*line,file=h)
if os.path.exists('route.out'):
 for line in open('route.out'):
  n,l,*coords=line.split();x=list(map(float,coords))
  if l=='V':via(n,*x)
  else:tr(n,*list(zip(x[::2],x[1::2])),l=[F,B,p.In2_Cu][int(l)],w=.15)
 for l in [F,B,p.In1_Cu]:
  z=p.ZONE(b);z.SetLayer(l);z.SetNet(net('GND'));z.SetLocalClearance(mm(.17));z.SetMinThickness(mm(.16));z.SetPadConnection(p.ZONE_CONNECTION_FULL)
  poly=z.Outline();poly.NewOutline()
  for xy in [(-13,-19.1),(7,-19.1),(11,-23.1),(31,-23.1),(31,18),(-13,18)]:poly.Append(*pt(*xy))
  b.Add(z)
p.SaveBoard('W1.kicad_pcb',b)
for file,header,rows in [('BOM','Ref,Value,Footprint,Side,X_mm,Y_mm',bom),('Pads','Ref,Pin,Net,X_mm,Y_mm',pins)]:
 with open(file+'.csv','w') as h:h.write(header+'\n');csv.writer(h).writerows(rows)
json.dump(outline,open('outline.json','w'))
