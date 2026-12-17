import sys, os, numpy as np, struct
out = sys.argv[1]; sr = 44100
def write(path, a):
    a = np.repeat(a[:, None], 2, 1).astype('<f4'); d = a.tobytes()
    with open(path, 'wb') as f:
        f.write(b'RIFF'+struct.pack('<I',36+len(d))+b'WAVEfmt '+struct.pack('<IHHIIHH',16,3,2,sr,sr*8,8,32)+b'data'+struct.pack('<I',len(d))+d)
rng = np.random.default_rng(1)
n = sr * 8
X = np.fft.rfft(rng.standard_normal(n)); f = np.fft.rfftfreq(n, 1/sr); X[1:] /= np.sqrt(f[1:]); X[0] = 0
p = np.fft.irfft(X, n); p *= 10**(-30/20) / np.sqrt(np.mean(p**2))
write(os.path.join(out, 'pink_m30.wav'), p)
steps = np.arange(-60, 1, 2); seg = int(0.4*sr); t = np.arange(seg*len(steps))/sr
amp = np.repeat(10**(steps/20)*np.sqrt(2), seg)
write(os.path.join(out, 'stair_1k.wav'), amp*np.sin(2*np.pi*1000*t))
