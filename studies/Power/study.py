"""Hypothesis testing, not a device model. Run with python3 study.py and ngspice in PATH."""
import itertools,csv,re,subprocess
from pathlib import Path
base=20 # uA
jobs=[('sleeping watch',.020,1,1),('watch UI burst',4,5,1000),('continuous CPU',3.5,490,500),('BLE event',6.4,2,1000),('continuous receiver',6.26,490,500),('8 dBm radio',16.4,2,1000),('status LED',1,490,500),('audio and processing',5.5,490,500),('audio and radio peak',10,10,25),('update pulse',10,6,12)]
rows=[]
# Shared model from Rev C, ESR plus slow polarization, precharged source and main bypass
for sens in [False,True]:
 text='Rev C rail margin sweep, illustrative loads\n.options numdgt=8\n'
 cases=[]
 for v,r,c in itertools.product([2.85,3,3.15],[10,25,50,80],[15,35,60]):
  for j in ([(cap,t) for cap in (5,8,11.5) for t in (1.3,4,8)] if sens else jobs):
   i=len(cases)
   text+=f"""V{i} a{i} 0 {v}
Resr{i} a{i} b{i} {r}
Rpol{i} b{i} c{i} {r*.25}
Cpol{i} b{i} c{i} {0.04/(r*.25)}
Rpath{i} c{i} d{i} 0.2
Cbulk{i} d{i} 0 {c}u
.meas tran lo{i} MIN v(d{i})
"""
   if sens:
    cap,t=j
    # Approximate a slew controlled charge, capped by available input and switch impedance.
    text+=f"""I{i} d{i} 0 {base}u
Vgate{i} g{i} 0 PWL(0 0 1m 0 1.002m 1)
Bsw{i} d{i} s{i} I=V(g{i})*min({v*cap/t}m,max(0,(V(d{i})-V(s{i}))/0.15))
Cs{i} s{i} 0 {cap}u
Rleak{i} s{i} 0 10meg
"""
    cases.append([v,r,c,'power up SENS',None,None,None,cap,t])
   else:
    n,m,w,p=j
    text+=f'I{i} d{i} 0 PULSE({base}u {m}m 2m 2u 2u {w}m {p}m)\n'
    cases.append([v,r,c,n,m,w,p,None,None])
 text+=('.tran 5u 15m' if sens else '.tran 20u 250m')+'\n.end\n'
 path='wake.cir' if sens else 'normal.cir'
 Path(path).write_text(text)
 out=subprocess.run(['ngspice','-b',path],capture_output=True,text=True,check=True)
 lows={int(i):float(x) for i,x in re.findall(r'lo(\d+)\s*=\s*([-\d.e+]+)',out.stdout)}
 assert len(lows)==len(cases),out.stderr[-500:]
 for i,row in enumerate(cases): rows.append(row+[lows[i]])
with open('sweep.csv','w') as f:
 w=csv.writer(f);w.writerow(['open_V','ESR_ohm','main_uF','scenario','total_mA','width_ms','period_ms','sensor_uF','sensor_ideal_full_ramp_ms','min_V']);w.writerows(rows)
for row in rows:
 if row[:3] in ([3,25,35],[3,50,35]): print(*row)
