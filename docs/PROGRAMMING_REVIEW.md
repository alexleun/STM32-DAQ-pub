# STM32-DAQ 程式結構審查報告

| 項目 | 內容 |
|---|---|
| 審查日期 | 2026-11-18 |
| 審查範圍 | `App/`、`Core/`（CubeMX 生成）、`CMakeLists.txt`、`scripts/`、`tools/`、`docs/` |
| 審查基準 | `migrate-acquisition-config-to-cubemx` 完成後的工作樹 |
| 審查方法 | 靜態閱讀、模組相依分析、資源估算、既有硬體驗證結果比對 |
| 限制 | 未進行動態剖析（CPU 使用率、heap high-water、堆疊高水位）；相關項目以估算標示 |

---

## 1. 結論摘要

整體而言，這是一個**結構清楚、邊界明確、可維護性良好**的裸機（bare-metal）專案。
CubeMX 生成層與應用層的分工已經在最近的遷移中確立，應用程式碼合計約 **1,507 行**，
沒有動態記憶體配置，中斷與主迴圈的職責劃分正確，且具備可重現的硬體驗證流程。

**主要優點**

- 硬體配置與應用邏輯分離徹底：`DAQBoard.ioc` 為單一真相來源，`App/` 不含週邊初始化。
- 單生產者／單消費者環形緩衝區設計正確，具備 `__DMB()` 與明確的丟棄策略。
- 通訊協定有編譯期大小檢查、CRC 與 Python 端驗證工具。
- 測試鉤子（fault／stall／txskip／linkdown）可重現邊界情境，並有 OpenSpec 規格對照。
- 文件完整（5 份 docs + `AGENTS.md` + OpenSpec specs）。

**主要風險（依嚴重度）**

1. 序列埠輸出為**逐位元阻塞**且每次等待上限 20 ms；若虛擬 COM 埠停止排空，會直接拖慢取樣迴圈。
2. **沒有看門狗**，主迴圈或中斷卡死時無法自我恢復。
3. `ui.c` 已成長為 **597 行的多功能模組**（LED、CLI、儀表板、按鍵、UART ISR）。
4. `app` 與 `ui` 存在**雙向模組相依**。
5. 統計數值的讀取**非原子**，UI 可能顯示前後不一致的計數。

以上皆不影響目前已驗證的功能（10.00 kSPS/ch、0 invalid、0 drop），屬於**技術債與韌性**層面。

---

## 2. 專案結構總覽

### 2.1 目錄職責

| 路徑 | 職責 | 所有權 |
|---|---|---|
| `App/Src`、`App/Inc` | 取樣行為、環形緩衝、UDP、UI、協調 | 手寫，可自由修改 |
| `Core/` | 啟動、時鐘、MPU、ADC/TIM/DMA/USART/I2C/USB 初始化、IRQ | CubeMX |
| `Drivers/` | CMSIS、STM32F7 HAL、LAN8742 BSP | CubeMX／ST |
| `LWIP/`、`Middlewares/` | LwIP 2.1.2、ethernetif、lwipopts | CubeMX |
| `cmake/` | ARM GCC toolchain file | 手寫 |
| `scripts/` | build／flash／monitor／debug／probe／cubemx／host-ip | 手寫 |
| `tools/` | UDP 接收器、串流生命週期測試 | 手寫 |
| `docs/`、`AGENTS.md`、`openspec/` | 規格、硬體事實、變更紀錄 | 手寫 |

### 2.2 程式碼規模

| 檔案 | 行數 | 說明 |
|---|---:|---|
| `App/Src/ui.c` | 597 | LED、儀表板、CLI、按鍵、UART ISR |
| `App/Src/net_udp.c` | 304 | 控制平面 + 資料平面 + CRC |
| `App/Src/acq.c` | 220 | 區塊緩衝、回呼、時脈守衛、統計 |
| `App/Src/app.c` | 92 | 啟動順序、主迴圈、printf retarget |
| `App/Src/acq_ring.c` | 66 | SPSC 環形緩衝 |
| `App/Inc/*.h` | 228 | 五個公開介面 |
| **App 合計** | **1,507** | |
| `Core/Src/main.c` | 462 | 含生成之 ADC/TIM/DMA/GPIO 初始化 |
| `Core/Src/stm32f7xx_hal_msp.c` | 376 | 週邊 MSP |
| `docs/*.md` | 614 | |
| `tools/*.py` | 355 | |

### 2.3 分層與相依方向

```text
                 ┌──────────────────────────────┐
                 │ Core/Src/main.c (CubeMX)     │
                 │ 時鐘、MPU、ADC/TIM/DMA/USART │
                 └──────────────┬───────────────┘
                                │ App_Init / App_Loop
                 ┌──────────────▼───────────────┐
                 │ App/Src/app.c                │
                 │ 啟動順序、主迴圈、printf     │
                 └───┬──────────┬───────────┬───┘
                     │          │           │
          ┌──────────▼──┐  ┌────▼─────┐  ┌──▼─────────┐
          │ acq.c       │  │ net_udp  │  │ ui.c       │
          │ acq_ring.c  │  │          │  │            │
          └──────┬──────┘  └────┬─────┘  └──┬─────────┘
                 │              │           │
                 └──────────────┴───────────┘
                        共用 acq.h / main.h
```

相依大致單向，但有兩個例外（見 SR-02）：

- `app.c` → `ui.h`（`UI_Init`／`UI_Loop`／`UI_SetFault`）
- `ui.c` → `app.h`（`App_TestStall`／`App_GetLastBlock`）

---

## 3. 模組邊界與所有權

這是本專案最值得肯定的部分。

1. **CubeMX 邊界**：`Acq_Init()` 不再配置任何週邊，只驗證生成值並啟動傳輸
   （`App/Src/acq.c:95`）。`hadc1`／`htim2` 以 `extern` 取用，不重複定義。
2. **USER CODE 保護**：`scripts/cubemx.ps1` 在生成後檢查 `App_Init`／`MX_LWIP_Init`
   是否仍存在，避免 `main.c` 被覆蓋而失去應用程式碼。
3. **單一真相來源**：`DAQBoard.ioc` 同時描述腳位、ADC 順序、取樣時間、DMA 與 NVIC。
   `scripts/cubemx.ps1` 已移除先前的手動 HAL 修補，`cubemx.cmd -DryRun` 可達 0 差異。
4. **建置期契約**：`_Static_assert(sizeof(DaqHeader) == 28u, ...)`
   （`App/Src/net_udp.c:37`）讓封包格式錯誤在編譯期失敗，而非上機才發現。
5. **時脈一致性守衛**：`acq_validate_clock()`（`App/Src/acq.c:63`）把「`.ioc` 過期」
   從靜默降速轉為可見故障（`FAULT: TIM2 clock`），已在硬體上實測。

**建議維持的不變量**

- `App/` 不得呼叫 `HAL_ADC_Init`、`HAL_TIM_Base_Init`、`HAL_DMA_Init`、`HAL_NVIC_*`。
- `Core/` 只透過 `App_Init`／`App_Loop` 與應用層接觸。
- 新增週邊一律先寫進 `.ioc`，再生成，不手寫進 `App/`。

---

## 4. 各模組評析

### 4.1 `acq.c` / `acq_ring.c`

**優點**

- 職責單一：緩衝、回呼、啟動、統計、故障。
- 區塊發布順序正確：DMA half/full → `AcqRing_Push` → 主迴圈 `Acq_PopBlock`。
- 環形緩衝為 drop-newest，生產者不移動消費者索引，符合檔案註解與 `AGENTS.md` 的不變量。
- 生產者與消費者兩側都有 `__DMB()`（`acq_ring.c:32,40,50`）。
- 統計有 `Acq_ResetStats()` 以 `__disable_irq()` 保護基準值（`acq.c:145`）。

**注意**

- `Acq_GetStats()`（`acq.c:132`）讀取多個計數器時**未關中斷**，可能取得
  「produced 已增加、consumed 尚未增加」的中間狀態。影響僅為顯示，不影響資料。
- ADC 內部通道使用 480 週期取樣，兩個內部通道合計約 53 µs／100 µs 週期，
  佔用率約 59%（詳見 SR-13）。

### 4.2 `net_udp.c`

**優點**

- 控制與資料平面共用一個 `udp_pcb`，但目的地位址與埠分離管理，語意清楚。
- `Net_IsStreaming()` 同時考慮 link 狀態，避免 link down 時誤報串流中。
- 封包標頭用 packed struct + 靜態斷言，欄位順序即 wire format。
- CRC-16/CCITT-FALSE 與主機端 `udp_receiver.py` 一致。
- 命令解析使用 `strcasecmp`，大小寫不敏感；緩衝長度有上限（`cmd[64]`）。
- 所有 LwIP 呼叫都在主迴圈輪詢環境（`NO_SYS=1`），沒有跨情境競態。

**注意**

- 每個資料包都 `pbuf_alloc(PBUF_TRANSPORT, 668, PBUF_RAM)` 後釋放
  （`net_udp.c:192-204`）。156 Hz 下的 heap 往返可接受，但沒有量測 high-water。
- `Net_Init()` 以常數 `192,168,1,106` 初始化目的位址（`net_udp.c:107`），
  與 `NET_DEFAULT_IP` 巨集（`net_udp.h:13`）重複定義。
- 傳送失敗與 backpressure 都計入 `s_skipped`，但**不消耗 sequence**，
  因此主機的 `lost(seq)` 不會反映 TX 端跳過，只能從 timestamp 間隙看出（見 SR-15）。

### 4.3 `ui.c`

**優點**

- LED 狀態機以 `HAL_GetTick()` + 無號減法計時，無阻塞延遲。
- 按鍵同時輪詢 PC13 與 PA0，容忍跳線設定差異（`ui.c:74-82`）。
- CLI 解析有長度上限、退格處理與未知命令回覆。
- 儀表板與緊湊模式共用同一份統計快照。

**注意**

- 597 行同時承擔五種職責：LED 時序、儀表板格式化、CLI 解析、按鍵狀態機、
  UART RX ISR。任何一項變更都需在此檔案中導航（見 SR-01）。
- UART RX 環形緩衝缺少 `__DMB()`，與 `acq_ring.c` 的做法不一致（見 SR-06）。
- 檔頭註解稱「本板使用 PA0」（`ui.c:31-33`），與 `AGENTS.md` 的「B1 在 PC13」
  互相矛盾；程式同時輪詢兩者，行為正確，但註解需修正（見 SR-12）。

### 4.4 `app.c`

**優點**

- 啟動順序清楚：`Acq_Init` → `Net_Init` → `UI_Init`，網路失敗不影響取樣。
- 主迴圈每次只處理一個區塊，讓傳送路徑有界，並以 16 格環形緩衝吸收抖動。
- `__io_putchar` 集中處理 printf retarget，`stdout` 設為無緩衝。

**注意**

- `__io_putchar()` 每個位元組呼叫一次 `HAL_UART_Transmit(..., 20 ms)`
  （`app.c:25-35`），屬於阻塞式輸出（見 SR-03）。
- `App_Init()` 忽略 `Acq_Init()` 的回傳值，僅事後檢查 `Acq_HasFault()`；
  行為正確，但呼叫端無法區分「初始化失敗」與「稍後故障」。

### 4.5 CubeMX 生成層

- `Core/Src/main.c` 的初始化順序為
  `MX_GPIO_Init → MX_DMA_Init → MX_I2C1_Init → MX_USART3_UART_Init →
  MX_USB_OTG_FS_PCD_Init → MX_LWIP_Init → MX_ADC1_Init → MX_TIM2_Init → App_Init`，
  符合「DMA 先於 ADC、ADC/TIM 先於 App」的要求。
- ETH 採輪詢（`MX_LWIP_Process()`），未啟用 `ETH_IRQn`，因此中斷優先權只需考慮
  `DMA2_Stream0`（5）、`TIM2`（6）、`USART3`（6），層級簡單且無倒置。
- 生成檔不可手改，這一點在 `AGENTS.md` 與 `docs/ADC_CONFIG.md` 都有明確規範。

---

## 5. 並行模型與中斷安全

| 執行環境 | 優先權 | 工作 |
|---|---|---|
| `DMA2_Stream0_IRQHandler` | 5 | ADC half/full → `AcqRing_Push` |
| `TIM2_IRQHandler` | 6 | `ADC_CR2_SWSTART` |
| `USART3_IRQHandler` | 6 | 位元組進 RX ring |
| 主迴圈 | — | LwIP 輪詢、區塊傳送、UI、CLI |

**評估**

- 生產者（DMA ISR）與消費者（主迴圈）之間是標準 SPSC，且索引為 `volatile`。
- `DMA2_Stream0` 優先權高於 `TIM2`／`USART3` 是合理的：取樣資料不可被 console 延遲。
- ISR 內沒有 `printf`、沒有動態配置、沒有阻塞呼叫，符合專案規則。
- 唯一缺少屏障的是 UART RX ring（SR-06）；在 D-cache 關閉、單核 M7 上實務可行，
  但與 `acq_ring` 的做法不一致，建議補齊以維持統一模型。

---

## 6. 資源使用與即時性

| 項目 | 數值 | 備註 |
|---|---:|---|
| RAM 使用 | 46,952 B / 320 KB（14.33%） | 含 16 格環形緩衝、LwIP heap |
| FLASH 使用 | 56,916 B / 1 MB（5.43%） | |
| 環形緩衝 | 16 × 648 B ≈ 10.4 KB | 可吸收約 102 ms |
| DMA 緩衝 | 2 × 640 B | 32-byte 對齊 |
| LwIP heap | 16,384 B | 每包 668 B |
| 區塊產生率 | 156.25 blocks/s | 10 kHz ÷ 64 |
| ADC 掃描時間 | 約 59 µs / 100 µs | 內部通道佔 53 µs |

**即時性觀察**

- 每個 100 µs 週期中有約 59% 的時間 ADC 正在轉換，這是目前架構的天然上限；
  若未來要加入 A3–A5（ADC3）或提高內部通道取樣率，需重新計算時序預算。
- 傳送路徑每個迴圈處理一個 668 B 封包，約 6.4 ms 的資料量在約 53 µs 內送出
  （100 Mbit 理論值），實際受限於 LwIP 與記憶體複製，但仍遠低於 6.4 ms。
- 主要抖動來源是 console 輸出與 `HAL_ETH_Transmit` 的有限等待。

---

## 7. 錯誤處理與容錯

**做得好的地方**

- 取樣初始化失敗會進入可見故障：LED 閃爍、每秒 `FAULT:`、`acq: stopped`。
- 網路初始化失敗與取樣失敗分開處理（`app.c:46-57`）。
- DMA 錯誤有計數器，`Acq_TestFault()` 可主動注入測試。
- 時脈不符會在啟動時被攔下，而不是靜默降速。

**缺口**

- 沒有獨立看門狗（IWDG），主迴圈卡死無法恢復（SR-05）。
- `HAL_ADC_ErrorCallback` 只累加計數，不嘗試重啟 DMA（見 `AGENTS.md` 的已知取捨）。
- UDP 控制平面無驗證與限流，任何同網段主機都能切換串流目的地（實驗室可接受）。

---

## 8. 可測試性與驗證

**優點**

- 四個測試鉤子涵蓋主要失效模式，且有文件化的預期證據。
- `tools/udp_receiver.py` 驗證封包率、CRC、sequence、timestamp 間隙與 VREF 範圍。
- `tools/stream_lifecycle.py` 驗證 START／STOP／目的地替換／link down 拒絕。
- 本次審查前後的實測結果一致：10.00–10.01 kSPS/ch、0 invalid、0 board drop。

**缺口**

- 沒有單元測試，也沒有 host 端編譯純邏輯（`AcqRing_*`、`crc16_ccitt`、
  封包標頭）的測試 target。這些程式碼實際上可在 PC 上編譯測試。
- 測試鉤子與量產邏輯混在一起，無法用一個編譯開關關閉（SR-08）。

---

## 9. 建置系統

**優點**

- CMake + Ninja，toolchain file 隔離，`-Wall -Wextra`，C11。
- `DAQ_BOARD_IP` 以 cache 變數注入，支援多板同一份原始碼。
- 自動產生 `.bin`／`.hex`／`.map` 與 `compile_commands.json`。
- `CONFIGURE_DEPENDS` 讓新增檔案自動被偵測。

**注意**

- `file(GLOB_RECURSE HAL_SOURCES Drivers/.../Src/*.c)` 會編譯整個 HAL，即使只用到部分模組；
  目前 116 個編譯單元，換來的是「不會漏檔」的簡單性。可接受，但可考慮明確清單以縮短建置時間。
- 全域 `-Wno-unused-parameter` 會掩蓋真正的未使用參數；且未啟用 `-Werror`。
- 沒有 `ctest`／`add_test`，驗證完全依賴硬體與 Python 工具。

---

## 10. 風險與建議清單

| ID | 嚴重度 | 位置 | 問題 | 建議 |
|---|---|---|---|---|
| SR-01 | 中 | `App/Src/ui.c` | 597 行多功能模組，變更成本高 | 拆為 `ui_leds.c`、`ui_console.c`、`ui_dashboard.c`、`ui_button.c`，以小型 context struct 傳遞狀態 |
| SR-02 | 中 | `app.c` ↔ `ui.c` | 模組雙向相依（`App_TestStall`／`App_GetLastBlock` 反向呼叫） | 抽出 `bench.h`（測試鉤子）或把 last-block 存取移到 `acq` |
| SR-03 | 中 | `App/Src/app.c:25-35` | printf 逐位元阻塞，每字元等待上限 20 ms；console 停止排空時會拖住主迴圈 | 加入 UART TX ring（ISR 驅動），或將 timeout 降為 1–2 ms 並計數逾時 |
| SR-04 | 中 | `acq.c:132`、`net_udp.c:217` | 多計數器快照非原子，UI 可能顯示不一致 | 以短臨界區（`__disable_irq`）或 sequence-lock 包住快照 |
| SR-05 | 中 | 全域 | 無看門狗，卡死無法恢復 | 啟用 IWDG（約 2 s），在 `App_Loop()` 正常路徑餵狗；故障模式不餵狗 |
| SR-06 | 低 | `ui.c:567-580` | UART RX ring 缺少 `__DMB()` | 在寫入資料與更新 `s_rx_head` 之間、讀取 head 與資料之間補屏障 |
| SR-07 | 低 | `net_udp.c:107` | 目的 IP 硬編碼，未使用 `NET_DEFAULT_IP` | 改用 `ip4addr_aton(NET_DEFAULT_IP, ...)` 或共用常數 |
| SR-08 | 低 | `ui.c:314-355` | 測試鉤子無條件編入量產映像 | 以 `#if DAQ_ENABLE_TEST_HOOKS` 包住，Release 預設關閉 |
| SR-09 | 低 | `DAQBoard.ioc` + `CMakeLists.txt` | 板子 IP 在兩處設定，`.ioc` 的 `LWIP.IP_ADDRESS` 實際被覆蓋 | 文件標明以 CMake 為準，或移除 `.ioc` 中的 IP |
| SR-10 | 低 | `net_udp.c:192` | 每包 668 B pbuf 往返，未量測 heap high-water | 以 `mem_malloc` 統計或 `MEMP_STATS` 量測；必要時改用固定 TX pbuf |
| SR-11 | 低 | `CMakeLists.txt:68-77` | 全域關閉未使用參數警告、無 `-Werror` | 針對 `App/` 啟用更嚴格選項，或加入 CI 警告門檻 |
| SR-12 | 低 | `ui.c:31-33` | 註解稱本板使用 PA0，與 `AGENTS.md` 的 PC13 矛盾 | 修正註解為「預設 PC13，亦輪詢 PA0」 |
| SR-13 | 資訊 | `acq.c`／`.ioc` | 內部通道 480 週期取樣佔 59% 週期 | 新增通道前重算時序；必要時降低內部通道取樣率或分時掃描 |
| SR-14 | 資訊 | `Core/Src/main.c` MPU | D-cache 關閉；若啟用需維護 DMA 緩衝 | 啟用前先將 ADC/ETH 緩衝設為 non-cacheable 或加入 clean/invalidate |
| SR-15 | 資訊 | `net_udp.c:170-214` | TX skip 不消耗 sequence，主機 `lost(seq)` 不反映背壓 | 在 `docs/UDP_PROTOCOL.md` 明確說明，或改為 skip 也遞增 sequence |

---

## 11. 建議重構路線

### 第一階段（韌性，建議優先）

1. **SR-03**：把 console 輸出改為 TX ring + `HAL_UART_Transmit_IT`，
   或在 `__io_putchar` 改用極短 timeout 並記錄丟棄次數。
2. **SR-05**：加入 IWDG，並在 `App_Loop()` 尾端餵狗；`Acq_HasFault()` 時停止餵狗。
3. **SR-04**：統計快照加臨界區，讓 `status` 的 produced/consumed/dropped 自洽。

### 第二階段（結構）

4. **SR-01**：拆分 `ui.c`。建議先抽出「CLI 解析」與「儀表板格式化」兩個純函式模組，
   這兩者不需要 HAL，可直接在主機端測試。
5. **SR-02**：把 `App_TestStall`／`App_TestStalled`／`App_GetLastBlock` 移到
   `bench.h`／`acq`，消除 `app ↔ ui` 反向相依。
6. **SR-08**：以編譯開關隔離測試鉤子。

### 第三階段（品質）

7. **SR-06／SR-07／SR-12**：一致性修正，成本低。
8. 建立 host 端單元測試 target：`AcqRing_*`、`crc16_ccitt`、封包標頭佈局。
9. **SR-10／SR-11**：量測 heap high-water，調整警告選項。

---

## 12. 結論

此專案的結構已經達到「可以長期維護」的水準：硬體配置與應用邏輯分離、通訊協定有契約、
失效模式可見且可測試。這次把 ADC/TIM/DMA 遷入 CubeMX 之後，`acq.c` 從 345 行降到 220 行，
且移除了重複初始化與 IRQ 定義，是明確的結構改善。

目前最值得投入的三件事，依序是：

1. **讓 console 輸出非阻塞**（避免單一週邊拖垮取樣迴圈）。
2. **加入看門狗**（讓無人值守的 DAQ 能自行恢復）。
3. **拆分 `ui.c` 並消除 `app ↔ ui` 反向相依**（降低後續功能成長的摩擦）。

其餘項目屬於一致性與量測層面的改善，可在後續變更中逐步處理，不需要一次到位。
