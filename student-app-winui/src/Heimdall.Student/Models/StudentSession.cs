using System.Text.Json.Serialization;

namespace Heimdall.Student.Models;

public sealed record StudentLoginRequest(
    [property: JsonPropertyName("group_name")] string GroupName,
    [property: JsonPropertyName("full_name")] string FullName,
    [property: JsonPropertyName("code")] string Code);

public sealed record StudentSession(
    [property: JsonPropertyName("access_token")] string AccessToken,
    [property: JsonPropertyName("expires_at")] DateTimeOffset ExpiresAt,
    [property: JsonPropertyName("student_id")] int StudentId,
    [property: JsonPropertyName("group_id")] int GroupId,
    [property: JsonPropertyName("group_name")] string GroupName,
    [property: JsonPropertyName("full_name")] string FullName);

public sealed record StudentGrade(
    [property: JsonPropertyName("value")] int Value,
    [property: JsonPropertyName("title")] string Title,
    [property: JsonPropertyName("comment")] string? Comment,
    [property: JsonPropertyName("source_type")] string SourceType,
    [property: JsonPropertyName("created_at")] DateTimeOffset CreatedAt);
