import math,collections,sys
for path in sys.argv[1:]:
 tt=collections.Counter(); via=collections.Counter()
 for l in open(path):
  n,z,*p=l.split()
  if z=='V': via[n]+=1;continue
  q=list(map(float,p));t=list(zip(q[::2],q[1::2]))
  tt[n]+=sum(math.dist(a,b) for a,b in zip(t,t[1:]))
 print(path,sum(tt.values()),sum(via.values()))
 for key in ['AUX1 AUX2 AUX3 AUX4 AUX5 AUX6','RED GREEN BLUE','WS BCLK SD','SCL2 SDA2','GND']:
  print(key, sum(tt[n] for n in key.split()),sum(via[n] for n in key.split()))
