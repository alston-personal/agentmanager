from __future__ import annotations

import io
import os
import platform
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from agentos_node.thin_client import NodeIdentity, ThinClient, ThinClientPolicy
from agentos_node.thin_client_transport import ThinClientTransport


class ThinClientP0BoundsTests(unittest.TestCase):
    def _make_client(self, *, ttl: float = 60.0) -> ThinClient:
        policy = ThinClientPolicy(
            allowed_executables={'python3', 'sh'},
            readable_roots=(Path('/tmp'),),
            writable_roots=(Path('/tmp'),),
            max_timeout_seconds=10,
        )
        return ThinClient(
            NodeIdentity(realm_id='realm-test', node_id='oracle-exec'),
            policy,
            manifest_cache_ttl_seconds=ttl,
        )

    def test_capability_manifest_uses_ttl_cache_and_supports_force_refresh(self) -> None:
        client = self._make_client(ttl=60.0)
        with (
            mock.patch.object(client, 'discover_tools', return_value={'python3': '/usr/bin/python3'}) as mock_tools,
            mock.patch.object(client, 'surface_inventory', return_value={'capabilities': [], 'surface_count': 0}),
            mock.patch('agentos_node.executor_reconcile.discover_executor_inventory', return_value={}),
            mock.patch('agentos_node.thin_client.observe_runtime', return_value={'status': 'known', 'source_commit': 'a' * 40}),
        ):
            m1 = client.capability_manifest()
            m2 = client.capability_manifest()
            self.assertEqual(mock_tools.call_count, 1)
            self.assertEqual(m1['node_id'], m2['node_id'])

            client.capability_manifest(force_refresh=True)
            self.assertEqual(mock_tools.call_count, 2)

    @unittest.skipIf(platform.system() == 'Windows', 'POSIX process group cleanup test')
    def test_linux_exec_shell_timeout_terminates_grandchild_process_group(self) -> None:
        client = self._make_client()
        with tempfile.TemporaryDirectory(dir='/tmp') as tmpdir:
            pid_file = Path(tmpdir) / 'grandchild.pid'
            script = (
                'import subprocess, sys, time\n'
                f'p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])\n'
                f'open({str(pid_file)!r}, "w").write(str(p.pid))\n'
                'time.sleep(60)\n'
            )
            with self.assertRaises(TimeoutError):
                client._exec_shell({
                    'executable': 'python3',
                    'argv': ['-c', script],
                    'cwd': tmpdir,
                    'timeout_seconds': 1,
                })
            self.assertTrue(pid_file.is_file(), 'grandchild pid file should have been written before timeout')
            grandchild_pid = int(pid_file.read_text(encoding='utf-8').strip())
            # Give the OS a brief moment to reap the terminated process group.
            alive = True
            for _ in range(20):
                try:
                    os.kill(grandchild_pid, 0)
                    time.sleep(0.05)
                except ProcessLookupError:
                    alive = False
                    break
            self.assertFalse(alive, f'grandchild pid {grandchild_pid} leaked after shell.exec timeout')

    def test_ota_drift_logs_with_backoff_and_emits_stall_alert(self) -> None:
        client = self._make_client()
        transport = ThinClientTransport(client)
        target = '38cbc7732c76ece806a432c5c7bb15466bb184b6'
        current = '33a75248af6de08ee36c6a9c6472c673fcd87add'

        clock = [1000.0]
        with (
            mock.patch('agentos_node.runtime_provenance.observe_runtime', return_value={'source_commit': current}),
            mock.patch('agentos_node.thin_client_transport.time.monotonic', side_effect=lambda: clock[0]),
        ):
            buf = io.StringIO()
            with redirect_stdout(buf):
                # First observation logs immediately.
                transport._check_and_trigger_ota({'target_release_commit': target})
                # Immediate repeat within 30s backoff is suppressed.
                clock[0] += 7.0
                transport._check_and_trigger_ota({'target_release_commit': target})
                # After 30s backoff, logs once with doubled next backoff (60s).
                clock[0] += 30.0
                transport._check_and_trigger_ota({'target_release_commit': target})
                # After 600s total stall, emits stall alert once.
                clock[0] += 600.0
                transport._check_and_trigger_ota({'target_release_commit': target})
                # Further calls within backoff after alert do not spam.
                clock[0] += 10.0
                transport._check_and_trigger_ota({'target_release_commit': target})

            lines = [line for line in buf.getvalue().splitlines() if line.strip()]
            self.assertEqual(len(lines), 3)
            self.assertIn('OTA drift observed', lines[0])
            self.assertIn('next_log_backoff=60s', lines[1])
            self.assertIn('OTA convergence stalled alert', lines[2])


if __name__ == '__main__':
    unittest.main()
