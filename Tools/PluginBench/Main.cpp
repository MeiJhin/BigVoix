// PluginBench : banc d'essai hors ligne pour plug-ins VST3.
//
//   PluginBench list  <plugin.vst3>
//       Liste les paramètres (index, nom, valeur par défaut, textes 0..1).
//
//   PluginBench batch <plugin.vst3> <in.wav> <jobs.txt> <outdir>
//                     [--bpm 120] [--start s] [--len s] [--tail s] [--rate hz]
//       Chaque ligne de jobs.txt :   nom | Param A=valeur | Param B=valeur ...
//       Une valeur est soit un texte affiché par le plug-in ("70", "1/4", "On"),
//       soit une valeur normalisée préfixée par "n:" ("n:0.5").
//       Le plug-in est rechargé à chaque job (état d'usine garanti).

#include <juce_audio_processors/juce_audio_processors.h>
#include <juce_audio_formats/juce_audio_formats.h>

#include <cmath>
#include <iostream>
#include <optional>

using namespace juce;

namespace
{
void out (const String& s) { std::cout << s.toStdString() << std::endl; }

//==============================================================================
struct FixedPlayHead final : public AudioPlayHead
{
    double bpm = 120.0, sampleRate = 44100.0;
    int64 samplePos = 0;

    Optional<PositionInfo> getPosition() const override
    {
        PositionInfo p;
        p.setBpm (bpm);
        p.setTimeSignature (TimeSignature { 4, 4 });
        p.setTimeInSamples (samplePos);
        p.setTimeInSeconds ((double) samplePos / sampleRate);
        p.setPpqPosition ((double) samplePos / sampleRate * bpm / 60.0);
        p.setIsPlaying (true);
        return p;
    }
};

//==============================================================================
std::unique_ptr<AudioPluginInstance> loadPlugin (AudioPluginFormatManager& fm, const String& path,
                                                 double sr, int block)
{
    OwnedArray<PluginDescription> types;
    for (auto* f : fm.getFormats())
        if (f->fileMightContainThisPluginType (path))
            f->findAllTypesForFile (types, path);

    if (types.isEmpty())
    {
        out ("ERREUR : aucun plug-in trouvé dans " + path);
        return {};
    }

    String err;
    auto inst = fm.createPluginInstance (*types[0], sr, block, err);
    if (inst == nullptr)
        out ("ERREUR : chargement impossible : " + err);
    return inst;
}

void setupStereo (AudioPluginInstance& p)
{
    auto layout = p.getBusesLayout();
    if (! layout.inputBuses.isEmpty())  layout.inputBuses.getReference (0)  = AudioChannelSet::stereo();
    if (! layout.outputBuses.isEmpty()) layout.outputBuses.getReference (0) = AudioChannelSet::stereo();
    if (! p.setBusesLayout (layout))
    {
        // essai mono -> stéréo
        if (! layout.inputBuses.isEmpty()) layout.inputBuses.getReference (0) = AudioChannelSet::mono();
        p.setBusesLayout (layout);
    }
}

//==============================================================================
std::optional<double> leadingNumber (const String& s)
{
    auto t = s.trim();
    int i = 0;
    while (i < t.length() && ! (CharacterFunctions::isDigit (t[i]) || t[i] == '-' || t[i] == '+' || t[i] == '.'))
        ++i;
    if (i >= t.length()) return {};
    auto num = t.substring (i).initialSectionContainingOnly ("0123456789.-+eE");
    if (num.isEmpty() || num == "-" || num == "+") return {};
    double v = num.getDoubleValue();
    if (i > 0 && t.substring (0, i).trim().endsWithIgnoreCase ("-")) v = -v;
    return v;
}

AudioProcessorParameter* findParam (AudioPluginInstance& p, const String& name)
{
    auto params = p.getParameters();
    if (name.startsWith ("#"))
    {
        int idx = name.substring (1).getIntValue();
        return isPositiveAndBelow (idx, params.size()) ? params[idx] : nullptr;
    }
    for (auto* prm : params)
        if (prm->getName (256).trim().equalsIgnoreCase (name.trim()))
            return prm;
    return nullptr;
}

// Trouve la valeur normalisée dont le texte affiché correspond à la cible.
std::optional<float> resolveValue (AudioProcessorParameter& prm, const String& target)
{
    auto t = target.trim();
    if (t.startsWithIgnoreCase ("n:"))
        return jlimit (0.0f, 1.0f, t.substring (2).getFloatValue());

    const int steps = prm.getNumSteps();
    const int grid  = (steps > 1 && steps <= 2000) ? steps - 1 : 2000;

    // 1) texte identique
    for (int i = 0; i <= grid; ++i)
    {
        float v = (float) i / (float) grid;
        if (prm.getText (v, 256).trim().equalsIgnoreCase (t))
            return v;
    }

    // 2) nombre le plus proche (puis affinage par dichotomie)
    auto wanted = leadingNumber (t);
    if (! wanted) return {};

    int best = -1; double bestErr = 1e30;
    for (int i = 0; i <= grid; ++i)
    {
        auto n = leadingNumber (prm.getText ((float) i / (float) grid, 256));
        if (n && std::abs (*n - *wanted) < bestErr) { bestErr = std::abs (*n - *wanted); best = i; }
    }
    if (best < 0) return {};

    float lo = (float) jmax (0, best - 1) / (float) grid;
    float hi = (float) jmin (grid, best + 1) / (float) grid;
    float bestV = (float) best / (float) grid;
    if (steps <= 1 || steps > 2000)
    {
        for (int it = 0; it < 40; ++it)
        {
            for (float v : { lo + (hi - lo) * 0.25f, lo + (hi - lo) * 0.5f, lo + (hi - lo) * 0.75f })
            {
                auto n = leadingNumber (prm.getText (v, 256));
                if (n && std::abs (*n - *wanted) < bestErr) { bestErr = std::abs (*n - *wanted); bestV = v; }
            }
            float span = (hi - lo) * 0.25f;
            lo = jmax (0.0f, bestV - span);
            hi = jmin (1.0f, bestV + span);
        }
    }
    return bestV;
}

//==============================================================================
int cmdList (AudioPluginFormatManager& fm, const String& path)
{
    auto p = loadPlugin (fm, path, 44100.0, 512);
    if (p == nullptr) return 1;

    out ("Plug-in : " + p->getName() + "  (" + p->getPluginDescription().manufacturerName + " "
         + p->getPluginDescription().version + ")");
    out ("Bus : in " + String (p->getTotalNumInputChannels()) + " / out " + String (p->getTotalNumOutputChannels()));
    out ("Latence : " + String (p->getLatencySamples()) + " échantillons");

    auto params = p->getParameters();
    out ("Paramètres : " + String (params.size()));
    for (int i = 0; i < params.size(); ++i)
    {
        auto* prm = params[i];
        float def = prm->getDefaultValue();
        String line = "#" + String (i) + " | " + prm->getName (256) + " | steps=" + String (prm->getNumSteps())
                    + " | def=" + String (def, 4) + " (" + prm->getText (def, 256) + prm->getLabel() + ")"
                    + " | 0=" + prm->getText (0.0f, 256) + " | .25=" + prm->getText (0.25f, 256)
                    + " | .5=" + prm->getText (0.5f, 256) + " | .75=" + prm->getText (0.75f, 256)
                    + " | 1=" + prm->getText (1.0f, 256);
        out (line);
    }
    return 0;
}

//==============================================================================
int cmdBatch (AudioPluginFormatManager& fm, const StringArray& args)
{
    const String pluginPath = args[2];
    const File inFile (args[3]), jobsFile (args[4]), outDir (args[5]);

    double bpm = 120.0, startSec = 0.0, lenSec = -1.0, tailSec = 6.0, warmupMs = 0.0;
    for (int i = 6; i + 1 < args.size(); i += 2)
    {
        if (args[i] == "--bpm")   bpm      = args[i + 1].getDoubleValue();
        if (args[i] == "--start") startSec = args[i + 1].getDoubleValue();
        if (args[i] == "--len")   lenSec   = args[i + 1].getDoubleValue();
        if (args[i] == "--tail")  tailSec  = args[i + 1].getDoubleValue();
        if (args[i] == "--warmup") warmupMs = args[i + 1].getDoubleValue();
    }

    AudioFormatManager afm;
    afm.registerBasicFormats();
    std::unique_ptr<AudioFormatReader> reader (afm.createReaderFor (inFile));
    if (reader == nullptr) { out ("ERREUR : lecture impossible de " + inFile.getFullPathName()); return 1; }

    const double sr = reader->sampleRate;
    const int64 start = (int64) (startSec * sr);
    const int64 len   = lenSec > 0 ? (int64) (lenSec * sr) : reader->lengthInSamples - start;
    const int tail    = (int) (tailSec * sr);
    const int total   = (int) len + tail;

    AudioBuffer<float> src (2, total);
    src.clear();
    reader->read (&src, 0, (int) len, start, true, true);
    if (reader->numChannels == 1) src.copyFrom (1, 0, src, 0, 0, (int) len);
    out ("Entrée : " + String (reader->numChannels) + " can., " + String (sr) + " Hz, " + String ((double) len / sr, 1)
         + " s, peak " + String (Decibels::gainToDecibels (src.getMagnitude (0, total)), 2) + " dBFS");

    outDir.createDirectory();
    StringArray lines;
    jobsFile.readLines (lines);

    const int block = 512;
    WavAudioFormat wav;

    for (auto rawLine : lines)
    {
        auto line = rawLine.trim();
        if (line.isEmpty() || line.startsWith ("//") || line.startsWith (";")) continue;

        auto parts = StringArray::fromTokens (line, "|", "\"");
        parts.trim();
        const String jobName = parts[0];

        auto plugin = loadPlugin (fm, pluginPath, sr, block);
        if (plugin == nullptr) return 1;
        setupStereo (*plugin);

        bool ok = true;
        String applied;
        for (int k = 1; k < parts.size(); ++k)
        {
            auto eq = parts[k].indexOfChar ('=');
            if (eq < 0) continue;
            auto pname = parts[k].substring (0, eq).trim();
            auto pval  = parts[k].substring (eq + 1).trim();
            auto* prm = findParam (*plugin, pname);
            if (prm == nullptr) { out ("  [" + jobName + "] paramètre introuvable : " + pname); ok = false; continue; }
            auto v = resolveValue (*prm, pval);
            if (! v) { out ("  [" + jobName + "] valeur introuvable : " + pname + "=" + pval); ok = false; continue; }
            prm->setValueNotifyingHost (*v);
            applied << pname << "=" << prm->getText (*v, 256) << "  ";
        }
        if (! ok) { out ("JOB IGNORÉ : " + jobName); continue; }

        FixedPlayHead ph;
        ph.bpm = bpm; ph.sampleRate = sr;
        plugin->setPlayHead (&ph);
        plugin->setNonRealtime (true);
        plugin->prepareToPlay (sr, block);

        // Laisse tourner la boucle de messages (vérifs de licence, init asynchrones)
        if (warmupMs > 0)
            MessageManager::getInstance()->runDispatchLoopUntil ((int) warmupMs);

        const int nCh = jmax (2, plugin->getTotalNumInputChannels(), plugin->getTotalNumOutputChannels());
        AudioBuffer<float> io (nCh, block);
        MidiBuffer midi;

        // 1 s de silence pour laisser les lissages se poser
        const int preroll = (int) sr;
        for (int pos = 0; pos < preroll; pos += block)
        {
            const int n = jmin (block, preroll - pos);
            io.setSize (nCh, n, false, false, true);
            io.clear();
            plugin->processBlock (io, midi);
            midi.clear();
        }

        AudioBuffer<float> dst (2, total);
        dst.clear();
        for (int pos = 0; pos < total; pos += block)
        {
            const int n = jmin (block, total - pos);
            io.setSize (nCh, n, false, false, true);
            io.clear();
            const int inCh = plugin->getTotalNumInputChannels();
            if (inCh == 1)
            {
                io.copyFrom (0, 0, src, 0, pos, n);
                io.addFrom (0, 0, src, 1, pos, n);
                io.applyGain (0, 0, n, 0.5f);
            }
            else
            {
                io.copyFrom (0, 0, src, 0, pos, n);
                io.copyFrom (1, 0, src, 1, pos, n);
            }
            ph.samplePos = pos;
            plugin->processBlock (io, midi);
            midi.clear();
            dst.copyFrom (0, pos, io, 0, 0, n);
            dst.copyFrom (1, pos, io, plugin->getTotalNumOutputChannels() > 1 ? 1 : 0, 0, n);
        }
        const double tailSec = plugin->getTailLengthSeconds();
        plugin->releaseResources();
        plugin->setPlayHead (nullptr);

        auto outFile = outDir.getChildFile (jobName + ".wav");
        outFile.deleteFile();
        std::unique_ptr<OutputStream> os (outFile.createOutputStream());
        std::unique_ptr<AudioFormatWriter> w (wav.createWriterFor (os.get(), sr, 2, 32, {}, 0));
        if (w == nullptr) { out ("ERREUR : écriture " + outFile.getFullPathName()); return 1; }
        os.release();
        w->writeFromAudioSampleBuffer (dst, 0, total);
        w.reset();

        float peak = jmax (dst.getMagnitude (0, 0, total), dst.getMagnitude (1, 0, total));
        out ("OK " + jobName + "  peak=" + String (Decibels::gainToDecibels (peak), 2) + " dBFS  tail=" + String (tailSec, 1) + " s  " + applied);
    }
    return 0;
}
} // namespace

//==============================================================================
int main (int argc, char* argv[])
{
    ScopedJuceInitialiser_GUI juceInit;
    StringArray args;
    for (int i = 0; i < argc; ++i) args.add (String::fromUTF8 (argv[i]));

    AudioPluginFormatManager fm;
    addDefaultFormatsToManager (fm);

    if (args.size() >= 3 && args[1] == "list")  return cmdList (fm, args[2]);
    if (args.size() >= 6 && args[1] == "batch") return cmdBatch (fm, args);

    out ("Usage :\n  PluginBench list <plugin.vst3>\n"
         "  PluginBench batch <plugin.vst3> <in.wav> <jobs.txt> <outdir> [--bpm 120] [--start s] [--len s] [--tail s]");
    return 2;
}
