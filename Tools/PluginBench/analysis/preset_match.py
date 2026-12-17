"""Recalage des presets d'usine : pour chaque preset et chaque effet, mesure l'effet produit
par l'ancienne version (référence) puis cherche la valeur qui donne le même effet sur la nouvelle.

usage : python -I preset_match.py <ref.vst3> <new.vst3> <voix.wav> <dossier_travail>
"""
import sys, os, subprocess, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, wavio

REF, NEW, VOICE, WORK = sys.argv[1:5]
BENCH = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'build', 'PluginBench_artefacts', 'Release', 'PluginBench.exe')
sr = 44100

BASE = dict(comp=70, low=0, mid=0, hi=0, air=0, deess=35, drive=0, phone=0, doubler=0, chorus=0,
            dsend=0, dfeed=30, dfilter=50, dtime='1/16', short=0, small=0, big=0, lush=0)
PRESETS = {
 'Startup Vocal':          dict(comp=70, hi=1.5, air=2, deess=35, small=20),
 'Modern Pop Lead':        dict(comp=74, low=-1.5, mid=1.5, hi=3, air=5, deess=50, drive=18, doubler=22, dsend=16, dtime='1/8', small=15, big=22),
 'Rap Upfront Punch':      dict(comp=84, low=1, mid=2.5, hi=3.5, air=3, deess=55, drive=32, doubler=12, dsend=10, dtime='1/16', short=25, small=8),
 'Intimate Velvet':        dict(comp=62, low=2.5, mid=-1, hi=1.5, air=6.5, deess=48, drive=25, small=18, lush=28),
 'Wide Stereo Harmonies':  dict(comp=78, low=-4.5, mid=-1.5, hi=2, air=4.5, deess=65, doubler=68, chorus=25, big=32),
 'Cloudy Trap Adlib':      dict(comp=80, low=-6, hi=3, air=5, deess=55, drive=35, phone=42, chorus=35, dsend=42, dfeed=55, dtime='1/8D', lush=58),
 'Vintage Radio Intro':    dict(comp=85, drive=55, phone=88, short=30),
 'Broadcast & Podcast Pro':dict(comp=72, low=2, mid=2, hi=2.5, air=2, deess=58, short=8),
 'R&B Silk & Lush':        dict(comp=68, low=1, hi=2.5, air=6, deess=52, drive=20, doubler=28, chorus=18, dsend=24, dtime='1/4', big=25, lush=35),
}
NAMES = dict(comp='COMP', low='EQ Low', mid='EQ Mid', hi='EQ Hi', air='EQ Air (Dynamic)', deess='De-ess', drive='Drive',
             phone='Phone', doubler='Doubler', chorus='Chorus', dsend='Delay Send', dfeed='Delay Feed', dfilter='Delay Filter',
             dtime='Delay Time Division', short='Short Reverb Send', small='Small Reverb Send', big='Big Reverb Send', lush='Lush Reverb Send')
SENDS = ['dsend', 'short', 'small', 'big', 'lush']
STEREO = ['doubler', 'chorus']

def line(name, s): return name + ' | ' + ' | '.join(f'{NAMES[k]}={v}' for k, v in s.items())

def render(plugin, jobs, outdir):
    os.makedirs(outdir, exist_ok=True)
    jf = os.path.join(WORK, 'jobs_tmp.txt')
    with open(jf, 'w', encoding='utf-8') as f: f.write('\n'.join(line(n, s) for n, s in jobs) + '\n')
    r = subprocess.run([BENCH, 'batch', plugin, VOICE, jf, outdir, '--tail', '6'], capture_output=True, text=True)
    bad = [l for l in r.stdout.splitlines() if not l.startswith(('OK', 'Entr'))]
    if bad: print('\n'.join(bad))

def load(d, n): return wavio.read(os.path.join(d, n + '.wav'))[1]

x = wavio.read(VOICE)[1].mean(1); N = len(x)
W = int(0.05 * sr); nF = N // W
fx = np.sqrt((x[:nF * W].reshape(nF, W) ** 2).mean(1)); voiced = fx > fx.max() * 10 ** (-35 / 20)
def specF(m):
    M = m[:nF * W].reshape(nF, W); return np.abs(np.fft.rfft(M * np.hanning(W), axis=1)) ** 2
fW = np.fft.rfftfreq(W, 1 / sr)
Fi = specF(x); ratio = 10 * np.log10((Fi[:, (fW > 5000) & (fW < 10000)].sum(1) + 1e-20) / (Fi[:, (fW > 200) & (fW < 2000)].sum(1) + 1e-20))
sib = voiced & (ratio > np.percentile(ratio[voiced], 85))

def m_send(a, base):
    n = min(len(a), len(base)); wet = a[:n] - base[:n]
    return 10 * np.log10(np.mean(wet ** 2) / np.mean(base ** 2) + 1e-20)
def m_deess(a, base):
    A = specF(a[:N].mean(1)); B = specF(base[:N].mean(1)); sel = (fW > 5000) & (fW < 10000)
    return 10 * np.log10(A[sib][:, sel].sum() / B[sib][:, sel].sum())
def m_sm(a, base):
    a = a[:N]; m = (a[:, 0] + a[:, 1]) / 2; s = (a[:, 0] - a[:, 1]) / 2
    return 10 * np.log10(np.mean(s ** 2) / np.mean(m ** 2) + 1e-20)
NF = 4096; fF = np.fft.rfftfreq(NF, 1 / sr); win = np.hanning(NF)
def m_drive(a, base):
    a = a[:N].mean(1); b = base[:N].mean(1); h = NF // 2; Saa = Sbb = 0; Sab = 0
    for i in range(0, (N - NF) // h, 2):
        A = np.fft.rfft(b[i*h:i*h+NF] * win); B = np.fft.rfft(a[i*h:i*h+NF] * win)
        Saa = Saa + abs(A) ** 2; Sbb = Sbb + abs(B) ** 2; Sab = Sab + np.conj(A) * B
    sel = (fF > 200) & (fF < 8000); coh = abs(Sab[sel]) ** 2 / (Saa[sel] * Sbb[sel])
    return 10 * np.log10(np.sum(Sbb[sel] * (1 - coh)) / np.sum(Sbb[sel]))
pts = [250, 500, 1000, 2000, 4000, 6300]
def bands(a):
    m = a[:N].mean(1); A = specF(m).sum(0)
    return np.array([10 * np.log10(A[(fW > c / 2 ** (1 / 6)) & (fW < c * 2 ** (1 / 6))].sum() + 1e-20) for c in pts])
def m_phone(a, base):
    d = bands(a) - bands(base); return d - d.max()

METRIC = dict(dsend=m_send, short=m_send, small=m_send, big=m_send, lush=m_send, deess=m_deess,
              doubler=m_sm, chorus=m_sm, drive=m_drive, phone=m_phone)

def base_for(p, k):
    """Contexte du preset, avec le module mesuré à 0 et les autres modules qui le perturbent coupés."""
    s = dict(BASE, **PRESETS[p])
    if k in SENDS or k in STEREO:
        for o in SENDS + STEREO: s[o] = 0
    if k == 'deess': s.update(drive=0, phone=0)
    if k in ('drive', 'phone'):
        for o in SENDS + STEREO: s[o] = 0
        s['deess'] = 0
        if k == 'phone': s['drive'] = 0
    if k == 'drive': s['phone'] = 0
    s[k] = 0
    return s

result = {}
for p, vals in PRESETS.items():
    tag = ''.join(c for c in p if c.isalnum())
    result[p] = {}
    ONLY = os.environ.get('ONLY', '').split(',') if os.environ.get('ONLY') else None
    mods = [k for k in METRIC if vals.get(k, BASE.get(k, 0)) not in (0, None) and (k in vals or k == 'deess')]
    if ONLY: mods = [k for k in mods if k in ONLY]
    for k in mods:
        v = vals.get(k, BASE[k])
        b = base_for(p, k); t = dict(b); t[k] = v
        newb = dict(b); newt_extra = {}
        if k == 'dsend':
            # le feedback et le filtre du delay ont changé d'échelle : on convertit d'abord
            newb['dfeed'] = round((b['dfeed'] / 100) ** 2 / 0.012, 1); newb['dfilter'] = 70
        dref = os.path.join(WORK, 'ref', tag, k); dnew = os.path.join(WORK, 'new', tag, k)
        render(REF, [('base', b), ('test', t)], dref)
        target = METRIC[k](load(dref, 'test'), load(dref, 'base'))
        grid = list(range(0, 101, 2)) if k in SENDS else list(range(0, 101, 4))
        render(NEW, [('base', newb)] + [(f'v{g}', dict(newb, **{k: g})) for g in grid], dnew)
        nb = load(dnew, 'base'); best = None
        for g in grid:
            mv = METRIC[k](load(dnew, f'v{g}'), nb)
            err = float(np.sqrt(np.mean((np.atleast_1d(mv) - np.atleast_1d(target)) ** 2)))
            if not np.isfinite(err): continue
            if best is None or err < best[0]: best = (err, g, mv)
        result[p][k] = dict(old=v, new=best[1], err=round(best[0], 2),
                            target=np.round(np.atleast_1d(target), 1).tolist(), got=np.round(np.atleast_1d(best[2]), 1).tolist())
        if k == 'dsend': result[p]['dfeed'] = dict(old=b['dfeed'] if 'dfeed' not in vals else vals['dfeed'], new=newb['dfeed']); result[p]['dfilter'] = dict(old=50, new=70)
        print(p, k, result[p][k], flush=True)
json.dump(result, open(os.path.join(WORK, 'preset_match_' + (os.environ.get('ONLY') or 'all').replace(',', '_') + '.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
