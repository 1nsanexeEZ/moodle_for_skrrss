using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Media;
using Microsoft.UI.Xaml.Media.Imaging;

namespace Heimdall.Student.Views;

/// <summary>Функции для x:Bind, которые выбирают оформление по данным.</summary>
public static class UiHelpers
{
    public static ImageSource BrandIcon { get; } = new SvgImageSource(
        new Uri(Path.Combine(AppContext.BaseDirectory, "Assets", "heimdall.svg")));

    public static Brush GradeBackground(int value) => Resource(value switch
    {
        >= 5 => "GradeExcellentBackgroundBrush",
        4 => "GradeGoodBackgroundBrush",
        3 => "GradeFairBackgroundBrush",
        _ => "GradePoorBackgroundBrush"
    });

    public static Brush GradeForeground(int value) => Resource(value switch
    {
        >= 5 => "GradeExcellentForegroundBrush",
        4 => "GradeGoodForegroundBrush",
        3 => "GradeFairForegroundBrush",
        _ => "GradePoorForegroundBrush"
    });

    public static Brush TimerBackground(bool isTimeLow) => Resource(isTimeLow
        ? "SystemFillColorCriticalBackgroundBrush"
        : "AccentSoftBrush");

    public static Brush TimerForeground(bool isTimeLow) => Resource(isTimeLow
        ? "SystemFillColorCriticalBrush"
        : "AccentTextFillColorPrimaryBrush");

    public static Visibility VisibleWhen(bool value) =>
        value ? Visibility.Visible : Visibility.Collapsed;

    public static Visibility CollapsedWhen(bool value) =>
        value ? Visibility.Collapsed : Visibility.Visible;

    private static Brush Resource(string key) =>
        Application.Current.Resources.TryGetValue(key, out var value) && value is Brush brush
            ? brush
            : (Brush)Application.Current.Resources["TextFillColorPrimaryBrush"];
}
