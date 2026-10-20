using System.Net;
using System.Net.Http.Headers;
using System.Text;
using System.Text.Json;
using Heimdall.Student.Models;
using Heimdall.Student.Services;
using Xunit;

namespace Heimdall.Student.Core.Tests;

public sealed class HeimdallApiClientTests
{
  private static readonly Uri BaseAddress = new("http://heimdall.test:8000");

  [Fact]
  public async Task CheckServerAsync_accepts_Heimdall_health_contract()
  {
    var handler = new RecordingHandler(_ =>
        JsonResponse(HttpStatusCode.OK, """
                {"status":"ok","app":"Heimdall","version":"1.2.3","authors":[]}
                """));
    using var client = new HeimdallApiClient(BaseAddress, handler);

    var health = await client.CheckServerAsync();

    Assert.Equal("Heimdall", health.App);
    Assert.Equal("1.2.3", health.Version);
    Assert.Equal(HttpMethod.Get, handler.LastRequest!.Method);
    Assert.Equal("/api/health", handler.LastRequest.RequestUri!.AbsolutePath);
  }

  [Fact]
  public async Task CheckServerAsync_rejects_an_unrelated_server()
  {
    var handler = new RecordingHandler(_ =>
        JsonResponse(HttpStatusCode.OK, """{"app":"other"}"""));
    using var client = new HeimdallApiClient(BaseAddress, handler);

    var exception = await Assert.ThrowsAsync<HeimdallApiException>(
        () => client.CheckServerAsync());

    Assert.Contains("не найден сервер Heimdall", exception.Message);
  }

  [Fact]
  public async Task LoginAsync_sends_student_credentials_and_sets_bearer_token()
  {
    var handler = new RecordingHandler(request =>
        request.RequestUri!.AbsolutePath == "/api/student/grades"
            ? JsonResponse(HttpStatusCode.OK, "[]")
            : JsonResponse(HttpStatusCode.OK, """
                {
                  "access_token":"student-token",
                  "token_type":"bearer",
                  "expires_at":"2026-10-14T20:00:00Z",
                  "student_id":41,
                  "group_id":7,
                  "group_name":"334",
                  "full_name":"Иванов Иван Иванович"
                }
                """));
    using var client = new HeimdallApiClient(BaseAddress, handler);

    var session = await client.LoginAsync("334", "Иванов Иван Иванович", "AB12");

    Assert.Equal(41, session.StudentId);
    Assert.Equal("334", session.GroupName);
    Assert.Equal("/api/student/session", handler.LastRequest!.RequestUri!.AbsolutePath);
    using var body = JsonDocument.Parse(handler.LastRequestBody!);
    Assert.Equal("334", body.RootElement.GetProperty("group_name").GetString());
    Assert.Equal("AB12", body.RootElement.GetProperty("code").GetString());

    await client.GetGradesAsync();
    Assert.Equal("Bearer", handler.LastAuthorizationScheme);
    Assert.Equal("student-token", handler.LastAuthorizationParameter);
  }

  [Fact]
  public async Task GetAvailableTestsAsync_maps_backend_snake_case_and_attempt_states()
  {
    var handler = new RecordingHandler(_ =>
        JsonResponse(HttpStatusCode.OK, """
                [{
                  "session_id":15,
                  "test_title":"Радиосвязь",
                  "description":"Основы",
                  "question_count":5,
                  "time_limit_sec":1200,
                  "attempt_id":28,
                  "attempt_status":"in_progress"
                }]
                """));
    using var client = new HeimdallApiClient(BaseAddress, handler);

    var tests = await client.GetAvailableTestsAsync();

    var test = Assert.Single(tests);
    Assert.Equal(15, test.SessionId);
    Assert.Equal("Радиосвязь", test.TestTitle);
    Assert.Equal(28, test.AttemptId);
    Assert.Equal("Продолжить", test.ActionLabel);
    Assert.Equal("/api/student/available", handler.LastRequest!.RequestUri!.AbsolutePath);
  }

  [Fact]
  public async Task GetGradesAsync_maps_student_grade_contract()
  {
    var handler = new RecordingHandler(_ =>
        JsonResponse(HttpStatusCode.OK, """
                [{
                  "id":10,
                  "student_id":41,
                  "value":5,
                  "source_type":"test",
                  "source_id":15,
                  "title":"Радиосвязь",
                  "comment":null,
                  "created_at":"2026-10-14T10:00:00Z"
                }]
                """));
    using var client = new HeimdallApiClient(BaseAddress, handler);

    var grades = await client.GetGradesAsync();

    var grade = Assert.Single(grades);
    Assert.Equal(5, grade.Value);
    Assert.Equal("Радиосвязь", grade.Title);
    Assert.Equal("/api/student/grades", handler.LastRequest!.RequestUri!.AbsolutePath);
  }

  [Fact]
  public async Task SaveAnswerAsync_sends_answers_without_correctness_metadata()
  {
    const string attemptJson = """
            {
              "attempt_id":28,
              "status":"in_progress",
              "deadline_at":"2026-10-14T11:00:00Z",
              "server_time":"2026-10-14T10:40:00Z",
              "test_title":"Радиосвязь",
              "time_limit_sec":1200,
              "show_result_to_student":true,
              "questions":[{
                "id":73,
                "type":"single",
                "text":"Частота?",
                "points":1,
                "options":[{"id":92,"text":"145 МГц"}],
                "selected_option_ids":[92],
                "text_value":null
              }],
              "grade":null,
              "score":null,
              "max_score":null
            }
            """;
    var handler = new RecordingHandler(request =>
        request.RequestUri!.AbsolutePath == "/api/student/session"
            ? JsonResponse(HttpStatusCode.OK, SessionJson)
            : JsonResponse(HttpStatusCode.OK, attemptJson));
    using var client = new HeimdallApiClient(BaseAddress, handler);
    await client.LoginAsync("334", "Иванов Иван Иванович", "AB12");

    var state = await client.SaveAnswerAsync(
        28,
        73,
        new SaveAnswerRequest([92], null));

    Assert.Equal(28, state.AttemptId);
    Assert.Equal("/api/student/attempts/28/answers/73",
        handler.LastRequest!.RequestUri!.AbsolutePath);
    Assert.Equal(HttpMethod.Put, handler.LastRequest.Method);
    Assert.Equal("Bearer", handler.LastRequest.Headers.Authorization!.Scheme);
    using var body = JsonDocument.Parse(handler.LastRequestBody!);
    Assert.Equal(92, body.RootElement.GetProperty("selected_option_ids")[0].GetInt32());
    Assert.False(body.RootElement.TryGetProperty("is_correct", out _));
  }

  [Fact]
  public async Task Start_submit_and_logout_use_expected_student_routes()
  {
    var handler = new RecordingHandler(request =>
    {
      if (request.RequestUri!.AbsolutePath == "/api/student/session")
      {
        return JsonResponse(HttpStatusCode.OK, """
                    {
                      "access_token":"student-token",
                      "expires_at":"2026-10-14T20:00:00Z",
                      "student_id":41,
                      "group_id":7,
                      "group_name":"334",
                      "full_name":"Иванов Иван Иванович"
                    }
                    """);
      }

      if (request.RequestUri.AbsolutePath is
              "/api/student/sessions/15/attempt" or "/api/student/attempts/28/submit")
      {
        return JsonResponse(HttpStatusCode.OK, AttemptJson);
      }

      if (request.RequestUri.AbsolutePath == "/api/student/available")
      {
        return JsonResponse(HttpStatusCode.OK, "[]");
      }

      return JsonResponse(HttpStatusCode.NoContent, string.Empty);
    });
    using var client = new HeimdallApiClient(BaseAddress, handler);
    await client.LoginAsync("334", "Иванов Иван Иванович", "AB12");

    await client.StartOrResumeAttemptAsync(15);
    Assert.Equal("/api/student/sessions/15/attempt",
        handler.LastRequest!.RequestUri!.AbsolutePath);
    Assert.Equal(HttpMethod.Post, handler.LastRequest.Method);

    await client.SubmitAttemptAsync(28);
    Assert.Equal("/api/student/attempts/28/submit",
        handler.LastRequest!.RequestUri!.AbsolutePath);
    Assert.Equal("Bearer", handler.LastRequest!.Headers.Authorization!.Scheme);

    await client.LogoutAsync();
    Assert.Equal("/api/student/session", handler.LastRequest!.RequestUri!.AbsolutePath);
    Assert.Equal(HttpMethod.Delete, handler.LastRequest.Method);
    Assert.Equal("Bearer", handler.LastAuthorizationScheme);
    await client.GetAvailableTestsAsync();
    Assert.Null(handler.LastAuthorizationScheme);
  }

  [Fact]
  public async Task ReportEventAsync_posts_integrity_event_and_reads_locked_attempt()
  {
    var handler = new RecordingHandler(request =>
        request.RequestUri!.AbsolutePath == "/api/student/session"
            ? JsonResponse(HttpStatusCode.OK, SessionJson)
            : JsonResponse(HttpStatusCode.OK, AttemptJson.Replace("in_progress", "locked")));
    using var client = new HeimdallApiClient(BaseAddress, handler);
    await client.LoginAsync("334", "Иванов Иван Иванович", "AB12");

    var attempt = await client.ReportEventAsync(
        28,
        new IntegrityEventRequest(
            "focus_lost",
            new Dictionary<string, string> { ["client"] = "student-app-winui" }));

    Assert.Equal("locked", attempt.Status);
    Assert.Equal(HttpMethod.Post, handler.LastRequest!.Method);
    Assert.Equal("/api/student/attempts/28/events", handler.LastRequest.RequestUri!.AbsolutePath);
    Assert.Equal("Bearer", handler.LastAuthorizationScheme);
    using var body = JsonDocument.Parse(handler.LastRequestBody!);
    Assert.Equal("focus_lost", body.RootElement.GetProperty("type").GetString());
    Assert.Equal(
        "student-app-winui",
        body.RootElement.GetProperty("details").GetProperty("client").GetString());
  }

  [Fact]
  public async Task Api_errors_show_backend_detail()
  {
    var handler = new RecordingHandler(_ =>
        JsonResponse(HttpStatusCode.Unauthorized, """
                {"detail":"Неверная группа, ФИО или код доступа"}
                """));
    using var client = new HeimdallApiClient(BaseAddress, handler);

    var exception = await Assert.ThrowsAsync<HeimdallApiException>(
        () => client.LoginAsync("334", "Иванов Иван Иванович", "AB12"));

    Assert.Equal(HttpStatusCode.Unauthorized, exception.StatusCode);
    Assert.Equal("Неверная группа, ФИО или код доступа", exception.Message);
  }

  [Fact]
  public async Task Logout_clears_local_bearer_token_even_if_server_returns_error()
  {
    var handler = new RecordingHandler(request =>
        request.RequestUri!.AbsolutePath == "/api/student/session" &&
        request.Method == HttpMethod.Post
            ? JsonResponse(HttpStatusCode.OK, """
                    {
                      "access_token":"student-token",
                      "expires_at":"2026-10-14T20:00:00Z",
                      "student_id":41,
                      "group_id":7,
                      "group_name":"334",
                      "full_name":"Иванов Иван Иванович"
                    }
                    """)
            : request.RequestUri!.AbsolutePath == "/api/student/session"
                ? JsonResponse(HttpStatusCode.InternalServerError, """{"detail":"Ошибка"}""")
                : JsonResponse(HttpStatusCode.OK, "[]"));
    using var client = new HeimdallApiClient(BaseAddress, handler);
    await client.LoginAsync("334", "Иванов Иван Иванович", "AB12");

    await Assert.ThrowsAsync<HeimdallApiException>(() => client.LogoutAsync());

    await client.GetAvailableTestsAsync();
    Assert.Null(handler.LastAuthorizationScheme);
  }

  private static HttpResponseMessage JsonResponse(HttpStatusCode statusCode, string json)
  {
    var response = new HttpResponseMessage(statusCode);
    if (json.Length > 0)
    {
      response.Content = new StringContent(json, Encoding.UTF8, "application/json");
    }

    return response;
  }

  private const string AttemptJson = """
        {
          "attempt_id":28,
          "status":"in_progress",
          "deadline_at":"2026-10-14T11:00:00Z",
          "server_time":"2026-10-14T10:40:00Z",
          "test_title":"Радиосвязь",
          "time_limit_sec":1200,
          "show_result_to_student":true,
          "questions":[],
          "grade":null,
          "score":null,
          "max_score":null
        }
        """;

  private const string SessionJson = """
        {
          "access_token":"student-token",
          "expires_at":"2026-10-14T20:00:00Z",
          "student_id":41,
          "group_id":7,
          "group_name":"334",
          "full_name":"Иванов Иван Иванович"
        }
        """;

  private sealed class RecordingHandler(
      Func<HttpRequestMessage, HttpResponseMessage> responseFactory) : HttpMessageHandler
  {
    public HttpRequestMessage? LastRequest { get; private set; }
    public string? LastRequestBody { get; private set; }
    public string? LastAuthorizationScheme { get; private set; }
    public string? LastAuthorizationParameter { get; private set; }

    protected override async Task<HttpResponseMessage> SendAsync(
        HttpRequestMessage request,
        CancellationToken cancellationToken)
    {
      LastRequest = request;
      LastAuthorizationScheme = request.Headers.Authorization?.Scheme;
      LastAuthorizationParameter = request.Headers.Authorization?.Parameter;
      LastRequestBody = request.Content is null
          ? null
          : await request.Content.ReadAsStringAsync(cancellationToken);
      return responseFactory(request);
    }
  }
}
