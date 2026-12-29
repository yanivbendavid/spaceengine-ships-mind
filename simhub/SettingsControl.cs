using System;
using System.Linq;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Threading;

namespace ShipsMindHaptics
{
    public class SettingsControl : UserControl
    {
        readonly ShipsMindPlugin _p;
        readonly TextBlock _status = new TextBlock { Margin = new Thickness(0, 8, 0, 0), TextWrapping = TextWrapping.Wrap };
        readonly StackPanel _devicesPanel = new StackPanel();
        readonly TextBlock _meters = new TextBlock();

        static string Bar(double v)
        {
            int n = (int)Math.Round(Math.Max(0, Math.Min(1, v)) * 20);
            return "[" + new string((char)0x2588, n) + new string((char)0x00B7, 20 - n) + "] " + (v * 100).ToString("0").PadLeft(3) + "%";
        }
        static readonly string[] Styles = { "punch", "surge", "rumble" };

        public SettingsControl(ShipsMindPlugin plugin)
        {
            _p = plugin;
            var s = _p.Settings;
            var root = new StackPanel { Margin = new Thickness(16), MaxWidth = 1080, HorizontalAlignment = HorizontalAlignment.Left };

            root.Children.Add(new TextBlock { Text = "Ship's Mind – feel the cosmos", FontSize = 18, Margin = new Thickness(0, 0, 0, 10) });

            var top = new StackPanel { Orientation = Orientation.Horizontal };
            var enabled = new CheckBox { Content = "Enabled", IsChecked = s.Enabled, VerticalAlignment = VerticalAlignment.Center };
            enabled.Click += (o, e) => { s.Enabled = enabled.IsChecked == true; _p.SaveSettings(); };
            top.Children.Add(enabled);
            top.Children.Add(Btn("Test all effects", () => _p.TestAll(), new Thickness(16, 0, 0, 0)));
            root.Children.Add(top);
            root.Children.Add(SliderRow("Master strength (%)", 0, 100, s.Volume * 100, v => s.Volume = v / 100));

            root.Children.Add(new TextBlock
            {
                TextWrapping = TextWrapping.Wrap, Opacity = 0.75, Margin = new Thickness(0, 8, 0, 0),
                Text = "Works while Ship's Mind runs next to SpaceEngine (ShipsMind.bat, or ShipsMind.bat --feel for the shakers alone). " +
                       "Pulsars beat at their real spin, stars hum at the pitch of their real vibrations, raised to where you can feel it."
            });
            _meters.Margin = new Thickness(0, 6, 0, 0);
            _meters.FontFamily = new System.Windows.Media.FontFamily("Consolas");
            root.Children.Add(_meters);

            // ---- effects ----
            root.Children.Add(new TextBlock { Text = "Effects", FontSize = 15, Margin = new Thickness(0, 18, 0, 4) });
            foreach (var kind in ShipsMindPlugin.Kinds)
            {
                var fx = _p.Effect(kind);
                var box = new GroupBox { Margin = new Thickness(0, 4, 0, 6), Padding = new Thickness(8) };
                var header = new StackPanel { Orientation = Orientation.Horizontal };
                var on = new CheckBox { IsChecked = fx.Enabled, VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(0, 0, 6, 0) };
                on.Click += (o, e) => { fx.Enabled = on.IsChecked == true; _p.SaveSettings(); };
                header.Children.Add(on);
                header.Children.Add(new TextBlock { Text = fx.Label, FontWeight = FontWeights.SemiBold, VerticalAlignment = VerticalAlignment.Center });
                header.Children.Add(Btn("Test", () => _p.Trigger(kind, 1.0), new Thickness(12, 0, 0, 0)));
                box.Header = header;

                var body = new WrapPanel();
                bool live = ShipsMindPlugin.IsLive(kind);
                if (kind != "pulsar") body.Children.Add(live ? SmallSlider("Pitch (%)", 50, 200, fx.Frequency, v => fx.Frequency = v)
                    : SmallSlider("Frequency (Hz)", 15, 100, fx.Frequency, v => fx.Frequency = v));
                body.Children.Add(live
                    ? SmallSlider("Fade out (ms)", 20, 1000, fx.DurationMs, v => fx.DurationMs = v)
                    : SmallSlider("Length (ms)", 40, 2000, fx.DurationMs, v => fx.DurationMs = v));
                body.Children.Add(SmallSlider("Strength (%)", 0, 100, fx.Strength, v => fx.Strength = v));
                if (live) { box.Content = body; root.Children.Add(box); continue; }
                var style = new ComboBox { Width = 110, Margin = new Thickness(0, 18, 0, 0) };
                foreach (var st in Styles) style.Items.Add(st);
                style.SelectedItem = Styles.Contains(fx.Style) ? fx.Style : "punch";
                style.SelectionChanged += (o, e) => { fx.Style = (string)style.SelectedItem; _p.SaveSettings(); };
                var stylePanel = new StackPanel();
                stylePanel.Children.Add(new TextBlock { Text = "Feel", Margin = new Thickness(0, 0, 0, -16) });
                stylePanel.Children.Add(style);
                body.Children.Add(stylePanel);
                box.Content = body;
                root.Children.Add(box);
            }

            // ---- outputs ----
            root.Children.Add(new TextBlock { Text = "Shakers – which effect plays where", FontSize = 15, Margin = new Thickness(0, 18, 0, 4) });
            var devButtons = new StackPanel { Orientation = Orientation.Horizontal, Margin = new Thickness(0, 0, 0, 6) };
            devButtons.Children.Add(Btn("Import from ShakeIt", () =>
            {
                _p.ImportFromShakeIt(out var msg);
                _p.ApplyDefaultSplit();
                _p.SaveSettings(); _p.StartAudio(); BuildDevices();
                MessageBox.Show(msg, "Ship's Mind Haptics");
            }));
            devButtons.Children.Add(Btn("Reset to default split", () =>
            {
                _p.ApplyDefaultSplit(); _p.SaveSettings(); BuildDevices();
            }));
            var addCombo = new ComboBox { MinWidth = 240, Margin = new Thickness(0, 0, 8, 0) };
            foreach (var d in ShipsMindPlugin.ListDevices()) addCombo.Items.Add(new ComboBoxItem { Content = d.FriendlyName, Tag = d.ID });
            devButtons.Children.Add(addCombo);
            devButtons.Children.Add(Btn("Add output", () =>
            {
                if (!(addCombo.SelectedItem is ComboBoxItem it)) return;
                var id = (string)it.Tag;
                if (s.Devices.Any(d => d.DeviceId == id)) return;
                s.Devices.Add(new DeviceSettings { DeviceId = id, Name = (string)it.Content });
                _p.SaveSettings(); _p.StartAudio(); BuildDevices();
            }));
            root.Children.Add(devButtons);
            root.Children.Add(_devicesPanel);
            BuildDevices();

            root.Children.Add(_status);
            root.Children.Add(new TextBlock
            {
                TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 10, 0, 0), Opacity = 0.75,
                Text = "Properties for ShakeIt custom effects / dashboards: ShipsMindPlugin.Pulse (0-100), " +
                       ".Level_flight / _air / _giant / _star / _hole / _pulsar (0-100), .Hz_..., .Place, .LastKind, .EventCount, .GameLinkActive."
            });

            Content = new ScrollViewer { Content = root, VerticalScrollBarVisibility = ScrollBarVisibility.Auto };

            var timer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(150) };
            timer.Tick += (o, e) =>
            {
                var link = _p.Link;
                string game = link.Alive ? "Ship's Mind: connected, at " + (link.Place.Length > 0 ? link.Place : "no object")
                                         : "Ship's Mind: not running (start ShipsMind.bat)";
                _meters.Text = string.Join("\n", ShipsMindPlugin.Layers.Select((k, i) =>
                    k.PadRight(8) + Bar(link.Alive ? link.Level[i] : 0) + "  " + (link.Alive ? link.Hz[i].ToString("0.0") + " Hz" : "")));
                var txt = _p.Status + "\n" + game + "\nJolts: " + _p.EventCountForUi + "   (last: " + _p.LastEventForUi + ")";
                foreach (var k in ShipsMindPlugin.Kinds)
                    if (!_p.HasRouting(k)) txt += $"\n⚠ No shaker plays '{_p.Effect(k).Label}'.";
                _status.Text = txt;
            };
            Loaded += (o, e) => timer.Start();
            Unloaded += (o, e) => { timer.Stop(); _p.SaveSettings(); };
        }

        void BuildDevices()
        {
            _devicesPanel.Children.Clear();
            var live = ShipsMindPlugin.ListDevices();
            var kinds = ShipsMindPlugin.Kinds;
            foreach (var ds in _p.Settings.Devices.ToList())
            {
                var dev = live.FirstOrDefault(d => string.Equals(d.ID, ds.DeviceId, StringComparison.OrdinalIgnoreCase));
                if (dev != null) ShipsMindPlugin.EnsureChannels(ds, dev.AudioClient.MixFormat.Channels);

                var box = new GroupBox { Margin = new Thickness(0, 4, 0, 8), Padding = new Thickness(8) };
                var header = new StackPanel { Orientation = Orientation.Horizontal };
                var en = new CheckBox { IsChecked = ds.Enabled, VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(0, 0, 6, 0) };
                en.Click += (o, e) => { ds.Enabled = en.IsChecked == true; _p.SaveSettings(); _p.StartAudio(); };
                header.Children.Add(en);
                header.Children.Add(new TextBlock { Text = ds.Name + (dev == null ? "   (not connected)" : ""), FontWeight = FontWeights.SemiBold, VerticalAlignment = VerticalAlignment.Center });
                // Move this output's settings (routing, levels, names) to another sound card
                var moveCombo = new ComboBox { MinWidth = 220, Margin = new Thickness(12, 0, 6, 0), VerticalAlignment = VerticalAlignment.Center, ToolTip = "Sound card to move these settings to" };
                foreach (var d in live)
                    if (!string.Equals(d.ID, ds.DeviceId, StringComparison.OrdinalIgnoreCase))
                        moveCombo.Items.Add(new ComboBoxItem { Content = d.FriendlyName, Tag = d.ID });
                header.Children.Add(moveCombo);
                header.Children.Add(Btn("Move to this card", () =>
                {
                    if (!(moveCombo.SelectedItem is ComboBoxItem it)) { MessageBox.Show("Pick a sound card in the list first.", "Ship's Mind Haptics"); return; }
                    var id = (string)it.Tag;
                    var target = live.FirstOrDefault(d => d.ID == id);
                    var other = _p.Settings.Devices.FirstOrDefault(d => d != ds && string.Equals(d.DeviceId, id, StringComparison.OrdinalIgnoreCase));
                    if (other != null &&
                        MessageBox.Show($"'{other.Name}' already has its own settings in this list. Replace them with the settings from '{ds.Name}'?",
                                        "Ship's Mind Haptics", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
                    if (other != null) _p.Settings.Devices.Remove(other);
                    int newCh = 0;
                    try { newCh = target?.AudioClient.MixFormat.Channels ?? 0; } catch { }
                    string note = newCh > 0 && newCh < ds.Channels.Count(c => c.Active)
                        ? $"\n\nNote: the new card has {newCh} channels; settings for channels above {newCh} are kept but won't play."
                        : "";
                    ds.DeviceId = id;
                    ds.Name = (string)it.Content;
                    if (newCh > 0) ShipsMindPlugin.EnsureChannels(ds, newCh);
                    _p.SaveSettings(); _p.StartAudio(); BuildDevices();
                    MessageBox.Show($"Settings moved to '{ds.Name}'.{note}", "Ship's Mind Haptics");
                }, new Thickness(0)));
                header.Children.Add(Btn("Remove", () =>
                {
                    if (MessageBox.Show($"Remove '{ds.Name}' and its settings?", "Ship's Mind Haptics", MessageBoxButton.YesNo) != MessageBoxResult.Yes) return;
                    _p.Settings.Devices.Remove(ds); _p.SaveSettings(); _p.StartAudio(); BuildDevices();
                }, new Thickness(8, 0, 0, 0)));
                box.Header = header;

                var grid = new Grid();
                foreach (var w in new[] { 34, 150, 62, 62, 62, 62, 62, 62, 72, 62, 62, 190, 60 }) grid.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(w) });
                var hdr = new UIElement[] { Hdr("Ch"), Hdr("Name") }
                    .Concat(kinds.Select(k => (UIElement)Hdr(k)))
                    .Concat(new UIElement[] { Hdr("Level"), Hdr("") }).ToArray();
                AddRow(grid, 0, hdr);

                for (int i = 0; i < ds.Channels.Count; i++)
                {
                    var ch = ds.Channels[i];
                    int idx = i;
                    var cells = new System.Collections.Generic.List<UIElement>
                    {
                        new TextBlock { Text = (i + 1).ToString(), VerticalAlignment = VerticalAlignment.Center }
                    };
                    var name = new TextBox { Text = ch.Name, Margin = new Thickness(0, 2, 8, 2) };
                    name.LostFocus += (o, e) => { ch.Name = name.Text; _p.SaveSettings(); };
                    cells.Add(name);
                    foreach (var k in kinds)
                    {
                        var kind = k;
                        var cb = new CheckBox { IsChecked = ch.Plays(kind), VerticalAlignment = VerticalAlignment.Center };
                        cb.Click += (o, e) => { ch.Set(kind, cb.IsChecked == true); _p.SaveSettings(); };
                        cells.Add(cb);
                    }
                    var lvlText = new TextBlock { Text = $"{ch.Gain:0}%", Width = 38, VerticalAlignment = VerticalAlignment.Center };
                    var lvl = new Slider { Minimum = 0, Maximum = 100, Value = ch.Gain, Width = 140, VerticalAlignment = VerticalAlignment.Center, IsSnapToTickEnabled = true, TickFrequency = 1 };
                    lvl.ValueChanged += (o, e) => { ch.Gain = lvl.Value; lvlText.Text = $"{lvl.Value:0}%"; };
                    lvl.PreviewMouseUp += (o, e) => _p.SaveSettings();
                    var lvlPanel = new StackPanel { Orientation = Orientation.Horizontal };
                    lvlPanel.Children.Add(lvl); lvlPanel.Children.Add(lvlText);
                    cells.Add(lvlPanel);
                    var test = new Button { Content = "Test", Margin = new Thickness(0, 2, 0, 2) };
                    test.Click += (o, e) => _p.Trigger("touchdown", 1.0, ds, idx);
                    cells.Add(test);
                    AddRow(grid, i + 1, cells.ToArray());
                }
                box.Content = grid;
                _devicesPanel.Children.Add(box);
            }
            if (_p.Settings.Devices.Count == 0)
                _devicesPanel.Children.Add(new TextBlock { Text = "No outputs. Click 'Import from ShakeIt' or add one.", Opacity = 0.7 });
        }

        static TextBlock Hdr(string t) => new TextBlock { Text = t, Opacity = 0.7, Margin = new Thickness(0, 0, 4, 4), TextWrapping = TextWrapping.Wrap };

        static void AddRow(Grid g, int row, UIElement[] cells)
        {
            g.RowDefinitions.Add(new RowDefinition { Height = GridLength.Auto });
            for (int c = 0; c < cells.Length; c++)
            {
                Grid.SetRow(cells[c], row); Grid.SetColumn(cells[c], c);
                g.Children.Add(cells[c]);
            }
        }

        static Button Btn(string text, Action a, Thickness? margin = null)
        {
            var b = new Button { Content = text, Padding = new Thickness(10, 3, 10, 3), Margin = margin ?? new Thickness(0, 0, 8, 0) };
            b.Click += (o, e) => a();
            return b;
        }

        FrameworkElement SliderRow(string label, double min, double max, double value, Action<double> set)
        {
            var panel = new StackPanel();
            var lbl = new TextBlock { Text = $"{label}: {value:0}", Margin = new Thickness(0, 10, 0, 2) };
            var slider = new Slider { Minimum = min, Maximum = max, Value = value, IsSnapToTickEnabled = true, TickFrequency = 1, Width = 500, HorizontalAlignment = HorizontalAlignment.Left };
            slider.ValueChanged += (o, e) => { set(slider.Value); lbl.Text = $"{label}: {slider.Value:0}"; };
            slider.PreviewMouseUp += (o, e) => _p.SaveSettings();
            panel.Children.Add(lbl);
            panel.Children.Add(slider);
            return panel;
        }

        FrameworkElement SmallSlider(string label, double min, double max, double value, Action<double> set)
        {
            var panel = new StackPanel { Margin = new Thickness(0, 0, 18, 0) };
            var lbl = new TextBlock { Text = $"{label}: {value:0}" };
            var slider = new Slider { Minimum = min, Maximum = max, Value = value, IsSnapToTickEnabled = true, TickFrequency = 1, Width = 180 };
            slider.ValueChanged += (o, e) => { set(slider.Value); lbl.Text = $"{label}: {slider.Value:0}"; };
            slider.PreviewMouseUp += (o, e) => _p.SaveSettings();
            panel.Children.Add(lbl);
            panel.Children.Add(slider);
            return panel;
        }
    }
}
