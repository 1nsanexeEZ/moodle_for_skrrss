using System.ComponentModel;
using Heimdall.Student.ViewModels;
using Microsoft.UI;
using Microsoft.UI.Dispatching;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Automation;
using Microsoft.UI.Xaml.Controls;
using Microsoft.UI.Xaml.Input;
using Microsoft.UI.Xaml.Media;
using Microsoft.UI.Xaml.Navigation;

namespace Heimdall.Student.Views;

public sealed partial class ExamPage : Page
{
    private static readonly TimeSpan RunningPollInterval = TimeSpan.FromSeconds(5);
    private static readonly TimeSpan LockedPollInterval = TimeSpan.FromSeconds(2);
    private static readonly SolidColorBrush LockedBrushA = new(ColorHelper.FromArgb(255, 185, 28, 28));
    private static readonly SolidColorBrush LockedBrushB = new(ColorHelper.FromArgb(255, 127, 29, 29));

    private DispatcherQueueTimer? _attemptClock;
    private DispatcherQueueTimer? _attemptPoller;
    private DispatcherQueueTimer? _answerSaveDebounce;
    private DispatcherQueueTimer? _lockedBlink;
    private bool _autoSubmitStarted;
    private bool _renderingAnswer;
    private bool _lockedPhase;
    private int? _renderedQuestionId;
    private string? _renderedStatus;

    public ExamPage()
    {
        InitializeComponent();
    }

    public MainViewModel ViewModel { get; private set; } = null!;

    protected override void OnNavigatedTo(NavigationEventArgs e)
    {
        ViewModel = (MainViewModel)e.Parameter;
        base.OnNavigatedTo(e);

        var dispatcherQueue = DispatcherQueue.GetForCurrentThread();
        _attemptClock = dispatcherQueue.CreateTimer();
        _attemptClock.Interval = TimeSpan.FromSeconds(1);
        _attemptClock.Tick += AttemptClock_Tick;
        _attemptClock.Start();

        _attemptPoller = dispatcherQueue.CreateTimer();
        _attemptPoller.Interval = RunningPollInterval;
        _attemptPoller.Tick += AttemptPoller_Tick;
        _attemptPoller.Start();

        _answerSaveDebounce = dispatcherQueue.CreateTimer();
        _answerSaveDebounce.Interval = TimeSpan.FromMilliseconds(650);
        _answerSaveDebounce.IsRepeating = false;
        _answerSaveDebounce.Tick += AnswerSaveDebounce_Tick;

        _lockedBlink = dispatcherQueue.CreateTimer();
        _lockedBlink.Interval = TimeSpan.FromMilliseconds(450);
        _lockedBlink.Tick += LockedBlink_Tick;

        ViewModel.PropertyChanged += ViewModel_PropertyChanged;
        _autoSubmitStarted = false;
        RenderCurrentQuestion();
        RenderNavigator();
        UpdateLockedState();
    }

    protected override void OnNavigatedFrom(NavigationEventArgs e)
    {
        ViewModel.PropertyChanged -= ViewModel_PropertyChanged;
        _attemptClock?.Stop();
        _attemptPoller?.Stop();
        _answerSaveDebounce?.Stop();
        _lockedBlink?.Stop();
        AnswerOptionsPanel.Children.Clear();
        base.OnNavigatedFrom(e);
    }

    private async void PreviousQuestionButton_Click(object sender, RoutedEventArgs e)
    {
        await GoToQuestionAsync(ViewModel.CurrentQuestionIndex - 1);
    }

    private async void NextQuestionButton_Click(object sender, RoutedEventArgs e)
    {
        await GoToQuestionAsync(ViewModel.CurrentQuestionIndex + 1);
    }

    private async void NavigatorButton_Click(object sender, RoutedEventArgs e)
    {
        if (sender is Button { Tag: int index })
        {
            await GoToQuestionAsync(index);
        }
    }

    private async Task GoToQuestionAsync(int index)
    {
        if (index == ViewModel.CurrentQuestionIndex || !await SaveCurrentAnswerAsync())
        {
            return;
        }

        ViewModel.GoToQuestion(index);
        RenderCurrentQuestion();
        RenderNavigator();
        QuestionScroller.ChangeView(null, 0, null, disableAnimation: true);
    }

    private async void SaveAnswerButton_Click(object sender, RoutedEventArgs e)
    {
        await SaveCurrentAnswerAsync();
    }

    private async Task<bool> SaveCurrentAnswerAsync()
    {
        var question = ViewModel.ActiveQuestion;
        var attempt = ViewModel.ActiveAttempt;
        _answerSaveDebounce?.Stop();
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
                .Select(option => (int)option.Tag)
                .ToArray();
        }
        else if (question.Type == "multiple")
        {
            selectedIds = AnswerOptionsPanel.Children
                .OfType<CheckBox>()
                .Where(option => option.IsChecked == true)
                .Select(option => (int)option.Tag)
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
        var unanswered = ViewModel.QuestionCount - ViewModel.AnsweredCount;
        var dialog = new ContentDialog
        {
            Title = "Завершить тест?",
            Content = unanswered > 0
                ? $"Без ответа осталось вопросов: {unanswered}. После отправки изменить ответы будет нельзя."
                : "После отправки изменить ответы будет нельзя.",
            PrimaryButtonText = "Завершить",
            CloseButtonText = "Продолжить тест",
            DefaultButton = ContentDialogButton.Close,
            XamlRoot = XamlRoot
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
        ViewModel.ReturnToDashboard();
    }

    private void RenderCurrentQuestion()
    {
        _renderingAnswer = true;
        AnswerOptionsPanel.Children.Clear();
        var question = ViewModel.ActiveQuestion;
        _renderedQuestionId = question?.Id;
        _renderedStatus = ViewModel.ActiveAttempt?.Status;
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
                    Content = OptionText(option.Text),
                    Tag = option.Id,
                    GroupName = $"question-{question.Id}",
                    IsChecked = question.SelectedOptionIds?.Contains(option.Id) == true,
                    IsEnabled = ViewModel.IsAnswerEntryEnabled,
                    HorizontalAlignment = HorizontalAlignment.Stretch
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
                    Content = OptionText(option.Text),
                    Tag = option.Id,
                    IsChecked = question.SelectedOptionIds?.Contains(option.Id) == true,
                    IsEnabled = ViewModel.IsAnswerEntryEnabled,
                    HorizontalAlignment = HorizontalAlignment.Stretch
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
                MinHeight = question.Type == "text" ? 120 : 0,
                MaxWidth = question.Type == "number" ? 320 : double.PositiveInfinity,
                HorizontalAlignment = HorizontalAlignment.Stretch,
                IsEnabled = ViewModel.IsAnswerEntryEnabled
            };
            if (question.Type == "number")
            {
                answerBox.HorizontalAlignment = HorizontalAlignment.Left;
                answerBox.Width = 320;
                var inputScope = new InputScope();
                inputScope.Names.Add(new InputScopeName
                {
                    NameValue = InputScopeNameValue.Number
                });
                answerBox.InputScope = inputScope;
            }
            AutomationProperties.SetName(answerBox, "Ответ");
            answerBox.TextChanged += AnswerInput_Changed;
            AnswerOptionsPanel.Children.Add(answerBox);
        }
        _renderingAnswer = false;
    }

    private static TextBlock OptionText(string text) => new()
    {
        Text = text,
        TextWrapping = TextWrapping.Wrap
    };

    private void RenderNavigator()
    {
        QuestionNavigator.Children.Clear();
        var attempt = ViewModel.ActiveAttempt;
        if (attempt is null || attempt.Questions.Count < 2)
        {
            QuestionNavigator.Visibility = Visibility.Collapsed;
            return;
        }

        QuestionNavigator.Visibility = Visibility.Visible;
        for (var index = 0; index < attempt.Questions.Count; index++)
        {
            var isCurrent = index == ViewModel.CurrentQuestionIndex;
            var isAnswered = attempt.Questions[index].IsAnswered;
            var button = new Button
            {
                Content = (index + 1).ToString(),
                Tag = index,
                Width = 36,
                Height = 36,
                Padding = new Thickness(0),
                FontWeight = isCurrent
                    ? Microsoft.UI.Text.FontWeights.Bold
                    : Microsoft.UI.Text.FontWeights.Normal,
                IsEnabled = ViewModel.IsAnswerEntryEnabled,
                Style = (Style)Application.Current.Resources[isCurrent
                    ? "AccentButtonStyle"
                    : "DefaultButtonStyle"]
            };
            if (!isCurrent && isAnswered)
            {
                button.Background = (Brush)Application.Current.Resources["AccentSoftBrush"];
                button.Foreground = (Brush)Application.Current.Resources["AccentTextFillColorPrimaryBrush"];
            }

            AutomationProperties.SetName(
                button,
                $"Вопрос {index + 1}{(isAnswered ? ", есть ответ" : string.Empty)}");
            button.Click += NavigatorButton_Click;
            QuestionNavigator.Children.Add(button);
        }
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
        await ViewModel.RefreshAttemptAsync();
    }

    private void AnswerInput_Changed(object sender, object args)
    {
        if (!_renderingAnswer && ViewModel.IsAnswerEntryEnabled)
        {
            _answerSaveDebounce?.Stop();
            _answerSaveDebounce?.Start();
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

    private void ViewModel_PropertyChanged(object? sender, PropertyChangedEventArgs e)
    {
        switch (e.PropertyName)
        {
            case nameof(MainViewModel.IsAnswerEntryEnabled):
                SetAnswerInputsEnabled(ViewModel.IsAnswerEntryEnabled);
                break;
            case nameof(MainViewModel.ActiveAttempt):
                var status = ViewModel.ActiveAttempt?.Status;
                if (status != _renderedStatus || ViewModel.ActiveQuestion?.Id != _renderedQuestionId)
                {
                    // Статус сменился (блокировка, разблокировка, завершение) — перерисовываем
                    // вопрос из состояния сервера.
                    RenderCurrentQuestion();
                }

                RenderNavigator();
                UpdateLockedState();
                break;
        }
    }

    private void UpdateLockedState()
    {
        var isLocked = ViewModel.IsAttemptLocked;
        if (_attemptPoller is not null)
        {
            _attemptPoller.Interval = isLocked ? LockedPollInterval : RunningPollInterval;
        }

        if (isLocked)
        {
            _answerSaveDebounce?.Stop();
            if (_lockedBlink is { IsRunning: false })
            {
                _lockedPhase = false;
                LockedOverlay.Background = LockedBrushA;
                _lockedBlink.Start();
            }
        }
        else
        {
            _lockedBlink?.Stop();
        }
    }

    private void LockedBlink_Tick(DispatcherQueueTimer sender, object args)
    {
        _lockedPhase = !_lockedPhase;
        LockedOverlay.Background = _lockedPhase ? LockedBrushB : LockedBrushA;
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

        foreach (var control in QuestionNavigator.Children)
        {
            if (control is Control navigatorButton)
            {
                navigatorButton.IsEnabled = isEnabled;
            }
        }
    }
}
