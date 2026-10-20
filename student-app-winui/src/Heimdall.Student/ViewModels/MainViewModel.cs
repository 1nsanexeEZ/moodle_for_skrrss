using System.Collections.ObjectModel;
using System.ComponentModel;
using System.Net;
using System.Net.Sockets;
using System.Runtime.CompilerServices;
using System.Text.Json;
using Heimdall.Student.Models;
using Heimdall.Student.Services;
using Microsoft.UI.Xaml.Controls;

namespace Heimdall.Student.ViewModels;

public enum AppStage
{
    Server,
    Login,
    Dashboard,
    Exam
}

public sealed class MainViewModel : INotifyPropertyChanged, IDisposable
{
    private readonly ServerDiscovery _discovery = new();
    private HeimdallApiClient? _apiClient;
    private StudentSession? _session;
    private CancellationTokenSource? _operationSource;
    private bool _isBusy;
    private string _statusMessage = "Укажите адрес сервера или найдите его в локальной сети.";
    private string _host = string.Empty;
    private string _port = "8000";
    private string _connectedServerLabel = string.Empty;
    private string _studentName = string.Empty;
    private string _studentGroup = string.Empty;
    private bool _isConnected;
    private bool _isAuthenticated;
    private bool _hasError;
    private bool _disposed;
    private string _dashboardStatus = "Загрузка личного кабинета…";
    private AttemptState? _activeAttempt;
    private int _currentQuestionIndex;
    private DateTimeOffset _attemptDeadlineLocally;
    private string _gradesStatus = "Загрузка оценок…";

    public event PropertyChangedEventHandler? PropertyChanged;

    public ObservableCollection<AvailableTest> AvailableTests { get; } = [];
    public ObservableCollection<StudentGrade> Grades { get; } = [];
    public AttemptState? ActiveAttempt
    {
        get => _activeAttempt;
        private set
        {
            if (SetField(ref _activeAttempt, value))
            {
                _attemptDeadlineLocally = value is null
                    ? default
                    : DateTimeOffset.UtcNow + (value.DeadlineAt - value.ServerTime);
                NotifyAttemptChanged();
                OnPropertyChanged(nameof(Stage));
            }
        }
    }

    public async Task RefreshAttemptAsync()
    {
        var attempt = ActiveAttempt;
        var apiClient = _apiClient;
        if (attempt is null ||
            apiClient is null ||
            IsBusy ||
            attempt.Status is not ("in_progress" or "locked"))
        {
            return;
        }

        try
        {
            var refreshed = await apiClient.GetAttemptAsync(attempt.AttemptId);
            if (ActiveAttempt?.AttemptId == refreshed.AttemptId)
            {
                ActiveAttempt = refreshed;
            }

            if (_hasError && !IsBusy)
            {
                SetStatus("Связь с сервером восстановлена.");
            }
        }
        catch (HttpRequestException exception)
        {
            SetStatus($"Не удалось обновить состояние теста: {exception.Message}", true);
        }
        catch (HeimdallApiException exception)
        {
            SetStatus(exception.Message, true);
        }
        catch (JsonException)
        {
            SetStatus("Сервер вернул ответ в неизвестном формате.", true);
        }
    }

    public StudentQuestion? ActiveQuestion =>
        ActiveAttempt is not null &&
        _currentQuestionIndex >= 0 &&
        _currentQuestionIndex < ActiveAttempt.Questions.Count
            ? ActiveAttempt.Questions[_currentQuestionIndex]
            : null;

    public string QuestionCounter => ActiveAttempt is null ||
        ActiveAttempt.Questions.Count == 0
            ? string.Empty
            : $"Вопрос {_currentQuestionIndex + 1} из {ActiveAttempt.Questions.Count}";

    public string AttemptHeading => ActiveAttempt?.TestTitle ?? "Тест";

    public int CurrentQuestionIndex => _currentQuestionIndex;

    public int QuestionCount => ActiveAttempt?.Questions.Count ?? 0;

    public int AnsweredCount => ActiveAttempt?.Questions.Count(question => question.IsAnswered) ?? 0;

    public double AnsweredPercent => QuestionCount == 0 ? 0 : 100.0 * AnsweredCount / QuestionCount;

    public string AnsweredText => $"Отвечено {AnsweredCount} из {QuestionCount}";

    public string ActiveQuestionText => ActiveQuestion?.Text ?? string.Empty;

    public string ActiveQuestionPointsText => ActiveQuestion is null
        ? string.Empty
        : $"ВОПРОС {_currentQuestionIndex + 1}  ·  {PointsLabel(ActiveQuestion.Points)}";

    public string ActiveQuestionHint => ActiveQuestion?.Type switch
    {
        "single" => "Выберите один вариант ответа.",
        "multiple" => "Выберите все подходящие варианты.",
        "number" => "Введите число.",
        "text" => "Введите ответ своими словами.",
        _ => string.Empty
    };

    public bool IsFirstQuestion => _currentQuestionIndex <= 0;

    public bool IsLastQuestion => _currentQuestionIndex >= QuestionCount - 1;

    public bool IsAttemptLocked => ActiveAttempt?.Status == "locked";

    public bool IsAttemptFinished =>
        ActiveAttempt?.Status is "submitted" or "timed_out" or "annulled";

    /// <summary>Попытка идёт или ждёт решения преподавателя — окно теста под защитой.</summary>
    public bool IsAttemptRunning => ActiveAttempt?.Status is "in_progress" or "locked";

    public bool CanGoBack => IsAnswerEntryEnabled && !IsFirstQuestion;

    public bool CanGoForward => IsAnswerEntryEnabled && !IsLastQuestion;

    public bool IsTimeLow =>
        ActiveAttempt?.Status == "in_progress" &&
        _attemptDeadlineLocally - DateTimeOffset.UtcNow < TimeSpan.FromMinutes(1);

    public string ResultTitle => ActiveAttempt?.Status switch
    {
        "annulled" => "Попытка аннулирована",
        "timed_out" => "Время вышло",
        _ => "Тест завершён"
    };

    public string ResultGlyph => ActiveAttempt?.Status == "annulled" ? "" : "";

    public bool HasResultGrade =>
        ActiveAttempt is { ShowResultToStudent: true, Grade: not null };

    public string ResultGradeText => ActiveAttempt?.Grade?.ToString() ?? string.Empty;

    public string ResultDetails
    {
        get
        {
            var attempt = ActiveAttempt;
            if (attempt is null)
            {
                return string.Empty;
            }

            if (attempt.Status == "annulled")
            {
                return "Преподаватель завершил попытку из-за нарушения на тесте.";
            }

            if (HasResultGrade)
            {
                return attempt.Score is not null && attempt.MaxScore is not null
                    ? $"Баллы: {attempt.Score:0.##} из {attempt.MaxScore:0.##}"
                    : "Оценка выставлена.";
            }

            return "Ответы переданы преподавателю. Результат появится в журнале.";
        }
    }

    public string AttemptStatusMessage
    {
        get
        {
            if (ActiveAttempt is null)
            {
                return string.Empty;
            }

            if (ActiveAttempt.Status is "submitted" or "timed_out" or "annulled")
            {
                if (ActiveAttempt.ShowResultToStudent && ActiveAttempt.Grade is not null)
                {
                    return $"Результат: {ActiveAttempt.Grade}. " +
                        $"Баллы: {ActiveAttempt.Score:0.##} из {ActiveAttempt.MaxScore:0.##}.";
                }

                return "Тест завершён. Результаты будут опубликованы преподавателем.";
            }

            return ActiveAttempt.Status switch
            {
                "locked" => "Попытка приостановлена преподавателем. Ожидайте решения.",
                _ => "Ответы сохраняются на сервере."
            };
        }
    }

    public string TimeRemainingText
    {
        get
        {
            if (ActiveAttempt is null || ActiveAttempt.Status != "in_progress")
            {
                return ActiveAttempt?.Status == "locked" ? "ПАУЗА" : "--:--";
            }

            var remaining = _attemptDeadlineLocally - DateTimeOffset.UtcNow;
            if (remaining < TimeSpan.Zero)
            {
                remaining = TimeSpan.Zero;
            }

            return $"{(int)remaining.TotalMinutes:00}:{remaining.Seconds:00}";
        }
    }

    public bool IsAttemptActive => ActiveAttempt is not null;

    public AppStage Stage
    {
        get
        {
            if (!_isConnected)
            {
                return AppStage.Server;
            }

            if (!_isAuthenticated)
            {
                return AppStage.Login;
            }

            return ActiveAttempt is null ? AppStage.Dashboard : AppStage.Exam;
        }
    }

    public string Host
    {
        get => _host;
        private set => SetField(ref _host, value);
    }

    public string Port
    {
        get => _port;
        private set => SetField(ref _port, value);
    }

    public bool IsBusy
    {
        get => _isBusy;
        private set
        {
            if (SetField(ref _isBusy, value))
            {
                OnPropertyChanged(nameof(IsIdle));
                OnPropertyChanged(nameof(IsAnswerEntryEnabled));
                OnPropertyChanged(nameof(CanGoBack));
                OnPropertyChanged(nameof(CanGoForward));
            }
        }
    }

    public bool IsIdle => !IsBusy;
    public bool IsConnected => _isConnected;
    public bool IsAuthenticated => _isAuthenticated;
    public string StatusMessage
    {
        get => _statusMessage;
        private set => SetField(ref _statusMessage, value);
    }

    public bool HasError => _hasError;

    public InfoBarSeverity StatusSeverity => _hasError
        ? InfoBarSeverity.Error
        : InfoBarSeverity.Informational;

    public string ConnectedServerLabel
    {
        get => _connectedServerLabel;
        private set => SetField(ref _connectedServerLabel, value);
    }

    public string StudentName
    {
        get => _studentName;
        private set => SetField(ref _studentName, value);
    }

    public string StudentGroup
    {
        get => _studentGroup;
        private set
        {
            if (SetField(ref _studentGroup, value))
            {
                OnPropertyChanged(nameof(StudentGroupLabel));
            }
        }
    }

    public string StudentGroupLabel => _studentGroup.Length == 0
        ? string.Empty
        : $"Группа {_studentGroup}";

    public string DashboardStatus
    {
        get => _dashboardStatus;
        private set => SetField(ref _dashboardStatus, value);
    }

    public string GradesStatus
    {
        get => _gradesStatus;
        private set => SetField(ref _gradesStatus, value);
    }

    public bool HasNoTests => AvailableTests.Count == 0;

    public bool HasNoGrades => Grades.Count == 0;

    public bool IsAnswerEntryEnabled => ActiveAttempt?.Status == "in_progress" && !IsBusy;

    public async Task ConnectAsync(string hostInput, string portInput)
    {
        if (!TryBuildServerUri(hostInput, portInput, out var serverUri, out var error))
        {
            SetStatus(error, isError: true);
            return;
        }

        await RunOperationAsync(async cancellationToken =>
        {
            _apiClient?.Dispose();
            _apiClient = new HeimdallApiClient(serverUri);
            SetStatus($"Проверяем сервер {serverUri.Host}:{serverUri.Port}…");
            var health = await _apiClient.CheckServerAsync(cancellationToken);

            Host = serverUri.Host;
            Port = serverUri.Port.ToString();
            ConnectedServerLabel = $"{serverUri.Host}:{serverUri.Port}";
            _isConnected = true;
            _isAuthenticated = false;
            _session = null;
            NotifyStagesChanged();
            SetStatus($"Сервер Heimdall {health.Version} доступен.");
        });
    }

    public async Task DiscoverServerAsync()
    {
        DiscoveredServer? discovered = null;
        await RunOperationAsync(async cancellationToken =>
        {
            SetStatus("Ищем Heimdall Server в локальной сети…");
            discovered = await _discovery.FindServerAsync(
                TimeSpan.FromSeconds(3),
                cancellationToken);
            if (discovered is null)
            {
                SetStatus("Сервер не найден. Проверьте сеть или введите адрес вручную.", true);
                return;
            }

            Host = discovered.Host;
            Port = discovered.Port.ToString();
        });

        if (discovered is not null)
        {
            await ConnectAsync(discovered.Host, discovered.Port.ToString());
        }
    }

    public async Task LoginAsync(string groupName, string fullName, string code)
    {
        var apiClient = _apiClient;
        if (!_isConnected || apiClient is null)
        {
            SetStatus("Сначала подключитесь к серверу.", true);
            return;
        }

        groupName = groupName.Trim();
        fullName = string.Join(' ', fullName.Split(
            (char[]?)null,
            StringSplitOptions.RemoveEmptyEntries));
        code = code.Trim();
        if (groupName.Length == 0 || fullName.Length == 0 || code.Length < 4)
        {
            SetStatus("Заполните группу, ФИО и код доступа (не менее 4 символов).", true);
            return;
        }

        await RunOperationAsync(async cancellationToken =>
        {
            SetStatus("Проверяем данные студента…");
            _session = await apiClient.LoginAsync(groupName, fullName, code, cancellationToken);
            StudentName = _session.FullName;
            StudentGroup = _session.GroupName;
            _isAuthenticated = true;
            NotifyStagesChanged();
            await LoadDashboardAsync(cancellationToken);
            SetStatus("Вход выполнен.");
        });
    }

    public async Task RefreshDashboardAsync()
    {
        var apiClient = _apiClient;
        if (!_isAuthenticated || apiClient is null)
        {
            return;
        }

        await RunOperationAsync(cancellationToken => LoadDashboardAsync(apiClient, cancellationToken));
    }

    public async Task StartAttemptAsync(int sessionId)
    {
        var apiClient = _apiClient;
        if (!_isAuthenticated || apiClient is null)
        {
            SetStatus("Войдите в систему, чтобы открыть тест.", true);
            return;
        }

        await RunOperationAsync(async cancellationToken =>
        {
            SetStatus("Открываем тест…");
            var attempt = await apiClient.StartOrResumeAttemptAsync(
                sessionId,
                cancellationToken);
            _currentQuestionIndex = 0;
            ActiveAttempt = attempt;
            NotifyQuestionChanged();
            SetStatus(AttemptStatusMessage);
        });
    }

    public async Task<bool> SaveAnswerAsync(
        int questionId,
        IReadOnlyList<int>? selectedOptionIds,
        string? textValue)
    {
        var attempt = ActiveAttempt;
        var apiClient = _apiClient;
        if (attempt is null || apiClient is null || attempt.Status != "in_progress" || IsBusy)
        {
            return false;
        }

        return await RunOperationAsync(async cancellationToken =>
        {
            SetStatus("Сохраняем ответ…");
            var answer = new SaveAnswerRequest(selectedOptionIds, textValue);
            ActiveAttempt = await apiClient.SaveAnswerAsync(
                attempt.AttemptId,
                questionId,
                answer,
                cancellationToken);
            SetStatus("Ответ сохранён.");
        });
    }

    public void MoveToQuestion(int offset) => GoToQuestion(_currentQuestionIndex + offset);

    public void GoToQuestion(int index)
    {
        if (ActiveAttempt is null)
        {
            return;
        }

        _currentQuestionIndex = Math.Clamp(
            index,
            0,
            Math.Max(0, ActiveAttempt.Questions.Count - 1));
        NotifyQuestionChanged();
    }

    public async Task SubmitAttemptAsync()
    {
        var attempt = ActiveAttempt;
        var apiClient = _apiClient;
        if (attempt is null || apiClient is null || IsBusy || attempt.Status != "in_progress")
        {
            return;
        }

        await RunOperationAsync(async cancellationToken =>
        {
            SetStatus("Отправляем тест…");
            ActiveAttempt = await apiClient.SubmitAttemptAsync(
                attempt.AttemptId,
                cancellationToken);
            SetStatus(AttemptStatusMessage);
            await LoadDashboardAsync(apiClient, cancellationToken);
        });
    }

    /// <summary>
    /// Сообщает серверу о нарушении. Не зависит от <see cref="IsBusy"/>: событие должно уйти,
    /// даже если в этот момент сохраняется ответ.
    /// </summary>
    public async Task<bool> ReportIntegrityEventAsync(
        string type,
        IReadOnlyDictionary<string, string> details)
    {
        var attempt = ActiveAttempt;
        var apiClient = _apiClient;
        if (attempt is null || apiClient is null)
        {
            return false;
        }

        try
        {
            using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(10));
            var state = await apiClient.ReportEventAsync(
                attempt.AttemptId,
                new IntegrityEventRequest(type, details),
                timeout.Token);
            if (ActiveAttempt?.AttemptId == state.AttemptId)
            {
                ActiveAttempt = state;
            }

            return true;
        }
        catch (OperationCanceledException)
        {
            SetStatus("Сервер не ответил вовремя.", true);
        }
        catch (HttpRequestException exception)
        {
            SetStatus($"Не удалось связаться с сервером: {exception.Message}", true);
        }
        catch (HeimdallApiException exception)
        {
            SetStatus(exception.Message, true);
        }
        catch (JsonException)
        {
            SetStatus("Сервер вернул ответ в неизвестном формате.", true);
        }

        return false;
    }

    public void ReturnToDashboard()
    {
        // Пока попытка идёт или заблокирована, уйти из теста нельзя.
        if (IsAttemptRunning)
        {
            return;
        }

        ActiveAttempt = null;
        _ = RefreshDashboardAsync();
    }

    public void UpdateAttemptClock()
    {
        OnPropertyChanged(nameof(TimeRemainingText));
        OnPropertyChanged(nameof(IsTimeLow));
    }

    public void ChangeServer()
    {
        ClearSession();
        _isConnected = false;
        StatusMessage = "Укажите адрес сервера или найдите его в локальной сети.";
        _hasError = false;
        NotifyStagesChanged();
        NotifyStatusChanged();
    }

    public async Task LogoutAsync()
    {
        var apiClient = _apiClient;
        if (apiClient is not null && _session is not null)
        {
            await RunOperationAsync(async cancellationToken =>
            {
                try
                {
                    await apiClient.LogoutAsync(cancellationToken);
                }
                finally
                {
                    ClearSession();
                    _isConnected = true;
                    NotifyStagesChanged();
                    SetStatus("Вы вышли из учётной записи.");
                }
            });
            return;
        }

        ClearSession();
        _isConnected = true;
        NotifyStagesChanged();
    }

    private async Task<bool> RunOperationAsync(Func<CancellationToken, Task> action)
    {
        if (IsBusy)
        {
            return false;
        }

        using var operationSource = new CancellationTokenSource(TimeSpan.FromSeconds(15));
        _operationSource = operationSource;
        IsBusy = true;
        _hasError = false;
        var succeeded = false;
        NotifyStatusChanged();
        try
        {
            await action(operationSource.Token);
            succeeded = true;
        }
        catch (OperationCanceledException) when (operationSource.IsCancellationRequested)
        {
            SetStatus("Операция отменена или превысила время ожидания.", true);
        }
        catch (OperationCanceledException)
        {
            SetStatus("Сервер не ответил вовремя.", true);
        }
        catch (HttpRequestException exception)
        {
            SetStatus($"Не удалось связаться с сервером: {exception.Message}", true);
        }
        catch (HeimdallApiException exception)
        {
            SetStatus(exception.Message, true);
        }
        catch (JsonException)
        {
            SetStatus("Сервер вернул ответ в неизвестном формате.", true);
        }
        catch (SocketException exception)
        {
            SetStatus($"Ошибка сетевого поиска: {exception.Message}", true);
        }
        finally
        {
            _operationSource = null;
            IsBusy = false;
        }

        return succeeded;
    }

    private static bool TryBuildServerUri(
        string hostInput,
        string portInput,
        out Uri serverUri,
        out string error)
    {
        serverUri = new Uri("http://127.0.0.1:8000/");
        error = string.Empty;
        var host = hostInput.Trim().Trim('[', ']');
        if (host.Length == 0)
        {
            error = "Введите IP-адрес или имя сервера.";
            return false;
        }

        if (!int.TryParse(portInput.Trim(), out var port) || port is < 1 or > 65535)
        {
            error = "Порт должен быть числом от 1 до 65535.";
            return false;
        }

        if (Uri.CheckHostName(host) == UriHostNameType.Unknown)
        {
            error = "Проверьте формат IP-адреса или имени сервера.";
            return false;
        }

        serverUri = new UriBuilder(Uri.UriSchemeHttp, host, port).Uri;
        return true;
    }

    private void ClearSession()
    {
        _session = null;
        StudentName = string.Empty;
        StudentGroup = string.Empty;
        _apiClient?.ClearSession();
        _isAuthenticated = false;
        AvailableTests.Clear();
        Grades.Clear();
        OnPropertyChanged(nameof(HasNoTests));
        OnPropertyChanged(nameof(HasNoGrades));
    }

    private async Task LoadDashboardAsync(CancellationToken cancellationToken)
    {
        var apiClient = _apiClient;
        if (apiClient is null)
        {
            throw new InvalidOperationException("Подключение к серверу отсутствует.");
        }

        await LoadDashboardAsync(apiClient, cancellationToken);
    }

    private async Task LoadDashboardAsync(
        HeimdallApiClient apiClient,
        CancellationToken cancellationToken)
    {
        DashboardStatus = "Загружаем тесты и оценки…";
        var testsTask = apiClient.GetAvailableTestsAsync(cancellationToken);
        var gradesTask = apiClient.GetGradesAsync(cancellationToken);
        await Task.WhenAll(testsTask, gradesTask);

        AvailableTests.Clear();
        foreach (var test in await testsTask)
        {
            AvailableTests.Add(test);
        }

        Grades.Clear();
        foreach (var grade in await gradesTask)
        {
            Grades.Add(grade);
        }

        OnPropertyChanged(nameof(HasNoTests));
        OnPropertyChanged(nameof(HasNoGrades));
        GradesStatus = Grades.Count == 0
            ? "Оценок пока нет."
            : $"Оценок: {Grades.Count}";
        DashboardStatus = AvailableTests.Count == 0
            ? "Пока нет доступных тестов."
            : $"Доступно тестов: {AvailableTests.Count}";
    }

    private void SetStatus(string message, bool isError = false)
    {
        StatusMessage = message;
        _hasError = isError;
        NotifyStatusChanged();
    }

    private void NotifyStatusChanged()
    {
        OnPropertyChanged(nameof(HasError));
        OnPropertyChanged(nameof(StatusSeverity));
    }

    private void NotifyStagesChanged()
    {
        OnPropertyChanged(nameof(IsConnected));
        OnPropertyChanged(nameof(IsAuthenticated));
        OnPropertyChanged(nameof(Stage));
    }

    private void NotifyAttemptChanged()
    {
        OnPropertyChanged(nameof(AttemptHeading));
        OnPropertyChanged(nameof(AttemptStatusMessage));
        OnPropertyChanged(nameof(TimeRemainingText));
        OnPropertyChanged(nameof(IsTimeLow));
        OnPropertyChanged(nameof(IsAttemptActive));
        OnPropertyChanged(nameof(IsAttemptLocked));
        OnPropertyChanged(nameof(IsAttemptFinished));
        OnPropertyChanged(nameof(IsAttemptRunning));
        OnPropertyChanged(nameof(IsAnswerEntryEnabled));
        OnPropertyChanged(nameof(ResultTitle));
        OnPropertyChanged(nameof(ResultGlyph));
        OnPropertyChanged(nameof(HasResultGrade));
        OnPropertyChanged(nameof(ResultGradeText));
        OnPropertyChanged(nameof(ResultDetails));
        NotifyQuestionChanged();
    }

    private void NotifyQuestionChanged()
    {
        OnPropertyChanged(nameof(ActiveQuestion));
        OnPropertyChanged(nameof(ActiveQuestionText));
        OnPropertyChanged(nameof(ActiveQuestionPointsText));
        OnPropertyChanged(nameof(ActiveQuestionHint));
        OnPropertyChanged(nameof(QuestionCounter));
        OnPropertyChanged(nameof(CurrentQuestionIndex));
        OnPropertyChanged(nameof(QuestionCount));
        OnPropertyChanged(nameof(AnsweredCount));
        OnPropertyChanged(nameof(AnsweredPercent));
        OnPropertyChanged(nameof(AnsweredText));
        OnPropertyChanged(nameof(IsFirstQuestion));
        OnPropertyChanged(nameof(IsLastQuestion));
        OnPropertyChanged(nameof(CanGoBack));
        OnPropertyChanged(nameof(CanGoForward));
    }

    private static string PointsLabel(int points)
    {
        var lastTwo = points % 100;
        var word = lastTwo is >= 11 and <= 14
            ? "БАЛЛОВ"
            : (points % 10) switch
            {
                1 => "БАЛЛ",
                2 or 3 or 4 => "БАЛЛА",
                _ => "БАЛЛОВ"
            };
        return $"{points} {word}";
    }

    private bool SetField<T>(
        ref T field,
        T value,
        [CallerMemberName] string? propertyName = null)
    {
        if (EqualityComparer<T>.Default.Equals(field, value))
        {
            return false;
        }

        field = value;
        OnPropertyChanged(propertyName);
        return true;
    }

    private void OnPropertyChanged([CallerMemberName] string? propertyName = null) =>
        PropertyChanged?.Invoke(this, new PropertyChangedEventArgs(propertyName));

    public void Dispose()
    {
        if (_disposed)
        {
            return;
        }

        _disposed = true;
        _operationSource?.Cancel();
        _apiClient?.Dispose();
    }
}
