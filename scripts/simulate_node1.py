#!/usr/bin/env python3
"""Interactive Field Node 1 simulator for testing Pos Jaga backend without ESP32 hardware."""

import argparse
from dataclasses import dataclass
import os
import random
import sys
import threading
import time
from typing import Optional

import requests

CMD_NAMES = {
    0: "AUTO",
    1: "FORCE_PUMP_ON",
    2: "FORCE_PUMP_OFF",
    3: "TEST_SIREN",
}


@dataclass(frozen=True)
class ScenarioConfig:
    name: str
    temp_c: float
    humidity: float
    soil_raw: int
    soil_pct: int
    bat_volt: float
    fire_alert: bool


SCENARIOS = {
    "1": ScenarioConfig(
        name="NORMAL",
        temp_c=27.5,
        humidity=68.0,
        soil_raw=1450,
        soil_pct=65,
        bat_volt=12.15,
        fire_alert=False,
    ),
    "2": ScenarioConfig(
        name="PRE_FIRE_KERING",
        temp_c=39.2,
        humidity=32.0,
        soil_raw=3350,
        soil_pct=15,
        bat_volt=11.65,
        fire_alert=True,
    ),
    "3": ScenarioConfig(
        name="KEBAKARAN",
        temp_c=47.8,
        humidity=22.0,
        soil_raw=3720,
        soil_pct=8,
        bat_volt=11.40,
        fire_alert=True,
    ),
    "4": ScenarioConfig(
        name="BATERAI_LEMAH",
        temp_c=29.0,
        humidity=60.0,
        soil_raw=1800,
        soil_pct=55,
        bat_volt=9.25,
        fire_alert=False,
    ),
}


class Node1Simulator:
    def __init__(self, base_url: str, node_id: int, interval: float, initial_scenario: str) -> None:
        self.telemetry_url = f"{base_url.rstrip('/')}/api/telemetry"
        self.node_id = node_id
        self.interval = interval
        self.scenario_key = initial_scenario
        self.packet_id = 1
        self.override_mode = "AUTO"  # AUTO | FORCE_ON | FORCE_OFF
        self.pump_on = False
        self.stop_event = threading.Event()
        self.state_lock = threading.Lock()

    def apply_downlink(self, pending_cmd: Optional[dict]) -> None:
        if not pending_cmd:
            return
        cmd = int(pending_cmd.get("cmd", 0))
        thresh = float(pending_cmd.get("temp_thresh", 0.0))
        label = CMD_NAMES.get(cmd, f"UNKNOWN({cmd})")
        print(f"  [DOWNLINK] pending_cmd diterima -> cmd={cmd} ({label}), temp_thresh={thresh}")

        with self.state_lock:
            if cmd == 0:
                self.override_mode = "AUTO"
            elif cmd == 1:
                self.override_mode = "FORCE_ON"
                self.pump_on = True
            elif cmd == 2:
                self.override_mode = "FORCE_OFF"
                self.pump_on = False
            elif cmd == 3:
                print("  [NODE 1] >>> TEST SIREN AKTIF (Buzzer Bip-Bip) <<<")

    def build_packet(self) -> dict:
        with self.state_lock:
            sc = SCENARIOS[self.scenario_key]
            temp_c = round(sc.temp_c + random.uniform(-0.4, 0.4), 2)
            humidity = round(max(0.0, min(100.0, sc.humidity + random.uniform(-1.0, 1.0))), 2)
            soil_raw = max(0, min(4095, sc.soil_raw + random.randint(-25, 25)))
            soil_pct = max(0, min(100, sc.soil_pct + random.randint(-1, 1)))
            bat_volt = round(max(8.5, min(12.6, sc.bat_volt + random.uniform(-0.04, 0.04))), 2)

            if self.override_mode == "FORCE_ON":
                self.pump_on = True
            elif self.override_mode == "FORCE_OFF":
                self.pump_on = False
            else:
                self.pump_on = sc.fire_alert

            packet = {
                "node_id": self.node_id,
                "packet_id": self.packet_id,
                "temp_c": temp_c,
                "humidity": humidity,
                "soil_raw": soil_raw,
                "soil_pct": soil_pct,
                "bat_volt": bat_volt,
                "fire_alert": sc.fire_alert,
                "pump_on": self.pump_on,
            }
            self.packet_id += 1
            return packet

    def _input_listener(self) -> None:
        while not self.stop_event.is_set():
            try:
                choice = sys.stdin.readline()
            except Exception:
                break
            if not choice:
                break
            cmd = choice.strip().lower()
            if cmd in SCENARIOS:
                with self.state_lock:
                    self.scenario_key = cmd
                print(f"\n[SCENARIO] Beralih ke {cmd}: {SCENARIOS[cmd].name}\n")
            elif cmd == "q":
                print("\n[SIMULATOR] Menghentikan simulator...")
                self.stop_event.set()
                break
            elif cmd:
                print("[INFO] Pilih 1=Normal, 2=Pre-Fire/Kering, 3=Kebakaran, 4=Baterai Lemah, q=Keluar")

    def run(self, count: Optional[int] = None, interactive: bool = True) -> None:
        print("=" * 68)
        print("Wildfire Sentinel - Node 1 Interactive Simulator")
        print(f"Target URL : {self.telemetry_url}")
        print(f"Interval   : {self.interval}s | Node ID: {self.node_id}")
        if interactive and sys.stdin.isatty():
            print("Menu       : [1] Normal  [2] Pre-Fire/Kering  [3] Kebakaran  [4] Baterai Lemah  [q] Keluar")
            t = threading.Thread(target=self._input_listener, daemon=True)
            t.start()
        print("=" * 68)

        sent = 0
        try:
            while not self.stop_event.is_set():
                packet = self.build_packet()
                sc_name = SCENARIOS[self.scenario_key].name
                try:
                    resp = requests.post(self.telemetry_url, json=packet, timeout=5.0)
                    resp.raise_for_status()
                    body = resp.json()
                    pending = body.get("pending_cmd")
                    print(
                        f"[PKT #{packet['packet_id']:04d}] ({sc_name:<15}) "
                        f"T={packet['temp_c']}C RH={packet['humidity']}% "
                        f"Soil={packet['soil_pct']}%({packet['soil_raw']}) "
                        f"Bat={packet['bat_volt']}V Alert={packet['fire_alert']} "
                        f"Pump={packet['pump_on']} | pending_cmd={pending}"
                    )
                    self.apply_downlink(pending)
                except requests.RequestException as exc:
                    print(f"[ERROR] Gagal kirim ke {self.telemetry_url}: {exc}")

                sent += 1
                if count is not None and sent >= count:
                    break
                self.stop_event.wait(self.interval)
        except KeyboardInterrupt:
            print("\n[SIMULATOR] Dihentikan oleh pengguna.")
            self.stop_event.set()


def main() -> None:
    parser = argparse.ArgumentParser(description="Simulator Field Node 1 Wildfire Sentinel")
    parser.add_argument(
        "--url",
        default=os.environ.get("SENTINEL_API_URL", "http://127.0.0.1:8000"),
        help="Base URL backend FastAPI (default: http://127.0.0.1:8000)",
    )
    parser.add_argument("--node-id", type=int, default=1, help="Node ID (default: 1)")
    parser.add_argument("--interval", type=float, default=2.0, help="Interval kirim dalam detik (default: 2.0)")
    parser.add_argument(
        "--scenario",
        choices=["1", "2", "3", "4"],
        default="1",
        help="Skenario awal: 1=Normal, 2=Pre-Fire, 3=Kebakaran, 4=Baterai Lemah",
    )
    parser.add_argument("--count", type=int, default=None, help="Jumlah paket yang dikirim sebelum berhenti")
    parser.add_argument("--non-interactive", action="store_true", help="Nonaktifkan input interaktif terminal")
    args = parser.parse_args()

    sim = Node1Simulator(
        base_url=args.url,
        node_id=args.node_id,
        interval=args.interval,
        initial_scenario=args.scenario,
    )
    sim.run(count=args.count, interactive=not args.non_interactive)


if __name__ == "__main__":
    main()

