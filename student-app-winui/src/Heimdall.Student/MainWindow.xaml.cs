using System.ComponentModel;
using Heimdall.Student.Shell;
using Heimdall.Student.ViewModels;
using Heimdall.Student.Views;
using Microsoft.UI.Windowing;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Media.Animation;
using Windows.Graphics;

namespace Heimdall.Student;

public sealed partial class MainWindow : Window
{
    private readonly ExamWindowGuard _examGuard;
    private AppStage? _shownStage;
    private readonly OverlappedPresenter _windowedPresenter;

    public MainViewModel ViewModel { get; } = new();

    public MainWindow()
    {
        InitializeComponent();
        Title = "Heimdall — студент";
        AppWindow.SetIcon(Path.Combine(AppContext.BaseDirectory, "Assets", "heimdall.ico"));

        // Системная строка заголовка в цвет темы приложения: она, в отличие от собственной,
        // корректно возвращается после полноэкранного режима теста.
        AppWindow.TitleBar.PreferredTheme = TitleBarTheme.UseDefaultAppMode;
        _windowedPresenter = CreateWindowedPresenter();
        AppWindow.SetPresenter(_windowedPresenter);
        AppWindow.Resize(new SizeInt32(1180, 800));

        _examGuard = new ExamWindowGuard(this, ViewModel, RestoreWindowedMode);

        ViewModel.PropertyChanged += ViewModel_PropertyChanged;
        ShowStage(ViewModel.Stage);

        Closed += (_, _) =>
        {
            _examGuard.Dispose();
            ViewModel.Dispose();
        };
    }

    private void ViewModel_PropertyChanged(object? sender, PropertyChangedEventArgs e)
    {
        if (e.PropertyName == nameof(MainViewModel.Stage))
        {
            ShowStage(ViewModel.Stage);
        }
    }

    private void ShowStage(AppStage stage)
    {
        if (_shownStage == stage)
        {
            return;
        }

        _shownStage = stage;
        var pageType = stage switch
        {
            AppStage.Login => typeof(LoginPage),
            AppStage.Dashboard => typeof(DashboardPage),
            AppStage.Exam => typeof(ExamPage),
            _ => typeof(ServerPage)
        };
        ShellFrame.Navigate(pageType, ViewModel, new DrillInNavigationTransitionInfo());
    }

    /// <summary>
    /// Возврат из полноэкранного режима теста. Возвращаем тот же оконный презентер:
    /// созданный системой заново после FullScreen остаётся без строки заголовка.
    /// </summary>
    private void RestoreWindowedMode()
    {
        if (AppWindow.Presenter.Kind != AppWindowPresenterKind.Overlapped)
        {
            AppWindow.SetPresenter(_windowedPresenter);
        }

        _windowedPresenter.SetBorderAndTitleBar(hasBorder: true, hasTitleBar: true);
    }

    private static OverlappedPresenter CreateWindowedPresenter()
    {
        var presenter = OverlappedPresenter.Create();
        presenter.IsResizable = true;
        presenter.IsMaximizable = true;
        presenter.IsMinimizable = true;
        presenter.PreferredMinimumWidth = 720;
        presenter.PreferredMinimumHeight = 560;
        return presenter;
    }
}
