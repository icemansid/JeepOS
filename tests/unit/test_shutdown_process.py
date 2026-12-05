"""Process-level graceful shutdown regression tests."""

import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]


@unittest.skipUnless(
    os.name == "posix",
    "POSIX signal tests require Linux or Unix",
)
class TestProcessShutdown(unittest.TestCase):

    def verify_shutdown(self, source, display, signum):
        with tempfile.TemporaryDirectory() as directory:
            log_path = Path(directory) / "jeepos.log"

            env = os.environ.copy()
            env["JEEPOS_LOG_FILE"] = str(log_path)
            env["SDL_VIDEODRIVER"] = "dummy"
            env["SDL_AUDIODRIVER"] = "dummy"
            env["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
            env["PYTHONUNBUFFERED"] = "1"

            existing_path = env.get("PYTHONPATH")

            env["PYTHONPATH"] = (
                str(PROJECT_ROOT)
                if not existing_path
                else str(PROJECT_ROOT)
                + os.pathsep
                + existing_path
            )

            command = [
                sys.executable,
                "-m",
                "src.main",
                "--source", source,
                "--display", display,
                "--interval", "60",
            ]

            if display == "graphics":
                command.extend([
                    "--driver", "dummy",
                    "--width", "640",
                    "--height", "480",
                    "--fps", "30",
                ])

            with subprocess.Popen(
                command,
                cwd=directory,
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            ) as process:

                try:
                    deadline = time.monotonic() + 20

                    while time.monotonic() < deadline:
                        if process.poll() is not None:
                            self.fail(
                                "Application exited before "
                                "signal delivery"
                            )

                        if log_path.exists():
                            log = log_path.read_text(
                                errors="replace"
                            )

                            marker = (
                                "Graphics initialized:"
                                if display == "graphics"
                                else "JeepOS starting:"
                            )

                            if marker in log:
                                break

                        time.sleep(0.05)

                    else:
                        self.fail("Application startup timed out")

                    time.sleep(0.5)

                    started = time.monotonic()
                    process.send_signal(signum)

                    exit_code = process.wait(timeout=10)
                    elapsed = time.monotonic() - started

                    log = log_path.read_text(
                        errors="replace"
                    )

                    self.assertEqual(exit_code, 0, log)

                    self.assertIn(
                        f"Shutdown requested by signal {int(signum)}",
                        log,
                    )

                    self.assertIn(
                        "JeepOS stopped with exit code 0",
                        log,
                    )

                    self.assertNotIn(
                        "Data source shutdown failed",
                        log,
                    )

                    self.assertLess(elapsed, 5.0)

                finally:
                    if process.poll() is None:
                        process.kill()
                        process.wait(timeout=5)

    def test_terminal_sigterm(self):
        self.verify_shutdown(
            "simulator", "terminal", signal.SIGTERM
        )

    def test_terminal_sigint(self):
        self.verify_shutdown(
            "simulator", "terminal", signal.SIGINT
        )

    def test_graphics_sigterm(self):
        self.verify_shutdown(
            "simulator", "graphics", signal.SIGTERM
        )

    def test_graphics_sigint(self):
        self.verify_shutdown(
            "simulator", "graphics", signal.SIGINT
        )

    def test_mock_terminal_sigterm(self):
        self.verify_shutdown(
            "mock", "terminal", signal.SIGTERM
        )

    def test_mock_graphics_sigterm(self):
        self.verify_shutdown(
            "mock", "graphics", signal.SIGTERM
        )


if __name__ == "__main__":
    unittest.main()
