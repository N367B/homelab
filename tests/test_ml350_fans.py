"""Offline regression tests using the deployed script's entry points and role defaults."""
import io
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

import yaml


ROLE = Path(__file__).resolve().parents[1] / "configure/roles/ml350_fans"


class FanTests(unittest.TestCase):
    def setUp(self):
        defaults = yaml.safe_load((ROLE / "defaults/main.yml").read_text())
        self.cfg = {key.removeprefix("ml350_fans_"): value for key, value in defaults.items()}
        self.fans = runpy.run_path(str(ROLE / "files/ml350-fans"))["cmd_agent"].__globals__
        self.clock = Mock()
        self.ssh = Mock()
        self.commands = Mock()
        self.temps = {name: {"0": 30} for name in self.cfg["sensors"]}
        self.state = Path(self.enterContext(tempfile.TemporaryDirectory())) / "critical"
        self.fans.update(time=self.clock, ilo_run=self.ssh, subprocess=self.commands,
                         sd_notify=Mock(), CRITICAL_FILE=str(self.state),
                         READERS={k: self.reader(k) for k in self.temps})
        self.commands.TimeoutExpired = subprocess.TimeoutExpired
        self.enterContext(patch("sys.stderr", new=io.StringIO()))
        self.sensors = self.fans["Sensors"](self.cfg, {})
        self.controller = self.fans["Controller"](self.cfg)

    def reader(self, name):
        return lambda: self.temps[name].copy()

    def sample(self, now):
        self.clock.monotonic.return_value = now
        return self.sensors.sample()

    def update(self, now, floor):
        self.clock.monotonic.return_value = now
        self.controller.update(floor, "test", {}, set())

    def pushes(self):
        pushes = []
        for call in self.ssh.call_args_list:
            commands = call.args[1]
            floors = [cmd for cmd in commands if cmd.startswith("fan p ")]
            floor = int(floors[0].split()[-1])
            self.assertEqual(floors, self.fans["floor_commands"](self.cfg, floor))
            pushes.append((len(commands), floor))
        return pushes

    def mock_disks(self):
        self.enterContext(patch("os.path.realpath", return_value="/sys/devices/pci/mock"))
        self.fans["glob"] = Mock()
        self.fans["glob"].glob.return_value = ["/dev/sda", "/dev/sdb"]
        self.fans["READERS"]["disk"] = self.fans["disk_temps"]

    def test_smart_timeout_in_both_orders(self):
        self.mock_disks()
        hot = Mock(stdout='{"temperature":{"current":60}}')
        error = subprocess.TimeoutExpired("smartctl", 5)
        for pair in ([hot, error], [error, hot]):
            self.sensors = self.fans["Sensors"](self.cfg, {})
            self.commands.run.side_effect = pair * 3
            for now in (0, 60, 120):
                floor, _, temps, missing, shutdown = self.sample(now)
                self.assertEqual((floor, temps["disk"], missing, bool(shutdown)),
                                 (255, 60, {"disk"}, now == 120))

    def test_sleeping_drive_and_open_error_with_same_exit_code(self):
        self.mock_disks()
        self.commands.run.side_effect = [Mock(returncode=2, stdout='{"power_mode":"SLEEP"}'),
                                         Mock(returncode=2, stdout='{}')]
        with patch("sys.stderr", new=io.StringIO()) as log:
            self.assertEqual(self.fans["disk_temps"](), {"/dev/sda": 0, "/dev/sdb": None})
            self.assertIn("/dev/sdb", log.getvalue())

    def test_second_nvme_loss_cannot_hide_first_missing_baseline(self):
        self.temps["nvme"] = {"a": 35, "b": None}
        self.assertEqual(self.sample(0)[0], 50)
        self.temps["nvme"]["a"] = None
        self.assertEqual(self.sample(10)[0], 50)
        self.temps["nvme"] = {"a": 35, "b": 35}
        self.assertEqual(self.sample(20)[0], 16)

    def test_periodic_push_ignores_tiny_rise_but_never_full_speed(self):
        for now, floor in [(0, 16), (300, 18), (310, 16), (370, 16), (380, 253), (600, 255)]:
            self.update(now, floor)
        self.assertEqual(self.pushes(), [(20, 16), (20, 16), (4, 253), (20, 255)])

    def test_disappearing_hot_drive_and_recovery(self):
        self.temps["disk"] = {"a": 60, "b": 41}
        self.sample(0)
        del self.temps["disk"]["a"]
        self.assertEqual(self.sample(60)[0], 255)
        self.assertFalse(self.sample(120)[-1])
        self.temps["disk"]["a"] = 60
        self.assertEqual(self.sample(180)[-1], ["a"])
        self.temps["disk"]["a"] = 41
        self.assertEqual(self.sample(240)[0], 16)
        self.assertFalse(self.sensors.critical)

    def test_unrelated_missing_disk_does_not_latch_full_speed(self):
        self.temps["disk"] = {"a": 60, "b": 41}
        self.sample(0)
        self.temps["disk"] = {"a": 43, "b": None}
        self.assertEqual(self.sample(60)[0], 80)
        self.assertFalse(self.sensors.critical)

    def test_full_push_protects_all_channels_before_quiet_settings(self):
        applied = []

        def interrupt(cfg, commands):
            first_quiet = next(i for i, cmd in enumerate(commands) if " lo " in cmd or cmd.startswith("fan t "))
            applied.extend(commands[:first_quiet])
            raise RuntimeError("session lost during quiet settings")

        self.ssh.side_effect = interrupt
        self.update(0, 255)
        self.assertEqual(applied[2:], self.fans["floor_commands"](self.cfg, 255))
        self.ssh.side_effect = None
        self.update(60, 255)
        self.assertEqual(self.pushes(), [(20, 255), (20, 255)])
        commands = self.ssh.call_args.args[1]
        self.assertEqual(commands[2:6], self.fans["floor_commands"](self.cfg, 255))

    def test_variable_reader_latency_does_not_skip_critical_confirmation(self):
        def delayed_reader(delays, temperature):
            def read():
                self.clock.monotonic.return_value += next(delays)
                return {"a": temperature}
            return read

        self.fans["READERS"]["gpu"] = delayed_reader(iter([0.5, 0.1, 0.1]), 30)
        self.fans["READERS"]["disk"] = delayed_reader(iter([5, 0.4, 0.3]), 60)
        self.assertFalse(self.sample(0)[-1])
        self.assertFalse(self.sample(60)[-1])
        self.assertEqual(self.sample(120)[-1], ["a"])

    def test_corrupt_alarm_cannot_break_agent_restart(self):
        for state in (123, {"disk": "bad"}, {"disk": {"a": [0]}}, {"disk": {"a": ["x", 5]}}):
            self.state.write_text(json.dumps(state))
            self.assertEqual(self.fans["load_critical"](), {})

    def test_cached_hot_value_cannot_power_off(self):
        self.temps["disk"] = {"a": 60}
        self.sample(0)
        self.sample(66)
        self.temps["disk"]["a"] = 44
        self.assertFalse(self.sample(121)[-1])
        self.assertEqual(self.sample(131)[0], 20)

    def test_distinct_critical_devices_do_not_share_a_timer(self):
        self.temps["disk"] = {"a": 60, "b": 41}
        self.sample(0)
        self.temps["disk"] = {"a": 41, "b": 60}
        self.sample(60)
        self.assertFalse(self.sample(120)[-1])
        self.assertEqual(self.sample(180)[-1], ["b"])

    def test_gpu_gap_after_normal_reading(self):
        self.sample(0)
        self.temps["gpu"] = {}
        self.assertEqual(self.sample(10)[0], 16)
        self.assertEqual(self.sample(39)[0], 16)
        self.assertEqual(self.sample(40)[0], 50)
        self.temps["gpu"] = {"0": 30}
        self.assertEqual(self.sample(50)[0], 16)

    def test_startup_without_gpu_and_other_hot_sensor(self):
        self.temps["gpu"] = {}
        self.assertEqual(self.sample(0)[0], 50)
        self.temps["nvme"] = {"0": 80}
        self.assertEqual(self.sample(10)[0], 255)

    def test_lost_hot_gpu_expires_without_shutdown(self):
        self.temps["gpu"] = {"0": 95}
        self.sample(0)
        self.temps["gpu"] = {}
        self.assertEqual(self.sample(299)[0], 255)
        self.assertEqual(self.sample(300)[0], 50)
        self.assertFalse(self.sensors.critical)

    def test_disk_curve(self):
        for t, expected in enumerate([16, 16, 18, 20, 22, 24, 26, 28, 30, 32, 96, 160, 160, 160, 255], 41):
            self.temps["disk"] = {"a": t}
            self.assertEqual(self.sample(t * 60)[0], expected)

    def test_rise_and_single_delayed_drop(self):
        for t, floor in [(0, 16), (10, 18), (20, 253), (30, 255), (40, 80),
                         (90, 255), (100, 40), (150, 16), (160, 16)]:
            self.update(t, floor)
        self.assertEqual(self.pushes(), [(20, 16), (4, 253), (4, 255), (4, 16)])

    def test_disk_oscillation_and_periodic_full_push(self):
        for t in range(0, 600, 10):
            self.temps["disk"] = {"a": 48 + (t // 60) % 2}
            self.update(t, self.sample(t)[0])
        self.assertEqual(self.pushes(), [(20, 28), (20, 28)])

    def replay(self, hours, heat=lambda t: 0, curve=None, read=lambda t, temp: temp, start=20.0):
        """Run the agent logic against a disk model fitted to the SMART and journal history of December 2026.

        At 21 C inlet a disk settles 30 C above it with the fans at 16, with time constants of 40 and 6 minutes.
        With the old curve this gives the recorded cycle of about 6 minutes at 40 and 9 minutes at 16.
        heat is the extra rise in C that a load would add with the fans at 16.
        """
        if curve:
            self.cfg["sensors"]["disk"]["curve"] = curve
        self.sensors = self.fans["Sensors"](self.cfg, {})
        self.controller = self.fans["Controller"](self.cfg)
        temp, cooling, changes, peak = start, 1.0, [], 0
        for t in range(0, int(hours * 3600), 10):
            self.temps["disk"] = {"a": read(t, int(temp))}
            before = self.controller.applied
            floor, *_, shutdown = self.sample(t)
            self.update(t, floor)
            self.assertFalse(shutdown)
            if self.controller.applied != before:
                changes.append((t, self.controller.applied))
            cooling += ((self.controller.applied / 16) ** -0.2 - cooling) / 36
            temp += (21 + (30 + heat(t)) * cooling - temp) / 240
            peak = max(peak, temp)
        return changes, peak, temp

    def test_idle_floor_settles_where_the_old_curve_kept_flipping(self):
        changes, _, _ = self.replay(12, curve=[[48, 16], [50, 64], [52, 160]])
        late = [floor for t, floor in changes if t > 6 * 3600]
        self.assertGreater(len(late), 30)
        self.assertEqual(set(late), {16, 40})

        self.cfg["sensors"]["disk"]["curve"] = [[42, 16], [50, 32], [52, 160]]
        changes, peak, _ = self.replay(12)
        self.assertEqual([c for c in changes if c[0] > 3 * 3600], [])
        self.assertLess(changes[-1][1], 32)
        self.assertLess(peak, 50)

    def test_slow_and_fast_disk_heating_then_return_to_idle(self):
        hour = 3600
        for name, heat, floor, limit in [
            ("slow", lambda t: max(0, min(12, (t / hour - 6) * 3)) if t < 14 * hour else 0, 96, 52),
            ("fast", lambda t: 20 if 6 * hour <= t < 14 * hour else 0, 160, 54),
            ("extreme", lambda t: 30 if 6 * hour <= t < 14 * hour else 0, 255, 57),
        ]:
            with self.subTest(name):
                changes, peak, _ = self.replay(24, heat)
                self.assertGreaterEqual(max(f for t, f in changes if 6 * hour < t < 14 * hour), floor)
                self.assertLess(peak, limit)
                self.assertEqual([c for c in changes if c[0] > 20 * hour], [])
                self.assertLess(changes[-1][1], 32)

    def test_disk_lost_at_idle_then_back(self):
        changes, _, _ = self.replay(12, read=lambda t, temp: None if 6 * 3600 <= t < 7 * 3600 else temp)
        self.assertIn((6 * 3600, 80), changes)
        self.assertEqual([f for t, f in changes if 6 * 3600 < t < 7 * 3600], [])
        self.assertLess(changes[-1][1], 32)

    def run_agent(self, start, stop, step=10):
        self.clock.monotonic.return_value = start

        def advance(_):
            self.clock.monotonic.return_value += step
            if self.clock.monotonic.return_value > stop:
                raise StopIteration

        self.clock.sleep.side_effect = advance
        with self.assertRaises(StopIteration):
            self.fans["cmd_agent"](self.cfg, None)

    def alerts(self):
        return [tuple(call.args[0][1:3]) for call in self.commands.Popen.call_args_list]

    def test_critical_alert_is_sent_once_per_incident(self):
        self.fans["READERS"]["cpu"] = lambda: {"0": 100 if self.clock.monotonic.return_value % 20 == 0 else 99}
        self.run_agent(0, 3590)
        self.assertEqual(self.alerts(), [("urgent", "ML350 cpu critical")])
        self.commands.run.assert_not_called()

    def test_critical_alert_is_not_repeated_after_restart_and_announces_shutdown(self):
        self.temps["disk"] = {"a": 60}
        self.run_agent(0, 60)
        self.run_agent(70, 200)
        self.assertEqual(self.alerts(), [("urgent", "ML350 disk critical"), ("urgent", "ML350 powering off")])

    def test_ilo_alert_waits_for_a_lasting_outage_and_reports_recovery(self):
        def ssh(cfg, commands):
            now = self.clock.monotonic.return_value
            if 300 <= now < 600 or 3000 <= now < 20000:
                raise RuntimeError("unreachable")

        self.ssh.side_effect = ssh
        self.run_agent(0, 2900)
        self.assertEqual(self.alerts(), [])
        self.run_agent(2910, 21000)
        self.assertEqual(self.alerts(), [("high", "ML350 fan control lost"), ("default", "ML350 fan control back")])

    def test_alert_failure_does_not_stop_cooling(self):
        self.commands.Popen.side_effect = FileNotFoundError()
        self.temps["disk"] = {"a": 60}
        self.run_agent(0, 120)
        self.assertEqual(self.pushes()[0], (20, 255))
        self.commands.run.assert_called_with(["systemctl", "poweroff"], check=False)

    def test_silent_ilo_reset_with_unchanged_demand(self):
        for now in (0, 10, 290, 300):
            self.update(now, 16)
        self.assertEqual(self.pushes(), [(20, 16), (20, 16)])
        self.assertEqual(self.ssh.call_args_list[0], self.ssh.call_args_list[1])

    def test_ilo_outage_then_recovery_during_peak(self):
        self.update(0, 16)
        self.ssh.side_effect = RuntimeError("unreachable")
        for now in range(10, 190, 10):
            self.update(now, 50 if now < 20 else 255)
        self.assertEqual(self.pushes(), [(20, 16), (4, 50), (20, 255), (20, 255)])
        self.ssh.side_effect = None
        self.update(190, 255)
        self.assertEqual(self.controller.applied, 255)
        self.assertEqual(self.ssh.call_args.args[1], self.fans["ilo_commands"](self.cfg, 255))
        self.assertEqual(self.controller.failures, 0)

    def test_full_retry_after_partial_write_and_slow_timeout(self):
        self.update(0, 16)

        def fail(cfg, cmds):
            self.clock.monotonic.return_value = 70
            raise RuntimeError("timeout at channel 2")

        self.ssh.side_effect = fail
        self.update(10, 80)
        self.ssh.side_effect = None
        self.update(71, 16)
        self.update(129, 16)
        self.assertEqual(len(self.pushes()), 2)
        self.update(130, 16)
        self.assertEqual(self.pushes(), [(20, 16), (4, 80), (20, 16)])

    def test_agent_restart_and_critical_shutdown_during_ssh_failures(self):
        self.temps["disk"] = {"a": 60}
        self.ssh.side_effect = RuntimeError("unreachable")
        self.clock.sleep.side_effect = StopIteration
        for now in (0, 60, 120):
            self.clock.monotonic.return_value = now
            with self.assertRaises(StopIteration):
                self.fans["cmd_agent"](self.cfg, None)
        self.commands.run.assert_called_once_with(["systemctl", "poweroff"], check=False)
        self.assertEqual(json.loads(self.state.read_text()), {"disk": {"a": [0, 120]}})

    def test_unwritable_state_keeps_cooling_and_shutdown_active(self):
        self.fans["CRITICAL_FILE"] = str(self.state / "missing" / "critical")
        self.temps["disk"] = {"a": 60}
        self.clock.monotonic.return_value = 0

        def advance(_):
            if self.clock.monotonic.return_value >= 120:
                raise StopIteration
            self.clock.monotonic.return_value += 10

        self.clock.sleep.side_effect = advance
        with self.assertRaises(StopIteration):
            self.fans["cmd_agent"](self.cfg, None)
        self.assertEqual(self.pushes(), [(20, 255)])
        self.commands.run.assert_called_once_with(["systemctl", "poweroff"], check=False)

    def test_failed_alarm_cleanup_is_retried(self):
        self.state.write_text('{"disk":{"0":[0,0]}}')
        self.clock.monotonic.return_value = 10
        self.clock.sleep.side_effect = [None, StopIteration]
        with patch("os.remove", side_effect=[PermissionError(), None]) as remove:
            with self.assertRaises(StopIteration):
                self.fans["cmd_agent"](self.cfg, None)
            self.assertEqual(remove.call_count, 2)
        self.assertEqual(self.pushes(), [(20, 16)])

    def test_interactive_ssh_session(self):
        # Only the local stand-in is on PATH. No network or iLO credentials are involved.
        ssh = self.state.parent / "ssh"
        ssh.write_text("""#!/bin/sh
printf '</>hpiLO->'
while read -r cmd; do
    case "$cmd" in
        exit) exit 0 ;;
        disconnect) exit 1 ;;
        stall) read -r ignored ;;
        reject) echo 'fan: unsupported.' ;;
    esac
    printf '</>hpiLO->'
done
""")
        ssh.chmod(0o700)
        cfg = {"ilo": {"ssh_key": "unused", "known_hosts": "unused", "user": "test",
                       "host": "test.invalid", "session_timeout": 1}}
        run = runpy.run_path(str(ROLE / "files/ml350-fans"))["ilo_run"]
        with patch.dict(os.environ, PATH=str(ssh.parent)):
            run(cfg, ["first", "second"])
            for command, message in [("disconnect", "ssh closed"), ("reject", "rejected"),
                                     ("stall", "timeout at 'stall'")]:
                with self.subTest(command=command), self.assertRaisesRegex(RuntimeError, message):
                    run(cfg, ["first", command])

    def test_edge_only_sends_cpu_setpoints(self):
        self.cfg["quiet"] = {}
        self.assertEqual(self.fans["ilo_commands"](self.cfg, None),
                         ["fan pid 1 sp -2000", "fan pid 2 sp -2000"])


if __name__ == "__main__":
    unittest.main()
