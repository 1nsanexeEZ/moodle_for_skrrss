from app.discovery import discovery_targets


def test_search_covers_classroom_subnet():
    """Сервер разворачивают в 10.10.10.0/24: запрос уходит туда адрес за адресом."""
    targets = [
        address.toString() for address in discovery_targets(local_broadcasts=["192.168.1.255"])
    ]
    assert targets[:4] == ["255.255.255.255", "127.0.0.1", "10.10.10.255", "192.168.1.255"]
    assert targets[4] == "10.10.10.1"
    assert "10.10.10.254" in targets and "10.10.10.0" not in targets
    assert not any(target.startswith("10.0.0.") for target in targets)
    assert len(targets) == 4 + 254


def test_local_broadcast_already_in_subnets_is_not_repeated():
    targets = [
        address.toString() for address in discovery_targets(local_broadcasts=["10.10.10.255"])
    ]
    assert targets.count("10.10.10.255") == 1
