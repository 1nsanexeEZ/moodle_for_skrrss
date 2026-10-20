using System.ComponentModel;
using System.Runtime.InteropServices;
using Heimdall.Student.Services;
using Heimdall.Student.ViewModels;
using Microsoft.UI.Dispatching;
using Microsoft.UI.Windowing;
using Microsoft.UI.Xaml;
using WinRT.Interop;

namespace Heimdall.Student.Shell;

/// <summary>
/// Античит на время попытки: полноэкранное окно поверх всех, запрет закрытия и
/// отслеживание потери фокуса, сворачивания и выхода из полноэкранного режима.
/// Решение, слать ли событие, принимает <see cref="IntegrityMonitor"/>.
/// </summary>
internal sealed class ExamWindowGuard : IDisposable
{
    private static readonly IntPtr HwndTopmost = new(-1);
    private static readonly IntPtr HwndNoTopmost = new(-2);
    private const uint SwpNoSize = 0x0001;
    private const uint SwpNoMove = 0x0002;
    private const uint SwpNoActivate = 0x0010;

    private readonly Window _window;
    private readonly MainViewModel _viewModel;
    private readonly Action _restoreWindowedMode;
    private readonly IntegrityMonitor _monitor = new();
    private readonly DispatcherQueueTimer _watchdog;
    private readonly IntPtr _hwnd;
    private bool _engaged;
    private string? _lastStatus;

    public ExamWindowGuard(Window window, MainViewModel viewModel, Action restoreWindowedMode)
    {
        _window = window;
        _viewModel = viewModel;
        _restoreWindowedMode = restoreWindowedMode;
        _hwnd = WindowNative.GetWindowHandle(window);

        _window.Activated += Window_Activated;
        _window.AppWindow.Changed += AppWindow_Changed;
        _window.AppWindow.Closing += AppWindow_Closing;
        _viewModel.PropertyChanged += ViewModel_PropertyChanged;

        // Страховка от пропущенных событий окна и повтор доставки после сетевой ошибки.
        _watchdog = DispatcherQueue.GetForCurrentThread().CreateTimer();
        _watchdog.Interval = TimeSpan.FromMilliseconds(250);
        _watchdog.Tick += (_, _) => Evaluate();
    }

    private void ViewModel_PropertyChanged(object? sender, PropertyChangedEventArgs e)
    {
        if (e.PropertyName is nameof(MainViewModel.ActiveAttempt) or nameof(MainViewModel.Stage))
        {
            Sync();
        }
    }

    private void Sync()
    {
        var status = _viewModel.ActiveAttempt?.Status;
        var previousStatus = _lastStatus;
        _lastStatus = status;
        _monitor.UpdateAttemptStatus(status);

        var shouldGuard = _viewModel.Stage == AppStage.Exam && _viewModel.IsAttemptRunning;
        if (shouldGuard && !_engaged)
        {
            Engage();
        }
        else if (!shouldGuard && _engaged)
        {
            Release();
        }
        else if (_engaged && previousStatus == "locked" && status == "in_progress")
        {
            // Преподаватель разрешил продолжить. Окно и так поверх всех; фокус не забираем,
            // иначе само переключение фокуса выглядело бы как новое нарушение.
            EnsureFullScreen();
        }

        Evaluate();
    }

    private void Engage()
    {
        _engaged = true;
        EnsureFullScreen();
        SetTopmost(true);
        _window.Activate();
        _monitor.Arm();
        _watchdog.Start();
    }

    private void Release()
    {
        _engaged = false;
        _monitor.Disarm();
        _watchdog.Stop();
        SetTopmost(false);
        _restoreWindowedMode();
    }

    private void EnsureFullScreen()
    {
        if (_window.AppWindow.Presenter.Kind != AppWindowPresenterKind.FullScreen)
        {
            _window.AppWindow.SetPresenter(AppWindowPresenterKind.FullScreen);
        }
    }

    private void Window_Activated(object sender, WindowActivatedEventArgs args) => Evaluate();

    private void AppWindow_Changed(AppWindow sender, AppWindowChangedEventArgs args)
    {
        if (args.DidPresenterChange || args.DidSizeChange || args.DidVisibilityChange)
        {
            Evaluate();
        }
    }

    private void AppWindow_Closing(AppWindow sender, AppWindowClosingEventArgs args)
    {
        if (_engaged)
        {
            args.Cancel = true;
        }
    }

    private void Evaluate()
    {
        if (!_engaged)
        {
            return;
        }

        var snapshot = new ExamWindowSnapshot(
            IsActive: IsForeground(),
            IsMinimized: IsIconic(_hwnd) || !_window.AppWindow.IsVisible,
            IsFullScreen: _window.AppWindow.Presenter.Kind == AppWindowPresenterKind.FullScreen);
        var violation = _monitor.Evaluate(snapshot);
        if (violation is not null)
        {
            _ = ReportAsync(violation);
        }

        // Полноэкранный режим возвращаем сразу; свёрнутое окно и фокус не трогаем,
        // чтобы не бороться со студентом — попытка уже заблокирована.
        if (!snapshot.IsFullScreen && !snapshot.IsMinimized)
        {
            EnsureFullScreen();
        }
    }

    private async Task ReportAsync(IntegrityViolation violation)
    {
        var details = new Dictionary<string, string>
        {
            ["client"] = "student-app-winui",
            ["description"] = violation.Description,
            ["occurred_at"] = DateTimeOffset.UtcNow.ToString("O")
        };
        var delivered = await _viewModel.ReportIntegrityEventAsync(violation.Type, details);
        _monitor.ReportCompleted(delivered);
        Sync();
    }

    /// <summary>
    /// Окно теста на переднем плане. Берём состояние у Windows, а не из событий
    /// Activated: так не бывает «застрявшего» значения после пропущенного события.
    /// </summary>
    private bool IsForeground()
    {
        var foreground = GetForegroundWindow();
        return foreground == _hwnd || GetAncestor(foreground, GaRootOwner) == _hwnd;
    }

    private void SetTopmost(bool topmost)
    {
        SetWindowPos(
            _hwnd,
            topmost ? HwndTopmost : HwndNoTopmost,
            0,
            0,
            0,
            0,
            SwpNoMove | SwpNoSize | SwpNoActivate);
    }

    public void Dispose()
    {
        _watchdog.Stop();
        _window.Activated -= Window_Activated;
        _window.AppWindow.Changed -= AppWindow_Changed;
        _window.AppWindow.Closing -= AppWindow_Closing;
        _viewModel.PropertyChanged -= ViewModel_PropertyChanged;
    }

    private const uint GaRootOwner = 3;

    [DllImport("user32.dll")]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool IsIconic(IntPtr hWnd);

    [DllImport("user32.dll")]
    private static extern IntPtr GetForegroundWindow();

    [DllImport("user32.dll")]
    private static extern IntPtr GetAncestor(IntPtr hWnd, uint gaFlags);

    [DllImport("user32.dll", SetLastError = true)]
    [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool SetWindowPos(
        IntPtr hWnd,
        IntPtr hWndInsertAfter,
        int x,
        int y,
        int cx,
        int cy,
        uint uFlags);
}
