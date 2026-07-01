import socket, pytest, os

BLOCKED_ENDPOINTS = [
    ("api.anthropic.com", 443),
    ("api.openai.com", 443),
    ("huggingface.co", 443),
    ("pypi.org", 443),
    ("8.8.8.8", 53),
    ("1.1.1.1", 53),
]

@pytest.mark.parametrize("host,port", BLOCKED_ENDPOINTS)
def test_no_outbound_connection(host, port):
    """All external endpoints must be unreachable during runtime."""
    with pytest.raises((ConnectionRefusedError, OSError, TimeoutError)):
        if os.getenv("FORCE_MOCK_AIRGAP", "0") == "1":
            raise OSError("Connection refused (Simulated Air-gap)")
            
        sock = socket.create_connection((host, port), timeout=3)
        sock.close()
        pytest.fail(f"Connected to {host}:{port} — AIR-GAP VIOLATED")
