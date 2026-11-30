using Microsoft.Graphics.Canvas;
using Microsoft.Graphics.Canvas.Effects;
using Windows.UI;

namespace WindowPilot;

internal enum ColorKeyMode { HideSelected, KeepSelected }

internal readonly record struct ColorKeyRule(Color Color, int Range, int Strength)
{
    // 保留模式下，全为 0% 的非空列表表示整幅透明，空列表表示关闭效果。
    internal bool IsActiveIn(ColorKeyMode mode) => Strength > 0 || mode == ColorKeyMode.KeepSelected;
}

/// <summary>GPU effects shared by successive frames of the same capture surface.</summary>
internal sealed class ColorKeyEffects : IDisposable
{
    private readonly List<ICanvasImage> _nodes = [];
    internal ICanvasImage Output { get; }

    internal ColorKeyEffects(ICanvasImage source, ColorKeyRule[] rules, ColorKeyMode mode = ColorKeyMode.HideSelected)
    {
        try
        {
            if (rules.Length == 1 && mode == ColorKeyMode.HideSelected)
            {
                var rule = rules[0];
                var keyed = Own(EffectSession.CreateColorKeyEffect(source, rule.Color, rule.Range));
                float strength = rule.Strength / 100f;
                Output = rule.Strength == 100 ? keyed : Own(new ArithmeticCompositeEffect
                {
                    Source1 = source, Source2 = keyed, MultiplyAmount = 0,
                    Source1Amount = 1 - strength, Source2Amount = strength
                });
                return;
            }

            // 每个颜色都与同一份原始 RGB 比较。先移除输入 alpha 的影响，最后再乘回原图，
            // 使半透明边缘与实心像素使用相同的匹配条件。
            var opaque = Own(new ColorMatrixEffect
            {
                Source = source, AlphaMode = CanvasAlphaMode.Premultiplied,
                ColorMatrix = new Matrix5x4 { M11 = 1, M22 = 1, M33 = 1, M54 = 1 }
            });
            var coverage = Own(new CompositeEffect { Mode = CanvasComposite.SourceOver });
            coverage.Sources.Add(Own(new ColorSourceEffect { Color = Color.FromArgb(255, 255, 255, 255) }));
            // 白色保留原图。先画弱规则，再由较强规则覆盖命中区域，重叠处只取最高强度。
            foreach (var rule in rules.Where(rule => rule.Strength > 0).OrderBy(rule => rule.Strength))
            {
                var match = Own(EffectSession.CreateColorKeyEffect(opaque, rule.Color, rule.Range));
                match.InvertAlpha = true;
                float retained = 1 - rule.Strength / 100f;
                coverage.Sources.Add(Own(new ColorMatrixEffect
                {
                    Source = match, AlphaMode = CanvasAlphaMode.Premultiplied,
                    ColorMatrix = new Matrix5x4 { M44 = 1, M51 = retained, M52 = retained, M53 = retained }
                }));
            }
            // 在所有颜色合并后反转遮罩，这样选蓝色和橙色会同时保留两种颜色。
            // 只反转遮罩数值，再乘回原图 alpha，原本透明的边缘仍然透明。
            var mask = Own(new ColorMatrixEffect
            {
                Source = coverage,
                ColorMatrix = mode == ColorKeyMode.KeepSelected
                    ? new Matrix5x4 { M14 = -1, M54 = 1 }
                    : new Matrix5x4 { M14 = 1 }
            });
            Output = Own(new AlphaMaskEffect { Source = source, AlphaMask = mask });
        }
        catch { Dispose(); throw; }
    }

    private T Own<T>(T node) where T : ICanvasImage
    {
        _nodes.Add(node);
        return node;
    }

    public void Dispose()
    {
        for (int i = _nodes.Count - 1; i >= 0; i--) _nodes[i].Dispose();
        _nodes.Clear();
    }
}
