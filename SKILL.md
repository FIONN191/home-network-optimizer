---
name: home-network-optimizer
description: >-
  系统化排查并优化家庭 Wi-Fi、路由器/5G CPE 与电脑网络瓶颈。当用户说「优化网络」「排查家里 Wi-Fi 瓶颈」「网速慢/延迟高/抖动大」「选最空闲信道」「测 DNS 速度」「跑 networkQuality」「优化路由器/5G CPE」「做网络优化前后对比」时使用。严格串行执行四项基线诊断（无线频段信道扫描、路由器与外网 Ping/Traceroute、多组 DNS 实测、带宽与满载响应度），自动识破本机代理/TUN 虚拟网卡对测速和 DNS 的劫持，按影响排序并协助落地优化，必要时做 40MHz vs 80MHz A/B 验证，最后输出完整优化前后对比表与可视化配图。
---

# Home Network Optimizer（家庭 Wi-Fi 与电脑网络瓶颈排查优化）

面向 macOS（含 Windows 同类命令回退）的端到端家庭网络诊断、调优与复测工作流。

## 核心铁律（执行前必读）

1. **严禁并发测速**：四项网络诊断（以及每一项内部的不同目标）必须**严格逐项串行执行**。任何并发都会污染延迟、抖动、吞吐量与缓冲膨胀读数。
2. **先查代理 / TUN 虚拟网卡，防假数据**：
   - 执行外网探测前必须先检查默认路由表（`netstat -rn -f inet` / `route -n get 1.1.1.1`）与 `scutil --proxy`。
   - 若存在活跃的代理 TUN 接口（如 `utun*` 接管 `1/8`、`8/5` 或开启 `dns-hijack: any:53`），常规 `ping 1.1.1.1` 会返回 1 ms / TTL 64 的本地伪造应答，`dig` 会命中 Fake-IP（`198.18.x.x`）或本地缓存，`traceroute` 会全 `*`。
   - **禁止擅自关闭或修改用户代理软件**。应保留默认路径结果的同时，通过物理网卡绑定（macOS：`ping -b en0`、`traceroute -i en0`、Python `IP_BOUND_IF` 原始 UDP/53 查询、`networkQuality -v -I en0`）补测真实物理链路，实现「家宽/Wi-Fi」与「代理隧道」彻底剥离。
3. **只讲实测数据，绝不编造参数**：型号、信道、RSRP/SINR、吞吐与延迟均以真实工具输出为准；从 SSID/DHCP 推断出的设备型号须标注为推断并向用户确认。
4. **认证与安全边界**：绝不猜测、暴力尝试或绕过路由器后台密码；需要登录路由器管理页时暂停交由用户亲自输密码。保存无线信道/频宽修改应放在**所有路由器操作最后一步**（因为保存无线配置会触发 10–20 秒断网重连）。

---

## 标准五步工作流

可直接使用随附脚本 [scripts/net_audit.py](./scripts/net_audit.py) 分步执行并保存 JSON 快照，方便最终自动生成前后对比表与配图。

### 第 1 步：Wi-Fi 射频、周边信道与本机环境快照（纯本地 + 扫描）

```bash
python3 scripts/net_audit.py step1 --out baseline.json
```

核查要点：
- 当前活跃网卡、默认网关、本机手动 DNS vs 路由器 DHCP 下发 DNS（`ipconfig getpacket en0`）、IPv6 与活跃 `utun*` 路由。
- Wi-Fi 物理层参数：`PHY Mode`、主信道与协商频宽（注意 Apple Silicon 常见 Broadcom `0x4387` 仅支持 80 MHz，路由器开 160 MHz 对它无收益却吃双倍干扰与 DFS 信道）、`Signal / Noise / SNR`、`Transmit Rate`、`MCS Index`。
- 扫描周边 5GHz 与 2.4GHz 占用，找出最空闲信道：
  - **CN 5GHz 选信道原则**：避开强同频/邻频与 DFS（52–64）。若外网带宽 ≤ 350 Mbps 或低段 36–64 拥挤，优先评估 **信道 `149` + `40 MHz`**（占 149–153；不仅避开低段干扰，还与国行 Mac `awdl0` 默认 5GHz 社交信道 149 同频，显著消除离频扫描毛刺）。若需验证更高外网峰值或局域网千兆传文件，再做 `40MHz vs 80MHz` A/B 实测。
  - **2.4GHz 选信道原则**：频宽固定 `20 MHz`，仅在 `1 / 6 / 11`（全为国行设备时可考虑 `13`）中选干扰最轻者，并关闭路由器「夜间信道优化」避免凌晨自动切回拥挤信道。
- 检查 macOS `awdl0` 及隔空投送状态（`defaults read com.apple.sharingd DiscoverableMode`），若为 `Everyone` 极易诱发周期性 40–100 ms 局域网毛刺；顺带检查是否存在百兆 USB 网卡（`USB 10/100 LAN`）以防误插限速。

### 第 2 步：串行 Ping（各 30 包）与 5 跳 Traceroute

```bash
python3 scripts/net_audit.py step2 --out baseline.json
```

严格按顺序执行，互不重叠：
1. `ping -c 30 <gateway>`：检查局域网 Wi-Fi 真实底噪与毛刺（正常 5GHz 应稳定在 `1–5 ms`，标准差 `< 3 ms`；若频繁出现 40–1000 ms 尖峰，重点查同频/160MHz 干扰、贴脸信号过载、`awdl0` 跳频）。
2. `ping -c 30 1.1.1.1`（若默认路由被 `utun*` 接管，再串行补跑 `ping -b <phys_if> -c 30 1.1.1.1`）。
3. `traceroute -n -m 5 -w 2 1.1.1.1`（若被 `utun*` 拦截，补跑 `traceroute -i <phys_if> -n -m 5 -w 2 1.1.1.1`），识别是否存在 CGNAT / 5G CPE 蜂窝核心网跳点及骨干抖动。

### 第 3 步：多组 DNS 真实解析速度对比

```bash
python3 scripts/net_audit.py step3 --out baseline.json
```

严格串行对比：`路由器自带（gateway）`、`阿里 223.5.5.5`、`腾讯 DNSPod 119.29.29.29`、`114 114.114.114.114`、`Cloudflare 1.1.1.1`、`Google 8.8.8.8`。
- 若检测到 `utun*` 劫持 UDP 53（返回 `198.18.x.x` Fake-IP 或重复命中 1 ms 缓存），脚本自动通过 `IP_BOUND_IF` 绑定物理网卡发送真实 UDP/53 查询。
- **不仅看耗时，还必须核对返回的 A 记录归属**：无 ECS 支持的海外 DNS（如直连 `1.1.1.1`）会把国内大站解析至海外 IP，严禁直接填进国内路由器 DHCP。

### 第 4 步：带宽与满载响应度（Bufferbloat）测试

```bash
python3 scripts/net_audit.py step4 --out baseline.json
```

- **macOS**：先单独跑 `networkQuality -v`（默认路径）；若默认走的是 `utun*`，等其完全结束后再单独跑 `networkQuality -v -I <phys_if>`（物理直连），拿到下行、上行、空载延迟、满载响应度（RPM 与毫秒）以及 `ECN/L4S` 状态。
- **Windows 回退**：使用 `speedtest` CLI / Cloudflare Speedtest / 连续后台 ping + 单向下载上传观察负载延迟膨胀（详见 [references/router-playbooks.md](./references/router-playbooks.md)）。

### 第 5 步：按影响排序 → 协助落地优化 → A/B 验证 → 前后对比表与配图

1. **按影响从大到小排序瓶颈**，给出清晰基线表，询问并确认路由器准确型号与接入方式（光猫宽带 vs 5G CPE 插卡）。
2. **先改本机可逆项**（经用户同意后）：关闭隔空投送 `Everyone` → `Off`，补齐主备国内最优 DNS（如 `223.5.5.5` + `119.29.29.29`）。
3. **路由器后台操作顺序**（详见 [references/router-playbooks.md](./references/router-playbooks.md)）：
   - 先读只读信息（5G CPE 必看 `RSRP / SINR / RSRQ / Band / CQI`，判断是否需要调整摆放位置；若 `RSRP > -80 dBm` 且 `SINR > 20 dB`，说明基站信号已极佳，无需搬机）。
   - 再改 `DHCP 手动 DNS` 并保存验证。
   - **最后**改 `WLAN 高级设置`（关夜间信道优化、锁 2.4G 20MHz 最空闲信道、锁 5G 目标频宽与最空闲信道）并保存。
4. **同条件严格串行重测 4 项**（输出至 `after.json`）。
5. **可选频宽 A/B 验证（40MHz vs 80MHz）**：当 40MHz 双向并发接近 ~380–430 Mbps 时，可单变量切到同信道 `80MHz` 复测 ping 与 `networkQuality -v`；若持续下行受套餐限速封顶而满载 RPM 明显恶化，立即回退 `40MHz` 并复核。
6. **输出对比表与可视化配图**：
   ```bash
   python3 scripts/render_comparison.py --before baseline.json --after after.json --out-dir ./charts
   ```
   生成高分辨率前后对比总览图（及可选 40MHz/80MHz/160MHz 三方对比图），核验无乱码重叠后呈现给用户。

---

## 参考文档与脚本索引

- 串行诊断与 JSON 快照采集脚本：[scripts/net_audit.py](./scripts/net_audit.py)
- 前后对比可视化配图生成脚本：[scripts/render_comparison.py](./scripts/render_comparison.py)
- 常见路由器 / 5G CPE 调优路径与 Windows 等价命令：[references/router-playbooks.md](./references/router-playbooks.md)
