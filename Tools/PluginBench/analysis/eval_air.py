import sys; sys.path.insert(0,'.')
import numpy as np, wavio
sr=44100; d=np.load('air_d.npy'); y=np.load('air_y.npy'); hf=np.load('air_hf.npy')
x=wavio.read('C:/BigVoix/TestAudio/bench/couplet2/bigvoix_neutre.wav')[1][:sr*40].mean(1)
xin=wavio.read('C:/BigVoix/TestAudio/bench/voix_couplet2.wav')[1][:sr*40].mean(1)
W=int(0.05*sr); nF=len(x)//W
def F(s): 
    m=s[:nF*W].reshape(nF,W); return np.abs(np.fft.rfft(m*np.hanning(W),axis=1))**2
f=np.fft.rfftfreq(W,1/sr)
Fi=F(xin); r=10*np.log10((Fi[:,(f>5000)&(f<10000)].sum(1)+1e-20)/(Fi[:,(f>200)&(f<2000)].sum(1)+1e-20))
rms=np.sqrt((xin[:nF*W].reshape(nF,W)**2).mean(1)); voiced=rms>rms.max()*10**(-35/20)
sib=voiced&(r>np.percentile(r[voiced],85)); vow=voiced&(r<np.percentile(r[voiced],50))
sel=(f>8000)&(f<16000); B=F(x)[:,sel].sum(1)
def soft(v,t,ra,k):
    o=v-t; g=np.where(o<=-k/2,0,np.where(o>=k/2,o*(1-1/ra),(1-1/ra)*(o+k/2)**2/(2*k))); return g
def score(thr,ra,mx,extra=0):
    gr=np.minimum(mx,soft(d,thr,ra,6)); out=(y-(1-10**(-gr/20))*hf)*10**(extra/20)
    A=F(out)[:,sel].sum(1); return 10*np.log10(A[sib].sum()/B[sib].sum()),10*np.log10(A[vow].sum()/B[vow].sum())
print('sans dyn', score(100,4,0))
best=[]
for thr in [-12,-8,-5,-2,0,3,6]:
  for ra in [2,4,8]:
    for mx in [6,9,12]:
      s,v=score(thr,ra,mx); best.append(((s-4.4)**2+(v-8.7)**2,thr,ra,mx,round(s,1),round(v,1)))
best.sort(); print(best[:6])
