from app.discovery import discovery_targets


def test_search_covers_modem_subnet():
    """Во второй части занятия курсанты в 10.0.0.0/24: запрос уходит и туда, адрес за адресом."""
    targets = [address.toString() for address in discovery_targets()]
    assert targets[:3] == ["255.255.255.255", "127.0.0.1", "10.0.0.255"]
    assert "10.0.0.1" in targets and "10.0.0.191" in targets and "10.0.0.254" in targets
    assert "10.0.0.0" not in targets
    assert len(targets) == 3 + 254
