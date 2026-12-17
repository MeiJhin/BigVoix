import sys; sys.path.insert(0,'.')
import numpy as np, wavio, math, itertools
sr=44100
V='C:/BigVoix/TestAudio/bench/couplet2'
x=wavio.read(f'{V}/bigvoix_neutre.wav')[1][:sr*40].mean(1)
def biq(kind,f0,q,g=0):
    A=10**(g/40); w=2*np.pi*f0/sr; c=np.cos(w); al=np.sin(w)/(2*q); s=2*np.sqrt(A)*al
    if kind=='hs': b=[A*((A+1)+(A-1)*c+s),-2*A*((A-1)+(A+1)*c),A*((A+1)+(A-1)*c-s)]; a=[(A+1)-(A-1)*c+s,2*((A-1)-(A+1)*c),(A+1)-(A-1)*c-s]
    if kind=='bell': b=[1+al*A,-2*c,1-al*A]; a=[1+al/A,-2*c,1-al/A]
    if kind=='hp': b=[(1+c)/2,-(1+c),(1+c)/2]; a=[1+al,-2*c,1-al]
    if kind=='bp': b=[al,0,-al]; a=[1+al,-2*c,1-al]
    return [v/a[0] for v in b],[v/a[0] for v in a[1:]]
def filt(ba,x):
    # IIR via FFT impossible ; use recursive in chunks with python loop on numpy scalars -> use lfilter-like via np
    (b0,b1,b2),(a1,a2)=ba; y=np.empty_like(x); s1=s2=0.0
    for i,v in enumerate(x.tolist()):
        o=b0*v+s1; s1=b1*v-a1*o+s2; s2=b2*v-a2*o; y[i]=o
    return y
air=15*1.2
y=filt(biq('bell',5000,0.7,-4),filt(biq('hs',9850,0.5,air),x))
hf=filt(biq('hp',9200,0.707),y); vw=filt(biq('bp',850,0.9),y)
def env(sig,att,rel):
    a=math.exp(-1/(sr*att)); r=math.exp(-1/(sr*rel)); e=0.0; out=np.empty_like(sig)
    for i,v in enumerate(np.abs(sig).tolist()):
        e = a*e+(1-a)*v if v>e else r*e+(1-r)*v; out[i]=e
    return out
res={}
for name,(f0,q) in {'bp7k':(7000,1.0),'bp6k':(6000,1.2),'hp5k':(5000,None)}.items():
    det = filt(biq('hp',f0,0.707),y) if q is None else filt(biq('bp',f0,q),y)
    for rel in (0.05,0.12):
        eh=env(det,0.001,rel); eb=env(y,0.001,rel)
        res[f'{name}_{rel}']=20*np.log10(eh+1e-9)-20*np.log10(eb+1e-9)
np.save('air_dets.npy',res,allow_pickle=True)
ev=env(vw,0.010,0.120); eh=env(hf,0.001,0.05)
d=20*np.log10(eh+1e-9)-20*np.log10(ev+1e-9)
np.save('air_d.npy',d); np.save('air_y.npy',y); np.save('air_hf.npy',hf)
print('ok', np.percentile(d,[10,50,90,99]))
