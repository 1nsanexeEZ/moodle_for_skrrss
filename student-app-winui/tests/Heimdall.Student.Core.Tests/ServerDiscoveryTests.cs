using Heimdall.Student.Services;
using Xunit;

namespace Heimdall.Student.Core.Tests;

public sealed class ServerDiscoveryTests
{
  [Fact]
  public void Search_covers_modem_subnet()
  {
    // Во второй части занятия обучающиеся в 10.0.0.0/24: запрос уходит и туда, адрес за адресом.
    var targets = ServerDiscovery.DiscoveryTargets().Select(address => address.ToString()).ToList();

    Assert.Equal(new[] { "255.255.255.255", "127.0.0.1", "10.0.0.255" }, targets.Take(3));
    Assert.Contains("10.0.0.1", targets);
    Assert.Contains("10.0.0.191", targets);
    Assert.Contains("10.0.0.254", targets);
    Assert.DoesNotContain("10.0.0.0", targets);
    Assert.Equal(3 + 254, targets.Count);
  }
}
