using System; using System.IO; using System.Linq; using System.Reflection; using System.Threading;
using NAudio.Wave; using ShipsMindHaptics;
static class P
{
    static void Main()
    {
        AppDomain.CurrentDomain.AssemblyResolve += (s, e) => {
            var f = Path.Combine(@"C:\Program Files (x86)\SimHub", new AssemblyName(e.Name).Name + ".dll"); return File.Exists(f) ? Assembly.LoadFrom(f) : null; };
        Run();
    }
    static void Run()
    {
        var all = BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public;
        var p = new ShipsMindPlugin(); var t = typeof(ShipsMindPlugin);
        t.GetMethod("LoadSettings", all).Invoke(p, null);
        var names = new[] { "Front left corner", "Front right corner", "Rear left corner", "Rear right corner", "Seat bottom", "Seat back left", "Pedals", "Wheel deck" };
        var ds = new DeviceSettings { Name = "test", DeviceId = "x" };
        foreach (var n in names) ds.Channels.Add(new ChannelSettings { Name = n });
        p.Settings.Devices.Add(ds); p.ApplyDefaultSplit();
        foreach (var k in ShipsMindPlugin.Kinds) Console.WriteLine($"  {k,-9} on: {string.Join(", ", ds.Channels.Where(c => c.Plays(k)).Select(c => c.Name))}");
        var fmt = WaveFormat.CreateIeeeFloatWaveFormat(48000, 8);
        var layer = (ISampleProvider)Activator.CreateInstance(t.Assembly.GetType("ShipsMindHaptics.LiveLayer"), all, null, new object[] { p, ds, fmt }, null);
        t.GetField("_running", all).SetValue(p, true);
        new Thread(() => t.GetMethod("WatchLoop", all).Invoke(p, null)) { IsBackground = true }.Start();
        string was = ""; var buf = new float[48000 / 50 * 8]; double peak = 0; int beats = 0, zc = 0, n0 = 0; float prev = 0; double env = 0; bool high = false;
        var t0 = DateTime.UtcNow; long made = 0;
        while (true)
        {
            var place = p.Link.Alive ? p.Link.Place : "";
            if (place != was)
            {
                if (was.Length > 0) Console.WriteLine($"{was,-12} peak {peak:0.00}  pitch {zc / 2.0 / (n0 / 48000.0),5:0.0} Hz  beats {beats / (n0 / 48000.0),5:0.0}/s  jolts {p.EventCountForUi} ({p.LastEventForUi})");
                if (was == "end") return;
                was = place; peak = 0; beats = zc = n0 = 0;
            }
            layer.Read(buf, 0, buf.Length); made += buf.Length / 8;
            for (int i = 4; i < buf.Length; i += 8)            // the seat bottom plays everything
            {
                float v = buf[i]; peak = Math.Max(peak, Math.Abs(v)); if (prev < 0 && v >= 0 || prev > 0 && v <= 0) zc++; if (v != 0) prev = v;
                env = Math.Max(Math.Abs(v), env * 0.9985); if (!high && env > 0.3) { high = true; beats++; } else if (high && env < 0.12) high = false; n0++;
            }
            double ahead = made / 48000.0 - (DateTime.UtcNow - t0).TotalSeconds; if (ahead > 0.02) Thread.Sleep((int)(ahead * 1000));
            if ((DateTime.UtcNow - t0).TotalSeconds > 45) { Console.WriteLine("timeout"); return; }
        }
    }
}
