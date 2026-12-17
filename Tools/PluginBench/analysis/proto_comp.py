"""Simulation du COMP : enveloppe crête (feed-forward) puis courbe de gain, calée sur la dynamique de la référence."""
import sys, os, math; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, wavio
sr=44100
EX={'couplet':'C:/BigVoix/TestAudio/bench/voix_couplet2.wav','refrain':'C:/BigVoix/TestAudio/bench/voix_ref.wav'}
TGT={'couplet':{0:(14.8,.66),30:(14.9,.66),50:(14.6,.65),70:(14.1,.64),100:(8.9,.35)},
     'refrain':{0:(15.0,.73),30:(14.7,.71),50:(14.2,.70),70:(13.5,.67),100:(7.5,.37)}}
W=int(0.05*sr)
def hp1(x,fc):
    w=math.tan(math.pi*fc/sr); g=w/(1+w); y=np.empty_like(x); z=0.0
    for i,v in enumerate(x.tolist()):
        vv=(v-z)*g; lp=vv+z; z=lp+vv; y[i]=v-lp
    return y
def env(x,att,rel):
    a=math.exp(-1/(sr*att)); r=math.exp(-1/(sr*rel)); e=0.0; out=np.empty_like(x)
    for i,v in enumerate(x.tolist()):
        e = a*e+(1-a)*v if v>e else r*e+(1-r)*v; out[i]=e
    return out
def soft(v,t,ra,k):
    o=v-t; s=1-1/ra
    return np.where(o<=-k/2,0,np.where(o>=k/2,o*s,s*(o+k/2)**2/(2*k)))
data={}
for k,p in EX.items():
    a=wavio.read(p)[1]; m=a.mean(1)
    lc=hp1(hp1(m,108),108)   # approx low cut
    fr=lambda s: 10*np.log10((s[:len(s)//W*W].reshape(-1,W)**2).mean(1)+1e-20)
    fin=fr(m); voiced=fin>fin.max()-35
    data[k]=dict(x=lc,sc=np.abs(hp1(lc,95)),fin=fin,voiced=voiced,fr=fr)
def stats(k,y):
    d=data[k]; fo=d['fr'](y)[d['voiced']]; fi=d['fin'][d['voiced']]
    lo,hi=np.percentile(fo,[10,95]); return hi-lo, np.polyfit(fi,fo,1)[0], 10*np.log10(np.mean(10**(fo/10)))
