#!/usr/bin/env python3
"""
Home Network Optimizer — Sequential Network Diagnostic Runner (macOS / Cross-Platform)

Strictly runs each diagnostic test sequentially (NEVER concurrently):
  step1: Wi-Fi RF status, nearby channel scan, DHCP/DNS/Proxy/TUN & AWDL check
  step2: 30-packet Ping (router + 1.1.1.1, with physical-interface bypass if TUN active) + 5-hop Traceroute
  step3: Sequential DNS latency benchmark (with IP_BOUND_IF physical binding on macOS to defeat TUN DNS hijack)
  step4: networkQuality -v (default route + direct physical interface if TUN active)

Outputs structured JSON snapshots so render_comparison.py can build Before/After tables & visual charts.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import random
import re
import socket
import statistics
import struct
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

IP_BOUND_IF_DARWIN = 25  # IPPROTO_IP -> IP_BOUND_IF on macOS

DEFAULT_DNS_SERVERS = [
    ("路由器自带", "GATEWAY"),
    ("阿里DNS", "223.5.5.5"),
    ("腾讯DNSPod", "119.29.29.29"),
    ("114DNS", "114.114.114.114"),
    ("Cloudflare", "1.1.1.1"),
    ("Google", "8.8.8.8"),
]

DEFAULT_DNS_DOMAINS = [
    "www.qq.com",
    "www.taobao.com",
    "www.jd.com",
    "www.zhihu.com",
    "www.apple.com",
]


def run_cmd(cmd: list[str], timeout: int = 120) -> tuple[int, str]:
    proc = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=timeout,
    )
    return proc.returncode, proc.stdout


def load_snapshot(path: Path | None) -> dict[str, Any]:
    if path and path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {
        "schema_version": 1,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "platform": platform.platform(),
    }


def save_snapshot(path: Path | None, data: dict[str, Any]) -> None:
    if not path:
        return
    data["updated_at"] = datetime.now(timezone.utc).isoformat()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def detect_default_route_macos() -> dict[str, Any]:
    _, out = run_cmd(["route", "-n", "get", "default"], timeout=10)
    gw = re.search(r"gateway:\s*(\S+)", out)
    iface = re.search(r"interface:\s*(\S+)", out)

    _, out_1111 = run_cmd(["route", "-n", "get", "1.1.1.1"], timeout=10)
    gw_1111 = re.search(r"gateway:\s*(\S+)", out_1111)
    iface_1111 = re.search(r"interface:\s*(\S+)", out_1111)

    phys_if = iface.group(1) if iface else "en0"
    route_if_1111 = iface_1111.group(1) if iface_1111 else phys_if
    tun_active = route_if_1111.startswith("utun") or (route_if_1111 != phys_if)

    return {
        "gateway": gw.group(1) if gw else None,
        "physical_interface": phys_if,
        "route_1_1_1_1_interface": route_if_1111,
        "route_1_1_1_1_gateway": gw_1111.group(1) if gw_1111 else None,
        "tun_or_vpn_hijack_detected": tun_active,
    }


def parse_airport_profiler(text: str) -> dict[str, Any]:
    info: dict[str, Any] = {"current": {}, "nearby_5ghz": [], "nearby_2ghz": []}
    lines = text.splitlines()
    section = None
    cur_net: dict[str, Any] | None = None

    def flush_net() -> None:
        nonlocal cur_net
        if not cur_net:
            return
        ch_str = cur_net.get("channel_raw", "")
        if "5GHz" in ch_str:
            info["nearby_5ghz"].append(cur_net)
        elif "2GHz" in ch_str:
            info["nearby_2ghz"].append(cur_net)
        cur_net = None

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("Current Network Information:"):
            flush_net()
            section = "current"
            continue
        if stripped.startswith("Other Local Wi-Fi Networks:"):
            section = "other"
            continue
        if stripped.startswith("awdl0:"):
            flush_net()
            section = None
            continue

        if section == "current":
            if stripped.endswith(":") and not any(
                stripped.startswith(k)
                for k in ("PHY Mode", "Channel", "Country", "Network", "Security", "Signal", "Transmit", "MCS")
            ):
                info["current"]["ssid"] = stripped[:-1]
            elif ":" in stripped:
                k, v = [x.strip() for x in stripped.split(":", 1)]
                if k == "PHY Mode":
                    info["current"]["phy_mode"] = v
                elif k == "Channel":
                    info["current"]["channel_raw"] = v
                    m = re.match(r"(\d+)\s*\(([^,]+),\s*(\d+)MHz\)", v)
                    if m:
                        info["current"]["channel"] = int(m.group(1))
                        info["current"]["band"] = m.group(2)
                        info["current"]["width_mhz"] = int(m.group(3))
                elif k == "Signal / Noise":
                    m = re.search(r"(-?\d+)\s*dBm\s*/\s*(-?\d+)\s*dBm", v)
                    if m:
                        sig, noise = int(m.group(1)), int(m.group(2))
                        info["current"]["rssi_dbm"] = sig
                        info["current"]["noise_dbm"] = noise
                        info["current"]["snr_db"] = sig - noise
                elif k == "Transmit Rate":
                    try:
                        info["current"]["tx_rate_mbps"] = int(v)
                    except ValueError:
                        info["current"]["tx_rate_mbps"] = v
                elif k == "MCS Index":
                    try:
                        info["current"]["mcs_index"] = int(v)
                    except ValueError:
                        info["current"]["mcs_index"] = v
                elif k == "Country Code":
                    info["current"]["country_code"] = v

        elif section == "other":
            indent = len(line) - len(line.lstrip(" "))
            if indent == 12 and stripped.endswith(":"):
                flush_net()
                cur_net = {"ssid": stripped[:-1]}
            elif cur_net and ":" in stripped:
                k, v = [x.strip() for x in stripped.split(":", 1)]
                if k == "Channel":
                    cur_net["channel_raw"] = v
                    m = re.match(r"(\d+)\s*\(([^,]+),\s*(\d+)MHz\)", v)
                    if m:
                        cur_net["channel"] = int(m.group(1))
                        cur_net["band"] = m.group(2)
                        cur_net["width_mhz"] = int(m.group(3))
                elif k == "Signal / Noise":
                    m = re.search(r"(-?\d+)\s*dBm\s*/\s*(-?\d+)\s*dBm", v)
                    if m:
                        cur_net["rssi_dbm"] = int(m.group(1))
                        cur_net["noise_dbm"] = int(m.group(2))
                elif k == "PHY Mode":
                    cur_net["phy_mode"] = v
    flush_net()
    return info


def run_step1(snapshot: dict[str, Any]) -> dict[str, Any]:
    print("=== [STEP 1] Wi-Fi RF, Channel Scan & Local Network Config ===")
    if platform.system() != "Darwin":
        raise SystemExit("step1 automated parser currently supports macOS; on Windows see references/router-playbooks.md")

    route_info = detect_default_route_macos()
    phys_if = route_info["physical_interface"]

    _, dhcp_out = run_cmd(["ipconfig", "getpacket", phys_if], timeout=10)
    dhcp_dns = re.findall(r"domain_name_server[^:]*:\s*\{([^}]+)\}", dhcp_out)
    dhcp_dns_list = [x.strip() for x in dhcp_dns[0].split(",")] if dhcp_dns else []

    _, mac_dns_out = run_cmd(["networksetup", "-getdnsservers", "Wi-Fi"], timeout=10)
    mac_dns = [l.strip() for l in mac_dns_out.splitlines() if l.strip()]

    _, airdrop_out = run_cmd(["defaults", "read", "com.apple.sharingd", "DiscoverableMode"], timeout=5)
    airdrop_mode = airdrop_out.strip()

    _, airport_out = run_cmd(["system_profiler", "SPAirPortDataType"], timeout=30)
    wifi = parse_airport_profiler(airport_out)

    result = {
        "route": route_info,
        "dhcp_dns": dhcp_dns_list,
        "wifi_manual_dns": mac_dns,
        "airdrop_discoverable_mode": airdrop_mode,
        "wifi": wifi,
    }
    snapshot["step1"] = result

    cur = wifi["current"]
    print(f"  Gateway / Phys IF : {route_info['gateway']} / {phys_if}")
    print(f"  TUN Hijack Active : {route_info['tun_or_vpn_hijack_detected']} (1.1.1.1 -> {route_info['route_1_1_1_1_interface']})")
    print(f"  Current Wi-Fi     : Ch {cur.get('channel')} ({cur.get('band')}, {cur.get('width_mhz')}MHz) | "
          f"RSSI/Noise {cur.get('rssi_dbm')}/{cur.get('noise_dbm')} dBm (SNR {cur.get('snr_db')} dB) | "
          f"Rate {cur.get('tx_rate_mbps')} Mbps (MCS {cur.get('mcs_index')})")
    print(f"  DHCP DNS / Mac DNS: {dhcp_dns_list} / {mac_dns}")
    print(f"  AirDrop Mode      : {airdrop_mode}")
    print(f"  Nearby APs        : 5GHz={len(wifi['nearby_5ghz'])}, 2.4GHz={len(wifi['nearby_2ghz'])}")
    return result


def parse_ping_output(out: str) -> dict[str, Any]:
    loss_m = re.search(r"([0-9.]+)%\s+packet loss", out)
    rtt_m = re.search(
        r"min/avg/max/stddev\s*=\s*([0-9.]+)/([0-9.]+)/([0-9.]+)/([0-9.]+)\s*ms", out
    )
    ttl_m = re.search(r"ttl=(\d+)", out)
    samples = [float(x) for x in re.findall(r"time=([0-9.]+)\s*ms", out)]
    return {
        "loss_pct": float(loss_m.group(1)) if loss_m else None,
        "min_ms": float(rtt_m.group(1)) if rtt_m else None,
        "avg_ms": float(rtt_m.group(2)) if rtt_m else None,
        "max_ms": float(rtt_m.group(3)) if rtt_m else None,
        "stddev_ms": float(rtt_m.group(4)) if rtt_m else None,
        "ttl": int(ttl_m.group(1)) if ttl_m else None,
        "sample_count": len(samples),
        "spikes_over_20ms": [round(x, 2) for x in samples if x >= 20.0],
    }


def run_step2(snapshot: dict[str, Any], count: int = 30) -> dict[str, Any]:
    print(f"=== [STEP 2] Sequential Ping ({count} pkts each) & 5-Hop Traceroute ===")
    route_info = snapshot.get("step1", {}).get("route") or detect_default_route_macos()
    gateway = route_info.get("gateway") or "192.168.8.1"
    phys_if = route_info.get("physical_interface") or "en0"
    tun_active = bool(route_info.get("tun_or_vpn_hijack_detected"))

    print(f"  -> [2.1] Pinging router {gateway} ({count} packets)...")
    _, out_gw = run_cmd(["ping", "-c", str(count), gateway], timeout=count + 30)
    gw_stats = parse_ping_output(out_gw)
    print(f"     Router: loss={gw_stats['loss_pct']}% min/avg/max/std="
          f"{gw_stats['min_ms']}/{gw_stats['avg_ms']}/{gw_stats['max_ms']}/{gw_stats['stddev_ms']} ms")

    result: dict[str, Any] = {"router": {"target": gateway, **gw_stats}}

    if tun_active:
        print(f"  -> [2.2] TUN detected ({route_info['route_1_1_1_1_interface']}); pinging 1.1.1.1 via default route...")
        _, out_def = run_cmd(["ping", "-c", str(count), "1.1.1.1"], timeout=count + 30)
        def_stats = parse_ping_output(out_def)
        result["wan_default_route"] = {"target": "1.1.1.1", "note": "via TUN/default", **def_stats}
        print(f"     1.1.1.1 (default/TUN): avg={def_stats['avg_ms']} ms ttl={def_stats['ttl']}")

        print(f"  -> [2.3] Pinging 1.1.1.1 directly via physical {phys_if} ({count} packets)...")
        _, out_direct = run_cmd(["ping", "-b", phys_if, "-c", str(count), "1.1.1.1"], timeout=count + 30)
        dir_stats = parse_ping_output(out_direct)
        result["wan_direct"] = {"target": "1.1.1.1", "interface": phys_if, **dir_stats}
        print(f"     1.1.1.1 (direct {phys_if}): loss={dir_stats['loss_pct']}% min/avg/max/std="
              f"{dir_stats['min_ms']}/{dir_stats['avg_ms']}/{dir_stats['max_ms']}/{dir_stats['stddev_ms']} ms")

        print(f"  -> [2.4] 5-hop traceroute to 1.1.1.1 directly via {phys_if}...")
        _, out_tr = run_cmd(["traceroute", "-i", phys_if, "-n", "-m", "5", "-w", "2", "1.1.1.1"], timeout=45)
        result["traceroute_direct"] = [l.strip() for l in out_tr.splitlines() if l.strip()]
    else:
        print(f"  -> [2.2] Pinging 1.1.1.1 ({count} packets)...")
        _, out_direct = run_cmd(["ping", "-c", str(count), "1.1.1.1"], timeout=count + 30)
        dir_stats = parse_ping_output(out_direct)
        result["wan_direct"] = {"target": "1.1.1.1", "interface": phys_if, **dir_stats}
        print(f"     1.1.1.1: loss={dir_stats['loss_pct']}% min/avg/max/std="
              f"{dir_stats['min_ms']}/{dir_stats['avg_ms']}/{dir_stats['max_ms']}/{dir_stats['stddev_ms']} ms")

        print("  -> [2.3] 5-hop traceroute to 1.1.1.1...")
        _, out_tr = run_cmd(["traceroute", "-n", "-m", "5", "-w", "2", "1.1.1.1"], timeout=45)
        result["traceroute_direct"] = [l.strip() for l in out_tr.splitlines() if l.strip()]

    for hop in result["traceroute_direct"]:
        print(f"     {hop}")

    snapshot["step2"] = result
    return result


def build_dns_query(domain: str) -> bytes:
    tid = random.randint(1, 65534)
    header = struct.pack("!HHHHHH", tid, 0x0100, 1, 0, 0, 0)
    qname = b"".join(bytes([len(p)]) + p.encode("ascii") for p in domain.split(".")) + b"\x00"
    return header + qname + struct.pack("!HH", 1, 1)


def parse_dns_response(data: bytes) -> tuple[str, list[str]]:
    if len(data) < 12:
        return "BAD", []
    _, flags, qd, an, _, _ = struct.unpack("!HHHHHH", data[:12])
    rcode = flags & 0x0F
    off = 12
    for _ in range(qd):
        while off < len(data) and data[off] != 0:
            if (data[off] & 0xC0) == 0xC0:
                off += 2
                break
            off += 1 + data[off]
        else:
            off += 1
        off += 4
    ips: list[str] = []
    for _ in range(an):
        if off >= len(data):
            break
        if (data[off] & 0xC0) == 0xC0:
            off += 2
        else:
            while off < len(data) and data[off] != 0:
                off += 1 + data[off]
            off += 1
        if off + 10 > len(data):
            break
        rtype, _, _, rdlen = struct.unpack("!HHIH", data[off : off + 10])
        off += 10
        if rtype == 1 and rdlen == 4 and off + 4 <= len(data):
            ips.append(socket.inet_ntoa(data[off : off + 4]))
        off += rdlen
    return ("NOERROR" if rcode == 0 else f"RCODE={rcode}"), ips


def probe_dns_direct(server: str, domain: str, phys_if: str | None, timeout: float = 3.0) -> tuple[float | None, str, list[str]]:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        if platform.system() == "Darwin" and phys_if:
            ifidx = socket.if_nametoindex(phys_if)
            s.setsockopt(socket.IPPROTO_IP, IP_BOUND_IF_DARWIN, struct.pack("I", ifidx))
        s.settimeout(timeout)
        pkt = build_dns_query(domain)
        t0 = time.perf_counter()
        s.sendto(pkt, (server, 53))
        resp, _ = s.recvfrom(4096)
        dt_ms = (time.perf_counter() - t0) * 1000.0
        rcode, ips = parse_dns_response(resp)
        return dt_ms, rcode, ips[:2]
    except socket.timeout:
        return None, "TIMEOUT", []
    except Exception as exc:
        return None, f"ERR:{exc}", []
    finally:
        s.close()


def run_step3(snapshot: dict[str, Any]) -> dict[str, Any]:
    print("=== [STEP 3] Sequential Direct-Interface DNS Latency Benchmark ===")
    route_info = snapshot.get("step1", {}).get("route") or detect_default_route_macos()
    gateway = route_info.get("gateway") or "192.168.8.1"
    phys_if = route_info.get("physical_interface") or "en0"

    servers = [(label, gateway if ip == "GATEWAY" else ip) for label, ip in DEFAULT_DNS_SERVERS]
    results: dict[str, Any] = {"interface": phys_if, "domains": DEFAULT_DNS_DOMAINS, "servers": []}

    for label, ip in servers:
        times: list[float] = []
        queries = []
        for domain in DEFAULT_DNS_DOMAINS:
            dt, rcode, ips = probe_dns_direct(ip, domain, phys_if)
            queries.append({"domain": domain, "rcode": rcode, "ms": round(dt, 1) if dt is not None else None, "ips": ips})
            if dt is not None:
                times.append(dt)
            time.sleep(0.15)
        entry = {
            "label": label,
            "ip": ip,
            "ok": len(times),
            "total": len(DEFAULT_DNS_DOMAINS),
            "min_ms": round(min(times), 1) if times else None,
            "avg_ms": round(statistics.mean(times), 1) if times else None,
            "max_ms": round(max(times), 1) if times else None,
            "queries": queries,
        }
        results["servers"].append(entry)
        print(f"  {label:<10} ({ip:<15}): ok={entry['ok']}/{entry['total']} | "
              f"min={entry['min_ms']} avg={entry['avg_ms']} max={entry['max_ms']} ms")

    snapshot["step3"] = results
    return results


def parse_network_quality(out: str) -> dict[str, Any]:
    def find_float(pattern: str) -> float | None:
        m = re.search(pattern, out)
        return float(m.group(1)) if m else None

    def find_str(pattern: str) -> str | None:
        m = re.search(pattern, out)
        return m.group(1).strip() if m else None

    resp_m = re.search(r"Responsiveness:\s*(\w+)\s*\(([\d.]+)\s*(seconds|milliseconds)\s*\|\s*(\d+)\s*RPM\)", out)
    resp_ms = None
    resp_rpm = None
    resp_rating = None
    if resp_m:
        resp_rating = resp_m.group(1)
        val = float(resp_m.group(2))
        resp_ms = round(val * 1000.0 if resp_m.group(3) == "seconds" else val, 1)
        resp_rpm = int(resp_m.group(4))

    idle_m = re.search(r"Idle Latency:\s*([\d.]+)\s*(seconds|milliseconds)\s*\|\s*(\d+)\s*RPM", out)
    idle_ms = None
    idle_rpm = None
    if idle_m:
        val = float(idle_m.group(1))
        idle_ms = round(val * 1000.0 if idle_m.group(2) == "seconds" else val, 1)
        idle_rpm = int(idle_m.group(3))

    return {
        "downlink_mbps": find_float(r"Downlink capacity:\s*([\d.]+)\s*Mbps"),
        "uplink_mbps": find_float(r"Uplink capacity:\s*([\d.]+)\s*Mbps"),
        "responsiveness_rating": resp_rating,
        "responsiveness_rpm": resp_rpm,
        "responsiveness_ms": resp_ms,
        "idle_latency_ms": idle_ms,
        "idle_latency_rpm": idle_rpm,
        "interface": find_str(r"Interface:\s*(\S+)"),
        "endpoint": find_str(r"Test Endpoint:\s*(\S+)"),
    }


def run_step4(snapshot: dict[str, Any]) -> dict[str, Any]:
    print("=== [STEP 4] Sequential networkQuality -v ===")
    if platform.system() != "Darwin":
        raise SystemExit("networkQuality is macOS-only; on Windows use speedtest CLI / Cloudflare RPM.")

    route_info = snapshot.get("step1", {}).get("route") or detect_default_route_macos()
    phys_if = route_info.get("physical_interface") or "en0"
    tun_active = bool(route_info.get("tun_or_vpn_hijack_detected"))

    print("  -> [4.1] Running default networkQuality -v...")
    _, out_def = run_cmd(["networkQuality", "-v"], timeout=120)
    res_def = parse_network_quality(out_def)
    print(f"     Default ({res_def['interface']}): DL={res_def['downlink_mbps']} Mbps | UL={res_def['uplink_mbps']} Mbps | "
          f"RPM={res_def['responsiveness_rpm']} ({res_def['responsiveness_ms']} ms) | Idle={res_def['idle_latency_ms']} ms")

    result: dict[str, Any] = {"default": res_def}

    if tun_active or (res_def.get("interface") and res_def["interface"] != phys_if):
        print(f"  -> [4.2] Running direct physical-interface networkQuality -v -I {phys_if}...")
        _, out_phys = run_cmd(["networkQuality", "-v", "-I", phys_if], timeout=120)
        res_phys = parse_network_quality(out_phys)
        result["direct_physical"] = res_phys
        print(f"     Direct ({res_phys['interface']}): DL={res_phys['downlink_mbps']} Mbps | UL={res_phys['uplink_mbps']} Mbps | "
              f"RPM={res_phys['responsiveness_rpm']} ({res_phys['responsiveness_ms']} ms) | Idle={res_phys['idle_latency_ms']} ms")
    else:
        result["direct_physical"] = res_def

    snapshot["step4"] = result
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Sequential Home Network Optimizer Diagnostic Tool")
    parser.add_argument(
        "step",
        choices=["step1", "step2", "step3", "step4", "all"],
        help="Run a single step or all 4 steps strictly sequentially",
    )
    parser.add_argument("--out", type=Path, default=None, help="Path to read/write JSON snapshot")
    parser.add_argument("--ping-count", type=int, default=30, help="Packets per ping target in step2 (default: 30)")
    args = parser.parse_args()

    snapshot = load_snapshot(args.out)

    if args.step in ("step1", "all"):
        run_step1(snapshot)
        save_snapshot(args.out, snapshot)
    if args.step in ("step2", "all"):
        run_step2(snapshot, count=args.ping_count)
        save_snapshot(args.out, snapshot)
    if args.step in ("step3", "all"):
        run_step3(snapshot)
        save_snapshot(args.out, snapshot)
    if args.step in ("step4", "all"):
        run_step4(snapshot)
        save_snapshot(args.out, snapshot)

    if args.out:
        print(f"\nSaved snapshot -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
