"""Run one Watch UI smoke test using configuration evidence from this runner."""

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from probe_watch_simulator import EvidenceError, SCHEMES, inventory, uuid


TEST_METHOD = "testInitialLaunchShowsDefaultProgress"
TEST_IDENTIFIER = f"{SCHEMES[1]}/{SCHEMES[1]}/{TEST_METHOD}"


def version(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d+\.\d+(?:\.\d+)?", value):
        raise EvidenceError(f"Invalid version: {value!r}")
    return tuple(int(part) for part in (value.split(".") + ["0"])[:3])


def select_destination(report):
    if report["status"] != "established" or report["test_target_configuration"]["verified"] is not True:
        raise EvidenceError("Watch configuration gate is not established")
    sdk_versions = {version(value) for value in re.findall(
        r"-sdk watchsimulator(\d+(?:\.\d+)+)\s*$", report["toolchain"]["sdks"], re.MULTILINE)}
    runtimes = {runtime["identifier"]: runtime for runtime in report["inventory"]["runtimes"]}
    devices = {entry["device"]["udid"]: entry for entry in report["inventory"]["devices"]}
    candidates = []
    for value in report["verified_watch_udids"]:
        identifier = uuid(value)
        evidence = report["configuration"][identifier]
        settings = evidence["application_settings"]
        entry = devices[identifier]
        runtime = runtimes[entry["runtime_identifier"]]
        if (identifier not in report["common_eligible_watch_udids"]
                or identifier not in report["inventory"]["available_watch_udids"]
                or evidence["verified"] is not True or "destination_issue" in evidence
                or uuid(settings["TARGET_DEVICE_IDENTIFIER"]) != identifier
                or settings["TARGET_DEVICE_PLATFORM_NAME"] != "watchsimulator"
                or entry["device"]["isAvailable"] is not True or runtime["isAvailable"] is not True):
            raise EvidenceError(f"Inconsistent Watch destination evidence for {identifier}")
        runtime_version = version(runtime["version"])
        candidates.append({
            "udid": identifier, "name": entry["device"]["name"], "runtime": runtime["identifier"],
            "device_type": entry["device"]["deviceTypeIdentifier"],
            "runtime_version": runtime["version"], "sdk_runtime_match": runtime_version in sdk_versions,
            "sdk": settings["SDKROOT"],
        })
    if not candidates:
        raise EvidenceError("No verified Watch simulator destination")
    # SDK and runtime minor versions need not match. CI must still build and run the test.
    return min(candidates, key=lambda item: (
        tuple(-n for n in version(item["runtime_version"])), not item["sdk_runtime_match"], item["udid"]))


def test_cases(nodes):
    if not isinstance(nodes, list):
        raise EvidenceError("Expected a list of test nodes")
    for node in nodes:
        if not isinstance(node, dict):
            raise EvidenceError("Expected a test node object")
        if node.get("nodeType") == "Test Case":
            yield node
        yield from test_cases(node.get("children", []))


class Smoke:
    def __init__(self, output, *, cli=False):
        self.output = output
        self.cli = cli
        self.outcome = {"stage": "setup", "status": "running", "commands": {}}

    def save(self):
        temporary = self.output / "outcome.json.tmp"
        temporary.write_text(json.dumps(self.outcome, indent=2) + "\n", encoding="utf-8")
        temporary.replace(self.output / "outcome.json")

    def diagnostic_error(self, stage, error_type, message, **details):
        errors = self.outcome.setdefault("diagnostic_errors", [])
        errors.append({"stage": stage, "type": error_type, "message": message, **details})
        self.report(stage, f"Watch smoke diagnostics ({stage}): {error_type}: {message}")

    def report(self, stage, message, *, stream="stderr"):
        output = getattr(sys, stream)
        try:
            if output is None:
                raise OSError(f"{stream} is unavailable")
            print(message, file=output, flush=True)
        except OSError as error:
            errors = self.outcome.setdefault("diagnostic_errors", [])
            errors.append({
                "stage": f"{stream}_reporting", "related_stage": stage,
                "type": type(error).__name__, "message": str(error),
            })
            if self.cli and output is not None and output is getattr(sys, f"__{stream}__", None):
                try:
                    # Drain any pending bytes harmlessly when Python flushes the stream at shutdown.
                    with open(os.devnull, "wb", buffering=0) as sink:
                        os.dup2(sink.fileno(), output.fileno())
                except (OSError, ValueError) as redirect_error:
                    errors.append({
                        "stage": f"{stream}_redirection", "related_stage": stage,
                        "type": type(redirect_error).__name__, "message": str(redirect_error),
                    })
                    # This CLI owns its standard streams. Removing the broken stream
                    # from sys prevents Python from flushing it during finalization.
                    setattr(sys, stream, None)
                    setattr(sys, f"__{stream}__", None)

    def save_checkpoint(self, stage, record):
        try:
            self.save()
        except OSError as error:
            record["evidence_incomplete"] = True
            self.diagnostic_error(stage, type(error).__name__, str(error), path="outcome.json",
                                  arguments=record["arguments"])

    def run_command(self, name, args, timeout, *, checkpoint=True):
        record = {"arguments": args, "timeout_seconds": timeout}
        self.outcome["commands"][name] = record
        if checkpoint:
            self.save_checkpoint(name, record)
        stdout = stderr = b""
        try:
            result = subprocess.run(args, capture_output=True, timeout=timeout, check=False)
            stdout, stderr = result.stdout, result.stderr
            record["returncode"] = result.returncode
        except subprocess.TimeoutExpired as error:
            stdout, stderr = error.stdout or b"", error.stderr or b""
            record.update(returncode=124, execution_error=str(error), execution_error_type=type(error).__name__)
        except OSError as error:
            record.update(returncode=1, execution_error=str(error), execution_error_type=type(error).__name__)
        for stream, data in (("stdout", stdout), ("stderr", stderr)):
            path = self.output / f"{name}.{stream}.log"
            try:
                path.write_bytes(data)
            except OSError as error:
                record["evidence_incomplete"] = True
                self.diagnostic_error(name, type(error).__name__, str(error), path=path.name, arguments=args)
        if checkpoint:
            self.save_checkpoint(name, record)
        return record["returncode"], stdout, stderr

    def require(self, stage, args, timeout):
        self.outcome["stage"] = stage
        code, stdout, _ = self.run_command(stage, args, timeout)
        if code:
            raise subprocess.CalledProcessError(code, args)
        self.require_command_evidence(stage)
        return stdout

    def require_command_evidence(self, name):
        if self.outcome["commands"][name].get("evidence_incomplete"):
            raise EvidenceError(f"Could not preserve {name} command evidence")

    def collect_final_inventory(self):
        name = "inventory_after"
        args = ["xcrun", "simctl", "list", "--json"]
        code, raw, _ = self.run_command(name, args, 30, checkpoint=False)
        record = self.outcome["commands"][name]
        if code:
            self.diagnostic_error(name, record.get("execution_error_type", "CalledProcessError"),
                                  record.get("execution_error", f"simctl exited with status {code}"),
                                  arguments=args, returncode=code)
            return False
        try:
            payload = json.loads(raw)
            inventory(payload, payload)
        except (ValueError, RecursionError) as error:
            self.diagnostic_error(name, type(error).__name__, str(error), arguments=args)
            return False
        return not record.get("evidence_incomplete", False)

    def live_device_state(self, stage, selected):
        raw = json.loads(self.require(stage, ["xcrun", "simctl", "list", "--json"], 30))
        snapshot = inventory(raw, raw)
        udid = selected["udid"]
        entry = next((e for e in snapshot["devices"] if e["device"]["udid"] == udid), None)
        if entry is None:
            raise EvidenceError(f"Selected Watch {udid} is absent from live Watch inventory")
        device = entry["device"]
        runtime = next((r for r in snapshot["runtimes"] if r["identifier"] == selected["runtime"]), {})
        if udid not in snapshot["available_watch_udids"]:
            reason = device.get("availabilityError") or runtime.get("availabilityError") or "device or runtime unavailable"
            raise EvidenceError(f"Selected Watch {udid} on {selected['runtime']}: {reason}")
        if (entry["runtime_identifier"] != selected["runtime"] or runtime.get("version") != selected["runtime_version"]
                or device["deviceTypeIdentifier"] != selected["device_type"] or device["name"] != selected["name"]):
            raise EvidenceError(f"Selected Watch {udid} no longer matches its verified device or runtime")
        return device["state"]

    def execute(self):
        project = "DaylightApp.xcodeproj"
        self.require("xcode_version", ["xcodebuild", "-version"], 30)
        self.require("inventory_before", ["xcrun", "simctl", "list", "--json"], 30)
        self.require("project_generation", ["xcodegen", "generate", "--spec", "project.yml"], 120)
        self.require("configuration_gate", [sys.executable, "-B", "scripts/ci/probe_watch_simulator.py",
                     "--project", project, "--output", str(self.output / "capability")], 1080)
        self.outcome["stage"] = "destination_selection"
        report = json.loads((self.output / "capability/report.json").read_bytes())
        self.outcome["selected_destination"] = selected = select_destination(report)
        udid = selected["udid"]
        self.save()

        state = self.live_device_state("inventory_pre_boot", selected)
        if state == "Shutdown":
            self.require("simulator_boot", ["xcrun", "simctl", "boot", udid], 60)
        elif state != "Booted":
            raise EvidenceError(f"Unexpected pre-boot state for {udid}: {state}")
        self.require("simulator_startup", ["xcrun", "simctl", "bootstatus", udid], 180)
        state = self.live_device_state("inventory_post_boot", selected)
        if state != "Booted":
            raise EvidenceError(f"Expected {udid} to be Booted after readiness, found {state}")

        base = ["xcodebuild", "-project", project, "-scheme", SCHEMES[1], "-configuration", "Debug",
                "-sdk", "watchsimulator", "-destination", f"platform=watchOS Simulator,id={udid}",
                "-destination-timeout", "60", "-derivedDataPath", str(self.output / "DerivedData")]
        self.require("build_for_testing", base + ["CODE_SIGNING_ALLOWED=NO", "build-for-testing"], 600)
        bundle = self.output / "WatchSmoke.xcresult"
        self.outcome["stage"] = "test_execution"
        code, stdout, stderr = self.run_command("test_execution", base + [
            "-parallel-testing-enabled", "NO", "-maximum-concurrent-test-simulator-destinations", "1",
            "-test-timeouts-enabled", "YES", "-default-test-execution-time-allowance", "120",
            "-maximum-test-execution-time-allowance", "120", "-resultBundlePath", str(bundle),
            f"-only-testing:{TEST_IDENTIFIER}", "CODE_SIGNING_ALLOWED=NO", "test-without-building"], 300)
        result = []
        reader_code = None
        try:
            bundle_exists = bundle.is_dir()
        except OSError as error:
            self.diagnostic_error("test_result_verification", type(error).__name__, str(error), path=str(bundle))
            bundle_exists = False
        if bundle_exists:
            reader_code, raw, _ = self.run_command("test_results", [
                "xcrun", "xcresulttool", "get", "test-results", "tests", "--path", str(bundle)], 30)
            if reader_code:
                self.outcome["result_error"] = f"xcresulttool exited with status {reader_code}"
            else:
                try:
                    result = list(test_cases(json.loads(raw)["testNodes"]))
                except (ValueError, KeyError, TypeError, RecursionError):
                    self.outcome["result_error"] = "Could not read test cases from the result bundle"
        else:
            self.outcome["result_error"] = "WatchSmoke.xcresult was not produced"
        expected = [node for node in result if node.get("nodeIdentifier")
                    in (f"{SCHEMES[1]}/{TEST_METHOD}", f"{SCHEMES[1]}/{TEST_METHOD}()")]
        if len(result) == len(expected) == 1:
            self.outcome["test_result"] = expected[0].get("result")
        stage = "test_result_verification"
        logs = stdout + b"\n" + stderr
        if re.search(rb"failed to (?:boot|start) (?:the )?simulator", logs, re.IGNORECASE):
            stage = "simulator_startup"
        elif re.search(rb"(?:failed|unable) to launch (?:the )?test runner|test runner failed to launch",
                       logs, re.IGNORECASE):
            stage = "test_runner_launch"
        elif (code or self.outcome.get("test_result") == "Failed") and re.search(
                rb"XCT(?:Assert\w*|Fail) failed", logs):
            stage = "xctest_assertion"
        elif self.outcome.get("test_result") == "Failed":
            stage = "xctest_failure"
        elif code:
            stage = "test_execution" if bundle_exists else "test_runner_launch_or_pretest"
        self.outcome["stage"] = stage
        if code:
            raise subprocess.CalledProcessError(code, ["xcodebuild", "test-without-building"])
        if reader_code:
            raise subprocess.CalledProcessError(reader_code, ["xcresulttool", "get", "test-results", "tests"])
        if stage in ("simulator_startup", "test_runner_launch"):
            raise EvidenceError("Xcode reported a startup or runner launch failure")
        if self.outcome.get("test_result") != "Passed":
            raise EvidenceError("The result bundle did not verify that exactly the requested test passed")
        self.require_command_evidence("test_execution")
        self.require_command_evidence("test_results")

    def run(self):
        try:
            self.output.mkdir(parents=True, exist_ok=False)
        except OSError as error:
            self.report("setup", f"Watch smoke failed at setup: {error}")
            return 1
        try:
            self.execute()
            self.outcome.update(stage="complete", status="passed", exit_code=0)
        except (EvidenceError, OSError, KeyError, TypeError, ValueError, subprocess.CalledProcessError) as error:
            self.outcome.update(status="failed", error=str(error), exit_code=getattr(error, "returncode", 1))
        self.outcome["final_inventory_complete"] = self.collect_final_inventory()
        try:
            self.save()
        except OSError as error:
            self.diagnostic_error("outcome_persistence", type(error).__name__, str(error), path="outcome.json")
            if self.outcome["exit_code"] == 0:
                self.outcome.update(stage="outcome_persistence", status="failed", exit_code=1, error=str(error))
            self.report("outcome_persistence",
                        f"Authoritative outcome at {self.outcome['stage']} (exit {self.outcome['exit_code']}): "
                        f"{self.outcome['error']}")
        self.report(self.outcome["stage"], f"Watch smoke {self.outcome['status']} at {self.outcome['stage']}",
                    stream="stdout")
        return self.outcome["exit_code"]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    return Smoke(parser.parse_args(argv).output, cli=True).run()


if __name__ == "__main__":
    raise SystemExit(main())
