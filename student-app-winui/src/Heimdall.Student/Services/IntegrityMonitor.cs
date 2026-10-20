namespace Heimdall.Student.Services;

/// <summary>Состояние окна теста в момент проверки.</summary>
public readonly record struct ExamWindowSnapshot(bool IsActive, bool IsMinimized, bool IsFullScreen);

/// <summary>Нарушение, о котором нужно сообщить серверу.</summary>
public sealed record IntegrityViolation(string Type, string Description);

/// <summary>
/// Решает, когда отправлять серверу событие о нарушении во время теста.
/// Не зависит от WinUI: окно сообщает своё состояние, монитор отвечает, слать ли событие.
/// </summary>
/// <remarks>
/// Правила:
/// <list type="bullet">
/// <item>события шлются только пока монитор взведён и попытка в статусе <c>in_progress</c>;</item>
/// <item>сразу после взведения есть короткий период, пока окно переходит в полноэкранный режим;</item>
/// <item>нарушение засчитывается, только если окно остаётся в нём дольше
/// <c>confirmDelay</c>: кратковременное «мигание» фокуса при смене режима окна не считается;</item>
/// <item>одно событие на эпизод: эпизод заканчивается, когда окно снова активно, развёрнуто
/// и в полноэкранном режиме, либо когда преподаватель разблокировал попытку;</item>
/// <item>пока предыдущее событие не доставлено, новое не шлётся; при ошибке доставки
/// следующая проверка состояния пробует снова.</item>
/// </list>
/// </remarks>
public sealed class IntegrityMonitor(
    Func<DateTimeOffset> clock,
    TimeSpan armingGrace,
    TimeSpan confirmDelay)
{
  public const string FocusLost = "focus_lost";
  public const string Minimized = "minimized";
  public const string FullScreenExit = "fullscreen_exit";

  private DateTimeOffset _armedAt;
  private DateTimeOffset? _abnormalSince;
  private string? _attemptStatus;
  private bool _episodeOpen;
  private bool _reportInFlight;

  public IntegrityMonitor()
      : this(() => DateTimeOffset.UtcNow, TimeSpan.FromSeconds(1.5), TimeSpan.FromMilliseconds(400))
  {
  }

  public bool IsArmed { get; private set; }

  public bool IsReportInFlight => _reportInFlight;

  public void Arm()
  {
    if (IsArmed)
    {
      return;
    }

    IsArmed = true;
    _armedAt = clock();
    _abnormalSince = null;
    _episodeOpen = false;
  }

  public void Disarm()
  {
    IsArmed = false;
    _abnormalSince = null;
    _episodeOpen = false;
  }

  public void UpdateAttemptStatus(string? status)
  {
    // Преподаватель нажал «Продолжить»: если студент всё ещё не в окне теста,
    // это уже новый эпизод, о котором нужно сообщить.
    if (_attemptStatus == "locked" && status == "in_progress")
    {
      _episodeOpen = false;
      _abnormalSince = null;
    }

    _attemptStatus = status;
  }

  public IntegrityViolation? Evaluate(ExamWindowSnapshot snapshot)
  {
    var violation = Classify(snapshot);
    if (violation is null)
    {
      _episodeOpen = false;
      _abnormalSince = null;
      return null;
    }

    var now = clock();
    _abnormalSince ??= now;
    if (!IsArmed ||
        _attemptStatus != "in_progress" ||
        now - _armedAt < armingGrace ||
        now - _abnormalSince.Value < confirmDelay ||
        _episodeOpen ||
        _reportInFlight)
    {
      return null;
    }

    _episodeOpen = true;
    _reportInFlight = true;
    return violation;
  }

  public void ReportCompleted(bool delivered)
  {
    _reportInFlight = false;
    if (!delivered)
    {
      _episodeOpen = false;
    }
  }

  public static IntegrityViolation? Classify(ExamWindowSnapshot snapshot)
  {
    if (snapshot.IsMinimized)
    {
      return new IntegrityViolation(Minimized, "Окно теста свёрнуто");
    }

    if (!snapshot.IsFullScreen)
    {
      return new IntegrityViolation(FullScreenExit, "Окно теста вышло из полноэкранного режима");
    }

    if (!snapshot.IsActive)
    {
      return new IntegrityViolation(FocusLost, "Окно теста потеряло фокус");
    }

    return null;
  }
}
