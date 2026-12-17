#!/bin/sh
# Re-rend tous les jobs BigVoix (après recompilation) et relance les analyses.
cd "$(dirname "$0")/.."
B=build/PluginBench_artefacts/Release/PluginBench.exe; V=/c/BigVoix/TestAudio/bench; P="C:/Program Files/Common Files/VST3/BigVoix.vst3"
$B batch "$P" $V/voix_couplet2.wav analysis/jobs_bigvoix.txt $V/couplet2 --tail 6 >/dev/null
$B batch "$P" $V/voix_couplet2.wav analysis/jobs_bigvoix_extra.txt $V/couplet2 --tail 6 >/dev/null
$B batch "$P" $V/pink_m30.wav analysis/jobs_bigvoix_synth.txt $V/pink --tail 1 >/dev/null
$B batch "$P" $V/stair_1k.wav analysis/jobs_bigvoix_synth.txt $V/stair --tail 1 >/dev/null
cd analysis
python -I compare.py C:/BigVoix/TestAudio/bench/couplet2 C:/BigVoix/TestAudio/bench/voix_couplet2.wav > report_couplet2.txt 2>/dev/null
python -I synth.py C:/BigVoix/TestAudio/bench > report_synth.txt 2>/dev/null
python -I fx2.py C:/BigVoix/TestAudio/bench/couplet2 > report_fx2.txt 2>/dev/null
