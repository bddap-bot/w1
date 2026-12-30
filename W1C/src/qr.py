import os,qrcode,base64,numpy as np,cv2
from pathlib import Path

checks = Path(__file__).resolve().parents[1]/'checks'
checks.mkdir(exist_ok=True)
os.chdir(checks)
# Fixed, public test vector only
data='W1:'+base64.b32encode(bytes(range(22))).decode().strip('=')
q=qrcode.QRCode(version=3,error_correction=qrcode.constants.ERROR_CORRECT_M,box_size=3,border=4)
q.add_data(data);q.make(fit=False)
a=np.array(q.make_image().convert('L')); b=np.full((128,128),255,np.uint8); b[8:119,8:119]=a
if not cv2.imwrite('demo.png',b):raise OSError('Failed to write demo.png')
d=cv2.QRCodeDetector()
with open('qr.txt','w') as h:
 for rot in range(4):
  for k in [1,3]:
   res=d.detectAndDecode(cv2.resize(np.rot90(b,rot),(128*k,)*2,interpolation=cv2.INTER_NEAREST))[0]
   print(rot*90,k,res==data,file=h)
   assert res==data
