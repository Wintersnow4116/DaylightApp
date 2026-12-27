"""Test smoke-lane contracts with synthetic runner responses."""

from contextlib import redirect_stderr
import io
import json
import os
from pathlib import Path
from queue import Queue
import runpy
import subprocess
import sys
import tempfile
from threading import Thread
import unittest
from unittest.mock import Mock, patch

RUNNER_PATH = Path(__file__).resolve().parents[1] / "run_watch_smoke.py"
sys.path.insert(0, str(RUNNER_PATH.parent))
from run_watch_smoke import EvidenceError, Smoke, TEST_IDENTIFIER, TEST_METHOD, select_destination


A = "AAAAAAAA-AAAA-AAAA-AAAA-AAAAAAAAAAAA"
B = "BBBBBBBB-BBBB-BBBB-BBBB-BBBBBBBBBBBB"
WATCH_RUNTIME = "com.apple.CoreSimulator.SimRuntime.watchOS-"
WATCH_TYPE = "com.apple.CoreSimulator.SimDeviceType.Apple-Watch-SE"


def capability():
    runtimes = [
        {"identifier": WATCH_RUNTIME + number.replace(".", "-"), "version": number, "isAvailable": True}
        for number in ("27.0", "27.2")
    ]
    return {
        "status": "established", "test_target_configuration": {"verified": True},
        "toolchain": {"sdks": "Simulator - watchOS 27.0  -sdk watchsimulator27.0\n"},
        "common_eligible_watch_udids": [A, B], "verified_watch_udids": [B, A],
        "inventory": {"runtimes": runtimes, "available_watch_udids": [A, B], "devices": [
            {"runtime_identifier": runtime["identifier"],
             "device": {"udid": identifier, "name": "Apple Watch", "deviceTypeIdentifier": WATCH_TYPE,
                        "isAvailable": True, "state": "Shutdown"}}
            for identifier, runtime in zip((A, B), runtimes)]},
        "configuration": {identifier: {"verified": True, "application_settings": {
            "TARGET_DEVICE_IDENTIFIER": identifier, "TARGET_DEVICE_PLATFORM_NAME": "watchsimulator",
            "SDKROOT": "watchsimulator27.0"}} for identifier in (A, B)},
    }


def live_inventory(state):
    inventory = capability()["inventory"]
    return {"runtimes": inventory["runtimes"], "devices": {
        entry["runtime_identifier"]: [dict(entry["device"], state=state)] for entry in inventory["devices"]}}


def run_cli_fixture():
    runner_path, output_path, failure = sys.argv[1:]
    output = Path(output_path)
    write_bytes = Path.write_bytes
    replace = Path.replace
    dup2 = os.dup2
    stderr_fd = sys.stderr.fileno()
    booted = False

    def run_command(args, *, capture_output, timeout, check):
        nonlocal booted
        stdout, stderr, code = b"", b"", 0
        if args[:3] == ["xcrun", "simctl", "list"]:
            stdout = json.dumps(live_inventory("Booted" if booted else "Shutdown")).encode()
        elif args[:3] == ["xcrun", "simctl", "boot"]:
            booted = True
        elif "scripts/ci/probe_watch_simulator.py" in args:
            report = output / "capability" / "report.json"
            report.parent.mkdir()
            report.write_text(json.dumps(capability()), encoding="utf-8")
        elif "build-for-testing" in args:
            code, stderr = 70, b"build failed"
        elif "-version" not in args and args[0] != "xcodegen" and "bootstatus" not in args:
            raise AssertionError(f"Unexpected command: {args}")
        return subprocess.CompletedProcess(args, code, stdout, stderr)

    def write_log(path, data):
        if failure != "outcome" and path.name == "inventory_after.stdout.log":
            print("final inventory log failed", flush=True)
            raise OSError("cannot write inventory_after.stdout.log")
        return write_bytes(path, data)

    def publish_outcome(path, target):
        if failure == "outcome" and (output / "inventory_after.stdout.log").exists():
            print("final outcome publication failed", flush=True)
            raise OSError("cannot publish outcome.json")
        return replace(path, target)

    def redirect_descriptor(source, target):
        assert target == stderr_fd
        print("stderr redirection attempted", flush=True)
        if failure == "redirection":
            raise OSError("cannot redirect stderr")
        return dup2(source, target)

    print("ready", flush=True)
    if sys.stdin.readline() != "run\n":
        raise AssertionError("Parent did not release the child")
    sys.argv = [runner_path, "--output", output_path]
    try:
        with (patch("subprocess.run", side_effect=run_command),
              patch.object(Path, "write_bytes", write_log),
              patch.object(Path, "replace", publish_outcome),
              patch.object(os, "dup2", redirect_descriptor)):
            runpy.run_path(runner_path, run_name="__main__")
    except SystemExit as result:
        print(f"CLI returned {result.code}", flush=True)
        raise


class WatchSmokeTests(unittest.TestCase):
    def test_prefers_newest_runtime_only_among_verified_devices(self):
        report = capability()
        self.assertEqual(select_destination(report)["udid"], B)
        report["verified_watch_udids"] = [A]
        report["configuration"][B]["destination_issue"] = "destination_mismatch"
        self.assertEqual(select_destination(report)["udid"], A)

    def test_equal_runtime_prefers_lowest_uuid_in_either_order(self):
        report = capability()
        first, second = report["inventory"]["devices"]
        second["runtime_identifier"] = first["runtime_identifier"]
        for order in ([B, A], [A, B]):
            report["verified_watch_udids"] = order
            self.assertEqual(select_destination(report)["udid"], A)

    def test_unestablished_empty_and_contradictory_reports_fail_closed(self):
        for mutation in (
            lambda report: report.update(status="not_established"),
            lambda report: report.update(verified_watch_udids=[]),
            lambda report: report["configuration"][A].update(destination_issue="destination_unavailable"),
            lambda report: report["inventory"].update(available_watch_udids=[B]),
        ):
            report = capability()
            mutation(report)
            with self.assertRaises(EvidenceError):
                select_destination(report)

    def run_smoke(self, *, fail_on=None, result="Passed", test_code=0, test_output=b"", report=None,
                  reader_code=0, reader_output=None, pre_boot=None, post_boot=None, readiness_timeout=False,
                  build_code=64, final_inventory=None, failed_log=None, fail_outcome=False):
        calls = []
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "evidence"

            smoke = Smoke(output)
            write_bytes = Path.write_bytes
            replace = Path.replace

            def write_log(path, data):
                if path.name == failed_log:
                    raise OSError(f"cannot write {path.name}")
                return write_bytes(path, data)

            def publish_outcome(path, target):
                if fail_outcome and "final_inventory_complete" in smoke.outcome:
                    raise OSError("cannot publish outcome.json")
                return replace(path, target)

            def runner(args, *, capture_output, timeout, check):
                calls.append(args)
                if args == ["xcrun", "simctl", "list", "--json"]:
                    snapshots = {"inventory_pre_boot": pre_boot, "inventory_post_boot": post_boot}
                    name = next(reversed(smoke.outcome["commands"]))
                    if name == "inventory_after" and final_inventory is not None:
                        if isinstance(final_inventory, Exception):
                            raise final_inventory
                        code, raw = final_inventory
                        return subprocess.CompletedProcess(args, code, raw, b"final inventory stderr")
                    snapshot = snapshots.get(name)
                    if snapshot is None:
                        snapshot = live_inventory("Booted" if name == "inventory_post_boot" else "Shutdown")
                    return subprocess.CompletedProcess(args, 0, json.dumps(snapshot).encode(), b"")
                if "bootstatus" in args and readiness_timeout:
                    raise subprocess.TimeoutExpired(args, timeout, output=b"still starting")
                if "probe_watch_simulator.py" in " ".join(args) and fail_on != "configuration_gate":
                    folder = output / "capability"
                    folder.mkdir()
                    (folder / "report.json").write_text(json.dumps(report if report is not None else capability()))
                stages = {"build-for-testing": "build_for_testing", "bootstatus": "simulator_startup",
                          "boot": "simulator_boot",
                          "scripts/ci/probe_watch_simulator.py": "configuration_gate"}
                if any(token in args and phase == fail_on for token, phase in stages.items()):
                    code = build_code if fail_on == "build_for_testing" else 64
                    return subprocess.CompletedProcess(args, code, b"partial stdout\r\n", b"failure\xff")
                if "test-without-building" in args:
                    if result is not None:
                        (output / "WatchSmoke.xcresult").mkdir()
                    return subprocess.CompletedProcess(args, test_code, test_output, b"test stderr\xff")
                if "xcresulttool" in args:
                    nodes = {"testNodes": [{"nodeType": "Test Suite", "children": [
                        {"nodeType": "Test Case", "nodeIdentifier": f"DaylightWatchUITests/{TEST_METHOD}()",
                         "result": result}]}]}
                    stdout = json.dumps(nodes).encode() if reader_output is None else reader_output
                    stderr = b"xcresulttool: result read failed\r\n" if reader_code else b""
                    return subprocess.CompletedProcess(args, reader_code, stdout, stderr)
                return subprocess.CompletedProcess(args, 0, b"{}", b"")

            with (patch("run_watch_smoke.subprocess.run", side_effect=runner),
                  patch.object(Path, "write_bytes", write_log),
                  patch.object(Path, "replace", publish_outcome)):
                code = smoke.run()
            files = {path.name: path.read_bytes() for path in output.glob("*.log")}
            report_path = output / "capability/report.json"
            if report_path.exists():
                files["capability/report.json"] = report_path.read_bytes()
            files["outcome.json"] = (output / "outcome.json").read_bytes()
            outcome = smoke.outcome if fail_outcome else json.loads(files["outcome.json"])
            return code, outcome, files, calls

    def test_launches_exactly_one_serial_test_on_verified_device_and_preserves_evidence(self):
        code, outcome, files, calls = self.run_smoke(test_output=b"test stdout\r\n")
        self.assertEqual(code, 0)
        self.assertEqual(outcome["status"], "passed")
        self.assertTrue(outcome["final_inventory_complete"])
        self.assertEqual(json.loads(files["outcome.json"]), outcome)
        self.assertEqual(outcome["test_result"], "Passed")
        self.assertEqual(outcome["commands"]["test_execution"]["returncode"], 0)
        self.assertEqual(outcome["commands"]["test_results"]["returncode"], 0)
        self.assertEqual(outcome["selected_destination"]["udid"], B)
        tests = [call for call in calls if "test-without-building" in call]
        self.assertEqual(len(tests), 1)
        self.assertIn(f"-only-testing:{TEST_IDENTIFIER}", tests[0])
        self.assertIn(f"platform=watchOS Simulator,id={B}", tests[0])
        self.assertEqual(tests[0][tests[0].index("-parallel-testing-enabled") + 1], "NO")
        self.assertEqual([call for call in calls if "boot" in call], [["xcrun", "simctl", "boot", B]])
        self.assertEqual([call for call in calls if "bootstatus" in call], [["xcrun", "simctl", "bootstatus", B]])
        self.assertEqual(list(outcome["commands"]), [
            "xcode_version", "inventory_before", "project_generation", "configuration_gate",
            "inventory_pre_boot", "simulator_boot", "simulator_startup", "inventory_post_boot",
            "build_for_testing", "test_execution", "test_results", "inventory_after"])
        self.assertEqual(files["test_execution.stdout.log"], b"test stdout\r\n")
        self.assertEqual(files["test_execution.stderr.log"], b"test stderr\xff")
        self.assertEqual(calls[-1], ["xcrun", "simctl", "list", "--json"])

    def test_failed_prerequisites_prevent_test_execution_and_preserve_exit_code(self):
        for stage in ("configuration_gate", "build_for_testing", "simulator_boot", "simulator_startup"):
            with self.subTest(stage=stage):
                code, outcome, files, calls = self.run_smoke(fail_on=stage)
                self.assertEqual(code, 64)
                self.assertEqual(outcome["stage"], stage)
                self.assertEqual(files[f"{stage}.stderr.log"], b"failure\xff")
                self.assertFalse(any("test-without-building" in call for call in calls))
                if stage != "build_for_testing":
                    self.assertFalse(any("build-for-testing" in call for call in calls))
                self.assertIn("inventory_after.stdout.log", files)

    def test_build_exit_70_survives_either_final_inventory_log_write_failure(self):
        for stream, preserved in (("stdout", "stderr"), ("stderr", "stdout")):
            with self.subTest(stream=stream):
                filename = f"inventory_after.{stream}.log"
                code, outcome, files, calls = self.run_smoke(
                    fail_on="build_for_testing", build_code=70, failed_log=filename)
                self.assertEqual((code, outcome["exit_code"], outcome["status"], outcome["stage"]),
                                 (70, 70, "failed", "build_for_testing"))
                self.assertIn("returned non-zero exit status 70", outcome["error"])
                self.assertFalse(outcome["final_inventory_complete"])
                self.assertEqual(json.loads(files["outcome.json"]), outcome)
                self.assertEqual(outcome["diagnostic_errors"], [{
                    "stage": "inventory_after", "type": "OSError", "message": f"cannot write {filename}",
                    "path": filename, "arguments": calls[-1]}])
                self.assertEqual(calls[-1], ["xcrun", "simctl", "list", "--json"])
                self.assertNotIn(filename, files)
                self.assertIn(f"inventory_after.{preserved}.log", files)
                self.assertEqual(files["build_for_testing.stderr.log"], b"failure\xff")
                self.assertEqual(files["build_for_testing.stdout.log"], b"partial stdout\r\n")
                self.assertEqual(json.loads(files["capability/report.json"]), capability())

    def test_final_inventory_process_failures_are_recorded_without_masking_build_failure(self):
        args = ["xcrun", "simctl", "list", "--json"]
        for response, expected_code, error_type in (
            (FileNotFoundError("simctl unavailable"), 1, "FileNotFoundError"),
            (subprocess.TimeoutExpired(args, 30, output=b"partial", stderr=b"timed out"), 124, "TimeoutExpired"),
            ((72, b"partial"), 72, "CalledProcessError"),
            ((0, b"{}"), 0, "EvidenceError"),
            ((0, b'{"runtimes":'), 0, "JSONDecodeError"),
        ):
            with self.subTest(error_type=error_type):
                code, outcome, files, _ = self.run_smoke(
                    fail_on="build_for_testing", build_code=70, final_inventory=response)
                self.assertEqual((code, outcome["stage"]), (70, "build_for_testing"))
                self.assertFalse(outcome["final_inventory_complete"])
                self.assertEqual(outcome["commands"]["inventory_after"]["returncode"], expected_code)
                self.assertEqual(outcome["diagnostic_errors"][0]["type"], error_type)
                if expected_code == 124:
                    self.assertEqual(files["inventory_after.stdout.log"], b"partial")
                    self.assertEqual(files["inventory_after.stderr.log"], b"timed out")

    def test_final_inventory_decoder_recursion_error_preserves_build_failure(self):
        depth = sys.getrecursionlimit() + 1
        raw = b"[" * depth + b"0" + b"]" * depth
        decode = json.loads

        def reject_deep_inventory(data):
            if data == raw:
                raise RecursionError("final inventory exceeds decoder depth")
            return decode(data)

        # JSON decoders differ in when they enforce nesting limits. Exercise
        # the recursion error handler independently of the installed decoder.
        with patch("run_watch_smoke.json.loads", side_effect=reject_deep_inventory):
            code, outcome, files, _ = self.run_smoke(
                fail_on="build_for_testing", build_code=70, final_inventory=(0, raw))

        self.assertEqual((code, outcome["exit_code"], outcome["stage"], outcome["status"]),
                         (70, 70, "build_for_testing", "failed"))
        self.assertIn("exit status 70", outcome["error"])
        self.assertFalse(outcome["final_inventory_complete"])
        self.assertEqual(outcome["diagnostic_errors"], [{
            "stage": "inventory_after", "type": "RecursionError",
            "message": "final inventory exceeds decoder depth",
            "arguments": ["xcrun", "simctl", "list", "--json"],
        }])
        self.assertEqual(files["inventory_after.stdout.log"], raw)

    def test_verified_xctest_pass_with_incomplete_optional_inventory(self):
        code, outcome, files, _ = self.run_smoke(failed_log="inventory_after.stdout.log")
        self.assertEqual((code, outcome["stage"], outcome["status"], outcome["test_result"]),
                         (0, "complete", "passed", "Passed"))
        self.assertFalse(outcome["final_inventory_complete"])
        self.assertEqual(json.loads(files["outcome.json"]), outcome)

    def test_test_and_result_reader_failures_survive_final_diagnostic_failure(self):
        for test_code, reader_code, expected_stage in (
            (65, 73, "test_execution"), (0, 73, "test_result_verification"),
        ):
            with self.subTest(test_code=test_code):
                code, outcome, _, _ = self.run_smoke(
                    test_code=test_code, reader_code=reader_code, final_inventory=(72, b"partial"))
                self.assertEqual((code, outcome["stage"], outcome["status"]),
                                 (test_code or reader_code, expected_stage, "failed"))
                self.assertFalse(outcome["final_inventory_complete"])
                self.assertIn(f"exit status {test_code or reader_code}", outcome["error"])

    def test_final_outcome_write_failure_reports_primary_status_on_stderr(self):
        for fail_on, expected_code, expected_stage in (
            ("build_for_testing", 70, "build_for_testing"), (None, 1, "outcome_persistence"),
        ):
            with self.subTest(fail_on=fail_on), redirect_stderr(io.StringIO()) as stderr:
                code, outcome, files, _ = self.run_smoke(fail_on=fail_on, build_code=70, fail_outcome=True)
                self.assertEqual((code, outcome["stage"], outcome["status"]),
                                 (expected_code, expected_stage, "failed"))
                self.assertIn("cannot publish outcome.json", stderr.getvalue())
                self.assertIn(f"at {expected_stage} (exit {expected_code})", stderr.getvalue())
                self.assertEqual(json.loads(files["outcome.json"])["status"], "running")
                self.assertIn("inventory_after.stdout.log", files)
                if not fail_on:
                    self.assertEqual(outcome["test_result"], "Passed")

    def test_build_exit_70_survives_inventory_log_and_stderr_write_failures(self):
        broken_stderr = Mock()
        broken_stderr.write.side_effect = OSError("diagnostic stderr unavailable")
        with redirect_stderr(broken_stderr):
            code, outcome, files, _ = self.run_smoke(
                fail_on="build_for_testing", build_code=70, failed_log="inventory_after.stdout.log")

        self.assertEqual((code, outcome["exit_code"], outcome["status"], outcome["stage"]),
                         (70, 70, "failed", "build_for_testing"))
        self.assertIn("exit status 70", outcome["error"])
        self.assertFalse(outcome["final_inventory_complete"])
        inventory_error, reporting_error = outcome["diagnostic_errors"]
        self.assertEqual((inventory_error["stage"], inventory_error["path"]),
                         ("inventory_after", "inventory_after.stdout.log"))
        self.assertEqual(reporting_error, {
            "stage": "stderr_reporting", "related_stage": "inventory_after",
            "type": "OSError", "message": "diagnostic stderr unavailable",
        })
        self.assertEqual(json.loads(files["outcome.json"]), outcome)
        self.assertIn("inventory_after.stderr.log", files)
        self.assertEqual(files["build_for_testing.stderr.log"], b"failure\xff")
        self.assertEqual(broken_stderr.write.call_count, 1)

    def test_outcome_persistence_and_stderr_failures_preserve_the_exit_policy(self):
        for build_failure, expected_code, expected_stage in (
            (True, 70, "build_for_testing"), (False, 1, "outcome_persistence"),
        ):
            with self.subTest(build_failure=build_failure):
                broken_stderr = Mock()
                broken_stderr.write.side_effect = OSError("diagnostic stderr unavailable")
                with redirect_stderr(broken_stderr):
                    code, outcome, files, _ = self.run_smoke(
                        fail_on="build_for_testing" if build_failure else None, build_code=70, fail_outcome=True)
                self.assertEqual((code, outcome["exit_code"], outcome["status"], outcome["stage"]),
                                 (expected_code, expected_code, "failed", expected_stage))
                self.assertEqual(json.loads(files["outcome.json"])["status"], "running")
                self.assertEqual([error["stage"] for error in outcome["diagnostic_errors"]],
                                 ["outcome_persistence", "stderr_reporting", "stderr_reporting"])
                self.assertTrue(all(error["related_stage"] == "outcome_persistence"
                                    for error in outcome["diagnostic_errors"][1:]))
                self.assertIn(f"(exit {expected_code})", broken_stderr.write.call_args.args[0])
                self.assertEqual(broken_stderr.write.call_count, 2)
                if build_failure:
                    self.assertIn("exit status 70", outcome["error"])
                else:
                    self.assertEqual(outcome["test_result"], "Passed")
                    self.assertIn("cannot publish outcome.json", outcome["error"])

    def test_inventory_write_error_is_reported_on_working_stderr(self):
        with redirect_stderr(io.StringIO()) as stderr:
            code, outcome, _, _ = self.run_smoke(
                fail_on="build_for_testing", build_code=70, failed_log="inventory_after.stdout.log")
        self.assertEqual(code, 70)
        self.assertIn("Watch smoke diagnostics (inventory_after): OSError:", stderr.getvalue())
        self.assertIn("cannot write inventory_after.stdout.log", stderr.getvalue())
        self.assertEqual([error["stage"] for error in outcome["diagnostic_errors"]], ["inventory_after"])

    def test_final_stdout_failure_cannot_replace_primary_exit_code(self):
        broken_stdout = Mock()
        broken_stdout.write.side_effect = OSError("status stdout unavailable")
        with patch("sys.stdout", broken_stdout):
            code, outcome, _, _ = self.run_smoke(fail_on="build_for_testing", build_code=70)
        self.assertEqual((code, outcome["exit_code"], outcome["stage"]), (70, 70, "build_for_testing"))
        broken_stdout.write.assert_called_once_with("Watch smoke failed at build_for_testing")

    def test_cli_preserves_exit_70_with_broken_stderr_pipe(self):
        for failure in ("inventory", "outcome", "redirection"):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as directory:
                output = Path(directory) / "evidence"
                args = [
                    sys.executable, "-B", "-c", "from test_run_watch_smoke import run_cli_fixture; run_cli_fixture()",
                    str(RUNNER_PATH), str(output), failure,
                ]
                with subprocess.Popen(args, cwd=Path(__file__).parent, stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
                    ready = Queue()
                    reader = Thread(target=lambda: ready.put(process.stdout.readline()), daemon=True)
                    reader.start()
                    try:
                        self.assertEqual(ready.get(timeout=15).strip(), b"ready")
                        process.stderr.close()
                        process.stderr = None
                        stdout, _ = process.communicate(input=b"run\n", timeout=15)
                    finally:
                        if process.poll() is None:
                            process.kill()
                            process.wait(timeout=5)
                        reader.join(timeout=5)

                self.assertIn(b"CLI returned 70", stdout)
                self.assertEqual(process.returncode, 70, stdout)
                self.assertIn(b"stderr redirection attempted", stdout)
                self.assertEqual((output / "build_for_testing.stderr.log").read_bytes(), b"build failed")
                outcome = json.loads((output / "outcome.json").read_bytes())
                if failure == "outcome":
                    self.assertIn(b"final outcome publication failed", stdout)
                    self.assertEqual(outcome["status"], "running")
                else:
                    self.assertIn(b"final inventory log failed", stdout)
                    self.assertEqual((outcome["stage"], outcome["exit_code"]), ("build_for_testing", 70))
                    self.assertFalse(outcome["final_inventory_complete"])
                    expected_errors = ["inventory_after", "stderr_reporting"]
                    if failure == "redirection":
                        expected_errors.append("stderr_redirection")
                    self.assertEqual([error["stage"] for error in outcome["diagnostic_errors"]], expected_errors)

    def test_log_failures_cannot_mask_build_or_test_command_exit_codes(self):
        for filename, fail_on, test_code, reader_code, expected_code in (
            ("build_for_testing.stderr.log", "build_for_testing", 0, 0, 70),
            ("test_execution.stdout.log", None, 65, 0, 65),
            ("test_results.stderr.log", None, 65, 73, 65),
            ("test_results.stderr.log", None, 0, 73, 73),
        ):
            with self.subTest(filename=filename, expected_code=expected_code):
                code, outcome, _, _ = self.run_smoke(
                    fail_on=fail_on, build_code=70, test_code=test_code, reader_code=reader_code, failed_log=filename)
                self.assertEqual((code, outcome["status"]), (expected_code, "failed"))
                self.assertTrue(outcome["final_inventory_complete"])
                self.assertEqual(outcome["diagnostic_errors"][0]["path"], filename)

    def test_booted_device_only_waits_for_readiness(self):
        code, _, _, calls = self.run_smoke(pre_boot=live_inventory("Booted"))
        self.assertEqual(code, 0)
        self.assertFalse(any("boot" in call for call in calls))
        self.assertEqual([call for call in calls if "bootstatus" in call], [["xcrun", "simctl", "bootstatus", B]])

    def test_readiness_timeout_preserves_partial_evidence_and_prevents_build(self):
        code, outcome, files, calls = self.run_smoke(readiness_timeout=True)
        self.assertEqual((code, outcome["stage"]), (124, "simulator_startup"))
        self.assertEqual(files["simulator_startup.stdout.log"], b"still starting")
        self.assertIn("execution_error", outcome["commands"]["simulator_startup"])
        self.assertFalse(any("build-for-testing" in call for call in calls))
        self.assertIn("inventory_after.stdout.log", files)

    def test_live_availability_and_identity_failures_prevent_build_without_reselection(self):
        runtime_id = WATCH_RUNTIME + "27-2"
        for phase in ("pre_boot", "post_boot"):
            for issue in ("missing runtime", "unavailable runtime", "missing device", "unavailable device",
                          "changed name", "changed type", "changed runtime", "unexpected state"):
                with self.subTest(phase=phase, issue=issue):
                    snapshot = live_inventory("Shutdown" if phase == "pre_boot" else "Booted")
                    device = snapshot["devices"][runtime_id][0]
                    if issue == "missing runtime":
                        snapshot["runtimes"].pop()
                    elif issue == "unavailable runtime":
                        snapshot["runtimes"][-1]["isAvailable"] = False
                    elif issue == "missing device":
                        snapshot["devices"][runtime_id].clear()
                    elif issue == "unavailable device":
                        device.update(isAvailable=False, availabilityError="runtime profile not found")
                    elif issue == "changed name":
                        device["name"] = "Different Watch"
                    elif issue == "changed type":
                        device["deviceTypeIdentifier"] = WATCH_TYPE + "-Other"
                    elif issue == "changed runtime":
                        snapshot["devices"][WATCH_RUNTIME + "27-0"].append(snapshot["devices"][runtime_id].pop())
                    else:
                        device["state"] = "Shutting Down"
                    code, outcome, files, calls = self.run_smoke(**{phase: snapshot})
                    stage = "inventory_" + phase
                    self.assertEqual((code, outcome["stage"]), (1, stage))
                    self.assertEqual(outcome["selected_destination"]["udid"], B)
                    self.assertEqual(json.loads(files[stage + ".stdout.log"]), snapshot)
                    if issue == "unavailable device":
                        self.assertIn("runtime profile not found", outcome["error"])
                    self.assertFalse(any("build-for-testing" in call or "test-without-building" in call
                                         for call in calls))
                    if phase == "pre_boot":
                        self.assertFalse(any("boot" in call or "bootstatus" in call for call in calls))
                    self.assertIn("inventory_after.stdout.log", files)

    def test_empty_verified_list_stops_before_build_or_boot(self):
        report = capability()
        report["verified_watch_udids"] = []
        code, outcome, _, calls = self.run_smoke(report=report)
        self.assertEqual(code, 1)
        self.assertEqual(outcome["stage"], "destination_selection")
        self.assertIn("No verified Watch simulator", outcome["error"])
        self.assertFalse(any("build-for-testing" in call or "bootstatus" in call for call in calls))

    def test_runner_launch_assertion_and_skipped_results_are_distinct(self):
        for result, code, logs, stage in (
            (None, 65, b"Failed to launch the test runner", "test_runner_launch"),
            ("Failed", 65, b"XCTAssertEqual failed", "xctest_assertion"),
            ("Skipped", 0, b"", "test_result_verification"),
            (None, 0, b"", "test_result_verification"),
        ):
            with self.subTest(stage=stage, result=result):
                returned, outcome, _, _ = self.run_smoke(result=result, test_code=code, test_output=logs)
                self.assertEqual(returned, code or 1)
                self.assertEqual(outcome["stage"], stage)
                self.assertEqual(outcome["status"], "failed")

    def test_failed_result_reader_cannot_use_passing_json_as_evidence(self):
        code, outcome, files, _ = self.run_smoke(reader_code=1)
        self.assertEqual(code, 1)
        self.assertEqual(outcome["status"], "failed")
        self.assertEqual(outcome["stage"], "test_result_verification")
        self.assertNotIn("test_result", outcome)
        self.assertEqual(outcome["commands"]["test_execution"]["returncode"], 0)
        self.assertEqual(outcome["commands"]["test_results"]["returncode"], 1)
        self.assertIn("xcresulttool exited with status 1", outcome["result_error"])
        nodes = json.loads(files["test_results.stdout.log"])["testNodes"]
        self.assertEqual(nodes[0]["children"][0]["result"], "Passed")
        self.assertEqual(files["test_results.stderr.log"], b"xcresulttool: result read failed\r\n")

    def test_execution_exit_code_remains_primary_even_if_reader_passes_or_fails(self):
        for reader_code in (0, 1):
            with self.subTest(reader_code=reader_code):
                code, outcome, _, _ = self.run_smoke(test_code=65, reader_code=reader_code)
                self.assertEqual(code, 65)
                self.assertEqual(outcome["status"], "failed")
                self.assertEqual(outcome["stage"], "test_execution")
                self.assertEqual(outcome["commands"]["test_execution"]["returncode"], 65)
                self.assertEqual(outcome["commands"]["test_results"]["returncode"], reader_code)
                if reader_code:
                    self.assertIn("xcresulttool exited with status 1", outcome["result_error"])
                    self.assertNotIn("test_result", outcome)
                else:
                    self.assertEqual(outcome["test_result"], "Passed")

    def test_unreadable_empty_unexpected_and_duplicate_results_fail_closed(self):
        case = {"nodeType": "Test Case", "nodeIdentifier": f"DaylightWatchUITests/{TEST_METHOD}()",
                "result": "Passed"}
        for stdout in (b"{malformed", b'{"testNodes": null}', b'{"testNodes": []}',
                       json.dumps({"testNodes": [{**case, "nodeIdentifier": "OtherTests/testUnexpected()"}]}).encode(),
                       json.dumps({"testNodes": [case, case]}).encode()):
            with self.subTest(stdout=stdout):
                code, outcome, files, _ = self.run_smoke(reader_output=stdout)
                self.assertEqual(code, 1)
                self.assertEqual(outcome["status"], "failed")
                self.assertEqual(outcome["stage"], "test_result_verification")
                self.assertNotIn("test_result", outcome)
                self.assertEqual(outcome["commands"]["test_results"]["returncode"], 0)
                self.assertEqual(files["test_results.stdout.log"], stdout)

    def test_runner_launch_failure_is_preserved_when_result_reader_also_fails(self):
        code, outcome, _, _ = self.run_smoke(
            test_code=65, reader_code=1, test_output=b"Failed to launch the test runner")
        self.assertEqual(code, 65)
        self.assertEqual(outcome["stage"], "test_runner_launch")
        self.assertIn("xcresulttool exited with status 1", outcome["result_error"])
