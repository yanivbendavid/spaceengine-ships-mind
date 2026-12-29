using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Threading;
using System.Windows.Controls;
using System.Windows.Media;
using GameReaderCommon;
using NAudio.CoreAudioApi;
using NAudio.Wave;
using NAudio.Wave.SampleProviders;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using SimHub.Plugins;

namespace ShipsMindHaptics
{
    /// <summary>One kind of game event and how it feels.</summary>
    public class EffectSettings
    {
        public string Kind = "";
        public string Label = "";
        public bool Enabled = true;
        public double Frequency = 40;   // Hz; for live layers % of the pitch the ship sends
        public double DurationMs = 150; // events: length; live rumble: fade-out
        public double Strength = 100;   // %
        public string Style = "punch";  // punch / surge / rumble (events only)
    }

    public class ChannelSettings
    {
        public string Name = "";
        public double Gain = 100;       // 0..100 %
        public Dictionary<string, bool> Routes = new Dictionary<string, bool>();
        public bool Plays(string kind) => Routes != null && Routes.TryGetValue(kind, out var on) && on;
        public void Set(string kind, bool on) { if (Routes == null) Routes = new Dictionary<string, bool>(); Routes[kind] = on; }
        [JsonIgnore] public bool Active => Name.IndexOf("not active", StringComparison.OrdinalIgnoreCase) < 0;
    }

    public class DeviceSettings
    {
        public string DeviceId = "";
        public string Name = "";
        public bool Enabled = true;
        public List<ChannelSettings> Channels = new List<ChannelSettings>();
    }

    public class Settings
    {
        public bool Enabled = true;
        public double Volume = 0.8;
        public bool RoutingInitialised = false;
        public List<EffectSettings> Effects = new List<EffectSettings>();
        public List<DeviceSettings> Devices = new List<DeviceSettings>();
    }

    [PluginDescription("Feel the cosmos in SpaceEngine: pulsars beat at their real spin, black holes growl, stars hum at their own pitch, air shakes the hull, landings thump. Needs Ship's Mind running (ShipsMind.bat, or ShipsMind.bat --feel for shakers only).")]
    [PluginAuthor("ShipsMindHaptics")]
    [PluginName("Ship's Mind Haptics")]
    public class ShipsMindPlugin : IPlugin, IDataPlugin, IWPFSettingsV2
    {
        /// <summary>Live layers, in the order the ship sends them; then the single jolts.</summary>
        public static readonly string[] Layers = { "flight", "air", "giant", "star", "hole", "pulsar" };
        public static readonly string[] Kinds = Layers.Concat(new[] { "touchdown", "arrive", "quake" }).ToArray();
        public static bool IsLive(string kind) => Array.IndexOf(Layers, kind) >= 0;

        public PluginManager PluginManager { get; set; }
        public ImageSource PictureIcon => null;
        public string LeftMenuTitle => "Ship's Mind Haptics";

        public Settings Settings { get; private set; } = new Settings();
        public string Status { get; private set; } = "Starting";
        public int EventCountForUi => _count;
        public string LastEventForUi => _lastUtc == DateTime.MinValue ? "none" : $"{Effect(_lastKind)?.Label ?? _lastKind} at {_lastUtc.ToLocalTime():HH:mm:ss}";
        public ShipLink Link => _link;
        static string SimHubDir => AppDomain.CurrentDomain.BaseDirectory;
        static string SettingsPath => Path.Combine(SimHubDir, "PluginsData", "ShipsMindHaptics.json");
        static string ShakeItPath => Path.Combine(SimHubDir, "PluginsData", "Common", "ShakeITBassShakersSettingsV2.json");

        readonly object _audioLock = new object();
        readonly List<Output> _outputs = new List<Output>();
        readonly ShipLink _link = new ShipLink();
        Thread _watcher;
        volatile bool _running;
        int _count;
        string _lastKind = "";
        double _lastIntensity, _lastDurationMs = 150;
        DateTime _lastUtc = DateTime.MinValue;
        DateTime _testUntilUtc = DateTime.MinValue;
        string _testKind = "";

        class Output
        {
            public DeviceSettings Cfg;
            public WasapiOut Out;
            public MixingSampleProvider Mixer;
            public int Channels;
        }

        public void Init(PluginManager pluginManager)
        {
            LoadSettings();
            if (Settings.Devices.Count == 0)
            {
                ImportFromShakeIt(out var msg);
                Log(msg);
                Settings.RoutingInitialised = false;
            }
            if (!Settings.RoutingInitialised && Settings.Devices.Count > 0)
            {
                ApplyDefaultSplit();
                Settings.RoutingInitialised = true;
            }
            SaveSettings();

            pluginManager.AddProperty("Pulse", GetType(), 0.0, "0-100, decays after each jolt");
            pluginManager.AddProperty("LastKind", GetType(), "", "touchdown / arrive / quake");
            pluginManager.AddProperty("EventCount", GetType(), 0, "Jolts so far");
            foreach (var k in Layers)
            {
                pluginManager.AddProperty("Level_" + k, GetType(), 0.0, k + " 0-100");
                pluginManager.AddProperty("Hz_" + k, GetType(), 0.0, k + " pitch");
            }
            pluginManager.AddProperty("Place", GetType(), "", "Where the ship is");
            pluginManager.AddProperty("GameLinkActive", GetType(), false, "Ship's Mind is running");
            StartAudio();
            _running = true;
            _watcher = new Thread(WatchLoop) { IsBackground = true, Name = "ShipsMindHaptics watcher" };
            _watcher.Start();
        }

        public void DataUpdate(PluginManager pluginManager, ref GameData data)
        {
            double ms = (DateTime.UtcNow - _lastUtc).TotalMilliseconds;
            double pulse = ms < _lastDurationMs ? 100.0 * _lastIntensity * (1 - ms / _lastDurationMs) : 0;
            pluginManager.SetPropertyValue("Pulse", GetType(), pulse);
            pluginManager.SetPropertyValue("LastKind", GetType(), _lastKind);
            pluginManager.SetPropertyValue("EventCount", GetType(), _count);
            for (int i = 0; i < Layers.Length; i++)
            {
                pluginManager.SetPropertyValue("Level_" + Layers[i], GetType(), 100.0 * _link.Level[i]);
                pluginManager.SetPropertyValue("Hz_" + Layers[i], GetType(), (double)_link.Hz[i]);
            }
            pluginManager.SetPropertyValue("Place", GetType(), _link.Place);
            pluginManager.SetPropertyValue("GameLinkActive", GetType(), _link.Alive);
        }

        public void End(PluginManager pluginManager)
        {
            _running = false;
            SaveSettings();
            StopAudio();
            _link.Dispose();
        }

        public Control GetWPFSettingsControl(PluginManager pluginManager) => new SettingsControl(this);

        // ---------- settings ----------
        static List<EffectSettings> DefaultEffects() => new List<EffectSettings>
        {
            new EffectSettings { Kind = "flight",    Label = "Flight (engines, speed)",              Frequency = 100, DurationMs = 500, Strength = 55 },
            new EffectSettings { Kind = "air",       Label = "Air (entry, storms)",                  Frequency = 100, DurationMs = 400, Strength = 90 },
            new EffectSettings { Kind = "giant",     Label = "Gas giants (deep rumble)",             Frequency = 100, DurationMs = 900, Strength = 55 },
            new EffectSettings { Kind = "star",      Label = "Stars (hum at their own pitch)",       Frequency = 100, DurationMs = 900, Strength = 50 },
            new EffectSettings { Kind = "hole",      Label = "Black holes (growl)",                  Frequency = 100, DurationMs = 900, Strength = 100 },
            new EffectSettings { Kind = "pulsar",    Label = "Pulsars (beat at their real spin)",    Frequency = 100, DurationMs = 300, Strength = 85 },
            new EffectSettings { Kind = "touchdown", Label = "Touchdown",                            Frequency = 32,  DurationMs = 450, Strength = 100, Style = "punch" },
            new EffectSettings { Kind = "arrive",    Label = "End of a flight",                      Frequency = 26,  DurationMs = 700, Strength = 70,  Style = "rumble" },
            new EffectSettings { Kind = "quake",     Label = "Volcanic quakes",                      Frequency = 22,  DurationMs = 1800, Strength = 80, Style = "rumble" },
        };

        public EffectSettings Effect(string kind) => Settings.Effects.FirstOrDefault(e => e.Kind == kind);

        void LoadSettings()
        {
            try { if (File.Exists(SettingsPath)) Settings = JsonConvert.DeserializeObject<Settings>(File.ReadAllText(SettingsPath)) ?? new Settings(); }
            catch { Settings = new Settings(); }
            if (Settings.Devices == null) Settings.Devices = new List<DeviceSettings>();
            if (Settings.Effects == null) Settings.Effects = new List<EffectSettings>();
            foreach (var d in DefaultEffects())
                if (Effect(d.Kind) == null) Settings.Effects.Add(d);
        }

        public void SaveSettings()
        {
            try
            {
                Directory.CreateDirectory(Path.GetDirectoryName(SettingsPath));
                File.WriteAllText(SettingsPath, JsonConvert.SerializeObject(Settings, Formatting.Indented));
            }
            catch { }
        }

        /// <summary>Default split: every effect on the shakers whose place fits it (channel names as in ShakeIt).</summary>
        public void ApplyDefaultSplit()
        {
            string[] Roles(string name)
            {
                var n = (name ?? "").ToLowerInvariant();
                if (n.Contains("corner"))      return new[] { "flight", "air", "giant", "hole", "touchdown", "arrive", "quake" };
                if (n.Contains("seat bottom")) return Kinds;
                if (n.Contains("seat back"))   return new[] { "star", "pulsar", "hole", "arrive" };
                if (n.Contains("wheel") || n.Contains("deck")) return new[] { "star", "air", "pulsar" };
                if (n.Contains("pedal") || n.Contains("brake") || n.Contains("throttle")) return new[] { "air", "pulsar", "touchdown", "quake" };
                return null;
            }
            var all = Settings.Devices.SelectMany(d => d.Channels).ToList();
            foreach (var ch in all) foreach (var k in Kinds) ch.Set(k, false);
            var active = all.Where(c => c.Active).ToList();
            bool rig = active.Count(c => Roles(c.Name) != null) >= 6;
            foreach (var ch in active)
                foreach (var k in (rig ? Roles(ch.Name) : null) ?? Kinds) ch.Set(k, true);
        }

        /// <summary>Copy enabled outputs and channel names from ShakeIt Bass Shakers' active profile.</summary>
        public bool ImportFromShakeIt(out string message)
        {
            try
            {
                var root = JObject.Parse(File.ReadAllText(ShakeItPath));
                var activeId = (string)root["activeProfileId"];
                var profile = (root["Profiles"] as JArray)?.FirstOrDefault(p => (string)p["ProfileId"] == activeId);
                var outputs = (profile?["OutputManager"]?["ChannelsSettingsV3"] ?? root["OutputManager"]?["ChannelsSettingsV3"]) as JArray;
                if (outputs == null) { message = "No ShakeIt outputs found"; return false; }

                var live = new Dictionary<string, MMDevice>(StringComparer.OrdinalIgnoreCase);
                try { foreach (var d in ListDevices()) live[d.ID] = d; }
                catch (Exception ex) { Log("Listing audio devices failed: " + ex.Message); }
                var result = new List<DeviceSettings>();
                foreach (var o in outputs.Where(o => (bool?)o["IsEnabled"] == true))
                {
                    var id = (string)o["OutputId"];
                    var ds = new DeviceSettings { DeviceId = id, Name = (string)o["Name"], Enabled = true };
                    int channels = 8;
                    try { if (live.TryGetValue(id, out var dev)) channels = dev.AudioClient.MixFormat.Channels; }
                    catch (Exception ex) { Log($"Reading channel count of {ds.Name} failed: {ex.Message}"); }

                    int mode = (int?)o["AudioMode"] ?? 3;
                    string[] modeKeys = mode == 3 ? new[] { "Custom" } : mode == 2 ? new[] { "Quad" } : mode == 1 ? new[] { "Stereo" } : new[] { "Mono", "Stereo" };
                    var maps = o["GlobalChannelsSettings"] as JObject;
                    string store = modeKeys.Select(k => (string)maps?[k]?["MapsStore"]).FirstOrDefault(s => s != null)
                                   ?? maps?.Properties().Select(p => (string)p.Value["MapsStore"]).FirstOrDefault();
                    var parsed = (store ?? "").Split('|').Where(s => s.Length > 0).Select(s => s.Split(';')).ToList();

                    for (int c = 0; c < channels; c++)
                    {
                        var e = parsed.FirstOrDefault(p => p.Length > 3 && p[0] == c.ToString());
                        bool on = e != null && e[1] == "1";
                        string name = e != null && e[3].Length > 0 ? e[3] : DefaultChannelName(c);
                        if (!on && name.IndexOf("not active", StringComparison.OrdinalIgnoreCase) < 0) name += " (not active)";
                        double gain = e != null && double.TryParse(e[2], out var g) ? g : 100;
                        ds.Channels.Add(new ChannelSettings { Name = name, Gain = gain });
                    }
                    result.Add(ds);
                }
                if (result.Count == 0) { message = "ShakeIt has no enabled outputs"; return false; }
                Settings.Devices = result;
                message = $"Imported {result.Count} output(s) from ShakeIt profile '{(string)profile?["Name"]}'";
                return true;
            }
            catch (Exception ex) { message = "Import failed: " + ex.Message; return false; }
        }

        public static void Log(string msg)
        {
            try { SimHub.Logging.Current.Info("[ShipsMindHaptics] " + msg); } catch { }
        }

        public bool HasRouting(string kind) => Settings.Devices.Any(d => d.Enabled && d.Channels.Any(c => c.Plays(kind)));

        public static string DefaultChannelName(int c)
        {
            string[] n = { "Front Left", "Front Right", "Center", "LFE", "Rear Left", "Rear Right", "Side Left", "Side Right" };
            return c < n.Length ? n[c] : "Channel " + (c + 1);
        }

        public static void EnsureChannels(DeviceSettings ds, int channels)
        {
            while (ds.Channels.Count < channels) ds.Channels.Add(new ChannelSettings { Name = DefaultChannelName(ds.Channels.Count) });
        }

        // ---------- audio ----------
        public static MMDevice[] ListDevices()
        {
            using (var en = new MMDeviceEnumerator())
                return en.EnumerateAudioEndPoints(DataFlow.Render, DeviceState.Active).ToArray();
        }

        public void StartAudio()
        {
            lock (_audioLock)
            {
                StopAudio();
                var msgs = new List<string>();
                var live = ListDevices();
                foreach (var ds in Settings.Devices.Where(d => d.Enabled))
                {
                    var dev = live.FirstOrDefault(d => string.Equals(d.ID, ds.DeviceId, StringComparison.OrdinalIgnoreCase))
                              ?? live.FirstOrDefault(d => d.FriendlyName == ds.Name);
                    if (dev == null) { msgs.Add(ds.Name + ": not connected"); continue; }
                    try
                    {
                        var mix = dev.AudioClient.MixFormat;
                        EnsureChannels(ds, mix.Channels);
                        var mixer = new MixingSampleProvider(WaveFormat.CreateIeeeFloatWaveFormat(mix.SampleRate, mix.Channels)) { ReadFully = true };
                        mixer.AddMixerInput(new LiveLayer(this, ds, mixer.WaveFormat));
                        var o = new WasapiOut(dev, AudioClientShareMode.Shared, true, 20);
                        o.Init(new FloatToDeviceFormat(mixer, mix));
                        o.Play();
                        _outputs.Add(new Output { Cfg = ds, Out = o, Mixer = mixer, Channels = mix.Channels });
                        msgs.Add($"{dev.FriendlyName}: {mix.Channels} ch OK");
                    }
                    catch (Exception ex) { msgs.Add(ds.Name + ": " + ex.Message); }
                }
                Status = msgs.Count == 0 ? "No outputs enabled" : string.Join("   •   ", msgs);
            }
        }

        void StopAudio()
        {
            lock (_audioLock)
            {
                foreach (var o in _outputs) { try { o.Out.Stop(); o.Out.Dispose(); } catch { } }
                _outputs.Clear();
            }
        }

        /// <summary>Level (0..1) and pitch of a live layer right now: from the ship, or a test.</summary>
        internal double LiveTarget(int layer, out double hz)
        {
            var now = DateTime.UtcNow;
            string kind = Layers[layer];
            hz = _link.Alive && _link.Hz[layer] > 0 ? _link.Hz[layer] : TestHz[layer];
            if (now < _testUntilUtc && _testKind == kind)
            {
                hz = TestHz[layer];
                double t = 1 - (_testUntilUtc - now).TotalMilliseconds / TestMs;   // swell and fade
                return Math.Sin(Math.PI * Math.Max(0, Math.Min(1, t)));
            }
            return _link.Alive ? _link.Level[layer] : 0;
        }
        const double TestMs = 2500;
        static readonly double[] TestHz = { 45, 32, 22, 34, 19, 4 };

        public void Trigger(string kind, double intensity) => Trigger(kind, intensity, null, -1);

        /// <summary>Play an effect. If onlyDevice/onlyChannel are given, play just there (channel test).</summary>
        public void Trigger(string kind, double intensity, DeviceSettings onlyDevice, int onlyChannel)
        {
            var fx = Effect(kind);
            if (fx == null) return;
            if (IsLive(kind) && onlyDevice == null)
            {
                _testKind = kind;
                _testUntilUtc = DateTime.UtcNow.AddMilliseconds(TestMs);
                return;
            }
            intensity = Math.Max(0, Math.Min(1, intensity));
            if (onlyDevice == null)
            {
                _count++;
                _lastKind = kind;
                _lastIntensity = intensity;
                _lastDurationMs = fx.DurationMs;
                _lastUtc = DateTime.UtcNow;
                if (!Settings.Enabled || !fx.Enabled) return;
            }
            double amp = intensity * Settings.Volume * fx.Strength / 100.0;
            string style = IsLive(kind) ? "rumble" : fx.Style;
            double freq = IsLive(kind) ? 35 : fx.Frequency;
            double dur = IsLive(kind) ? 600 : fx.DurationMs;
            Output[] outs;
            lock (_audioLock) outs = _outputs.ToArray();
            foreach (var o in outs)
            {
                if (onlyDevice != null && o.Cfg != onlyDevice) continue;
                var gains = new float[o.Channels];
                bool any = false;
                for (int c = 0; c < o.Channels && c < o.Cfg.Channels.Count; c++)
                {
                    var ch = o.Cfg.Channels[c];
                    bool on = onlyChannel >= 0 ? c == onlyChannel : ch.Plays(kind);
                    if (on) { gains[c] = (float)(ch.Gain / 100.0); any = true; }
                }
                if (any) o.Mixer.AddMixerInput(new Effect(o.Mixer.WaveFormat, style, freq, dur, amp, gains));
            }
        }

        /// <summary>One of each, in turn.</summary>
        public void TestAll()
        {
            new Thread(() =>
            {
                foreach (var k in Kinds) { Trigger(k, 1); Thread.Sleep(IsLive(k) ? (int)TestMs + 200 : 1200); }
            }) { IsBackground = true }.Start();
        }

        // ---------- link to the ship ----------
        void WatchLoop()
        {
            while (_running)
            {
                try
                {
                    if (_link.Poll(out var kind, out var power)) Trigger(kind, power);
                }
                catch { }
                Thread.Sleep(5);
            }
        }
    }

    /// <summary>Always-on layers per output that follow the levels and pitches the ship sends.</summary>
    class LiveLayer : ISampleProvider
    {
        readonly ShipsMindPlugin _p;
        readonly DeviceSettings _ds;
        readonly int _channels;
        readonly double _rate;
        readonly double[] _lv = new double[6], _hz = new double[6], _ph = new double[6], _slow = new double[6];
        readonly float[][] _g = new float[6][];
        readonly Random _rnd = new Random();
        double _n1, _n2, _sinceBeat = 9;

        public LiveLayer(ShipsMindPlugin p, DeviceSettings ds, WaveFormat fmt)
        {
            _p = p; _ds = ds; WaveFormat = fmt; _channels = fmt.Channels; _rate = fmt.SampleRate;
            for (int i = 0; i < 6; i++) _g[i] = new float[_channels];
        }

        public WaveFormat WaveFormat { get; }

        public int Read(float[] buffer, int offset, int count)
        {
            int frames = count / _channels;
            Array.Clear(buffer, offset, frames * _channels);
            var s = _p.Settings;
            for (int k = 0; k < 6; k++)
            {
                var fx = _p.Effect(ShipsMindPlugin.Layers[k]);
                double target = _p.LiveTarget(k, out double hz);
                if (!s.Enabled || !fx.Enabled) target = 0;
                if (target <= 0 && _lv[k] < 1e-4) { _lv[k] = 0; _hz[k] = 0; continue; }
                hz = k == 5 ? hz : Math.Max(12, Math.Min(100, hz * fx.Frequency / 100.0));   // a pulsar's beat is never bent
                if (_hz[k] <= 0) _hz[k] = hz;
                for (int c = 0; c < _channels; c++)
                {
                    var ch = c < _ds.Channels.Count ? _ds.Channels[c] : null;
                    _g[k][c] = ch != null && ch.Plays(fx.Kind) ? (float)(ch.Gain / 100.0) : 0f;
                }
                double amp = s.Volume * fx.Strength / 100.0;
                double up = 1 - Math.Exp(-1 / (_rate * 0.06)), down = 1 - Math.Exp(-1 / (_rate * Math.Max(0.02, fx.DurationMs / 3000.0)));
                double glide = 1 - Math.Exp(-1 / (_rate * 0.1));
                for (int i = 0; i < frames; i++)
                {
                    _lv[k] += (target - _lv[k]) * (target > _lv[k] ? up : down);
                    _hz[k] += (hz - _hz[k]) * glide;
                    float v = (float)(Sample(k) * _lv[k] * amp);
                    int b = offset + i * _channels;
                    for (int c = 0; c < _channels; c++) buffer[b + c] += v * _g[k][c];
                }
            }
            for (int i = offset; i < offset + frames * _channels; i++) buffer[i] = Math.Max(-1f, Math.Min(1f, buffer[i]));
            return frames * _channels;   // never ends
        }

        double Sample(int k)
        {
            const double Tau = 2 * Math.PI;
            _ph[k] += _hz[k] / _rate; bool turn = _ph[k] >= 1; if (turn) _ph[k] -= Math.Floor(_ph[k]);
            _slow[k] += 1 / _rate; if (_slow[k] > 1000) _slow[k] -= 1000;
            double a = Tau * _ph[k], t = _slow[k];
            switch (k)
            {
                case 0: return Math.Sin(a) * (0.85 + 0.15 * Math.Sin(Tau * 6.5 * t));                             // engines
                case 1:                                                                                            // air: shaken at random
                    _n1 += (_rnd.NextDouble() * 2 - 1 - _n1) * (Tau * 9 / _rate);
                    _n2 += (_n1 - _n2) * (Tau * 9 / _rate);
                    return Math.Sin(a) * Math.Max(-1, Math.Min(1, 0.45 + _n2 * 55));
                case 2: return 0.7 * Math.Sin(a) * (0.75 + 0.25 * Math.Sin(Tau * 0.23 * t)) + 0.3 * Math.Sin(2 * a) * Math.Sin(Tau * 0.41 * t);
                case 3: return Math.Sin(a) * (0.7 + 0.3 * Math.Sin(Tau * 0.19 * t));                              // stars breathe slowly
                case 4:                                                                                            // growl: rough and swelling
                    return Math.Tanh(2.2 * Math.Sin(a) * (0.55 + 0.45 * Math.Sin(Tau * 0.31 * t)) * (0.7 + 0.3 * Math.Sin(Tau * 7.3 * t)));
                default:                                                                                           // pulsar
                    if (_hz[5] >= 16) return Math.Sin(a);                                                          // so fast that the beats are a tone
                    if (turn) _sinceBeat = 0; else _sinceBeat += 1 / _rate;
                    return Math.Sin(Tau * 48 * _sinceBeat) * Math.Exp(-_sinceBeat * Math.Max(28, 3.2 * _hz[5]));
            }
        }
    }

    /// <summary>
    /// Low-frequency effect with per-channel gains.
    /// punch  = fast attack, quick decay, slight pitch drop (hits).
    /// surge  = swells in, pitch rises, 9 Hz tremolo.
    /// rumble = slow swell, long tail, two detuned tones beating (big moments).
    /// </summary>
    class Effect : ISampleProvider
    {
        readonly int _total, _channels;
        readonly double _f0, _amp, _rate;
        readonly string _style;
        readonly float[] _gains;
        int _pos;
        double _phase, _phase2;

        public Effect(WaveFormat fmt, string style, double freq, double durationMs, double amp, float[] gains)
        {
            WaveFormat = fmt;
            _rate = fmt.SampleRate;
            _channels = fmt.Channels;
            _style = style ?? "punch";
            _f0 = freq;
            _amp = amp;
            _gains = gains;
            _total = Math.Max(1, (int)(_rate * durationMs / 1000.0));
        }

        public WaveFormat WaveFormat { get; }

        public int Read(float[] buffer, int offset, int count)
        {
            int frames = Math.Min(count / _channels, _total - _pos);
            if (frames <= 0) return 0;
            for (int i = 0; i < frames; i++, _pos++)
            {
                double t = _pos / (double)_total;
                double sec = _pos / _rate;
                double s;
                switch (_style)
                {
                    case "surge":
                    {
                        double env = Math.Sin(Math.PI * Math.Min(1, t / 0.35) / 2) * (t < 0.7 ? 1 : (1 - t) / 0.3);
                        double trem = 0.7 + 0.3 * Math.Sin(2 * Math.PI * 9 * sec);
                        _phase += 2 * Math.PI * _f0 * (0.8 + 0.45 * t) / _rate;
                        s = Math.Sin(_phase) * env * trem;
                        break;
                    }
                    case "rumble":
                    {
                        double env = Math.Min(1, t / 0.25) * Math.Exp(-2.2 * Math.Max(0, t - 0.25));
                        _phase += 2 * Math.PI * _f0 / _rate;
                        _phase2 += 2 * Math.PI * (_f0 * 1.12) / _rate;
                        s = (0.6 * Math.Sin(_phase) + 0.4 * Math.Sin(_phase2)) * env;
                        break;
                    }
                    default:
                    {
                        double env = Math.Min(1.0, _pos / (_rate * 0.004)) * Math.Exp(-4.0 * t);
                        _phase += 2 * Math.PI * _f0 * (1.25 - 0.25 * t) / _rate;
                        s = Math.Sin(_phase) * env;
                        break;
                    }
                }
                float v = (float)(s * _amp);
                int b = offset + i * _channels;
                for (int c = 0; c < _channels; c++) buffer[b + c] = v * _gains[c];
            }
            return frames * _channels;
        }
    }

    /// <summary>Feeds float samples to WASAPI using the device's own mix format (needed for >2 channels).</summary>
    class FloatToDeviceFormat : IWaveProvider
    {
        readonly ISampleProvider _src;
        float[] _buf = new float[0];
        public FloatToDeviceFormat(ISampleProvider src, WaveFormat deviceFormat) { _src = src; WaveFormat = deviceFormat; }
        public WaveFormat WaveFormat { get; }

        public int Read(byte[] buffer, int offset, int count)
        {
            int samples = count / 4;
            if (_buf.Length < samples) _buf = new float[samples];
            int read = _src.Read(_buf, 0, samples);
            Buffer.BlockCopy(_buf, 0, buffer, offset, read * 4);
            return read * 4;
        }
    }
}
