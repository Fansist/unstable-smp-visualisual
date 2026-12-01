import re,sys
from PIL import Image
AL='ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'
def decode(path):
    L=open(path).read().strip().split('\n')
    _,w,h=L[0].split(); w,h=int(w),int(h)
    pal=[tuple(int(c[i:i+2],16) for i in (0,2,4)) for c in L[1][4:].split(',')]
    data=L[2][5:]; px=[]
    for ch,n in re.findall(r'([A-Za-z])(\d*)',data): px += [AL.index(ch)]*(int(n) if n else 1)
    print(path,w,h,len(px),w*h)
    px=(px+[0]*(w*h))[:w*h]
    im=Image.new('RGB',(w,h)); im.putdata([pal[i] for i in px]); return im
import os
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data'))
for n in ('spawnkingdom','farlands'):
    im=decode(n+'.txt'); im.save(n+'.png')
