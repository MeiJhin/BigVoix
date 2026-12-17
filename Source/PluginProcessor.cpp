#include "PluginProcessor.h"
#include "PluginEditor.h"

BigVoixAudioProcessor::BigVoixAudioProcessor()
    : AudioProcessor(BusesProperties()
          .withInput("Input", juce::AudioChannelSet::stereo(), true)
          .withOutput("Output", juce::AudioChannelSet::stereo(), true)),
      apvts(*this, nullptr, "BigVoixState", createParameterLayout())
{
    paramRefs.bind(apvts);
    buildFactoryPresets();

    const auto folder = getPresetsFolder();
    if (!folder.exists())
        folder.createDirectory();

    startTimerHz(20);
}

BigVoixAudioProcessor::~BigVoixAudioProcessor()
{
    stopTimer();
}

void BigVoixAudioProcessor::timerCallback()
{
    // Thread des messages : applique le résultat de l'auto input comme un geste d'automation.
    if (!autoInputResultReady.exchange(false, std::memory_order_acquire))
        return;

    if (auto* p = apvts.getParameter(BigVoixParamIDs::inGainDb))
    {
        const float newDb = autoInputResultDb.load(std::memory_order_relaxed);
        p->beginChangeGesture();
        p->setValueNotifyingHost(p->convertTo0to1(newDb));
        p->endChangeGesture();
    }
}

bool BigVoixAudioProcessor::isBusesLayoutSupported(const BusesLayout& layouts) const
{
    const auto& mainIn  = layouts.getMainInputChannelSet();
    const auto& mainOut = layouts.getMainOutputChannelSet();

    if (mainOut != juce::AudioChannelSet::stereo())
        return false;

    return (mainIn == juce::AudioChannelSet::mono() || mainIn == juce::AudioChannelSet::stereo());
}

void BigVoixAudioProcessor::prepareToPlay(double sampleRate, int samplesPerBlock)
{
    inputStage.prepare(sampleRate);
    vocalCompressor.prepare(sampleRate);
    vocalEQ.prepare(sampleRate);
    vocalFX.prepare(sampleRate);
    autoDucker.prepare(sampleRate, samplesPerBlock);
    delayModule.prepare(sampleRate);
    reverbRack.prepare(sampleRate, samplesPerBlock);
    outputStage.prepare(sampleRate);

    setLatencySamples(0);
}

void BigVoixAudioProcessor::releaseResources()
{
    inputStage.reset();
    vocalCompressor.reset();
    vocalEQ.reset();
    vocalFX.reset();
    autoDucker.reset();
    delayModule.reset();
    reverbRack.reset();
    outputStage.reset();
}

void BigVoixAudioProcessor::startAutoInputAnalysis() noexcept
{
    telemetry.autoInputProgress.store(0.0f, std::memory_order_relaxed);
    telemetry.autoInputListening.store(true, std::memory_order_relaxed);
    autoInputRequest.store(kAutoInputStart, std::memory_order_release);
}

void BigVoixAudioProcessor::cancelAutoInputAnalysis() noexcept
{
    autoInputRequest.store(kAutoInputCancel, std::memory_order_release);
    telemetry.autoInputListening.store(false, std::memory_order_relaxed);
    telemetry.autoInputProgress.store(0.0f, std::memory_order_relaxed);
    telemetry.autoInputVoiceActive.store(false, std::memory_order_relaxed);
}

void BigVoixAudioProcessor::setUiScaleFactor(float newScale) noexcept
{
    uiScaleFactor.store(std::clamp(newScale, 0.66f, 1.50f), std::memory_order_relaxed);
}

void BigVoixAudioProcessor::processBlockBypassed(juce::AudioBuffer<float>& buffer, juce::MidiBuffer&)
{
    const int numSamples = buffer.getNumSamples();
    if (getTotalNumInputChannels() == 1 && getTotalNumOutputChannels() >= 2)
        buffer.copyFrom(1, 0, buffer, 0, 0, numSamples);

    const float pk = buffer.getMagnitude(0, 0, numSamples);
    const float db = BigVoixDSP::gainToDb(pk);
    telemetry.inputPeakDb.store(db, std::memory_order_relaxed);
    telemetry.inputRmsDb.store(db - 3.0f, std::memory_order_relaxed);
    telemetry.outputPeakDb.store(db, std::memory_order_relaxed);
    telemetry.outputRmsDb.store(db - 3.0f, std::memory_order_relaxed);
    telemetry.compGainReductionDb.store(0.0f, std::memory_order_relaxed);
    telemetry.deEssGainReduction.store(0.0f, std::memory_order_relaxed);
    telemetry.dlyTailActive.store(false, std::memory_order_relaxed);
    telemetry.revShortTailActive.store(false, std::memory_order_relaxed);
    telemetry.revSmallTailActive.store(false, std::memory_order_relaxed);
    telemetry.revBigTailActive.store(false, std::memory_order_relaxed);
    telemetry.revLushTailActive.store(false, std::memory_order_relaxed);
}

void BigVoixAudioProcessor::processBlock(juce::AudioBuffer<float>& buffer, juce::MidiBuffer& midi)
{
    juce::ScopedNoDenormals noDenormals;

    const int totalInCh  = getTotalNumInputChannels();
    const int totalOutCh = getTotalNumOutputChannels();
    const int numSamples = buffer.getNumSamples();

    if (numSamples <= 0)
        return;

    if (totalInCh == 1 && totalOutCh >= 2)
        buffer.copyFrom(1, 0, buffer, 0, 0, numSamples);

    for (int ch = 2; ch < totalOutCh; ++ch)
        buffer.clear(ch, 0, numSamples);

    // Demandes de l'UI (auto input), exécutées ici pour que seul le thread audio touche inputStage
    switch (autoInputRequest.exchange(kAutoInputNone, std::memory_order_acquire))
    {
        case kAutoInputStart:  inputStage.startAutoInput();  break;
        case kAutoInputCancel: inputStage.cancelAutoInput(); break;
        default: break;
    }

    if (paramRefs.globalBypass->load(std::memory_order_relaxed) > 0.5f)
    {
        processBlockBypassed(buffer, midi);
        return;
    }

    double hostBpm = 120.0;
    if (auto* currentPlayHead = getPlayHead())
    {
        if (const auto pos = currentPlayHead->getPosition())
        {
            if (const auto bpmOpt = pos->getBpm())
                hostBpm = *bpmOpt;
        }
    }
    lastHostBpm.store(hostBpm, std::memory_order_relaxed);

    const bool lowCutOn = paramRefs.lowCut->load(std::memory_order_relaxed) > 0.5f;

    inputStage.process(
        buffer,
        paramRefs.inGainDb->load(std::memory_order_relaxed),
        lowCutOn,
        telemetry
    );

    float computedAutoInGainDb = 0.0f;
    if (inputStage.popCompletedAutoGainDb(computedAutoInGainDb))
    {
        // Pas d'appel à l'hôte depuis le thread audio : le timer appliquera la valeur
        autoInputResultDb.store(computedAutoInGainDb, std::memory_order_relaxed);
        autoInputResultReady.store(true, std::memory_order_release);
    }

    vocalCompressor.process(
        buffer,
        paramRefs.comp->load(std::memory_order_relaxed),
        paramRefs.compBypass->load(std::memory_order_relaxed) > 0.5f,
        telemetry
    );

    vocalEQ.process(
        buffer,
        paramRefs.eqBypass->load(std::memory_order_relaxed) > 0.5f,
        paramRefs.eqLowDb->load(std::memory_order_relaxed),
        paramRefs.eqMidDb->load(std::memory_order_relaxed),
        paramRefs.eqHiDb->load(std::memory_order_relaxed),
        paramRefs.eqAirDb->load(std::memory_order_relaxed),
        telemetry
    );

    int sleepingCount = 0;

    vocalFX.process(
        buffer,
        paramRefs.fxBypass->load(std::memory_order_relaxed) > 0.5f,
        paramRefs.fxDeEss->load(std::memory_order_relaxed),
        paramRefs.fxDrive->load(std::memory_order_relaxed),
        paramRefs.fxPhone->load(std::memory_order_relaxed),
        paramRefs.fxDoubler->load(std::memory_order_relaxed),
        paramRefs.fxChorus->load(std::memory_order_relaxed),
        telemetry,
        sleepingCount
    );

    autoDucker.analyzeVoiceBlock(buffer, telemetry);

    const int divIdx = std::clamp(
        static_cast<int>(paramRefs.dlyTimeDiv->load(std::memory_order_relaxed)),
        0, 20);
    const double qnMult = BigVoixRhythm::kDelayDivisions[static_cast<size_t>(divIdx)].quarterNoteMultiplier;

    delayModule.process(
        buffer,
        paramRefs.dlyCut->load(std::memory_order_relaxed) > 0.5f,
        paramRefs.dlySend->load(std::memory_order_relaxed),
        paramRefs.dlyFeed->load(std::memory_order_relaxed),
        paramRefs.dlyFilter->load(std::memory_order_relaxed),
        qnMult,
        paramRefs.dlyPingPong->load(std::memory_order_relaxed) > 0.5f,
        hostBpm,
        autoDucker,
        sleepingCount
    );

    reverbRack.process(
        buffer,
        paramRefs.revCut->load(std::memory_order_relaxed) > 0.5f,
        paramRefs.revShortSend->load(std::memory_order_relaxed),
        paramRefs.revShortCut->load(std::memory_order_relaxed) > 0.5f,
        paramRefs.revSmallSend->load(std::memory_order_relaxed),
        paramRefs.revSmallCut->load(std::memory_order_relaxed) > 0.5f,
        paramRefs.revBigSend->load(std::memory_order_relaxed),
        paramRefs.revBigCut->load(std::memory_order_relaxed) > 0.5f,
        paramRefs.revLushSend->load(std::memory_order_relaxed),
        paramRefs.revLushCut->load(std::memory_order_relaxed) > 0.5f,
        autoDucker,
        sleepingCount
    );

    telemetry.sleepingModulesCount.store(sleepingCount, std::memory_order_relaxed);
    telemetry.dlyTailActive.store(delayModule.isAwake(), std::memory_order_relaxed);
    telemetry.revShortTailActive.store(reverbRack.isEngineAwake(0), std::memory_order_relaxed);
    telemetry.revSmallTailActive.store(reverbRack.isEngineAwake(1), std::memory_order_relaxed);
    telemetry.revBigTailActive.store(reverbRack.isEngineAwake(2), std::memory_order_relaxed);
    telemetry.revLushTailActive.store(reverbRack.isEngineAwake(3), std::memory_order_relaxed);

    outputStage.process(
        buffer,
        paramRefs.outGainDb->load(std::memory_order_relaxed),
        lowCutOn,
        telemetry
    );
}

double BigVoixAudioProcessor::getTailLengthSeconds() const
{
    // Queue calculée d'après les réglages : échos du delay (jusqu'à -60 dB) puis reverb,
    // car les reverbs sont placées après le delay et réverbèrent aussi les échos.
    auto value = [](const std::atomic<float>* p) { return p->load(std::memory_order_relaxed); };

    double reverbTail = 0.0;
    if (value(paramRefs.revCut) < 0.5f)
    {
        // RT60 mesurés ≈ 0,4 / 1,8 / 3,7 / 6,9 s, plus une marge
        const std::array<std::pair<const std::atomic<float>*, double>, 4> reverbs {{
            { paramRefs.revShortSend, 0.6 }, { paramRefs.revSmallSend, 2.5 },
            { paramRefs.revBigSend,   5.0 }, { paramRefs.revLushSend,  9.0 } }};
        for (const auto& [send, seconds] : reverbs)
            if (value(send) > 0.0f)
                reverbTail = std::max(reverbTail, seconds);
    }

    double delayTail = 0.0;
    if (value(paramRefs.dlyCut) < 0.5f && value(paramRefs.dlySend) > 0.0f)
    {
        const int divIdx = std::clamp(static_cast<int>(value(paramRefs.dlyTimeDiv)), 0, 20);
        const double bpm = std::clamp(lastHostBpm.load(std::memory_order_relaxed), 30.0, 300.0);
        const double echoSec = 60.0 / bpm * BigVoixRhythm::kDelayDivisions[static_cast<size_t>(divIdx)].quarterNoteMultiplier;

        // Ping-pong : écho G puis D au même niveau, le feedback s'applique à chaque aller-retour
        const bool   pingPong = value(paramRefs.dlyPingPong) > 0.5f;
        const double loopSec  = pingPong ? 2.0 * echoSec : echoSec;
        const double fb       = std::clamp(static_cast<double>(value(paramRefs.dlyFeed)) * 0.012, 0.0, 0.97);
        const double loops    = (fb > 0.001) ? 60.0 / (-20.0 * std::log10(fb)) : 0.0;
        delayTail = loopSec * (1.0 + loops);
    }

    return std::min(0.3 + delayTail + reverbTail, 60.0);
}

void BigVoixAudioProcessor::setParameterPlainValue(const char* paramID, float plainValue)
{
    if (auto* p = apvts.getParameter(paramID))
        p->setValueNotifyingHost(p->convertTo0to1(plainValue));
}

void BigVoixAudioProcessor::buildFactoryPresets()
{
    // Valeurs recalées (mesures du banc d'essai) pour garder le son des presets 1.0.0 avec les courbes calibrées.
    // Le Phone calibré n'assombrit pas les aigus comme l'ancien : "Vintage Radio Intro" et "Cloudy Trap Adlib"
    // compensent avec l'EQ ; ils sortent moins fort qu'en 1.0.0 (les presets ne touchent pas au gain OUT).
    factoryPresets.clear();

    {
        BigVoixPresetData p;
        p.category = "Startup Vocal";
        p.name     = "Startup Vocal";
        p.comp = 70.0f; p.eqHiDb = 1.5f; p.eqAirDb = 2.0f; p.fxDeEss = 8.0f; p.revSmallSend = 44.0f;
        factoryPresets.push_back(p);
    }
    {
        BigVoixPresetData p;
        p.category = "Leads";
        p.name     = "Modern Pop Lead";
        p.comp = 74.0f; p.eqLowDb = -1.5f; p.eqMidDb = 1.5f; p.eqHiDb = 3.0f; p.eqAirDb = 5.0f;
        p.fxDeEss = 20.0f; p.fxDrive = 8.0f; p.fxDoubler = 12.0f;
        p.dlySend = 34.0f; p.dlyFeed = 7.5f; p.dlyFilter = 70.0f; p.dlyTimeDiv = BigVoixRhythm::divisionIndex("1/8"); p.revSmallSend = 36.0f; p.revBigSend = 56.0f;
        factoryPresets.push_back(p);
    }
    {
        BigVoixPresetData p;
        p.category = "Leads";
        p.name     = "Rap Upfront Punch";
        p.comp = 84.0f; p.eqLowDb = 1.0f; p.eqMidDb = 2.5f; p.eqHiDb = 3.5f; p.eqAirDb = 3.0f;
        p.fxDeEss = 24.0f; p.fxDrive = 20.0f; p.fxDoubler = 8.0f;
        p.dlySend = 28.0f; p.dlyFeed = 7.5f; p.dlyFilter = 70.0f; p.dlyTimeDiv = BigVoixRhythm::divisionIndex("1/16"); p.revShortSend = 16.0f; p.revSmallSend = 24.0f;
        factoryPresets.push_back(p);
    }
    {
        BigVoixPresetData p;
        p.category = "Leads";
        p.name     = "Intimate Velvet";
        p.comp = 62.0f; p.eqLowDb = 2.5f; p.eqMidDb = -1.0f; p.eqHiDb = 1.5f; p.eqAirDb = 6.5f;
        p.fxDeEss = 16.0f; p.fxDrive = 16.0f; p.revSmallSend = 44.0f; p.revLushSend = 52.0f;
        factoryPresets.push_back(p);
    }
    {
        BigVoixPresetData p;
        p.category = "Backs";
        p.name     = "Wide Stereo Harmonies";
        p.comp = 78.0f; p.eqLowDb = -4.5f; p.eqMidDb = -1.5f; p.eqHiDb = 2.0f; p.eqAirDb = 4.5f;
        p.fxDeEss = 28.0f; p.fxDoubler = 40.0f; p.fxChorus = 20.0f;
        p.revBigSend = 74.0f;
        factoryPresets.push_back(p);
    }
    {
        BigVoixPresetData p;
        p.category = "Adlibs";
        p.name     = "Cloudy Trap Adlib";
        p.comp = 80.0f; p.eqLowDb = -6.0f; p.eqHiDb = 3.0f; p.eqAirDb = 5.0f;
        p.fxDeEss = 24.0f; p.fxDrive = 20.0f; p.fxPhone = 6.0f; p.fxChorus = 32.0f;
        p.dlySend = 54.0f; p.dlyFeed = 25.0f; p.dlyFilter = 70.0f; p.dlyTimeDiv = BigVoixRhythm::divisionIndex("1/8D"); p.revLushSend = 62.0f;
        factoryPresets.push_back(p);
    }
    {
        BigVoixPresetData p;
        p.category = "FX";
        p.name     = "Vintage Radio Intro";
        p.comp = 85.0f; p.eqMidDb = 8.0f; p.eqHiDb = -12.0f; p.eqAirDb = -15.0f;
        p.fxDeEss = 4.0f; p.fxDrive = 36.0f; p.fxPhone = 30.0f; p.revShortSend = 14.0f;
        factoryPresets.push_back(p);
    }
    {
        BigVoixPresetData p;
        p.category = "Stream & Video";
        p.name     = "Broadcast & Podcast Pro";
        p.comp = 72.0f; p.eqLowDb = 2.0f; p.eqMidDb = 2.0f; p.eqHiDb = 2.5f; p.eqAirDb = 2.0f;
        p.fxDeEss = 24.0f; p.revShortSend = 6.0f;
        factoryPresets.push_back(p);
    }
    {
        BigVoixPresetData p;
        p.category = "Music Styles";
        p.name     = "R&B Silk & Lush";
        p.comp = 68.0f; p.eqLowDb = 1.0f; p.eqHiDb = 2.5f; p.eqAirDb = 6.0f;
        p.fxDeEss = 20.0f; p.fxDrive = 12.0f; p.fxDoubler = 16.0f; p.fxChorus = 16.0f;
        p.dlySend = 38.0f; p.dlyFeed = 7.5f; p.dlyFilter = 70.0f; p.dlyTimeDiv = BigVoixRhythm::divisionIndex("1/4"); p.revBigSend = 62.0f; p.revLushSend = 58.0f;
        factoryPresets.push_back(p);
    }
}

int BigVoixAudioProcessor::getNumPrograms()
{
    return std::max(1, static_cast<int>(factoryPresets.size()));
}

void BigVoixAudioProcessor::setCurrentProgram(int index)
{
    loadPresetByIndex(index);
}

const juce::String BigVoixAudioProcessor::getProgramName(int index)
{
    if (index >= 0 && index < static_cast<int>(factoryPresets.size()))
        return factoryPresets[static_cast<size_t>(index)].name;
    return "Startup Vocal";
}

juce::String BigVoixAudioProcessor::getCurrentPresetName() const
{
    if (customLoadedPresetName.isNotEmpty())
        return customLoadedPresetName;

    if (currentPresetIndex >= 0 && currentPresetIndex < static_cast<int>(factoryPresets.size()))
        return factoryPresets[static_cast<size_t>(currentPresetIndex)].name;

    return "Startup Vocal";
}

void BigVoixAudioProcessor::loadPresetByIndex(int index)
{
    if (factoryPresets.empty())
        return;

    currentPresetIndex = std::clamp(index, 0, static_cast<int>(factoryPresets.size()) - 1);
    customLoadedPresetName.clear();
    const auto& p = factoryPresets[static_cast<size_t>(currentPresetIndex)];

    using namespace BigVoixParamIDs;
    setParameterPlainValue(lowCut,       p.lowCut ? 1.0f : 0.0f);
    setParameterPlainValue(comp,         p.comp);
    setParameterPlainValue(compBypass,   p.compBypass ? 1.0f : 0.0f);

    setParameterPlainValue(eqBypass,     p.eqBypass ? 1.0f : 0.0f);
    setParameterPlainValue(eqLowDb,      p.eqLowDb);
    setParameterPlainValue(eqMidDb,      p.eqMidDb);
    setParameterPlainValue(eqHiDb,       p.eqHiDb);
    setParameterPlainValue(eqAirDb,      p.eqAirDb);

    setParameterPlainValue(fxBypass,     p.fxBypass ? 1.0f : 0.0f);
    setParameterPlainValue(fxDeEss,      p.fxDeEss);
    setParameterPlainValue(fxDrive,      p.fxDrive);
    setParameterPlainValue(fxPhone,      p.fxPhone);
    setParameterPlainValue(fxDoubler,    p.fxDoubler);
    setParameterPlainValue(fxChorus,     p.fxChorus);

    setParameterPlainValue(dlyCut,       p.dlyCut ? 1.0f : 0.0f);
    setParameterPlainValue(dlySend,      p.dlySend);
    setParameterPlainValue(dlyFeed,      p.dlyFeed);
    setParameterPlainValue(dlyFilter,    p.dlyFilter);
    setParameterPlainValue(dlyTimeDiv,   static_cast<float>(p.dlyTimeDiv));
    setParameterPlainValue(dlyPingPong,  p.dlyPingPong ? 1.0f : 0.0f);

    setParameterPlainValue(revCut,       p.revCut ? 1.0f : 0.0f);
    setParameterPlainValue(revShortSend, p.revShortSend);
    setParameterPlainValue(revShortCut,  0.0f);
    setParameterPlainValue(revSmallSend, p.revSmallSend);
    setParameterPlainValue(revSmallCut,  0.0f);
    setParameterPlainValue(revBigSend,   p.revBigSend);
    setParameterPlainValue(revBigCut,    0.0f);
    setParameterPlainValue(revLushSend,  p.revLushSend);
    setParameterPlainValue(revLushCut,   0.0f);
}

void BigVoixAudioProcessor::stepPreset(int delta)
{
    // Liste parcourue par les flèches : presets d'usine, puis presets utilisateur (ordre alphabétique)
    const auto userFiles  = getUserPresetFiles();
    const int numFactory  = static_cast<int>(factoryPresets.size());
    const int total       = numFactory + userFiles.size();
    if (total <= 0) return;

    int current = currentPresetIndex;
    if (customLoadedPresetName.isNotEmpty())
    {
        for (int i = 0; i < userFiles.size(); ++i)
            if (userFiles[i].getFileNameWithoutExtension() == customLoadedPresetName)
                current = numFactory + i;
    }

    const int next = ((current + delta) % total + total) % total;
    if (next < numFactory)
        loadPresetByIndex(next);
    else
        loadUserPresetFromFile(userFiles[next - numFactory]);
}

void BigVoixAudioProcessor::loadNextPreset()     { stepPreset(+1); }
void BigVoixAudioProcessor::loadPreviousPreset() { stepPreset(-1); }

juce::File BigVoixAudioProcessor::getPresetsFolder() const
{
    return juce::File::getSpecialLocation(juce::File::userDocumentsDirectory)
               .getChildFile("BigVoix");
}

juce::Array<juce::File> BigVoixAudioProcessor::getUserPresetFiles() const
{
    juce::Array<juce::File> files;
    getPresetsFolder().findChildFiles(files, juce::File::findFiles, false, "*.bigvoix_preset");
    files.sort(); // ordre alphabétique stable, identique au menu
    return files;
}

namespace
{
    // Version de la table des divisions de delay écrite dans les états et presets.
    // 1 (ou absente) = ancienne table "1/32 … 4/1" ; 2 = table "1/32T … 2/1D" (depuis 1.0.1).
    constexpr int kDelayDivTableVersion = 2;

    void migrateLegacyState(juce::XmlElement& xml)
    {
        if (xml.getIntAttribute("delayDivTable", 1) >= kDelayDivTableVersion)
            return;

        // Ancienne table : même ordre, mais sans 1/32T en tête → l'index ancien i vaut i + 1 maintenant.
        // L'ancien 4/1 (dernier) n'existe plus : il devient 2/1D, la plus longue division restante.
        for (auto* param : xml.getChildWithTagNameIterator("PARAM"))
        {
            if (param->getStringAttribute("id") == BigVoixParamIDs::dlyTimeDiv)
            {
                const int oldIdx = juce::roundToInt(param->getDoubleAttribute("value", 3.0));
                const int maxIdx = static_cast<int>(BigVoixRhythm::kDelayDivisions.size()) - 1;
                param->setAttribute("value", std::clamp(oldIdx + 1, 0, maxIdx));
            }
        }
        xml.setAttribute("delayDivTable", kDelayDivTableVersion);
    }
}

bool BigVoixAudioProcessor::saveUserPresetToFile(const juce::File& targetFile)
{
    auto state = apvts.copyState();
    if (std::unique_ptr<juce::XmlElement> xml = state.createXml())
    {
        const auto finalFile = targetFile.withFileExtension(".bigvoix_preset");
        xml->setAttribute("presetName", finalFile.getFileNameWithoutExtension());
        xml->setAttribute("pluginVersion", JucePlugin_VersionString);
        xml->setAttribute("delayDivTable", kDelayDivTableVersion);
        if (xml->writeTo(finalFile))
        {
            customLoadedPresetName = finalFile.getFileNameWithoutExtension();
            return true;
        }
    }
    return false;
}

bool BigVoixAudioProcessor::loadUserPresetFromFile(const juce::File& sourceFile)
{
    if (!sourceFile.existsAsFile())
        return false;

    if (auto xml = juce::XmlDocument::parse(sourceFile))
    {
        if (xml->hasTagName(apvts.state.getType()))
        {
            migrateLegacyState(*xml);
            apvts.replaceState(juce::ValueTree::fromXml(*xml));
            customLoadedPresetName = sourceFile.getFileNameWithoutExtension();
            return true;
        }
    }
    return false;
}

void BigVoixAudioProcessor::getStateInformation(juce::MemoryBlock& destData)
{
    auto state = apvts.copyState();
    if (std::unique_ptr<juce::XmlElement> xml = state.createXml())
    {
        xml->setAttribute("pluginVersion", JucePlugin_VersionString);
        xml->setAttribute("delayDivTable", kDelayDivTableVersion);
        xml->setAttribute("uiScaleFactor", static_cast<double>(getUiScaleFactor()));
        xml->setAttribute("presetIndex", currentPresetIndex);
        xml->setAttribute("customPresetName", customLoadedPresetName);
        copyXmlToBinary(*xml, destData);
    }
}

void BigVoixAudioProcessor::setStateInformation(const void* data, int sizeInBytes)
{
    if (std::unique_ptr<juce::XmlElement> xml = getXmlFromBinary(data, sizeInBytes))
    {
        if (xml->hasTagName(apvts.state.getType()))
        {
            setUiScaleFactor(static_cast<float>(xml->getDoubleAttribute("uiScaleFactor", 1.0)));
            currentPresetIndex     = xml->getIntAttribute("presetIndex", 0);
            customLoadedPresetName = xml->getStringAttribute("customPresetName", {});
            migrateLegacyState(*xml);
            apvts.replaceState(juce::ValueTree::fromXml(*xml));
        }
    }
}

juce::AudioProcessorEditor* BigVoixAudioProcessor::createEditor()
{
    return new BigVoixAudioProcessorEditor(*this);
}

juce::AudioProcessor* JUCE_CALLTYPE createPluginFilter()
{
    return new BigVoixAudioProcessor();
}
