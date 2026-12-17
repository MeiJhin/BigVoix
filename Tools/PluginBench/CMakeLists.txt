cmake_minimum_required(VERSION 3.22)

# Outil de banc d'essai hors ligne : charge un VST3, applique des réglages,
# rend un WAV. Sert à comparer BigVoix à un plug-in de référence.
project(PluginBench VERSION 1.0.0 LANGUAGES C CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")

add_subdirectory(../../JUCE ${CMAKE_BINARY_DIR}/JUCE EXCLUDE_FROM_ALL)

juce_add_console_app(PluginBench PRODUCT_NAME "PluginBench")

target_sources(PluginBench PRIVATE Main.cpp)

target_compile_definitions(PluginBench PRIVATE
    JUCE_PLUGINHOST_VST3=1
    JUCE_MODAL_LOOPS_PERMITTED=1
    JUCE_WEB_BROWSER=0
    JUCE_USE_CURL=0
    JUCE_USE_CAMERA=0)

target_link_libraries(PluginBench PRIVATE
    juce::juce_audio_processors
    juce::juce_audio_formats
    juce::juce_recommended_config_flags)
