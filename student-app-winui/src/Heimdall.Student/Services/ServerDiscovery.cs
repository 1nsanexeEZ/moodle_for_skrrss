using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Text.Json;

namespace Heimdall.Student.Services;

public sealed record DiscoveredServer(string Host, int Port, string Name, string Version);

public sealed class ServerDiscovery
{
    private const int DiscoveryPort = 41333;
    private static readonly byte[] Request = Encoding.UTF8.GetBytes("HEIMDALL_DISCOVER");

    public async Task<DiscoveredServer?> FindServerAsync(
        TimeSpan timeout,
        CancellationToken cancellationToken = default)
    {
        using var socket = new UdpClient(AddressFamily.InterNetwork)
        {
            EnableBroadcast = true
        };
        socket.Client.Bind(new IPEndPoint(IPAddress.Any, 0));

        var destinations = new[]
        {
            new IPEndPoint(IPAddress.Broadcast, DiscoveryPort),
            new IPEndPoint(IPAddress.Loopback, DiscoveryPort)
        };
        foreach (var destination in destinations)
        {
            await socket.SendAsync(Request, destination, cancellationToken);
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
                            : 8000;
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
