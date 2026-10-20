using System.Text.Json.Serialization;

namespace Heimdall.Student.Models;

public sealed record AvailableTest(
    [property: JsonPropertyName("session_id")] int SessionId,
    [property: JsonPropertyName("test_title")] string TestTitle,
    [property: JsonPropertyName("description")] string? Description,
    [property: JsonPropertyName("question_count")] int QuestionCount,
    [property: JsonPropertyName("time_limit_sec")] int TimeLimitSeconds,
    [property: JsonPropertyName("attempt_id")] int? AttemptId,
    [property: JsonPropertyName("attempt_status")] string? AttemptStatus)
{
  public string ActionLabel => AttemptStatus switch
  {
    "in_progress" => "Продолжить",
    "locked" => "Ожидание",
    "submitted" => "Результат",
    "timed_out" => "Результат",
    "annulled" => "Завершён",
    _ => "Начать"
  };

  public string StatusLabel => AttemptStatus switch
  {
    "in_progress" => "Попытка не завершена",
    "locked" => "Ожидает решения преподавателя",
    "submitted" => "Тест сдан",
    "timed_out" => "Время вышло",
    "annulled" => "Попытка завершена",
    _ => "Доступен"
  };

  public string DurationLabel => $"{Math.Max(1, TimeLimitSeconds / 60)} мин · {QuestionCount} вопросов";

  public string TimeLimitLabel => $"{Math.Max(1, TimeLimitSeconds / 60)} мин";

  public string QuestionCountLabel => $"Вопросов: {QuestionCount}";

  public string DescriptionText => Description?.Trim() ?? string.Empty;

  public bool HasDescription => !string.IsNullOrWhiteSpace(Description);

  public bool IsFinished => AttemptStatus is "submitted" or "timed_out" or "annulled";

  public bool CanOpenAttempt => true;
}

public sealed record StudentOption(
    [property: JsonPropertyName("id")] int Id,
    [property: JsonPropertyName("text")] string Text);

public sealed class StudentQuestion
{
  [JsonPropertyName("id")]
  public int Id { get; init; }

  [JsonPropertyName("type")]
  public string Type { get; init; } = string.Empty;

  [JsonPropertyName("text")]
  public string Text { get; init; } = string.Empty;

  [JsonPropertyName("points")]
  public int Points { get; init; }

  [JsonPropertyName("options")]
  public List<StudentOption> Options { get; init; } = [];

  [JsonPropertyName("selected_option_ids")]
  public List<int>? SelectedOptionIds { get; set; }

  [JsonPropertyName("text_value")]
  public string? TextValue { get; set; }

  public bool IsAnswered => Type is "single" or "multiple"
      ? SelectedOptionIds is { Count: > 0 }
      : !string.IsNullOrWhiteSpace(TextValue);
}

public sealed record AttemptState(
    [property: JsonPropertyName("attempt_id")] int AttemptId,
    [property: JsonPropertyName("status")] string Status,
    [property: JsonPropertyName("deadline_at")] DateTimeOffset DeadlineAt,
    [property: JsonPropertyName("server_time")] DateTimeOffset ServerTime,
    [property: JsonPropertyName("test_title")] string TestTitle,
    [property: JsonPropertyName("time_limit_sec")] int TimeLimitSeconds,
    [property: JsonPropertyName("show_result_to_student")] bool ShowResultToStudent,
    [property: JsonPropertyName("questions")] List<StudentQuestion> Questions,
    [property: JsonPropertyName("grade")] int? Grade,
    [property: JsonPropertyName("score")] double? Score,
    [property: JsonPropertyName("max_score")] double? MaxScore);

public sealed record SaveAnswerRequest(
    [property: JsonPropertyName("selected_option_ids")] IReadOnlyList<int>? SelectedOptionIds,
    [property: JsonPropertyName("text_value")] string? TextValue);

public sealed record IntegrityEventRequest(
    [property: JsonPropertyName("type")] string Type,
    [property: JsonPropertyName("details")] IReadOnlyDictionary<string, string>? Details);
