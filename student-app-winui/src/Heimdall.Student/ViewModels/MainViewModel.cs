using System.Collections.ObjectModel;
using System.ComponentModel;
using System.Net;
using System.Net.Sockets;
using System.Runtime.CompilerServices;
using System.Text.Json;
using Heimdall.Student.Models;
using Heimdall.Student.Services;
using Microsoft.UI;
using Microsoft.UI.Xaml;
using Microsoft.UI.Xaml.Media;

namespace Heimdall.Student.ViewModels;

public sealed class MainViewModel : INotifyPropertyChanged, IDisposable
{
    private readonly ServerDiscovery _discovery = new();
    private HeimdallApiClient? _apiClient;
    private StudentSession? _session;
    private CancellationTokenSource? _operationSource;
    private bool _isBusy;
    private string _statusMessage = "Укажите адрес сервера или найдите его в локальной сети.";
    private string _heading = "Подключение к серверу";
    private string _subheading = "Введите адрес сервера вашего учебного центра.";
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
                OnPropertyChanged(nameof(ActiveQuestion));
                OnPropertyChanged(nameof(ActiveQuestionPointsText));
                OnPropertyChanged(nameof(QuestionCounter));
                OnPropertyChanged(nameof(AttemptHeading));
                OnPropertyChanged(nameof(AttemptStatusMessage));
                OnPropertyChanged(nameof(TimeRemainingText));
                OnPropertyChanged(nameof(IsAttemptActive));
                OnPropertyChanged(nameof(IsAnswerEntryEnabled));
                OnPropertyChanged(nameof(AttemptStageVisibility));
                OnPropertyChanged(nameof(AccountStageVisibility));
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
            ActiveAttempt = await apiClient.GetAttemptAsync(attempt.AttemptId);
            OnPropertyChanged(nameof(TimeRemainingText));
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

    public string ActiveQuestionPointsText => ActiveQuestion is null
        ? string.Empty
        : $"{ActiveQuestion.Points} б.";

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
                return "--:--";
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
                OnPropertyChanged(nameof(BusyVisibility));
                OnPropertyChanged(nameof(IsAnswerEntryEnabled));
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

    public string Heading
    {
        get => _heading;
        private set => SetField(ref _heading, value);
    }

    public string Subheading
    {
        get => _subheading;
        private set => SetField(ref _subheading, value);
    }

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
        private set => SetField(ref _studentGroup, value);
    }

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

    public Visibility ServerStageVisibility => !_isConnected
        ? Visibility.Visible
        : Visibility.Collapsed;

    public Visibility LoginStageVisibility => _isConnected && !_isAuthenticated
        ? Visibility.Visible
        : Visibility.Collapsed;

    public Visibility AccountStageVisibility => _isAuthenticated
        && ActiveAttempt is null
        ? Visibility.Visible
        : Visibility.Collapsed;

    public Visibility AttemptStageVisibility => ActiveAttempt is not null
        ? Visibility.Visible
        : Visibility.Collapsed;

    public bool IsAnswerEntryEnabled => ActiveAttempt?.Status == "in_progress" && !IsBusy;

    public Visibility BusyVisibility => IsBusy ? Visibility.Visible : Visibility.Collapsed;

    public Brush StatusBrush => new SolidColorBrush(_hasError
        ? ColorHelper.FromArgb(255, 190, 54, 67)
        : ColorHelper.FromArgb(255, 113, 119, 138));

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
            ConnectedServerLabel = $"Подключено · {serverUri.Host}:{serverUri.Port}";
            _isConnected = true;
            _isAuthenticated = false;
            _session = null;
            Heading = "Вход студента";
            Subheading = "Введите данные, выданные преподавателем.";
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
            Heading = "Личный кабинет";
            Subheading = "Ваши тесты и оценки.";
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
            ActiveAttempt = await apiClient.StartOrResumeAttemptAsync(
                sessionId,
                cancellationToken);
            _currentQuestionIndex = 0;
            OnPropertyChanged(nameof(ActiveQuestion));
            OnPropertyChanged(nameof(ActiveQuestionPointsText));
            OnPropertyChanged(nameof(QuestionCounter));
            OnPropertyChanged(nameof(TimeRemainingText));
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
            var answer = new SaveAnswerRequest(selectedOptionIds, textValue);
            ActiveAttempt = await apiClient.SaveAnswerAsync(
                attempt.AttemptId,
                questionId,
                answer,
                cancellationToken);
            SetStatus("Ответ сохранён.");
        });
    }

    public void MoveToQuestion(int offset)
    {
        if (ActiveAttempt is null)
        {
            return;
        }

        _currentQuestionIndex = Math.Clamp(
            _currentQuestionIndex + offset,
            0,
            Math.Max(0, ActiveAttempt.Questions.Count - 1));
        OnPropertyChanged(nameof(ActiveQuestion));
        OnPropertyChanged(nameof(ActiveQuestionPointsText));
        OnPropertyChanged(nameof(QuestionCounter));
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

    public void ReturnToDashboard()
    {
        ActiveAttempt = null;
        OnPropertyChanged(nameof(AccountStageVisibility));
        _ = RefreshDashboardAsync();
    }

    public void UpdateAttemptClock() => OnPropertyChanged(nameof(TimeRemainingText));

    public void ChangeServer()
    {
        ClearSession();
        _isConnected = false;
        Heading = "Подключение к серверу";
        Subheading = "Введите адрес сервера вашего учебного центра.";
        StatusMessage = "Укажите адрес сервера или найдите его в локальной сети.";
        _hasError = false;
        NotifyStagesChanged();
        OnPropertyChanged(nameof(StatusBrush));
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
                    Heading = "Вход студента";
                    Subheading = "Введите данные, выданные преподавателем.";
                    NotifyStagesChanged();
                    SetStatus("Вы вышли из учётной записи.");
                }
            });
            return;
        }

        ClearSession();
        _isConnected = true;
        Heading = "Вход студента";
        Subheading = "Введите данные, выданные преподавателем.";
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
        OnPropertyChanged(nameof(StatusBrush));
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

        GradesStatus = Grades.Count == 0
            ? "Оценок пока нет."
            : $"Оценок: {Grades.Count}.";
        DashboardStatus = AvailableTests.Count == 0
            ? "Пока нет доступных тестов."
            : $"Доступно тестов: {AvailableTests.Count}.";
    }

    private void SetStatus(string message, bool isError = false)
    {
        StatusMessage = message;
        _hasError = isError;
        OnPropertyChanged(nameof(StatusBrush));
    }

    private void NotifyStagesChanged()
    {
        OnPropertyChanged(nameof(IsConnected));
        OnPropertyChanged(nameof(IsAuthenticated));
        OnPropertyChanged(nameof(ServerStageVisibility));
        OnPropertyChanged(nameof(LoginStageVisibility));
        OnPropertyChanged(nameof(AccountStageVisibility));
        OnPropertyChanged(nameof(AttemptStageVisibility));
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
