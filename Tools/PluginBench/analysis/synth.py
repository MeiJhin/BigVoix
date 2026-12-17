import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, wavio
V = sys.argv[1]; sr = 44100
def L(d, n): return wavio.read(f'{V}/{d}/{n}.wav')[1].mean(1)
# ---- EQ : fonction de transfert sur bruit rose (rendu / neutre), lissage 1/6 oct
NF = 8192; f = np.fft.rfftfreq(NF, 1/sr)
def psd(a):
    a = a[sr:8*sr]; h = NF//2; w = np.hanning(NF); acc = 0
    for i in range((len(a)-NF)//h): acc = acc + np.abs(np.fft.rfft(a[i*h:i*h+NF]*w))**2
    return acc
pts = [40,63,100,160,250,400,630,800,1000,1250,1600,2000,2500,3150,4000,5000,6300,8000,10000,12500,16000]
def at(ratio):
    return [10*np.log10(ratio[(f>c/2**(1/12))&(f<c*2**(1/12))].mean()) for c in pts]
inp = psd(wavio.read(f'{V}/pink_m30.wav')[1].mean(1))
print('Hz        ' + ''.join(f'{p:>6}' for p in pts))
for p in ('ref','bigvoix'):
    print(f'{p}_neutre/in'[:10].ljust(10) + ''.join(f'{v:6.1f}' for v in at(psd(L('pink',f'{p}_neutre'))/inp)))
for p in ('ref',):
    print('lv_compoff'.ljust(10) + ''.join(f'{v:6.1f}' for v in at(psd(L('pink','ref_compswitchoff'))/inp)))
for j in ['low_p15','low_m15','mid_p15','mid_m15','hi_p15','hi_m15','air_p15','air_m15']:
    for p in ('ref','bigvoix'):
        r = psd(L('pink',f'{p}_{j}'))/psd(L('pink',f'{p}_neutre'))
        print(f'{j[:7]}{p[0]}'.ljust(10) + ''.join(f'{v:6.1f}' for v in at(r)))
# ---- Compresseur : escalier 1 kHz
steps = np.arange(-60, 1, 2); seg = int(0.4*sr)
def stair(a):
    lv=[]; 
    for i in range(len(steps)):
        s = a[i*seg + int(0.3*sr): (i+1)*seg]; lv.append(20*np.log10(np.sqrt(np.mean(s**2))*np.sqrt(2)+1e-12))
    return np.array(lv)
print('\nCOMP statique (1 kHz) : niveau de sortie crête-équivalent (dBFS) selon l\'entrée')
show = [-60,-50,-40,-30,-24,-20,-16,-12,-8,-4,0]
print('entrée          ' + ''.join(f'{s:>6}' for s in show))
idx = [list(steps).index(s) for s in show]
for j in ['neutre','compswitchoff','comp030','comp050','comp070','comp070off','comp100']:
    for p in ('ref','bigvoix'):
        n = f'{V}/stair/{p}_{j}.wav'
        if not os.path.exists(n): continue
        lv = stair(L('stair', f'{p}_{j}'))
        print(f'{j[:9]} {p[:6]}'.ljust(16) + ''.join(f'{lv[i]:6.1f}' for i in idx))
