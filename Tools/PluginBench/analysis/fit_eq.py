import numpy as np, itertools
sr=44100
pts=np.array([63,100,160,250,400,630,800,1000,1250,1600,2000,2500,3150,4000,5000,6300,8000,10000,12500,16000],float)
def resp(b,a,f):
    z=np.exp(-1j*2*np.pi*f/sr); return 20*np.log10(abs((b[0]+b[1]*z+b[2]*z*z)/(1+a[0]*z+a[1]*z*z)))
def rbj(kind,f0,q,g):
    A=10**(g/40); w=2*np.pi*f0/sr; c=np.cos(w); al=np.sin(w)/(2*q); s=2*np.sqrt(A)*al
    if kind=='bell': b=[1+al*A,-2*c,1-al*A]; a=[1+al/A,-2*c,1-al/A]
    elif kind=='ls': b=[A*((A+1)-(A-1)*c+s),2*A*((A-1)-(A+1)*c),A*((A+1)-(A-1)*c-s)]; a=[(A+1)+(A-1)*c+s,-2*((A-1)+(A+1)*c),(A+1)+(A-1)*c-s]
    elif kind=='hs': b=[A*((A+1)+(A-1)*c+s),-2*A*((A-1)+(A+1)*c),A*((A+1)+(A-1)*c-s)]; a=[(A+1)-(A-1)*c+s,2*((A-1)-(A+1)*c),(A+1)-(A-1)*c-s]
    elif kind=='hp': b=[(1+c)/2,-(1+c),(1+c)/2]; a=[1+al,-2*c,1-al]
    return np.array(b)/a[0], np.array(a[1:])/a[0]
def H(kind,f0,q,g,f=pts): return resp(*rbj(kind,f0,q,g),f)
def hp1(f0,f=pts):
    w=np.tan(np.pi*f0/sr); b=np.array([1,-1])/(1+w); a1=(w-1)/(1+w); z=np.exp(-1j*2*np.pi*f/sr)
    return 20*np.log10(abs((b[0]+b[1]*z)/(1+a1*z)))
T={ # Ref +15 mesures (pink), aux pts
 'low': [9.9,7.5,4.8,2.7,1.3,0.6,0.4,0.2,0.2,0.1,0.1,0,0,0,0,0,0,0,0,0],
 'mid': [1.4,2.8,5.3,8.5,12.2,14.9,14.8,13.7,12.0,10.0,8.2,6.6,5.0,3.6,2.6,1.7,1.0,0.6,0.3,0.1],
 'hi':  [0.1,0.2,0.6,1.3,2.7,4.9,6.4,7.9,9.5,11.2,12.6,13.8,14.7,15.0,14.6,13.5,11.8,9.8,7.3,3.9],
 'air': [0,0,0,0,0,-0.1,-0.2,-0.2,-0.4,-0.6,-0.9,-1.2,-1.7,-1.9,-1.6,-0.1,3.0,6.7,9.8,11.6],
 'airm':[0,0,0,0,0,0,0,0,0,0,-0.1,-0.1,-0.3,-0.7,-1.6,-3.3,-6.2,-9.5,-12.3,-13.7],
}
def fit(kind,target,g,fr,qr):
    t=np.array(target); best=None
    for f0 in fr:
        for q in qr:
            e=np.sqrt(np.mean((H(kind,f0,q,g)-t)**2))
            if best is None or e<best[0]: best=(e,f0,q)
    return best
lg=np.geomspace
print('low  ls', fit('ls',T['low'],15,lg(30,300,80),lg(0.2,1.2,40)))
print('mid  bell', fit('bell',T['mid'],15,lg(300,1500,80),lg(0.15,1.5,60)))
print('hi   bell', fit('bell',T['hi'],15,lg(1500,8000,80),lg(0.15,1.5,60)))
print('air  hs +', fit('hs',T['air'],15,lg(5000,18000,80),lg(0.4,2.5,60)))
print('air  hs -', fit('hs',T['airm'],-15,lg(5000,18000,80),lg(0.4,2.5,60)))
# low cut + secret: Ref neutre rel 1k (pink)
lv=np.array([-13.4,-3.9,-0.1,0.0,-0.6,-0.7,-0.4,0,0.4,0.8,1.1,1.3,1.4,1.5,1.6,1.5,1.2,0.8,1.3,1.7])
best=None
for fh in lg(50,120,30):
  for qh in [0.5,0.6,0.707,0.8,0.9,1.0]:
    for o1 in (0,1):
      base=H('hp',fh,qh,0)+(hp1(fh) if o1 else 0)
      for fs in lg(800,4000,25):
        for gs in np.arange(0.8,2.4,0.2):
          for qs in [0.5,0.6,0.707]:
            for fb in [400,500,630,800]:
              for gb in [-0.4,-0.8,-1.2]:
                m=base+H('hs',fs,qs,gs)+H('bell',fb,1.0,gb); m-=np.interp(1000,pts,m)
                e=np.sqrt(np.mean((m-lv)**2))
                if best is None or e<best[0]: best=(e,fh,qh,o1,fs,gs,qs,fb,gb)
print('neutre', best)
