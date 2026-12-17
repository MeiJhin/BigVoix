# BigVoix — contexte projet

Plug-in vocal tout-en-un (*vocal channel strip*) de **BigAudio**, en C++20 / JUCE 8.
Identité visuelle propre (bois prune + néon violet, personnage cartoon). L'utilisateur parle français : répondre en français.

- **Version** : définie une seule fois dans `CMakeLists.txt` → `project(BigVoix VERSION x.y.z)`.
  Le code lit `JucePlugin_VersionString`, le workflow macOS lit `CMakeLists.txt`. À aligner à la main : `Installer/installer_win.iss` (`MyAppVersion`).
- **Identité Big Suite** (commune à tous les plug-ins de l'utilisateur) : `COMPANY_NAME "Big Suite"`, `VST3_CATEGORIES "Fx" "Big Suite"`, copyright « BigAudio - Big Suite par Big Stealth ». Codes `BgAu` / `BgVx` inchangés (projets existants).
- **Formats** : VST3, AU (macOS), Standalone. AAX si `-DJUCE_AAX_SDK_PATH=...` est fourni. (CLAP retiré en 1.0.1.)
- **Bus** : entrée mono ou stéréo → sortie stéréo.

## Contraintes absolues
- **0 échantillon de latence** (`setLatencySamples(0)`) : pas de lookahead, pas de FIR phase linéaire, pas de suréchantillonnage. Le plug-in sert au monitoring en direct pendant l'enregistrement.
- **Temps réel strict dans `processBlock()`** : aucune allocation, aucun verrou, aucun appel système. Toute la mémoire est allouée dans `prepare()`.
- Tout changement de paramètre audible doit être lissé (`juce::SmoothedValue`) pour éviter les clics.
- UI ↔ audio uniquement via atomiques (`BigVoixParamRefs`, `BigVoixTelemetry`), lecture `memory_order_relaxed`.

## Build (Windows, PowerShell)
```powershell
Stop-Process -Name "BigVoix" -Force -ErrorAction SilentlyContinue
cmake -B build -S .
cmake --build build --config Release
& ".\build\BigVoix_artefacts\Release\Standalone\BigVoix.exe"
```
- Générateur : Visual Studio 18 2026, MSVC `/W4 /permissive-`, runtime statique `/MT`, Release en `/fp:fast` + LTO, **sans `/arch:AVX2`** (SSE2 x64 de base : le plug-in doit tourner sur tous les CPU 64 bits ; le coût CPU mesuré est quasi identique).
- `COPY_PLUGIN_AFTER_BUILD TRUE` : chaque build écrase `C:\Program Files\Common Files\VST3\BigVoix.vst3`.
- `JUCE/` est une jonction NTFS locale vers une copie de JUCE (ignorée par git). En CI, JUCE 8.0.4 est cloné.
- Pas de tests automatisés : vérifier en compilant (0 erreur, 0 warning dans `Source/`) puis à l'oreille dans le Standalone.

## Distribution
- **Windows** : Inno Setup 6, `Installer/installer_win.iss` (dossier `Installer/` ignoré par git). Installe le VST3 dans `Common Files\VST3` + le Standalone.
- **macOS** : `.github/workflows/build_installers.yml` (à chaque push sur `main`) → binaire universel arm64+x86_64, signature ad-hoc, `pkgbuild`. Le `.pkg` (+ `.zip`) est un **artifact** du workflow.
- **Release** : pousser une étiquette `vX.Y.Z` (= version de CMakeLists) crée la release GitHub avec le `.pkg` et son `.zip`, notes dans `.github/RELEASE_NOTES.md`, guides d'installation `docs/INSTALLATION-Windows.txt` et `docs/INSTALLATION-Mac.txt` joints automatiquement. Ajouter ensuite à la main l'`.exe` Windows et son `.zip` (Inno Setup en local).
- Presets utilisateur : XML `.bigvoix_preset` dans `Documents/BigVoix/`. Les flèches parcourent les presets d'usine puis les presets utilisateur (ordre alphabétique, `getUserPresetFiles()`).

## Fichiers
- `Source/PluginProcessor.h` : IDs des paramètres (`BigVoixParamIDs`), 21 divisions de delay (`BigVoixRhythm`), `BigVoixParamRefs`, `BigVoixTelemetry`, `BigVoixPresetData`, layout APVTS.
- `Source/PluginProcessor.cpp` : `processBlock()` (ordre de la chaîne), bypass, 9 presets d'usine, sauvegarde d'état XML.
- `Source/DSP/BigVoixCoreDSP.h` : filtres TPT/biquad, `AutoSleepTracker`, `InputStageModule`, `ThreeStageVocalComp`, `VocalEQ4Band`, `VocalFXRack`.
- `Source/DSP/BigVoixSpaceDSP.h` : `VocalAutoDucker`, `DuckedPingPongDelay`, `ParallelReverbsRack`, `OutputStageModule`.
- `Source/GUI/BigVoixLookAndFeel.h` : palette `BigVoixColors`, `BigVoixKnob`, dessin des bandeaux bois et du personnage.
- `Source/PluginEditor.*` : canevas fixe 1040×585 mis à l'échelle (66–150 %) par `AffineTransform`, timer 60 Hz, menus, souris.

## Chaîne du signal
1. **Entrée** : gain IN ±24 dB ; Low cut 108 Hz 18 dB/oct (activé par défaut) ; vumètre RMS avec zone BEST −22…−14 dBFS ; clip réinitialisable au clic.
   **Auto input** : écoute 10 s de voix réelle (> −42 dBFS, pause dans les silences) puis règle IN pour −18 dBFS RMS. Un clic ailleurs annule.
   Sans verrou : l'UI dépose une demande atomique (`autoInputRequest`) exécutée par le thread audio ; le résultat est appliqué au paramètre IN par le `timerCallback()` du processeur (20 Hz, thread des messages).
2. **COMP** (0–100 %, défaut 70 ; clic sur « COMP » = couper, fondu 20 ms, paramètre `comp_bypass`) : compresseur crête feed-forward (attaque 2 ms, relâchement 60 ms, knee 10 dB, sidechain coupe-bas 95 Hz).
   Densité calée sur la référence, **volume constant** (le make-up compense pour une voix dans la zone BEST) : 0 % compresse déjà (seuil −29 dBFS, ratio 2,5),
   le seuil descend doucement jusqu'à −32 dBFS à 70 %, puis 70→100 % passe en mode limiteur (−38 dBFS, ratio 14). Courbe dans `ThreeStageVocalComp::updateCurve()`.
3. **EQ** (bypass au clic sur « EQ ») : pré-EQ fixe (−1,2 dB à 630 Hz, plateau +1,2 dB au-dessus de 1,28 kHz). ±15 dB, courbes larges :
   Low shelf 99 Hz Q 0,44 ; Mid cloche 706 Hz Q 0,35 ; Hi cloche 3,9 kHz Q 0,25 ; Air shelf 9,85 kHz Q 0,5 en boost (+ creux compensatoire à 5 kHz), 8,8 kHz Q 0,66 en coupe.
   Air est un shelf dynamique : quand la bande des sifflantes (~6 kHz) domine le signal, le boost est réduit (jusqu'à −9 dB du boost). Sur voix : ≈ +8,5 dB sur les voyelles, +4,5 dB sur les « S » à +15.
4. **FX** (bypass au clic sur « FX ») :
   - De-ess : bande ~9,5 kHz, détection relative (sifflantes vs signal complet), n'agit pas sur les voyelles. LED. Entrée progressive : 5 % ≈ −0,5 dB, 25 % ≈ −2 dB, 100 % ≈ −4,4 dB sur les « S ».
   - Drive : saturation tanh pleine bande (pas de bosse de médiums), compensée en niveau.
   - Phone : passe-haut + passe-bas Butterworth 6e ordre, 100 % mouillé ; 50 % ≈ 510 Hz–10 kHz, 100 % ≈ 950 Hz–5,2 kHz. Drive + Phone = mégaphone (la saturation passe dans le filtre).
   - Doubler : copie fixe à 3,7 ms (effet Haas) injectée en Side pur (−L / +R), même niveau que la voix à 100 % → très large, s'annule en mono.
   - Chorus : fondu voix / copies modulées en opposition L-R (moitié-moitié à 100 %).
5. **Auto-ducking** : la voix après les FX atténue DLY et REV de 1,5 dB au plus (les effets restent présents pendant le chant).
6. **DLY** : Send (0 % laisse finir les échos), clic sur « DLY » = coupe la sortie. Courbe d'envoi x^2,5 : 100 % → 1er écho à −4,5 dB, 50 % → −19,5 dB.
   Feed 0–95 % (×1,2 en interne, plafonné à 0,97). Filter dans la boucle : 0 % = plein spectre, 50 % ≈ 120 Hz–5,8 kHz, 100 % = bande étroite autour de 1 kHz.
   Ping-pong : écho G, puis D au même niveau, le feedback s'applique à chaque aller-retour. Désactivé = delay mono centré.
   Time : 21 divisions synchronisées au tempo, de 1/32T à 2/1D (7 valeurs × T/normale/D). Les presets désignent une division par son nom (`BigVoixRhythm::divisionIndex("1/8D")`), jamais par un numéro.
   Les états et presets portent `delayDivTable="2"`. Sans cet attribut (ancienne table 1/32…4/1), `migrateLegacyState()` décale l'index de +1 au chargement.
7. **REV** : 4 moteurs `juce::dsp::Reverb` en parallèle, en envoi, avec Cut individuel (clic sur le nom) et global (clic sur « REV »).
   Courbe d'envoi x^1,5 (50 % ≈ −9 dB). Retour filtré par `WetBandLimiter` (passe-haut + passe-bas Butterworth 4e ordre) : reverbs sombres, sans boue ni sifflantes.
   Réglages dans les tableaux `kWetGain`, `kRoomSize`, `kDamping`, `kWidth`, `kWetHpHz`, `kWetLpHz` de `ParallelReverbsRack`.
   - Short : petite pièce (~0,4 s), moteur à lignes raccourcies (`kShortTimeScale`), 150 Hz–3,8 kHz.
   - Small : ~1,8 s, 300 Hz–3,6 kHz. Big : ~3,6 s, 240 Hz–3,7 kHz. Lush : ~7 s, 480 Hz–3 kHz, queue modulée.
8. **Auto-sleep** : De-ess, Doubler, Chorus, Delay et les 4 reverbs se mettent en veille si leur réglage est à 0 et leur sortie < −80 dBFS pendant 200 ms. Leur état est exposé via `*TailActive`.
   **Queue annoncée au DAW** (`getTailLengthSeconds()`) : calculée d'après les réglages (tempo, division, feedback, ping-pong, reverbs actives), échos jusqu'à −60 dB + reverb, plafonnée à 60 s.
9. **Sortie** : anti-sub 40 Hz (2e ordre, même bouton que le Low cut), gain OUT ±24 dB, limiteur de sécurité −0,1 dBFS, vumètre + clip.
   Le Low cut d'entrée (3e ordre, 108 Hz) et l'anti-sub donnent ensemble ≈ −13 dB à 63 Hz.

## Calibrage (banc d'essai)
`Tools/PluginBench` : hôte VST3 en ligne de commande (`list` = paramètres, `batch` = rendus WAV avec réglages), voir l'en-tête de `Main.cpp`.
`Tools/PluginBench/analysis/` : listes de rendus (`jobs_*.txt`), mesures Python/numpy (`compare.py`, `synth.py`, `fx2.py`), `rerun_bigvoix.sh` (re-rend et re-mesure BigVoix après compilation).
Les extraits et rendus sont dans `TestAudio/bench/` (ignoré par git). Le plug-in de référence a besoin d'environ 300 ms de boucle de messages après chargement (`--warmup 1000`), sinon il sort du silence.

## UI
- Knob gris ardoise (inactif) / violet (actif). Un knob DLY/REV reste violet si son envoi > 0 **ou** si sa queue résonne (`*TailActive`). Il devient gris si sa section ou sa reverb est coupée.
- Chaque section se coupe en cliquant sur son nom : COMP (sous le gros knob), EQ, FX, DLY, REV, et chaque reverb.
- Double-clic = valeur par défaut, Ctrl/Cmd+clic = saisie au clavier, infobulle pendant le glissement.
- Bypass global (synchronisé avec le DAW) : clic sur la bouche du personnage ou sur le bandeau logo, avec curseur main au survol.
- Couleurs clés : fond gauche `#3B1054`→`#240836`, halo `#9333EA`, bandeaux `#1A0726` / bordures `#2E1042`, logo `#D8B4FE`, knob actif `#A855F7`→`#7E22CE`, inactif `#6B7280`, vumètres `#A855F7`→`#EC4899`, clip `#F43F5E`, texte `#E9D5FF`.

## Points connus, non traités
- Presets d'usine recalés sur le son de la 1.0.0 (`analysis/preset_match.py`, référence compilée dans un worktree `C:\BigVoix_ref`). Exceptions : « Vintage Radio Intro » (−9,5 dB, bande différente : le Phone calibré n'assombrit pas les aigus) et « Cloudy Trap Adlib » (−3,4 dB). Les presets ne règlent pas IN/OUT.
- Pas de manuel PDF dans le dépôt.
