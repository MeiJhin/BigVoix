import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, wavio
V=sys.argv[1]; sr=44100
pts=[63,125,250,500,1000,2000,4000,6300,10000,16000]
def L(p,j): return wavio.read(f'{V}/{p}_{j}.wav')[1]
NF=4096; f=np.fft.rfftfreq(NF,1/sr); w=np.hanning(NF)
def xfer(a,b):  # H = Sab/Saa  (a -> b)
    h=NF//2; n=(min(len(a),len(b))-NF)//h; Saa=0; Sab=0
    for i in range(n):
        A=np.fft.rfft(a[i*h:i*h+NF]*w); B=np.fft.rfft(b[i*h:i*h+NF]*w); Saa=Saa+abs(A)**2; Sab=Sab+np.conj(A)*B
    H=abs(Sab)/(Saa+1e-30); return [20*np.log10(H[(f>c/2**(1/6))&(f<c*2**(1/6))].mean()+1e-12) for c in pts]
def echo(p,j,D):
    neu=L(p,'neutre').mean(1); wet=(L(p,j)-L(p,'neutre')).mean(1)
    dry=np.concatenate([np.zeros(D),neu])[:len(wet)]
    return xfer(dry,wet)
print('Echo 1 (500 ms) et 2 (1000 ms), fonction de transfert par bande (dB)')
print(' '*24+''.join(f'{p:>7}' for p in pts))
for j in ['delay100_mono','dly_f000','dly_f100','dly_fb60','dly_send050']:
    for p in ('ref','bigvoix'):
        e1=echo(p,j,22050); e2=echo(p,j,44100)
        print(f'{j[:12]:12s} {p:7s} e1'+''.join(f'{v:7.1f}' for v in e1))
        print(f'{"":20s} e2'+''.join(f'{v:7.1f}' for v in e2))
def lvl(p,j):
    wet=(L(p,j)-L(p,'neutre')); return 10*np.log10(np.mean(wet**2)/np.mean(L(p,'neutre')**2))
print('\nNiveau wet 50% vs 100% (dB)')
for k in ['short','small','big','lush']:
    for p in ('ref','bigvoix'):
        print(f'{k:6s} {p:8s} 100%: {lvl(p,k+"100"):6.1f}   50%: {lvl(p,k+"050"):6.1f}')
for k in ['doubler','chorus']:
    for p in ('ref','bigvoix'):
        for a in ('050','100'):
            s=L(p,k+a)[:sr*40]; m=(s[:,0]+s[:,1])/2; d=(s[:,0]-s[:,1])/2
            n0=L(p,'neutre')[:sr*40].mean(1)
            print(f'{k}{a} {p:8s} S/M {10*np.log10(np.mean(d**2)/np.mean(m**2)):6.1f}  mid vs neutre {10*np.log10(np.mean(m**2)/np.mean(n0**2)):+5.1f}  side/neutre par bande '
                  + ' '.join(f'{v:6.1f}' for v in xfer(n0, d)) )
