using Heimdall.Student.ViewModels;
using Microsoft.UI.Dispatching;
using Microsoft.UI.Windowing;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Input;
using Microsoft.UI.Xaml.Media.Imaging;
using Windows.Graphics;

namespace Heimdall.Student;

public sealed partial class MainWindow : Window
{
    private readonly DispatcherQueueTimer _attemptClock;
    private readonly DispatcherQueueTimer _attemptPoller;
    private readonly DispatcherQueueTimer _answerSaveDebounce;
    private bool _autoSubmitStarted;
    private bool _renderingAnswer;

    public MainViewModel ViewModel { get; } = new();

    public MainWindow()
    {
        InitializeComponent();
        Title = "Heimdall — студент";
        var assetsUri = new Uri(AppContext.BaseDirectory);
        BrandIconImage.Source = new SvgImageSource(new Uri(assetsUri, "Assets/heimdall.svg"));
        AppWindow.SetIcon(Path.Combine(AppContext.BaseDirectory, "Assets", "heimdall.ico"));

        if (AppWindow.Presenter is OverlappedPresenter presenter)
        {
            presenter.IsResizable = true;
            presenter.IsMaximizable = true;
            presenter.IsMinimizable = true;
            presenter.PreferredMinimumWidth = 880;
            presenter.PreferredMinimumHeight = 640;
        }

        AppWindow.Resize(new SizeInt32(1180, 780));
        var dispatcherQueue = DispatcherQueue.GetForCurrentThread();
        _attemptClock = dispatcherQueue.CreateTimer();
        _attemptClock.Interval = TimeSpan.FromSeconds(1);
        _attemptClock.Tick += AttemptClock_Tick;
        _attemptClock.Start();

        _attemptPoller = dispatcherQueue.CreateTimer();
        _attemptPoller.Interval = TimeSpan.FromSeconds(5);
        _attemptPoller.Tick += AttemptPoller_Tick;
        _attemptPoller.Start();

        _answerSaveDebounce = dispatcherQueue.CreateTimer();
        _answerSaveDebounce.Interval = TimeSpan.FromMilliseconds(650);
        _answerSaveDebounce.IsRepeating = false;
        _answerSaveDebounce.Tick += AnswerSaveDebounce_Tick;
        ViewModel.PropertyChanged += ViewModel_PropertyChanged;

        Closed += (_, _) =>
        {
            _attemptClock.Stop();
            _attemptPoller.Stop();
            _answerSaveDebounce.Stop();
            ViewModel.Dispose();
        };
    }

    private async void ConnectButton_Click(object sender, RoutedEventArgs e)
    {
        await ViewModel.ConnectAsync(HostTextBox.Text, PortTextBox.Text);
    }

    private async void DiscoverButton_Click(object sender, RoutedEventArgs e)
    {
        await ViewModel.DiscoverServerAsync();
        if (!string.IsNullOrWhiteSpace(ViewModel.Host) && ViewModel.IsConnected)
        {
            HostTextBox.Text = ViewModel.Host;
            PortTextBox.Text = ViewModel.Port;
        }
    }

    private async void LoginButton_Click(object sender, RoutedEventArgs e)
    {
        await ViewModel.LoginAsync(
            GroupTextBox.Text,
            NameTextBox.Text,
            CodePasswordBox.Password);
        if (ViewModel.IsAuthenticated)
        {
            CodePasswordBox.Password = string.Empty;
        }
    }

    private void ChangeServerButton_Click(object sender, RoutedEventArgs e)
    {
        ViewModel.ChangeServer();
    }

    private async void LogoutButton_Click(object sender, RoutedEventArgs e)
    {
        await ViewModel.LogoutAsync();
        CodePasswordBox.Password = string.Empty;
    }

    private async void RefreshDashboardButton_Click(object sender, RoutedEventArgs e)
    {
        await ViewModel.RefreshDashboardAsync();
    }

    private async void StartTestButton_Click(object sender, RoutedEventArgs e)
    {
        if (sender is not Button { Tag: not null } button ||
            !int.TryParse(button.Tag.ToString(), out var sessionId))
        {
            return;
        }

        await ViewModel.StartAttemptAsync(sessionId);
        _autoSubmitStarted = false;
        RenderCurrentQuestion();
    }

    private async void PreviousQuestionButton_Click(object sender, RoutedEventArgs e)
    {
        if (!await SaveCurrentAnswerAsync())
        {
            return;
        }

        ViewModel.MoveToQuestion(-1);
        RenderCurrentQuestion();
    }

    private async void NextQuestionButton_Click(object sender, RoutedEventArgs e)
    {
        if (!await SaveCurrentAnswerAsync())
        {
            return;
        }

        ViewModel.MoveToQuestion(1);
        RenderCurrentQuestion();
    }

    private async void SaveAnswerButton_Click(object sender, RoutedEventArgs e)
    {
        await SaveCurrentAnswerAsync();
    }

    private async Task<bool> SaveCurrentAnswerAsync()
    {
        var question = ViewModel.ActiveQuestion;
        var attempt = ViewModel.ActiveAttempt;
        _answerSaveDebounce.Stop();
        if (question is null ||
            attempt is null ||
            attempt.Status != "in_progress" ||
            ViewModel.IsBusy)
        {
            return question is null || attempt is null || attempt.Status != "in_progress";
        }

        IReadOnlyList<int>? selectedIds = null;
        string? textValue = null;
        if (question.Type == "single")
        {
            selectedIds = AnswerOptionsPanel.Children
                .OfType<RadioButton>()
                .Where(option => option.IsChecked == true)
                .Select(option => int.Parse((string)option.Tag))
                .ToArray();
        }
        else if (question.Type == "multiple")
        {
            selectedIds = AnswerOptionsPanel.Children
                .OfType<CheckBox>()
                .Where(option => option.IsChecked == true)
                .Select(option => int.Parse((string)option.Tag))
                .ToArray();
        }
        else
        {
            textValue = AnswerOptionsPanel.Children
                .OfType<TextBox>()
                .FirstOrDefault()?.Text;
        }

        question.SelectedOptionIds = selectedIds?.ToList();
        question.TextValue = textValue;
        SetAnswerInputsEnabled(false);
        try
        {
            return await ViewModel.SaveAnswerAsync(question.Id, selectedIds, textValue);
        }
        finally
        {
            SetAnswerInputsEnabled(ViewModel.IsAnswerEntryEnabled);
        }
    }

    private async void SubmitAttemptButton_Click(object sender, RoutedEventArgs e)
    {
        var dialog = new ContentDialog
        {
            Title = "Завершить тест?",
            Content = "После отправки изменить ответы будет нельзя.",
            PrimaryButtonText = "Завершить",
            CloseButtonText = "Продолжить тест",
            DefaultButton = ContentDialogButton.Close,
            XamlRoot = Content.XamlRoot
        };
        if (await dialog.ShowAsync() == ContentDialogResult.Primary)
        {
            if (await SaveCurrentAnswerAsync())
            {
                await ViewModel.SubmitAttemptAsync();
            }
        }
    }

    private void BackToTestsButton_Click(object sender, RoutedEventArgs e)
    {
        AnswerOptionsPanel.Children.Clear();
        ViewModel.ReturnToDashboard();
    }

    private void RenderCurrentQuestion()
    {
        _renderingAnswer = true;
        AnswerOptionsPanel.Children.Clear();
        var question = ViewModel.ActiveQuestion;
        if (question is null)
        {
            _renderingAnswer = false;
            return;
        }

        if (question.Type == "single")
        {
            foreach (var option in question.Options)
            {
                var radio = new RadioButton
                {
                    Content = option.Text,
                    Tag = option.Id.ToString(),
                    GroupName = $"question-{question.Id}",
                    IsChecked = question.SelectedOptionIds?.Contains(option.Id) == true,
                    IsEnabled = ViewModel.IsAnswerEntryEnabled
                };
                radio.Checked += AnswerInput_Changed;
                AnswerOptionsPanel.Children.Add(radio);
            }
        }
        else if (question.Type == "multiple")
        {
            foreach (var option in question.Options)
            {
                var checkBox = new CheckBox
                {
                    Content = option.Text,
                    Tag = option.Id.ToString(),
                    IsChecked = question.SelectedOptionIds?.Contains(option.Id) == true,
                    IsEnabled = ViewModel.IsAnswerEntryEnabled
                };
                checkBox.Checked += AnswerInput_Changed;
                checkBox.Unchecked += AnswerInput_Changed;
                AnswerOptionsPanel.Children.Add(checkBox);
            }
        }
        else
        {
            var answerBox = new TextBox
            {
                Text = question.TextValue ?? string.Empty,
                PlaceholderText = question.Type == "number"
                    ? "Введите число"
                    : "Введите ответ",
                AcceptsReturn = question.Type == "text",
                TextWrapping = question.Type == "text"
                    ? TextWrapping.Wrap
                    : TextWrapping.NoWrap,
                IsEnabled = ViewModel.IsAnswerEntryEnabled
            };
            answerBox.TextChanged += AnswerInput_Changed;
            if (question.Type == "number")
            {
                var inputScope = new InputScope();
                inputScope.Names.Add(new InputScopeName
                {
                    NameValue = InputScopeNameValue.Number
                });
                answerBox.InputScope = inputScope;
            }
            AnswerOptionsPanel.Children.Add(answerBox);
        }
        _renderingAnswer = false;
    }

    private void AttemptClock_Tick(DispatcherQueueTimer sender, object args)
    {
        if (!ViewModel.IsAttemptActive)
        {
            return;
        }

        ViewModel.UpdateAttemptClock();
        if (ViewModel.TimeRemainingText == "00:00" &&
            ViewModel.ActiveAttempt?.Status == "in_progress")
        {
            if (!ViewModel.IsBusy && !_autoSubmitStarted)
            {
                _autoSubmitStarted = true;
                _ = SubmitAfterTimeExpiresAsync();
            }
            else if (ViewModel.IsBusy)
            {
                _autoSubmitStarted = false;
            }
        }
    }

    private async void AttemptPoller_Tick(DispatcherQueueTimer sender, object args)
    {
        var previousStatus = ViewModel.ActiveAttempt?.Status;
        await ViewModel.RefreshAttemptAsync();
        if (previousStatus != ViewModel.ActiveAttempt?.Status)
        {
            RenderCurrentQuestion();
        }
    }

    private void AnswerInput_Changed(object sender, object args)
    {
        if (!_renderingAnswer && ViewModel.IsAnswerEntryEnabled)
        {
            _answerSaveDebounce.Stop();
            _answerSaveDebounce.Start();
        }
    }

    private async void AnswerSaveDebounce_Tick(DispatcherQueueTimer sender, object args)
    {
        await SaveCurrentAnswerAsync();
    }

    private async Task SubmitAfterTimeExpiresAsync()
    {
        if (await SaveCurrentAnswerAsync())
        {
            await ViewModel.SubmitAttemptAsync();
        }
        else
        {
            _autoSubmitStarted = false;
        }
    }

    private void ViewModel_PropertyChanged(object? sender, System.ComponentModel.PropertyChangedEventArgs e)
    {
        if (e.PropertyName == nameof(ViewModel.IsAnswerEntryEnabled))
        {
            SetAnswerInputsEnabled(ViewModel.IsAnswerEntryEnabled);
        }
    }

    private void SetAnswerInputsEnabled(bool isEnabled)
    {
        foreach (var control in AnswerOptionsPanel.Children)
        {
            if (control is Control answerControl)
            {
                answerControl.IsEnabled = isEnabled;
            }
        }
    }
}
