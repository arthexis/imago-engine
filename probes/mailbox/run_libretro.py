"""Run the mailbox fixture in a real, explicitly supplied libretro frontend."""
import argparse
import hashlib
import json
import subprocess
import time
from pathlib import Path

from probe import await_ack, build, publish


def run(frontend, core, output, timeout):
    frontend, core = Path(frontend).resolve(strict=True), Path(core).resolve(strict=True)
    output = Path(output).resolve()
    output.mkdir(mode=0o700)
    for name in ("saves", "states", "system", "config", "cores", "screenshots"):
        (output / name).mkdir()
    fixture = output / "Imago-Mailbox-Probe.mkxpz"
    digest = build(fixture)
    cfg = output / "retroarch.cfg"
    settings = {
        "savefile_directory": str(output / "saves"),
        "savestate_directory": str(output / "states"),
        "system_directory": str(output / "system"),
        "rgui_config_directory": str(output / "config"),
        "libretro_directory": str(output / "cores"),
        "screenshot_directory": str(output / "screenshots"),
        "video_driver": "gl",
        "video_fullscreen": "false",
        "video_vsync": "true",
        "audio_enable": "false",
        "config_save_on_exit": "false",
        "sort_savefiles_enable": "false",
        "sort_savefiles_by_content_enable": "false",
        "savefiles_in_content_dir": "false",
        "savestates_in_content_dir": "false",
        "savestate_auto_load": "false",
        "savestate_auto_save": "false",
    }
    if any('"' in v or "\n" in v for v in settings.values()):
        raise ValueError("unsupported config path")
    cfg.write_text("".join(f'{k} = "{v}"\n' for k, v in settings.items()))
    # Pinned core.cpp maps /Save to <save directory>/mkxp-z/Saves/<punycode title>.
    mailbox = output / "saves" / "mkxp-z" / "Saves" / "Imago Mailbox Probe".encode("punycode").decode("ascii") / "ImagoMailbox"
    result = {"fixture_sha256": digest, "core_sha256": hashlib.sha256(core.read_bytes()).hexdigest(),
              "mailbox": str(mailbox.relative_to(output)), "checks": [], "status": "failed"}
    started = time.monotonic()
    with (output / "runtime.log").open("wb") as log:
        process = subprocess.Popen([str(frontend), "--verbose", "--config", str(cfg),
                                    "-L", str(core), str(fixture)], cwd=output,
                                   stdout=log, stderr=subprocess.STDOUT)
        def expect(revision, door, status):
            ack = await_ack(mailbox, revision, door, status, timeout,
                            running=lambda: process.poll() is None)
            result["checks"].append({"ack": ack, "elapsed_s": round(time.monotonic() - started, 3)})
        try:
            expect(0, "closed", "ready")
            publish(mailbox, 1, "open")
            expect(1, "open", "applied")
            publish(mailbox, 3, "closed")
            expect(1, "open", "gap")
            publish(mailbox, 1, "closed")
            expect(1, "open", "conflict")
            publish(mailbox, 1, "open")
            expect(1, "open", "duplicate")
            publish(mailbox, 2, "closed")
            expect(2, "closed", "applied")
            publish(mailbox, 1, "open")
            expect(2, "closed", "stale")
            # Atomically publish malformed test data; never inject into other games.
            bad = mailbox / ".malformed-test"
            bad.write_bytes(b"invalid\n")
            bad.replace(mailbox / "command")
            expect(2, "closed", "invalid")
            result["status"] = "passed"
        except Exception as exc:
            result["error"] = str(exc)
            raise
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
            result["exit_code"] = process.returncode
            (output / "receipt.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frontend", required=True)
    parser.add_argument("--core", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--timeout", type=float, default=15)
    args = parser.parse_args()
    if not 0 < args.timeout <= 60:
        parser.error("timeout must be in (0, 60]")
    run(args.frontend, args.core, args.output, args.timeout)
