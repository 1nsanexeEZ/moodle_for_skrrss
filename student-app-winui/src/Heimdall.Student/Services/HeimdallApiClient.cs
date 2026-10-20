using System.Net;
using System.Net.Http.Headers;
using System.Net.Http.Json;
using System.Text.Json;
using Heimdall.Student.Models;

namespace Heimdall.Student.Services;

public sealed class HeimdallApiClient : IDisposable
{
  private static readonly JsonSerializerOptions JsonOptions = new(JsonSerializerDefaults.Web);
  private readonly HttpClient _httpClient;

  public HeimdallApiClient(Uri baseAddress, HttpMessageHandler? handler = null)
  {
    _httpClient = new HttpClient(handler ?? CreateDefaultHandler())
    {
      BaseAddress = new Uri(baseAddress.AbsoluteUri.TrimEnd('/') + "/"),
      Timeout = TimeSpan.FromSeconds(10)
    };
  }

  private static SocketsHttpHandler CreateDefaultHandler() => new()
  {
    // Сервер в локальной сети: системный прокси (например, VPN) отвечает на такие запросы 502.
    UseProxy = false,
    // Uvicorn закрывает простаивающее соединение через 5 с — ровно с периодом опроса попытки.
    // Не держим соединение дольше, чтобы не отправить запрос в уже закрытый сокет.
    PooledConnectionIdleTimeout = TimeSpan.FromSeconds(2)
  };

  public async Task<ServerHealth> CheckServerAsync(CancellationToken cancellationToken = default)
  {
    using var response = await _httpClient.GetAsync("api/health", cancellationToken);
    await EnsureSuccessAsync(response, cancellationToken);

    var health = await response.Content.ReadFromJsonAsync<ServerHealth>(
        JsonOptions,
        cancellationToken);
    if (health is null || !string.Equals(health.App, "Heimdall", StringComparison.Ordinal))
    {
      throw new HeimdallApiException("По указанному адресу не найден сервер Heimdall.");
    }

    return health;
  }

  public async Task<StudentSession> LoginAsync(
      string groupName,
      string fullName,
      string code,
      CancellationToken cancellationToken = default)
  {
    var request = new StudentLoginRequest(groupName, fullName, code);
    using var response = await _httpClient.PostAsJsonAsync(
        "api/student/session",
        request,
        JsonOptions,
        cancellationToken);
    await EnsureSuccessAsync(response, cancellationToken);

    var session = await response.Content.ReadFromJsonAsync<StudentSession>(
        JsonOptions,
        cancellationToken);
    if (session is null || string.IsNullOrWhiteSpace(session.AccessToken))
    {
      throw new HeimdallApiException("Сервер вернул неполные данные сессии.");
    }

    _httpClient.DefaultRequestHeaders.Authorization =
        new AuthenticationHeaderValue("Bearer", session.AccessToken);
    return session;
  }

  public async Task<IReadOnlyList<AvailableTest>> GetAvailableTestsAsync(
      CancellationToken cancellationToken = default)
  {
    using var response = await _httpClient.GetAsync("api/student/available", cancellationToken);
    await EnsureSuccessAsync(response, cancellationToken);
    return await response.Content.ReadFromJsonAsync<List<AvailableTest>>(
            JsonOptions,
            cancellationToken)
        ?? [];
  }

  public async Task<IReadOnlyList<StudentGrade>> GetGradesAsync(
      CancellationToken cancellationToken = default)
  {
    using var response = await _httpClient.GetAsync("api/student/grades", cancellationToken);
    await EnsureSuccessAsync(response, cancellationToken);
    return await response.Content.ReadFromJsonAsync<List<StudentGrade>>(
            JsonOptions,
            cancellationToken)
        ?? [];
  }

  public async Task<AttemptState> StartOrResumeAttemptAsync(
      int sessionId,
      CancellationToken cancellationToken = default)
  {
    using var response = await _httpClient.PostAsync(
        $"api/student/sessions/{sessionId}/attempt",
        content: null,
        cancellationToken);
    return await ReadJsonAsync<AttemptState>(response, cancellationToken);
  }

  public async Task<AttemptState> GetAttemptAsync(
      int attemptId,
      CancellationToken cancellationToken = default)
  {
    using var response = await _httpClient.GetAsync(
        $"api/student/attempts/{attemptId}",
        cancellationToken);
    return await ReadJsonAsync<AttemptState>(response, cancellationToken);
  }

  public async Task<AttemptState> SaveAnswerAsync(
      int attemptId,
      int questionId,
      SaveAnswerRequest answer,
      CancellationToken cancellationToken = default)
  {
    using var response = await _httpClient.PutAsJsonAsync(
        $"api/student/attempts/{attemptId}/answers/{questionId}",
        answer,
        JsonOptions,
        cancellationToken);
    return await ReadJsonAsync<AttemptState>(response, cancellationToken);
  }

  public async Task<AttemptState> SubmitAttemptAsync(
      int attemptId,
      CancellationToken cancellationToken = default)
  {
    using var response = await _httpClient.PostAsync(
        $"api/student/attempts/{attemptId}/submit",
        content: null,
        cancellationToken);
    return await ReadJsonAsync<AttemptState>(response, cancellationToken);
  }

  public async Task<AttemptState> ReportEventAsync(
      int attemptId,
      IntegrityEventRequest integrityEvent,
      CancellationToken cancellationToken = default)
  {
    using var response = await _httpClient.PostAsJsonAsync(
        $"api/student/attempts/{attemptId}/events",
        integrityEvent,
        JsonOptions,
        cancellationToken);
    return await ReadJsonAsync<AttemptState>(response, cancellationToken);
  }

  public async Task LogoutAsync(CancellationToken cancellationToken = default)
  {
    if (_httpClient.DefaultRequestHeaders.Authorization is null)
    {
      return;
    }

    try
    {
      using var response = await _httpClient.DeleteAsync("api/student/session", cancellationToken);
      if (response.StatusCode is not (HttpStatusCode.Unauthorized or HttpStatusCode.NotFound))
      {
        await EnsureSuccessAsync(response, cancellationToken);
      }
    }
    finally
    {
      _httpClient.DefaultRequestHeaders.Authorization = null;
    }
  }

  public void ClearSession()
  {
    _httpClient.DefaultRequestHeaders.Authorization = null;
  }

  private static async Task<T> ReadJsonAsync<T>(
      HttpResponseMessage response,
      CancellationToken cancellationToken)
  {
    await EnsureSuccessAsync(response, cancellationToken);
    return await response.Content.ReadFromJsonAsync<T>(JsonOptions, cancellationToken)
        ?? throw new HeimdallApiException("Сервер вернул пустой ответ.");
  }

  private static async Task EnsureSuccessAsync(
      HttpResponseMessage response,
      CancellationToken cancellationToken)
  {
    if (response.IsSuccessStatusCode)
    {
      return;
    }

    var body = await response.Content.ReadAsStringAsync(cancellationToken);
    var message = TryReadDetail(body) ??
        $"Сервер вернул ошибку HTTP {(int)response.StatusCode}.";
    throw new HeimdallApiException(message, response.StatusCode);
  }

  private static string? TryReadDetail(string body)
  {
    if (string.IsNullOrWhiteSpace(body))
    {
      return null;
    }

    try
    {
      using var document = JsonDocument.Parse(body);
      if (!document.RootElement.TryGetProperty("detail", out var detail))
      {
        return null;
      }

      if (detail.ValueKind == JsonValueKind.String)
      {
        return detail.GetString();
      }

      if (detail.ValueKind == JsonValueKind.Array)
      {
        var messages = detail.EnumerateArray()
            .Select(item => item.TryGetProperty("msg", out var message)
                ? message.GetString()
                : null)
            .Where(message => !string.IsNullOrWhiteSpace(message));
        var combined = string.Join(" ", messages);
        return string.IsNullOrWhiteSpace(combined) ? null : combined;
      }
    }
    catch (JsonException)
    {
      return null;
    }

    return null;
  }

  public void Dispose() => _httpClient.Dispose();
}

public sealed class HeimdallApiException(
    string message,
    HttpStatusCode? statusCode = null) : Exception(message)
{
  public HttpStatusCode? StatusCode { get; } = statusCode;
}
