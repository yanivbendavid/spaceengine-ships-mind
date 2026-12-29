using System;
using System.IO.MemoryMappedFiles;
using System.Text;

namespace ShipsMindHaptics
{
    /// <summary>Reads what the ship feels from the shared memory Ship's Mind writes (app\feel.py): "Local\ShipsMind".</summary>
    public sealed class ShipLink : IDisposable
    {
        const uint Magic = 0x4D494853;                       // 'SHIM'
        const int N = 6, OffBeat = 12, OffLayers = 16, OffEvent = OffLayers + N * 8, OffKind = OffEvent + 4, OffPower = OffEvent + 8, OffPlace = OffEvent + 12;

        public readonly float[] Level = new float[N], Hz = new float[N];
        public string Place { get; private set; } = "";
        public bool Alive => _view != null && (DateTime.UtcNow - _beatUtc).TotalSeconds < 1;

        MemoryMappedFile _mmf;
        MemoryMappedViewAccessor _view;
        uint _beat, _event, _pid;
        DateTime _beatUtc = DateTime.MinValue, _nextTry = DateTime.MinValue;

        /// <summary>True when a new jolt arrived.</summary>
        public bool Poll(out string kind, out double power)
        {
            kind = null; power = 0;
            if (_view == null && !Open()) return false;
            if (_view.ReadUInt32(0) != Magic) return false;
            uint beat = _view.ReadUInt32(OffBeat), pid = _view.ReadUInt32(8);
            if (beat != _beat) { _beat = beat; _beatUtc = DateTime.UtcNow; }
            else if ((DateTime.UtcNow - _beatUtc).TotalSeconds > 3) { Close(); return false; }   // ended: look for a new one
            for (int i = 0; i < N; i++)
            {
                Level[i] = Clean(_view.ReadSingle(OffLayers + i * 8), 1);
                Hz[i] = Clean(_view.ReadSingle(OffLayers + i * 8 + 4), 2000);
            }
            var b = new byte[64];
            _view.ReadArray(OffPlace, b, 0, 64);
            int len = Array.IndexOf(b, (byte)0);
            Place = Encoding.UTF8.GetString(b, 0, len < 0 ? 64 : len);
            uint ev = _view.ReadUInt32(OffEvent);
            if (pid != _pid) { _pid = pid; _event = ev; return false; }
            if (ev == _event) return false;
            _event = ev;
            int k = _view.ReadInt32(OffKind);
            kind = k == 1 ? "touchdown" : k == 2 ? "arrive" : k == 3 ? "quake" : null;
            power = Clean(_view.ReadSingle(OffPower), 1);
            return kind != null;
        }

        static float Clean(float v, float max) => float.IsNaN(v) || v < 0 ? 0 : Math.Min(v, max);

        bool Open()
        {
            if (DateTime.UtcNow < _nextTry) return false;
            _nextTry = DateTime.UtcNow.AddSeconds(1);
            try
            {
                _mmf = MemoryMappedFile.OpenExisting("Local\\ShipsMind", MemoryMappedFileRights.Read);
                _view = _mmf.CreateViewAccessor(0, 256, MemoryMappedFileAccess.Read);
                _beatUtc = DateTime.UtcNow;
                return true;
            }
            catch { Close(); return false; }
        }

        void Close()
        {
            _view?.Dispose(); _mmf?.Dispose();
            _view = null; _mmf = null;
        }

        public void Dispose() => Close();
    }
}
