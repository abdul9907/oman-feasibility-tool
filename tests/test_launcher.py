"""The launcher used by the portable Windows download."""
import socket

import launch


def test_free_port_skips_a_port_in_use():
    with socket.socket() as busy:
        busy.bind((launch.HOST, 0))
        busy.listen()
        taken = busy.getsockname()[1]
        assert launch.free_port(taken, tries=5) != taken


def test_streamlit_args_serve_local_only_and_point_at_home():
    args = launch.streamlit_args(8600)
    assert args[:2] == ["streamlit", "run"] and args[2].endswith("Home.py")
    assert args[args.index("--server.address") + 1] == "127.0.0.1"
    assert args[args.index("--server.port") + 1] == "8600"
    assert args[args.index("--browser.gatherUsageStats") + 1] == "false"
