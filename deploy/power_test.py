"""Compare kernel undervoltage reports across two boots, without changing settings."""
import argparse
import json
from pathlib import Path
import re
import subprocess

WINDOW = 180


def measure(log, uptime):
    stamps = re.findall(r"^\[\s*(\d+\.\d+)\]", log, re.M)
    if not stamps or float(stamps[0]) > 5:
        raise ValueError("Kerneljournal ab Start fehlt")
    if uptime < WINDOW:
        raise ValueError("Bitte mindestens 180 Sekunden nach Systemstart warten")
    start = None
    count = later = 0
    seconds = 0.0
    for stamp, event in re.findall(
            r"^\[\s*(\d+\.\d+)\].*?(Undervoltage detected|Voltage normalised)", log, re.M):
        t = float(stamp)
        if event.startswith("Under"):
            if start is None:
                start = t
                if t < WINDOW:
                    count += 1
                else:
                    later += 1
        elif start is None:
            raise ValueError("Unvollständiges Ereignis im Kerneljournal")
        else:
            seconds += max(0, min(t, WINDOW) - start)
            start = None
    if start is not None:
        seconds += max(0, WINDOW - start)
    return dict(boot_events=count, boot_seconds=round(seconds, 2),
                later_events=later, open_event=start is not None)


def compare(old, new):
    if old["boot"] == new["boot"]:
        raise ValueError("Beide Messungen stammen vom selben Systemstart")
    if old["limit"] != new["limit"]:
        raise ValueError("Unterschiedliche CPU-Limits")
    return round(new["boot_seconds"] - old["boot_seconds"], 2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cable", choices=["long", "short"])
    cable = parser.parse_args().cable
    folder = Path.home() / ".local/state/music-screen-api"
    folder.mkdir(parents=True, exist_ok=True)
    uptime = float(Path("/proc/uptime").read_text().split()[0])
    log = subprocess.check_output(
        ["sudo", "journalctl", "-k", "-b", "-o", "short-monotonic", "--no-pager"], text=True)
    data = measure(log, uptime)
    data.update(boot=Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
                limit=int(Path("/sys/devices/system/cpu/cpufreq/policy0/scaling_max_freq").read_text()),
                uptime_s=int(uptime),
                power=subprocess.check_output(["vcgencmd", "get_throttled"], text=True).strip())
    print(cable, data)
    if cable == "short":
        old = json.loads((folder / "power-long.json").read_text())
        delta = compare(old, data)
        print("long", old)
        print(f"Unterspannung in den ersten {WINDOW} s (kurz minus lang) {delta:+.2f} s")
    path = folder / f"power-{cable}.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n")
    tmp.replace(path)
    print("Gespeichert", path)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as error:
        raise SystemExit(str(error))
