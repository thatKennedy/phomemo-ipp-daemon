import socket
from unittest.mock import MagicMock, patch
import pytest
from src.config import PrinterConfig
from src.transport import send_to_printer


@pytest.fixture
def printer_config():
    return PrinterConfig(
        ip="127.0.0.1",
        port=9100,
        timeout=5,
    )


@patch("src.transport.socket.socket")
def test_send_to_printer_success(mock_socket_cls, printer_config):
    mock_sock = MagicMock()
    mock_socket_cls.return_value.__enter__.return_value = mock_sock

    payload = b"SIZE 4.0,6.0\nCLS\nPRINT 1,1\n"
    result = send_to_printer(payload, printer_config)

    assert result is True
    mock_sock.settimeout.assert_called_once_with(5)
    mock_sock.connect.assert_called_once_with(("127.0.0.1", 9100))
    mock_sock.sendall.assert_called_once_with(payload)


@patch("src.transport.time.sleep")
@patch("src.transport.socket.socket")
def test_send_to_printer_retries_then_succeeds(mock_socket_cls, mock_sleep, printer_config):
    mock_sock = MagicMock()
    mock_sock.connect.side_effect = [socket.timeout("timed out"), None]
    mock_socket_cls.return_value.__enter__.return_value = mock_sock

    payload = b"CLS\nPRINT 1,1\n"
    result = send_to_printer(payload, printer_config)

    assert result is True
    assert mock_sock.connect.call_count == 2
    mock_sock.sendall.assert_called_once_with(payload)
    mock_sleep.assert_called_once_with(2)


@patch("src.transport.time.sleep")
@patch("src.transport.socket.socket")
def test_send_to_printer_exhausts_retries(mock_socket_cls, mock_sleep, printer_config):
    mock_sock = MagicMock()
    mock_sock.connect.side_effect = socket.error("Connection refused")
    mock_socket_cls.return_value.__enter__.return_value = mock_sock

    with pytest.raises(socket.error, match="Connection refused"):
        send_to_printer(b"CLS\nPRINT 1,1\n", printer_config)

    assert mock_sock.connect.call_count == 3
    assert mock_sleep.call_count == 2
