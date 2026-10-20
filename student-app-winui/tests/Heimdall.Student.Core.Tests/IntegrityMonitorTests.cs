using Heimdall.Student.Services;
using Xunit;

namespace Heimdall.Student.Core.Tests;

public sealed class IntegrityMonitorTests
{
  private static readonly ExamWindowSnapshot Normal = new(IsActive: true, IsMinimized: false, IsFullScreen: true);
  private static readonly ExamWindowSnapshot Unfocused = Normal with { IsActive = false };
  private static readonly ExamWindowSnapshot Minimized = new(IsActive: false, IsMinimized: true, IsFullScreen: true);
  private static readonly ExamWindowSnapshot Windowed = Normal with { IsFullScreen = false };

  private DateTimeOffset _now = new(2026, 10, 20, 10, 0, 0, TimeSpan.Zero);

  private IntegrityMonitor CreateArmedMonitor()
  {
    var monitor = new IntegrityMonitor(() => _now, TimeSpan.FromSeconds(2), TimeSpan.Zero);
    monitor.UpdateAttemptStatus("in_progress");
    monitor.Arm();
    _now += TimeSpan.FromSeconds(3);
    return monitor;
  }

  [Theory]
  [InlineData(true, false, true, null)]
  [InlineData(false, false, true, IntegrityMonitor.FocusLost)]
  [InlineData(false, true, true, IntegrityMonitor.Minimized)]
  [InlineData(true, false, false, IntegrityMonitor.FullScreenExit)]
  [InlineData(false, true, false, IntegrityMonitor.Minimized)]
  public void Classify_maps_window_state_to_event_type(
      bool isActive,
      bool isMinimized,
      bool isFullScreen,
      string? expectedType)
  {
    var violation = IntegrityMonitor.Classify(new ExamWindowSnapshot(isActive, isMinimized, isFullScreen));

    Assert.Equal(expectedType, violation?.Type);
  }

  [Fact]
  public void Event_types_fit_server_limit()
  {
    foreach (var type in new[] { IntegrityMonitor.FocusLost, IntegrityMonitor.Minimized, IntegrityMonitor.FullScreenExit })
    {
      Assert.InRange(type.Length, 1, 50);
    }
  }

  [Fact]
  public void Reports_focus_loss_during_attempt()
  {
    var monitor = CreateArmedMonitor();

    var violation = monitor.Evaluate(Unfocused);

    Assert.Equal(IntegrityMonitor.FocusLost, violation?.Type);
    Assert.True(monitor.IsReportInFlight);
  }

  [Fact]
  public void Sends_only_one_event_per_episode()
  {
    var monitor = CreateArmedMonitor();

    Assert.NotNull(monitor.Evaluate(Unfocused));
    monitor.ReportCompleted(delivered: true);

    Assert.Null(monitor.Evaluate(Unfocused));
    Assert.Null(monitor.Evaluate(Minimized));
    Assert.Null(monitor.Evaluate(Windowed));
  }

  [Fact]
  public void New_episode_starts_after_window_returns_to_normal()
  {
    var monitor = CreateArmedMonitor();
    monitor.Evaluate(Unfocused);
    monitor.ReportCompleted(delivered: true);

    Assert.Null(monitor.Evaluate(Normal));

    Assert.Equal(IntegrityMonitor.Minimized, monitor.Evaluate(Minimized)?.Type);
  }

  [Fact]
  public void Does_not_report_while_attempt_is_locked()
  {
    var monitor = CreateArmedMonitor();
    monitor.Evaluate(Unfocused);
    monitor.ReportCompleted(delivered: true);
    monitor.UpdateAttemptStatus("locked");
    monitor.Evaluate(Normal);

    Assert.Null(monitor.Evaluate(Unfocused));
    Assert.Null(monitor.Evaluate(Minimized));
  }

  [Fact]
  public void Teacher_continue_starts_new_episode_even_if_student_is_still_away()
  {
    var monitor = CreateArmedMonitor();
    monitor.Evaluate(Unfocused);
    monitor.ReportCompleted(delivered: true);
    monitor.UpdateAttemptStatus("locked");
    Assert.Null(monitor.Evaluate(Unfocused));

    monitor.UpdateAttemptStatus("in_progress");

    Assert.Equal(IntegrityMonitor.FocusLost, monitor.Evaluate(Unfocused)?.Type);
  }

  [Fact]
  public void Does_not_send_second_event_while_first_is_in_flight()
  {
    var monitor = CreateArmedMonitor();
    monitor.Evaluate(Unfocused);
    monitor.Evaluate(Normal);

    Assert.Null(monitor.Evaluate(Minimized));
  }

  [Fact]
  public void Retries_after_failed_delivery()
  {
    var monitor = CreateArmedMonitor();
    monitor.Evaluate(Unfocused);

    monitor.ReportCompleted(delivered: false);

    Assert.Equal(IntegrityMonitor.FocusLost, monitor.Evaluate(Unfocused)?.Type);
  }

  [Fact]
  public void Ignores_window_changes_during_arming_grace_period()
  {
    var monitor = new IntegrityMonitor(() => _now, TimeSpan.FromSeconds(2), TimeSpan.Zero);
    monitor.UpdateAttemptStatus("in_progress");
    monitor.Arm();

    Assert.Null(monitor.Evaluate(Windowed));

    _now += TimeSpan.FromSeconds(2);
    Assert.Equal(IntegrityMonitor.FullScreenExit, monitor.Evaluate(Windowed)?.Type);
  }

  [Fact]
  public void Short_focus_flicker_is_not_a_violation()
  {
    var monitor = new IntegrityMonitor(() => _now, TimeSpan.Zero, TimeSpan.FromMilliseconds(400));
    monitor.UpdateAttemptStatus("in_progress");
    monitor.Arm();

    Assert.Null(monitor.Evaluate(Unfocused));
    _now += TimeSpan.FromMilliseconds(150);
    Assert.Null(monitor.Evaluate(Normal));
    _now += TimeSpan.FromMilliseconds(300);
    Assert.Null(monitor.Evaluate(Unfocused));
    _now += TimeSpan.FromMilliseconds(300);

    Assert.Null(monitor.Evaluate(Unfocused));
    Assert.False(monitor.IsReportInFlight);
  }

  [Fact]
  public void Lasting_focus_loss_is_reported_after_confirmation_delay()
  {
    var monitor = new IntegrityMonitor(() => _now, TimeSpan.Zero, TimeSpan.FromMilliseconds(400));
    monitor.UpdateAttemptStatus("in_progress");
    monitor.Arm();

    Assert.Null(monitor.Evaluate(Unfocused));
    _now += TimeSpan.FromMilliseconds(250);
    Assert.Null(monitor.Evaluate(Unfocused));
    _now += TimeSpan.FromMilliseconds(250);

    Assert.Equal(IntegrityMonitor.FocusLost, monitor.Evaluate(Unfocused)?.Type);
  }

  [Theory]
  [InlineData(null)]
  [InlineData("submitted")]
  [InlineData("timed_out")]
  [InlineData("annulled")]
  public void Does_not_report_outside_running_attempt(string? status)
  {
    var monitor = CreateArmedMonitor();
    monitor.UpdateAttemptStatus(status);

    Assert.Null(monitor.Evaluate(Unfocused));
  }

  [Fact]
  public void Does_not_report_when_disarmed()
  {
    var monitor = CreateArmedMonitor();
    monitor.Disarm();

    Assert.False(monitor.IsArmed);
    Assert.Null(monitor.Evaluate(Minimized));
  }
}
