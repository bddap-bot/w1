"""Transient design-space sweep. No battery chemistry fitting implied."""
import numpy as np,os,csv,subprocess,re,math
from pathlib import Path
checks = Path(__file__).resolve().parents[1]/'checks'
checks.mkdir(exist_ok=True)
os.chdir(checks)
# Series ESR plus a slow polarization RC. Same stimulus for all cases.
text='''W1C illustrative supply margin
.options numdgt=8
'''
runs=[]
for voc in (2.85,3.0,3.15):
 for r in (10,25,50,80):
  for cap in (15,35,60):
   for job,peak,width,period in [('paced',.007,.001,.030),('radio',.0064,.002,.05),('update',.010,.006,.012),('overlap',.015,.007,.012),('sensor',.002,.001,.025)]:
    i=len(runs)
    text+=f'''V{i} a{i} 0 {voc}
Rcell{i} a{i} b{i} {r}
Rpol{i} b{i} c{i} {0.25*r}
Cpol{i} b{i} c{i} {0.04/(0.25*r)}
Rpath{i} c{i} d{i} 0.2
Cbulk{i} d{i} 0 {cap}u
I{i} d{i} 0 PULSE(20u {peak} 1m 2u 2u {width} {period})
.meas tran low{i} MIN v(d{i})
'''
    runs.append([voc,r,cap,job,peak*1e3])
text+='.tran 20u 101m\n.end\n'
Path('supply.cir').write_text(text)
r=subprocess.run(['ngspice','-b','supply.cir'],capture_output=True,text=True,check=True)
v={int(i):float(x) for i,x in re.findall(r'low(\d+)\s*=\s*([-\d.e+]+)',r.stdout)}
assert len(v)==len(runs)
with open('supply.csv','w') as f:
 c=csv.writer(f);c.writerow(['open_V','ESR_ohm','effective_uF','scenario','peak_mA','min_V','LCD_2.7V_margin_mV'])
 for i,row in enumerate(runs):c.writerow(row+[v[i],round(1000*(v[i]-2.7),2)])
summary=[]
for job in ['paced','radio','sensor','update','overlap']:
 ids=[i for i,row in enumerate(runs) if row[3]==job]
 examples=[(runs[i][1],v[i]) for i in ids if runs[i][0]==3 and runs[i][2]==35]
 summary.append(f'{job} {sum(v[i]<2.7 for i in ids)} of {len(ids)} under 2.7V {examples}')
report = '\n'.join(summary)
Path('summary.txt').write_text(report+'\n')
print(report)
# NFC parallel LC resonance, equal capacitors and estimated net differential parasitic C
with open('tuning.csv','w') as f:
 c=csv.writer(f);c.writerow(['L_uH','each_pF','parasitic_pF','ideal_MHz'])
 for l in np.arange(2,2.81,.05):
  for cp in [4,7,10,13]:
   for each in [82,91,100,110,120]:
    c.writerow([round(l,3),each,cp,round(1/(2*math.pi*math.sqrt(l*1e-6*(each/2+cp)*1e-12))*1e-6,3)])
