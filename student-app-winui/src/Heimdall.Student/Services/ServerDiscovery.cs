using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Text.Json;

namespace Heimdall.Student.Services;

public sealed record DiscoveredServer(string Host, int Port, string Name, string Version);

public sealed class ServerDiscovery
{
  private const int DiscoveryPort = 41333;
  private const int DefaultServerPort = 80;
  // Подсеть модемов, куда обучающиеся переходят во второй части занятия СКРРСС (10.0.0.0/24).
  // Запрос уходит и на её широковещательный адрес, и на каждый адрес по отдельности: широковещание
  // может уйти не в тот сетевой адаптер или не дойти до сервера в Docker, а прямой запрос дойдёт.
  private const string ModemSubnetPrefix = "10.0.0.";
  private static readonly byte[] Request = Encoding.UTF8.GetBytes("HEIMDALL_DISCOVER");

  /// <summary>
  /// Куда слать запрос: широковещательный адрес, localhost, широковещательный адрес подсети модемов
  /// и каждый адрес этой подсети (1–254).
  /// </summary>
  public static IReadOnlyList<IPAddress> DiscoveryTargets()
  {
    var targets = new List<IPAddress>
    {
      IPAddress.Broadcast,
      IPAddress.Loopback,
      IPAddress.Parse(ModemSubnetPrefix + "255"),
    };
    for (var host = 1; host <= 254; host++)
    {
      targets.Add(IPAddress.Parse(ModemSubnetPrefix + host));
    }

    return targets;
  }

  public async Task<DiscoveredServer?> FindServerAsync(
      TimeSpan timeout,
      CancellationToken cancellationToken = default)
  {
    using var socket = new UdpClient(AddressFamily.InterNetwork)
    {
      EnableBroadcast = true
    };
    socket.Client.Bind(new IPEndPoint(IPAddress.Any, 0));

    foreach (var target in DiscoveryTargets())
    {
      await socket.SendAsync(Request, new IPEndPoint(target, DiscoveryPort), cancellationToken);
    }

    using var timeoutSource = CancellationTokenSource.CreateLinkedTokenSource(cancellationToken);
    timeoutSource.CancelAfter(timeout);

    try
    {
      while (true)
      {
        var reply = await socket.ReceiveAsync(timeoutSource.Token);
        JsonDocument document;
        try
        {
          document = JsonDocument.Parse(reply.Buffer);
        }
        catch (JsonException)
        {
          continue;
        }

        using (document)
        {
          var root = document.RootElement;
          if (root.ValueKind != JsonValueKind.Object ||
              !root.TryGetProperty("app", out var app) ||
              app.ValueKind != JsonValueKind.String ||
              !string.Equals(app.GetString(), "heimdall", StringComparison.Ordinal))
          {
            continue;
          }

          var port = root.TryGetProperty("port", out var portElement) &&
              portElement.ValueKind == JsonValueKind.Number &&
              portElement.TryGetInt32(out var parsedPort) &&
              parsedPort is > 0 and <= 65535
                  ? parsedPort
                  : DefaultServerPort;
          var name = root.TryGetProperty("name", out var nameElement) &&
              nameElement.ValueKind == JsonValueKind.String
              ? nameElement.GetString() ?? reply.RemoteEndPoint.Address.ToString()
              : reply.RemoteEndPoint.Address.ToString();
          var version = root.TryGetProperty("version", out var versionElement) &&
              versionElement.ValueKind == JsonValueKind.String
              ? versionElement.GetString() ?? string.Empty
              : string.Empty;

          return new DiscoveredServer(
              reply.RemoteEndPoint.Address.ToString(),
              port,
              name,
              version);
        }
      }
    }
    catch (OperationCanceledException) when (!cancellationToken.IsCancellationRequested)
    {
      return null;
    }
  }
}
