using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Automation;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Media;
using Windows.UI;

namespace WindowPilot;

public sealed partial class MainWindow
{
    private readonly List<ColorKeyRow> _colorRows = [];
    private ColorKeyRule[] _configuredKeys = [];
    private CancellationTokenSource? _colorPicking;
    private ColorKeyRow? _paletteRow;
    private int _nextColorRowId;

    private ColorKeyRule[] ActiveColorKeys =>
        _colorPicking == null && KeyEnabled.IsChecked == true ? _configuredKeys : [];

    private void RefreshColorKeyControls(bool supported)
    {
        if (!supported) _colorPicking?.Cancel();
        bool picking = _colorPicking != null;
        int count = _colorRows.Count;
        KeyEnabled.IsEnabled = supported && !picking && count > 0;
        KeyEyedropper.IsEnabled = supported;
        KeyPaletteAdd.IsEnabled = KeyScroll.IsEnabled = supported && !picking;
        KeyColumns.Visibility = count > 0 ? Visibility.Visible : Visibility.Collapsed;
        string label = picking ? "完成取色" : "吸管添加";
        KeyPickLabel.Text = label;
        AutomationProperties.SetName(KeyEyedropper, label);
        string hint = _windows.Target == null ? "先到「基础」绑定要过滤颜色的窗口。" :
            !supported ? "此窗口不支持颜色过滤。" :
            picking ? $"已选 {count} 色。继续点击屏幕添加，按 Esc 或点「完成取色」应用。" :
            count == 0 ? "用吸管连续点选屏幕上的颜色，或从色盘添加。" :
            $"共 {count} 色。范围包含近似色，强度 100% 时匹配处完全透明。";
        if (AdvancedHint.Text != hint) AdvancedHint.Text = hint;
    }

    private void ToggleColorKey(object sender, RoutedEventArgs args)
    {
        if (_ready && !_updating && KeyEnabled.IsEnabled) Run(ApplyAppearance);
    }

    private void ColorRulesChanged()
    {
        Status("");
        _configuredKeys = _colorRows.Select(row => row.Rule).Where(rule => rule.Strength > 0).ToArray();
        bool enabledBeforeChange = KeyEnabled.IsChecked == true;
        if (_colorRows.Count == 0) KeyEnabled.IsChecked = false;
        // 最后一项被删除时也要撤去效果。整组已暂停时，离线编辑无需重写目标窗口的样式。
        if (enabledBeforeChange && _colorPicking == null) ApplyAppearance();
        else SyncControls();
    }

    private void ClearColorKeys()
    {
        _paletteRow = null;
        foreach (var row in _colorRows) row.StopEditing();
        _colorRows.Clear();
        KeyRows.Children.Clear();
        _configuredKeys = [];
        _nextColorRowId = 0;
    }

    private void AddOrEditColor(Color color, ColorKeyRow? editing = null)
    {
        var existing = _colorRows.Find(row => row.Rule.Color.Equals(color));
        if (existing != null && existing != editing)
        {
            existing.View.StartBringIntoView();
            Status("列表中已有此颜色，已保留它的范围与强度。");
            return;
        }
        if (editing != null) editing.SetColor(color);
        else
        {
            var row = new ColorKeyRow(this, ++_nextColorRowId, color);
            _colorRows.Add(row);
            KeyRows.Children.Add(row.View);
            if (_colorRows.Count == 1) KeyEnabled.IsChecked = true;
            row.View.StartBringIntoView();
        }
        ColorRulesChanged();
    }

    private void RemoveColor(ColorKeyRow row)
    {
        if (!_colorRows.Remove(row)) return;
        row.StopEditing();
        KeyRows.Children.Remove(row.View);
        ColorRulesChanged();
    }

    private void OpenKeyPalette(Button anchor, ColorKeyRow? row)
    {
        _paletteRow = row;
        KeyColorPicker.Color = row?.Rule.Color ?? Color.FromArgb(255, 0, 0, 255);
        KeyPaletteConfirm.Content = row == null ? "添加" : "确定";
        KeyPaletteFlyout.ShowAt(anchor);
    }

    private void AddPaletteColor(object sender, RoutedEventArgs args) => OpenKeyPalette(KeyPaletteAdd, null);

    private void ConfirmPaletteColor(object sender, RoutedEventArgs args) => Run(() =>
    {
        var row = _paletteRow;
        KeyPaletteFlyout.Hide();
        _paletteRow = null;
        if (_windows.Target != null && (row == null || _colorRows.Contains(row)))
            AddOrEditColor(KeyColorPicker.Color, row);
    });

    private async void PickScreenColor(object sender, RoutedEventArgs args)
    {
        if (_colorPicking != null) { _colorPicking.Cancel(); return; }
        if (!_ready || !KeyEyedropper.IsEnabled || _windows.Target is not { } target) return;
        using var session = new CancellationTokenSource();
        bool suspendKeys = ActiveColorKeys.Length != 0;
        _colorPicking = session;
        try
        {
            // 连续取色时先显示过滤前的画面，否则再次吸取已透明的位置会选到底下的桌面。
            if (suspendKeys) ApplyAppearance();
            else SyncControls();
            Status("");
            await ScreenPicker.PickColorsAsync(color =>
            {
                if (_colorPicking == session && !session.IsCancellationRequested &&
                    _ready && _windows.Target == target && _windows.IsAlive())
                    AddOrEditColor(color);
            }, session.Token);
        }
        catch (OperationCanceledException) { }
        catch (Exception ex) { if (_ready && !session.IsCancellationRequested) Status(ex.Message); }
        finally
        {
            _colorPicking = null;
            if (_ready) Run(() =>
            {
                if (ActiveColorKeys.Length != 0 && _windows.Target == target && _windows.IsAlive()) ApplyAppearance();
                else SyncControls();
            });
        }
    }

    // 每行持有自己的输入框和规则。删除或滚动相邻行时，延迟提交仍指向原来的颜色。
    private sealed class ColorKeyRow
    {
        internal Grid View { get; }
        internal ColorKeyRule Rule { get; private set; }
        private readonly Button _colorButton, _delete;
        private readonly TextBox _rangeBox, _strengthBox;
        private readonly Border _swatch;
        private readonly TextBlock _hex;
        private readonly PercentageInput _range, _strength;

        internal ColorKeyRow(MainWindow owner, int id, Color color)
        {
            View = (Grid)((DataTemplate)owner.AdvancedPage.Resources["ColorKeyRow"]).LoadContent();
            _colorButton = (Button)View.FindName("ColorButton");
            _delete = (Button)View.FindName("DeleteButton");
            _swatch = (Border)View.FindName("Swatch");
            _hex = (TextBlock)View.FindName("Hex");
            _rangeBox = (TextBox)View.FindName("RangeBox");
            _strengthBox = (TextBox)View.FindName("StrengthBox");
            AutomationProperties.SetAutomationId(_colorButton, $"KeyRow.{id}.Color");
            AutomationProperties.SetAutomationId(_rangeBox, $"KeyRow.{id}.Range");
            AutomationProperties.SetAutomationId(_strengthBox, $"KeyRow.{id}.Strength");
            AutomationProperties.SetAutomationId(_delete, $"KeyRow.{id}.Delete");
            Rule = new(color, 0, 100);
            SetColor(color);
            _range = new(owner, _rangeBox, "颜色范围", () => Rule.Range, value =>
            {
                Rule = Rule with { Range = value };
                owner.ColorRulesChanged();
            });
            _strength = new(owner, _strengthBox, "过滤强度", () => Rule.Strength, value =>
            {
                Rule = Rule with { Strength = value };
                owner.ColorRulesChanged();
            });
            _range.ShowValue();
            _strength.ShowValue();
            _colorButton.Click += (_, _) => owner.OpenKeyPalette(_colorButton, this);
            _delete.Click += (_, _) => owner.Run(() => owner.RemoveColor(this));
        }

        internal void SetColor(Color color)
        {
            Rule = Rule with { Color = color };
            _swatch.Background = new SolidColorBrush(color);
            _hex.Text = $"#{color.R:X2}{color.G:X2}{color.B:X2}";
            AutomationProperties.SetName(_colorButton, "更改颜色 " + _hex.Text);
            AutomationProperties.SetName(_rangeBox, _hex.Text + " 颜色范围百分比");
            AutomationProperties.SetName(_strengthBox, _hex.Text + " 过滤强度百分比");
            AutomationProperties.SetName(_delete, "删除 " + _hex.Text);
        }

        internal void StopEditing()
        {
            _rangeBox.IsEnabled = _strengthBox.IsEnabled = false;
            _range.Stop();
            _strength.Stop();
        }
    }
}
