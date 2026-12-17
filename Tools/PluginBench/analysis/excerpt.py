import sys, os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sys, numpy as np, wavio, struct
src,dst,start,length=sys.argv[1],sys.argv[2],float(sys.argv[3]),float(sys.argv[4])
sr,a=wavio.read(src); seg=a[int(start*sr):int((start+length)*sr)]
m=seg.mean(1); w=sr//20; n=len(m)//w
r=np.sqrt((m[:n*w].reshape(n,w)**2).mean(1)+1e-20); thr=r.max()*10**(-30/20)
voiced=np.sqrt((r[r>thr]**2).mean())
g=10**(-20/20)/voiced; seg=seg*g
fade=int(0.01*sr); ramp=np.linspace(0,1,fade)[:,None]; seg[:fade]*=ramp; seg[-fade:]*=ramp[::-1]
print(f"gain {20*np.log10(g):+.1f} dB, peak {20*np.log10(abs(seg).max()):.1f} dBFS, sr {sr}")
d=seg.astype('<f4').tobytes()
with open(dst,'wb') as f:
    f.write(b'RIFF'+struct.pack('<I',36+len(d))+b'WAVEfmt '+struct.pack('<IHHIIHH',16,3,2,sr,sr*8,8,32)+b'data'+struct.pack('<I',len(d))+d)
