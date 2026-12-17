"""Compare les rendus Ref / BigVoix produits par PluginBench.

usage : python -I compare.py <dossier_rendus> <entree.wav> [tail_s]
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, wavio

d, inPath = sys.argv[1], sys.argv[2]
TAIL = float(sys.argv[3]) if len(sys.argv) > 3 else 6.0
sr, x = wavio.read(inPath)
N = len(x)

def load(name):
    p = os.path.join(d, name + '.wav')
    return wavio.read(p)[1] if os.path.exists(p) else None

def db(v): return 20 * np.log10(np.maximum(v, 1e-12))

# --- trames voisées (sur l'entrée) ------------------------------------------
W = int(0.05 * sr)
nF = N // W
xm = x.mean(1)
frms = np.sqrt((xm[:nF * W].reshape(nF, W) ** 2).mean(1))
voiced = frms > frms.max() * 10 ** (-35 / 20)

def frame_db(sig):
    m = sig[:nF * W].mean(1) if sig.ndim > 1 else sig[:nF * W]
    return db(np.sqrt((m.reshape(nF, W) ** 2).mean(1)))

def rms_voiced(sig): return db(np.sqrt(np.mean(10 ** (frame_db(sig)[voiced] / 10))))

# --- spectre en tiers d'octave ----------------------------------------------
centers = np.array([63, 80, 100, 125, 160, 200, 250, 315, 400, 500, 630, 800, 1000, 1250, 1600,
                    2000, 2500, 3150, 4000, 5000, 6300, 8000, 10000, 12500, 16000], float)
NFFT = 4096
win = np.hanning(NFFT)
freqs = np.fft.rfftfreq(NFFT, 1 / sr)

def spectrum(sig, start=0, stop=None):
    m = sig[start:stop].mean(1)
    hop = NFFT // 2
    n = (len(m) - NFFT) // hop
    acc = np.zeros(len(freqs))
    for i in range(max(n, 0)):
        acc += np.abs(np.fft.rfft(m[i * hop:i * hop + NFFT] * win)) ** 2
    out = []
    for c in centers:
        sel = (freqs >= c / 2 ** (1 / 6)) & (freqs < c * 2 ** (1 / 6))
        out.append(acc[sel].mean() + 1e-30)
    return 10 * np.log10(np.array(out))

def band_line(diff):
    pick = [63, 125, 250, 500, 1000, 2000, 4000, 6300, 10000, 16000]
    return ' '.join(f'{diff[list(centers).index(p)]:+5.1f}' for p in pick)

BAND_HDR = '   63   125   250   500    1k    2k    4k  6.3k   10k   16k'

# --- dynamique -----------------------------------------------------------------
def dyn_stats(sig):
    fd = frame_db(sig)[voiced]
    lo, hi = np.percentile(fd, [10, 95])
    xin = frame_db(x)[voiced]
    slope = np.polyfit(xin, fd, 1)[0]            # pente sortie/entrée -> 1/ratio
    peak = db(np.abs(sig[:N]).max())
    return rms_voiced(sig), hi - lo, slope, peak

# --- effets en envoi : wet = rendu - neutre ------------------------------------
def wet_stats(wet, dry):
    wl, wr = wet[:, 0], wet[:, 1]
    lvl = rms_voiced(wet) - rms_voiced(dry)
    corr = np.corrcoef(wl[:N], wr[:N])[0, 1]
    side = db(np.sqrt(np.mean(((wl - wr) / 2) ** 2))) - db(np.sqrt(np.mean(((wl + wr) / 2) ** 2)) + 1e-12)
    # décroissance de la queue : enveloppe 20 ms sur la fin
    tail = wet[N:].mean(1) if len(wet) > N else wet[-int(TAIL * sr):].mean(1)
    ew = int(0.02 * sr)
    k = len(tail) // ew
    env = db(np.sqrt((tail[:k * ew].reshape(k, ew) ** 2).mean(1)))
    t = np.arange(k) * 0.02
    top = env.max()
    sel = (env < top - 5) & (env > top - 35)
    rt60 = (-60 / np.polyfit(t[sel], env[sel], 1)[0]) if sel.sum() > 5 else float('nan')
    return lvl, corr, side, rt60

def delay_taps(wet, dry):
    """Retards et niveaux des échos (corrélation croisée L et R avec le sec)."""
    res = {}
    ref = dry[:N].mean(1)
    seg = int(4 * sr)
    for ch, name in ((0, 'L'), (1, 'R')):
        w = wet[:N + seg, ch]
        L = 1 << int(np.ceil(np.log2(len(w) + len(ref))))
        cc = np.fft.irfft(np.fft.rfft(w, L) * np.conj(np.fft.rfft(ref, L)), L)[:seg]
        cc = np.abs(cc) / (np.sum(ref ** 2) + 1e-20)
        taps = []
        c = cc.copy()
        for _ in range(4):
            i = int(c.argmax())
            if c[i] < 1e-3: break
            taps.append((i / sr * 1000, db(c[i])))
            c[max(0, i - int(0.03 * sr)):i + int(0.03 * sr)] = 0
        res[name] = sorted(taps)
    return res

# ------------------------------------------------------------------------------
specIn = spectrum(x, 0, N)
out = []
P = lambda *a: out.append(' '.join(str(v) for v in a))

neutral = {p: load(f'{p}_neutre') for p in ('ref', 'bigvoix')}
specNeutral = {p: spectrum(neutral[p], 0, N) for p in neutral}

P('=== Entrée :', inPath, f'  RMS voisé {rms_voiced(x):.1f} dBFS  dynamique P95-P10 {dyn_stats(x)[1]:.1f} dB')
P('\n=== NEUTRE (sortie - entrée), en dB par bande')
P(f'{"":10s}' + BAND_HDR)
for p in neutral:
    P(f'{p:10s}' + band_line(specNeutral[p] - specIn))

P('\n=== DYNAMIQUE   RMS voisé | dynamique P95-P10 | pente sortie/entrée | crête')
for job in ['neutre', 'comp030', 'comp050', 'comp070', 'comp100', 'defaults']:
    for p in neutral:
        s = load(f'{p}_{job}')
        r, dr, sl, pk = dyn_stats(s)
        P(f'{job:10s} {p:8s} {r:6.1f} dB | {dr:5.1f} dB | {sl:4.2f} | {pk:6.1f} dBFS')

P('\n=== EQ / FX en insert : (rendu - neutre du même plug-in), dB par bande   + écart de RMS')
P(f'{"":22s}' + BAND_HDR + '    dRMS')
for job in ['low_p15', 'low_m15', 'mid_p15', 'mid_m15', 'hi_p15', 'hi_m15', 'air_p15', 'air_m15',
            'deess050', 'deess100', 'drive050', 'drive100', 'phone050', 'phone100', 'megaphone']:
    for p in neutral:
        s = load(f'{p}_{job}')
        diff = spectrum(s, 0, N) - specNeutral[p]
        P(f'{job:12s} {p:9s}' + band_line(diff) + f'   {rms_voiced(s) - rms_voiced(neutral[p]):+5.1f}')

P('\n=== DE-ESS : réduction 5–10 kHz sur les trames les plus sifflantes vs les autres')
def sib_profile(sig):
    m = sig[:nF * W].mean(1).reshape(nF, W)
    F = np.abs(np.fft.rfft(m * np.hanning(W), axis=1)) ** 2
    f = np.fft.rfftfreq(W, 1 / sr)
    hi = F[:, (f > 5000) & (f < 10000)].sum(1)
    lo = F[:, (f > 200) & (f < 2000)].sum(1)
    return hi, lo
hiIn, loIn = sib_profile(x)
ratio = 10 * np.log10((hiIn + 1e-20) / (loIn + 1e-20))
sib = voiced & (ratio > np.percentile(ratio[voiced], 85))
vow = voiced & (ratio < np.percentile(ratio[voiced], 50))
for job in ['deess050', 'deess100']:
    for p in neutral:
        hN, lN = sib_profile(neutral[p]); hJ, lJ = sib_profile(load(f'{p}_{job}'))
        rs = 10 * np.log10(hJ[sib].sum() / hN[sib].sum()); rv = 10 * np.log10(hJ[vow].sum() / hN[vow].sum())
        P(f'{job:10s} {p:8s} sifflantes {rs:+5.1f} dB | voyelles (aigus) {rv:+5.1f} dB')

P('\n=== AIR dynamique : gain 8–16 kHz sur sifflantes vs voyelles')
for p in neutral:
    hN, _ = sib_profile(neutral[p])
    s = load(f'{p}_air_p15')
    m = s[:nF * W].mean(1).reshape(nF, W); mN = neutral[p][:nF * W].mean(1).reshape(nF, W)
    f = np.fft.rfftfreq(W, 1 / sr); sel = (f > 8000) & (f < 16000)
    A = (np.abs(np.fft.rfft(m * np.hanning(W), axis=1)) ** 2)[:, sel].sum(1)
    B = (np.abs(np.fft.rfft(mN * np.hanning(W), axis=1)) ** 2)[:, sel].sum(1)
    P(f'air_p15    {p:8s} sifflantes {10*np.log10(A[sib].sum()/B[sib].sum()):+5.1f} dB | voyelles {10*np.log10(A[vow].sum()/B[vow].sum()):+5.1f} dB')

P('\n=== ENVOIS (wet = rendu - neutre) : niveau wet/sec | corr L/R | side/mid | RT60 de la queue')
P(f'{"":22s}' + BAND_HDR + '  (spectre wet - spectre sec)')
for job in ['short100', 'small100', 'big100', 'lush100', 'delay100', 'delay100_mono', 'doubler100', 'chorus100']:
    for p in neutral:
        s = load(f'{p}_{job}')
        n = min(len(s), len(neutral[p]))
        wet = s[:n] - neutral[p][:n]
        lvl, corr, side, rt = wet_stats(wet, neutral[p][:n])
        P(f'{job:12s} {p:9s} wet {lvl:+5.1f} dB | corr {corr:+.2f} | S/M {side:+5.1f} dB | RT60 {rt:5.2f} s')
        P(f'{"":22s}' + band_line(spectrum(wet, 0, N) - specNeutral[p]))
        if job.startswith('delay'):
            taps = delay_taps(wet, neutral[p])
            P(f'{"":22s}échos L ' + ', '.join(f'{t:.0f} ms {g:+.1f}' for t, g in taps['L'])
              + ' | R ' + ', '.join(f'{t:.0f} ms {g:+.1f}' for t, g in taps['R']))

print('\n'.join(out))
