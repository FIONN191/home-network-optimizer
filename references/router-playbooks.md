# 路由器 / 5G CPE 调优速查与跨平台命令参考

## 1. 华为 / 卓翼 5G CPE 5 / 5s（H153-381 等）

默认后台：`http://192.168.8.1`（登录需设备管理员密码，绝不跳过或猜测）。

### 只读核查（先做，不断网）
- **5G 信号与频段**：`高级设置 → 系统 → 设备信息` & `高级设置 → 系统 → 小区信息`
  - 重点看：`Band`（如 `N41 100MHz` / `N28` / `N79`）、`RSRP`、`SINR`、`RSRQ`、`CQI`。
  - 参考判据：
    - `RSRP ≥ -85 dBm` 且 `SINR ≥ 18 dB`：基站信号优秀，**不必移动机器**，重点治理 Wi-Fi 干扰与缓冲膨胀。
    - `RSRP < -100 dBm` 或 `SINR < 10 dB`：先移至靠外窗高位并微调朝向，优先拉升上行与 SINR。
- **SSID 与发射模式**：`WLAN 设置`
  - 确认 `5 GHz 优选`（双频合一）状态与 `WLAN 信号模式`（同房间贴脸 `< 1 m` 信号达 `-15 ~ -30 dBm` 时可从 `穿墙` 调为 `标准` 降低近场过载与发热）。
  - **不要随意修改 SSID 名称或密码**，防止全屋终端掉线。

### 配置修改顺序（Wi-Fi 放最后）
1. **DHCP 手动 DNS**：`高级设置 → 路由 → DHCP`
   - 勾选 `手动设置 DNS 服务器`
   - 首选：`223.5.5.5`（阿里 DNS）；备用：`119.29.29.29`（腾讯 DNSPod）
   - 点击 `保存`，切换页面后返回复核已持久化。
2. **WLAN 信道与频宽（最后保存，触发 10–20 秒重连）**：`高级设置 → WLAN → WLAN 高级设置`
   - 取消勾选 `夜间信道优化`（解锁 2.4GHz 手动信道并避免凌晨自动跳回拥挤信道）。
   - `2.4 GHz WLAN`：`带宽 = 20MHz`，`信道 = 6`（按实测选 1/6/11 最空闲者）。
   - `5 GHz WLAN`：`带宽 = 40MHz`（若套餐 > 350M 或有局域网高速传输需求再测 `80MHz`），`信道 = 149`（按实测最空闲非 DFS 信道，兼顾国行 Mac `awdl0` 社交信道 149）。
   - 点击 `保存`，等待客户端重新连上并核验新信道与 DHCP 租约。

---

## 2. 其他常见家用路由器速查路径

| 品牌 / 系统 | 信道与频宽入口 | DHCP DNS 入口 | 缓冲膨胀 / QoS 重点 |
| :--- | :--- | :--- | :--- |
| **华硕 / 梅林 (Asuswrt-Merlin)** | `无线网络 → 一般设置`（关闭 Smart Connect，5GHz 关闭 160MHz） | `内部网络 (LAN) → DHCP 服务器 → DNS` | `QoS → Adaptive QoS / Cake`（按实测上行 85–90% 限速可极大拉升 RPM） |
| **OpenWrt / ImmortalWrt** | `网络 → 无线 → 编辑`（频宽 40/80MHz，选空闲非 DFS 信道） | `网络 → 接口 → LAN → DHCP 服务器 → 高级设置`（DHCP 选项 `6,223.5.5.5,119.29.29.29`） | 安装 `luci-app-sqm`，队列选 `cake` + `piece_of_cake.qos`，上下行设为实测峰值 85–90% |
| **小米 / 红米** | `常用设置 → Wi-Fi 设置`（关闭双频合一，手动指定 5G 频宽与信道） | `常用设置 → 上网设置`（WAN 手动 DNS） | 开启/测试 `游戏加速` 或避免固定死限速 |
| **TP-Link / 普联** | `路由设置 → 无线设置`（关闭多频合一，锁定频宽与信道） | `路由设置 → 上网设置` 或 `DHCP 服务器` | 注意关闭多余访客网络与低效带宽控制 |

---

## 3. macOS 端配套微调命令

```bash
# 查看与关闭隔空投送（减少 awdl0 离频扫描造成的局域网毛刺）
defaults read com.apple.sharingd DiscoverableMode
defaults write com.apple.sharingd DiscoverableMode -string "Off" && killall sharingd

# 恢复隔空投送（如需按需恢复为仅联系人）
defaults write com.apple.sharingd DiscoverableMode -string "Contacts Only" && killall sharingd

# 配置 Wi-Fi 主备 DNS 或恢复自动 DHCP
networksetup -setdnsservers Wi-Fi 223.5.5.5 119.29.29.29
networksetup -setdnsservers Wi-Fi "Empty"
```

---

## 4. Windows 同类命令回退

当目标主机为 Windows 10/11 时，按相同**严格串行**原则替换为：

1. **Wi-Fi 参数与周边扫描**：
   ```powershell
   netsh wlan show interfaces
   netsh wlan show networks mode=bssid
   ipconfig /all
   ```
2. **Ping（30 包）与 5 跳路由**：
   ```powershell
   ping -n 30 <gateway_ip>
   ping -n 30 1.1.1.1
   tracert -d -h 5 -w 2000 1.1.1.1
   ```
3. **DNS 速度对比**（串行测量每次 `Resolve-DnsName` 耗时）：
   ```powershell
   foreach ($dns in @("<gateway_ip>","223.5.5.5","119.29.29.29","114.114.114.114","1.1.1.1","8.8.8.8")) {
     $ms = (Measure-Command { Resolve-DnsName www.taobao.com -Server $dns -Type A -DnsOnly }).TotalMilliseconds
     "{0,-16} {1:N1} ms" -f $dns, $ms
   }
   ```
4. **带宽与缓冲膨胀（替代 `networkQuality -v`）**：
   - 优先使用 Ookla `speedtest --accept-license`（直接输出 Idle Latency、Download/Upload Loaded Latency）。
   - 或使用 `waveform.com/tools/bufferbloat` / `speed.cloudflare.com` 记录空载延迟、下载/上传满载延迟与上下行吞吐。
