using System.Text.Json.Serialization;

namespace Heimdall.Student.Models;

public sealed record ServerHealth(
    [property: JsonPropertyName("status")] string Status,
    [property: JsonPropertyName("app")] string App,
    [property: JsonPropertyName("version")] string Version);
