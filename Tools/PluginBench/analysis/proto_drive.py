import sys; sys.path.insert(0,'.')
import numpy as np, wavio
V='C:/BigVoix/TestAudio/bench/couplet2'; sr=44100
pts=[63,125,250,500,1000,2000,4000,6300,10000,16000]
NF=4096; f=np.fft.rfftfreq(NF,1/sr); w=np.hanning(NF)
def an(a,b):
    h=NF//2; n=(min(len(a),len(b))-NF)//h; Saa=Sbb=0; Sab=0
    for i in range(0,n,2):
        A=np.fft.rfft(a[i*h:i*h+NF]*w); B=np.fft.rfft(b[i*h:i*h+NF]*w); Saa=Saa+abs(A)**2; Sbb=Sbb+abs(B)**2; Sab=Sab+np.conj(A)*B
    H=abs(Sab)/Saa; coh=abs(Sab)**2/(Saa*Sbb); res=Sbb*(1-coh)
    band=lambda X,c:X[(f>c/2**(1/6))&(f<c*2**(1/6))].mean()
    return np.array([20*np.log10(band(H,c)) for c in pts]), np.array([10*np.log10(band(res,c)/band(Saa,c)+1e-12) for c in pts])
tgt={0.5:an(wavio.read(f'{V}/ref_neutre.wav')[1].mean(1),wavio.read(f'{V}/ref_drive050.wav')[1].mean(1)),
     1.0:an(wavio.read(f'{V}/ref_neutre.wav')[1].mean(1),wavio.read(f'{V}/ref_drive100.wav')[1].mean(1))}
x=wavio.read(f'{V}/bigvoix_neutre.wav')[1].mean(1)[:sr*40]
def drive(x,a,k,p,mk):
    g=1+k*a; s=np.tanh(g*x)/g*(1+mk*a)*g**0.5   # sat with partial makeup
    m=a**p
    return (1-m)*x+m*s
best=None
for k in [4,8,12,16,24,32]:
  for p in [0.5,0.75,1.0]:
    for mk in [0,0.5,1,2]:
      e=0
      for a,(tl,td) in tgt.items():
        l,d=an(x,drive(x,a,k,p,mk)); e+=np.mean((l-tl)**2)+0.5*np.mean((d-td)**2)
      if best is None or e<best[0]: best=(e,k,p,mk)
print(best)
e,k,p,mk=best
for a,(tl,td) in tgt.items():
    l,d=an(x,drive(x,a,k,p,mk)); print(a,'lin',np.round(l,1),'\n    tgt',np.round(tl,1),'\n   dist',np.round(d,1),'\n    tgt',np.round(td,1))
