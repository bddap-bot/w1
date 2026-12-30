import csv,os,uuid,re
os.chdir(os.path.dirname(os.path.abspath(__file__))+'/../pcb')
def uid(n):return str(uuid.uuid5(uuid.NAMESPACE_URL,'watchW1/'+n))
root=uid('root')
def fx(sz=1.27):return f'(effects(font(size {sz} {sz})))'
def prop(k,v,x,y,h=False):return f'(property "{k}" "{v}" (at {x} {y} 0) '+fx().replace(')))', ')) (hide yes))' if h else ')))')+')'
parts=list(csv.reader(open('BOM.csv')))[1:]
radio='GND GND P1.10 P1.11 P1.12 P1.13 P1.14 P1.15 P0.03 P0.29 P0.02 P0.31 P0.28 P0.30 GND P0.27 XL1 XL2 P0.26 P0.04 P0.05 P0.06 P0.07 P0.08 P1.08 P1.09 P0.11 VDD P0.12 VDDH DCCH VBUS GND D- D+ P0.14 P0.13 P0.16 P0.15 RESET P0.17 P0.19 P0.21 P0.20 P0.23 P0.22 P1.00 P0.24 P0.25 P1.02 SWDIO NFC1 SWCLK NFC2 GND P1.04 P1.06 P1.07 P1.05 P1.03 P1.01'.split()
import json
nets=json.load(open('pins.json'))
pnames={'U1':radio,'J1':'SCLK SI SCS EXTCOMIN DISP VDDA VDD EXTMODE VSS VSSA SHIELD'.split(),'U2':'VIN GND CE_N NC ST VOUT'.split(),'U3':'IN GND ON NC QOD OUT'.split(),'U4':'VIO NC NC SCL GND SDA SA0 CS INT2 GND INT1 GND ADC3 VDD ADC2 ADC1'.split(),'U5':'SCL NC CS SDA C1 GND DRDY GND VDD VIO NC NC'.split(),'U6':'VIO SCL GND SDA SA0 CS IRQ GND GND VDD'.split(),'U7':'VDD NC GND SCL INT SDA'.split(),'M1':'WS LR GND BCLK VDD SD'.split(),'D1':'B A R G'.split(),'BT1':['+','-'],'J2':['NFC1','NFC2','MP']}
loc={'U1':(55,100),'J1':(137,66),'BT1':(135,116),'Y1':(135,145),'U2':(223,60),'U3':(223,120),'U4':(310,70),'U5':(396,70),'U6':(480,70),'U7':(310,140),'M1':(396,140),'D1':(480,140),'BZ1':(550,137),'J2':(550,56)}
for i in range(1,6):loc['TP'+str(i)]=(44+42*(i-1),183)
for i in range(1,9):loc['X'+str(i)]=(261+42*(i-1),183)
loc['C22']=(531,278)
for i in range(1,22):loc['C'+str(i)]=(51+76*((i-1)%7),236+21*((i-1)//7))
for i in range(1,15):loc['R'+str(i)]=(51+76*((i-1)%7),312+20*((i-1)//7))
for i in range(1,5):loc['SW'+str(i)]=(51+76*(i-1),365)
lib=draw=''
for ref,val,fp,*_ in parts:
 X,Y=loc[ref];x=round(X/1.27)*1.27;y=round(Y/1.27)*1.27
 big=ref in pnames and ref!='BT1'; ns=[nets[ref].get('MP' if ref.startswith('J') and i==len(pnames[ref]) else str(i),'') for i in range(1,len(pnames.get(ref,nets[ref]))+1)];w=12.7 if big else 5.08;h=60.96 if ref=='U1' else (len(ns)+1)*1.905 if big else 2.54
 name='W1:'+ref; sym=uid(ref)
 lib+=f'(symbol "{name}" (pin_names(offset 1.016))(exclude_from_sim no)(in_bom yes)(on_board yes)'+prop('Reference',ref,0,h+5.08)+prop('Value',val,0,h+2.54)+f'(symbol "{ref}_0_1"(rectangle(start {-w} {h})(end {w} {-h})(stroke(width 0.25)(type default))(fill(type background))))(symbol "{ref}_1_1"'
 draw+=f'(symbol(lib_id "{name}")(at {x} {y} 0)(unit 1)(in_bom {"no" if ref.startswith(("TP","X")) else "yes"})(on_board yes)(uuid "{sym}")'+prop('Reference',ref,x,y-h-5.08)+prop('Value',val,x,y-h-2.54)+prop('Footprint',fp,x,y,True)
 extra=''
 for j,n in enumerate(ns):
  a=1 if (ref=='U1' and j>=31) or (not big and j==1) else -1
  b1=round((15-j%31)*3.81,4) if ref=='U1' else (len(ns)//2-j)*3.81 if big else 0
  dx=a*(w+2.54);i='MP' if ref.startswith('J') and j==len(ns)-1 else str(j+1)
  pn=(pnames[ref][j] if ref in pnames else '~')
  if ref!='U1' and not n:pn='NC'+i
  typ='power_in' if ref=='U1' and n in ['BAT','GND'] else 'power_out' if ref=='BT1' or (ref,i) in [('U2','6'),('U3','6')] else 'bidirectional' if ref=='U1' else 'power_in' if ref in pnames and pn in ['VDD','VIO','VIN','IN','GND'] else 'passive'
  lib+=f'(pin {typ} line(at {dx} {b1} {90+90*a})(length 2.54)(name "{pn}" {fx(1.0)})(number "{i}" {fx(1.0)}))'
  draw+=f'(pin "{i}" (uuid "{uid(ref+i)}"))'
  qx=round(x+dx,4);qy=round(y-b1,4)
  if n:extra+=f'(global_label "{n}" (shape bidirectional)(at {qx} {qy} {180 if a<0 else 0}) (effects(font(size 1.0 1.0))(justify {"right" if a<0 else "left"}))(uuid "{uid("l"+ref+i)}"))'
  else:extra+=f'(no_connect(at {qx} {qy})(uuid "{uid("nc"+ref+i)}"))'
 lib+='))';draw+=f'(instances(project "W1"(path "/{root}"(reference "{ref}")(unit 1)))))'+extra
for x,y,s in [(48,20,'01   /   BLE + NFC'),(135,20,'02   /   MEMORY LCD'),(223,20,'03   /   POWER'),(396,20,'04   /   MOTION, LIGHT, PRESSURE + AUDIO'),(135,200,'05   /   SWD • CELL OUT • 3.0 V'),(395,200,'06   /   EXPANSION • EXT VIA 1k'),(129,218,'07   /   DECOUPLING AND TUNING'),(130,294,'08   /   BIAS, CURRENT LIMIT AND CONTROLS')]:draw+=f'(text "{s}" (at {x} {y} 0) {fx(1.75)}(uuid "{uid(s)}"))'
open('W1.kicad_sch','w').write(f'(kicad_sch(version 20231120)(generator "eeschema")(uuid "{root}")(paper "A2")(title_block(title "W1   /   BLE development watch")(rev "C • engineering prototype"))(lib_symbols {lib}){draw}(sheet_instances(path "/"(page "1"))))')
s=open('W1.kicad_pcb').read()
for r,*_ in parts:
 pos=s.index('(property "Reference" "'+r+'"')
 if '(path "/'+uid(r)+'")' not in s:s=s[:pos]+'(path "/'+uid(r)+'")\n'+s[pos:]
open('W1.kicad_pcb','w').write(s)
open("sym-lib-table","w").write('(sym_lib_table \n(version 7)\n(lib (name "W1")(type "KiCad")(uri "${KIPRJMOD}/W1.kicad_sym")(options "")(descr "")))')
open('W1.kicad_sym','w').write('(kicad_symbol_lib (version 20231120)(generator "kicad_symbol_editor")'+lib.replace('symbol "W1:','symbol "')+')')
