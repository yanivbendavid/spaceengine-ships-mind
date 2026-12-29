# Ship's Mind

A talking ship for SpaceEngine VR. She sees where you are, flies you around, remembers your
journeys, and lets your bass shakers feel the cosmos.

## Install
You need SpaceEngine 0.991 (Steam), Windows 10 or 11, a microphone, headphones and an NVIDIA graphics card
(tested on an RTX 4090 with 24 GB; the voice and speech recognition share the card with the game).

1. Download `ShipsMind-<version>.zip` from the Releases page and extract it.
2. Double-click `Install.bat`. It asks for a folder (about 12 GB) and sets everything up there: a private
   Python, the voice, speech recognition and, through [Ollama](https://ollama.com), a small AI. It asks
   before installing Ollama. First time: about 10 GB of downloads.
3. Say yes to the SimHub plugin if you have bass shakers.

To update, do the same with the new zip and the same folder: your settings and your log are kept, and nothing
is downloaded twice. If the download stops, run `Install.bat` again.

## Start
1. Start SpaceEngine (VR as always) and enter the planetarium.
2. Start "Ship's Mind" from the desktop, or `ShipsMind.bat` (before or after). After about 25 seconds: "ready. Talk to me, Captain."
3. Use headphones: she stops talking when you speak, and with speakers she would hear herself.

Shakers: `InstallShakerPlugin.bat` puts the plugin into SimHub (SimHub must be closed). Then say
yes to "Ship's Mind Haptics" when SimHub starts. Shakers without the voice: `ShipsMind.bat --feel`.

## Just talk
Any words work. Some ideas:
- "Take me to Saturn" / "TRAPPIST-1 e" / "its biggest moon" / "the third planet" / "a black hole" / "somewhere with life"
- Select something in SpaceEngine: "What is that?" "Take me there."
- "Land." "Take off." "Orbit it." "Closer." "Stop." "Go back." "Surprise me." "Give me a tour." "Take me home."
- "Let's fly." "Faster." "Slower." "Somewhere else." "Stop spinning." "Unlock the steering." "Close the menu."
- "Speed up time." "Freeze time." "Normal time." "Back to today." "Show the orbits."
- "Is there life here?" "What if I stepped outside?" "Captain's log: ..." "Where were we yesterday?"

## What you feel
| | |
|---|---|
| Pulsar | beats at its real spin; the Crab Pulsar (30 a second) becomes a tone |
| Black hole | growl that grows as you come closer |
| Star | hum at the pitch of its real vibrations, raised about 11,000 times; giants are deeper |
| Gas giant | slow deep rumble |
| Air | shaking on entry, gusts on stormy worlds |
| Flight, arrival, touchdown, volcanic quakes | engine, jolt, thump, rumble |

Strengths and which shaker plays what: SimHub > Ship's Mind Haptics.

## Settings
`config.ini`: voice (iris / atlas), name, how often she speaks unasked, flight time,
`travel = fade` if VR flights make you dizzy, microphone.
`app/knowledge.txt`: what she knows about famous places; add your own lines.
`captains-log.md`: your journeys, to read. `shipsmind.log`: what happened, if something goes wrong.

## If something is wrong
- **SpaceEngine crashes at its menu in VR:** if you use OpenComposite instead of SteamVR, it lacks a function that
  SpaceEngine's menu needs. Choose SteamVR for SpaceEngine in OpenComposite.
- **The view keeps turning:** SpaceEngine treats pedals and wheels as joysticks. Say "stop spinning", or clear the
  axes of that device in SpaceEngine's controls.
- **She doesn't hear you:** the window shows which microphone is used. `ShipsMind.bat --list-mics` lists them;
  set `mic_device` in `config.ini`.

## How it works
Commands go in as SpaceEngine scripts, the official way
(https://spaceengine.org/manual/making-addons/scenario-scripts/). Where you are is read from the
game's memory, read-only; nothing in SpaceEngine is changed. If an update breaks that, she says so.
After the installation everything runs on this PC and nothing goes online.

Built with [Qwen3-TTS](https://huggingface.co/Qwen), [faster-whisper](https://github.com/SYSTRAN/faster-whisper),
[Qwen3](https://ollama.com/library/qwen3) and [Ollama](https://ollama.com). Not affiliated with SpaceEngine or SimHub.

## For developers
`simhub/` is the plugin's source (`dotnet build -c Release`). `tests/test_orders.py` needs no running game; set
`SPACEENGINE` to the game folder. `tools/build_release.ps1 <version>` builds the zip from git.
