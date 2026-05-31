# BMS Simulink 模型 复习文档

> 面向 HIL 测试面试的 BMS 知识体系，涵盖模型结构、SOC/SOH 算法、均衡策略、故障保护、Simulink 建模实践。

---

## 一、BMS 系统总览

### 1.1 BMS 在整车中的位置

```
┌────────────────────────────────────────────────────────────┐
│                      整车电气架构                           │
│                                                            │
│  ┌──────┐  ┌──────┐  ┌──────┐  ┌──────┐  ┌──────┐        │
│  │ VCU  │  │ MCU  │  │ BMS  │  │ OBC  │  │ DCDC │        │
│  └──┬───┘  └──┬───┘  └──┬───┘  └──┬───┘  └──┬───┘        │
│     └─────────┴─────────┴───┬─────┴─────────┘             │
│                             │                              │
│                    ┌────────┴────────┐                     │
│                    │   CAN 网络       │                     │
│                    │  (动力CAN 500k)  │                     │
│                    └────────┬────────┘                     │
│                             │                              │
│  ┌──────────────┐  ┌───────┴───────┐  ┌──────────────┐    │
│  │ 电池包        │  │  高压配电箱   │  │  热管理系统    │    │
│  │ (96串锂离子)  │  │ (继电器/熔断器)│  │ (液冷/PTC加热) │    │
│  └──────────────┘  └───────────────┘  └──────────────┘    │
└────────────────────────────────────────────────────────────┘
```

### 1.2 BMS 核心功能框图

```
┌──────────────────────────────────────────────────────────────────┐
│                           BMS 主控                                │
│                                                                   │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐               │
│  │  信号采集    │  │  状态估计    │  │  均衡管理    │               │
│  │             │  │             │  │             │               │
│  │ ·单体电压   │→│ ·SOC 估计   │  │ ·被动均衡   │               │
│  │ ·温度(NTC)  │  │ ·SOH 估计   │  │ ·主动均衡   │               │
│  │ ·总电流(Hall)│  │ ·SOP 估计   │  │ ·均衡策略   │               │
│  │ ·总电压     │  │ ·SOF 估计   │  │             │               │
│  └─────────────┘  └─────────────┘  └─────────────┘               │
│                                                                   │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐               │
│  │  故障诊断    │  │  继电器控制  │  │  热管理      │               │
│  │             │  │             │  │             │               │
│  │ ·过压/欠压  │  │ ·预充继电器  │  │ ·风扇控制   │               │
│  │ ·过温/低温  │  │ ·主正继电器  │  │ ·水泵控制   │               │
│  │ ·过流/短路  │  │ ·主负继电器  │  │ ·PTC 加热   │               │
│  │ ·绝缘故障   │  │ ·快充继电器  │  │ ·液冷阀控制 │               │
│  │ ·通信故障   │  │ ·时序控制    │  │             │               │
│  └─────────────┘  └─────────────┘  └─────────────┘               │
│                                                                   │
│  ┌─────────────────────────────────────────────────────┐         │
│  │                  通信 (CAN / LIN / SPI)              │         │
│  │  ·与VCU通信: 电池状态/充放电能力/故障状态             │         │
│  │  ·与充电桩通信: GB/T 27930 快充握手                  │         │
│  │  ·与从板通信: 菊花链 (isoSPI / CAN)                 │         │
│  └─────────────────────────────────────────────────────┘         │
└──────────────────────────────────────────────────────────────────┘
```

---

## 二、Simulink 模型结构

### 2.1 顶层模型架构

```
BMS_TopLevel.slx
│
├── [子系统] Signal_Acquisition    — 信号采集与预处理
│   ├── Voltage_Sensing             — 单体电压采样 + 滤波
│   ├── Temperature_Sensing         — NTC 温度采集 + 线性化
│   ├── Current_Sensing             — Hall 电流采集 + 零点校正
│   └── Isolation_Detection        — 绝缘电阻检测 (注入法/电桥法)
│
├── [子系统] State_Estimation      — 状态估计算法
│   ├── SOC_Estimation             — 安时积分 + EKF + OCV 校正
│   ├── SOH_Estimation             — 容量估计 + 内阻估计
│   ├── SOP_Estimation             — 峰值功率估计
│   └── Cell_Model                 — 电池等效电路模型 (Thevenin 1阶/2阶)
│
├── [子系统] Balancing_Control     — 均衡控制
│   ├── Balance_Strategy           — 均衡策略 (目标SOC/压差判断)
│   ├── Passive_Balancing          — 被动均衡 (PWM 控制放电电阻)
│   └── Balance_Monitor            — 均衡状态监控
│
├── [子系统] Fault_Diagnosis       — 故障诊断
│   ├── OverVoltage_Detection      — 过压检测 (单体/总压)
│   ├── UnderVoltage_Detection     — 欠压检测
│   ├── OverTemp_Detection         — 过温检测
│   ├── OverCurrent_Detection      — 过流检测 (放电/充电)
│   ├── ShortCircuit_Detection     — 短路检测 (硬件+软件)
│   ├── Isolation_Fault            — 绝缘故障判断
│   ├── Sensor_Fault               — 传感器故障 (合理性/卡滞/跳变)
│   └── DTC_Manager                — DTC 状态机 (ISO 14229)
│
├── [子系统] Relay_Control         — 继电器控制
│   ├── Power_Up_Sequence          — 上电时序 (预充→主正→主负)
│   ├── Power_Down_Sequence        — 下电时序
│   ├── Precharge_Logic            — 预充逻辑 (ΔV < 20V 闭合主继电器)
│   └── FastCharge_Sequence        — 快充握手+上电时序
│
├── [子系统] Thermal_Management    — 热管理
│   ├── Cooling_Strategy           — 冷却策略 (风扇/水泵)
│   ├── Heating_Strategy           — 加热策略 (PTC)
│   └── Temperature_Prediction     — 温升预测
│
└── [子系统] CAN_Communication     — CAN 通信
    ├── TX_Message_Builder         — 发送报文组装 (信号→物理值)
    ├── RX_Message_Parser          — 接收报文解析 (物理值→信号)
    └── Signal_Database            — DBC 信号映射
```

### 2.2 Simulink 建模规范

```
模型层次:
  TopLevel → 子系统 → 原子子系统 → 基本模块

信号命名:
  V_Cell_01 [V]          — 单体电压 01, 单位 V
  T_Bat_Max [degC]       — 电池最高温度, 单位 °C
  I_Bat [A]              — 电池总电流 (放电为正)
  SOC [%]                — SOC 百分比
  Flag_OverVoltage [bool] — 过压故障标志

数据类型:
  物理信号: single/double
  逻辑信号: boolean
  枚举状态: Stateflow Enum
  定点数:   fixdt(1,16,0.01,0) — 嵌入式部署

求解器:
  连续模型: ode3 (Bogacki-Shampine) 定步长 1ms
  离散模型: 离散定步长 10ms (BMS主频)
  推荐:     多速率模型, 关键路径 1ms, 通用逻辑 10ms
```

---

## 三、SOC 估计 — 核心算法

### 3.1 电池等效电路模型 (ECM)

#### 一阶 Thevenin 模型

```
         R0          Rp
   ┌────/\/\/\────┬──/\/\/\───┬──────┐
   │              │           │      │
   │              └────||─────┘      │
   │                  Cp            │
   │                                │
  VOCV(SOC)                        Vt (端电压)
   │                                │
   └────────────────────────────────┘

电路方程:
  dVp/dt = -Vp/(Rp×Cp) + I/Cp      — 极化电压动态
  Vt = VOCV(SOC) - I×R0 - Vp       — 端电压
```

#### 二阶 Thevenin 模型

```
         R0          Rp1         Rp2
   ┌────/\/\/\────┬──/\/\/\──┬──/\/\/\──┬──────┐
   │              │          │          │      │
   │              └──||──────┘          │      │
   │                 Cp1               │      │
   │                            ┌─────||──────┘
   │                            │      Cp2
  VOCV(SOC)                    │
   │                            │
   └────────────────────────────┘

  Rp1/Cp1 — 电化学极化 (秒级时间常数)
  Rp2/Cp2 — 浓差极化 (分钟级时间常数)
```

### 3.2 安时积分法 (Coulomb Counting)

```
                   1    t
    SOC(t) = SOC₀ - ── × ∫ η × i(τ) dτ
                   Cn   0

    SOC₀   — 初始 SOC (上次下电保存值或 OCV 查表)
    Cn     — 电池当前可用容量 (Ah), Cn = Cn_nominal × SOH
    η      — 库伦效率
             充电 η ≈ 0.98 (LiFePO₄ η ≈ 0.99)
             放电 η ≈ 0.99
    i(τ)   — 电流 (A), 放电为正

优点: 实时性好, 计算简单
缺点: 累积误差 → 需定期 OCV/EKF 校正
```

**Simulink 实现**:

```
离散积分器 (Discrete-Time Integrator):
  Gain: -η×Δt/Cn
  Input: I_Bat
  Initial Condition: SOC_init (来自 Memory 或 OCV 查表)
  Output: SOC_Ah

  SOC_Ah(k) = SOC_Ah(k-1) - (η×Δt/Cn) × I_Bat(k)
```

### 3.3 OCV 法 (开路电压法)

```
    SOC = f⁻¹(OCV)

    OCV = Vt + I×R0 + Vp1 + Vp2   (消除 IR 降和极化电压)

    SOC-OCV 曲线特征 (磷酸铁锂 LiFePO₄):
      SOC 10-90%: OCV 在 3.25-3.35V, 斜率极低(~1mV/%) → SOC 对 OCV 不敏感
      SOC 0-10% 和 90-100%: OCV 变化剧烈 → 适合校正

    SOC-OCV 曲线特征 (三元 NCM):
      全范围 SOC 0-100%: OCV 3.2-4.2V, 斜率较高 → 适合 OCV 查表

适用场景:
  - 车辆静置 > 30min (极化消退后) 初始 SOC 计算
  - 低 SOC (< 10%) 和高 SOC (> 90%) 在线校正
```

**Simulink 实现**:

```
1-D Lookup Table:
  Table data: SOC = [0, 5, 10, ..., 95, 100]
  Breakpoints: OCV = [2.5, 3.20, 3.25, ..., 3.40, 3.60]  (LiFePO₄ 示例)

Enable 条件 (OCV 校正仅在静置时):
  |I_Bat| < 0.5A 持续 > 30min
  AND 极化电压 Vp < 5mV (通过模型估算)
```

### 3.4 扩展卡尔曼滤波 (EKF) — 核心融合算法

#### 3.4.1 状态空间模型 (一阶 ECM)

```
状态向量:  x = [SOC; Vp]
输入:      u = I (电流)
输出:      y = Vt (端电压)

状态方程 (非线性):
  ┌          ┐   ┌                     ┐
  │ SOC(k+1) │ = │ SOC(k) - Δt/Cn×I(k) │ + w(k)
  │ Vp(k+1)  │   │ A×Vp(k) + B×I(k)    │
  └          ┘   └                     ┘

  其中:
    A = exp(-Δt/(Rp×Cp))     — 极化衰减系数
    B = Rp×(1 - exp(-Δt/(Rp×Cp))) — 极化激励系数

观测方程 (非线性):
  Vt(k) = OCV(SOC(k)) - I(k)×R0 - Vp(k) + v(k)

  w(k) ~ N(0, Q)  过程噪声
  v(k) ~ N(0, R)  测量噪声 (电压测量误差)
```

#### 3.4.2 EKF 递推五步法

```
步骤1 — 预测状态:
  x̂(k|k-1) = f(x̂(k-1), u(k))
  
  SOC_pred = SOC(k-1) - (Δt/Cn)×I(k)
  Vp_pred  = A×Vp(k-1) + B×I(k)

步骤2 — 预测协方差:
  P(k|k-1) = A(k)×P(k-1)×A(k)^T + Q
  
  A(k) = ∂f/∂x |x̂(k-1):
       ┌           ┐
       │ 1     0   │
  A =  │           │
       │ 0     A   │   (A = exp(-Δt/(Rp×Cp)))
       └           ┘

步骤3 — 计算卡尔曼增益:
  K(k) = P(k|k-1)×H(k)^T × [H(k)×P(k|k-1)×H(k)^T + R]⁻¹
  
  H(k) = ∂h/∂x |x̂(k|k-1):
  H = [dOCV/dSOC(SOC_pred),  -1]   (对 SOC 和 Vp 的偏导)

步骤4 — 更新状态 (利用电压测量):
  x̂(k) = x̂(k|k-1) + K(k)×[Vt_measured - Vt_predicted]
  
  创新 (Innovation): ỹ(k) = Vt_measured - Vt_predicted
  Vt_predicted = OCV(SOC_pred) - I(k)×R0 - Vp_pred

步骤5 — 更新协方差:
  P(k) = [I - K(k)×H(k)] × P(k|k-1)
```

#### 3.4.3 EKF 参数整定

```matlab
% Q 矩阵 — 过程噪声协方差
% Q 越大 → 更信任测量, 收敛快但波动大
Q = diag([1e-6,  1e-4]);   % [SOC噪声, Vp噪声]
                            % SOC 噪声用小的值 → 平滑
                            
% R 矩阵 — 测量噪声协方差  
% R 越大 → 更信任模型, 响应慢但稳定
R = 0.01;                    % 端电压测量噪声 (V²)
                             % 0.01 → 标准差 0.1V, 合理

% P0 — 初始协方差 (反映初始状态不确定度)
P0 = diag([0.01,  0.1]);   % SOC不确定度~10%, Vp不确定
```

#### 3.4.4 EKF Simulink 实现

```
MATLAB Function 模块 (ekf_update):

function [SOC, Vp, P] = ekf_update(SOC_prev, Vp_prev, P_prev, I, Vt_meas, dt, Cn, R0, Rp, Cp)
    
    % 模型参数
    tau = Rp * Cp;
    A_d = exp(-dt/tau);
    B_d = Rp * (1 - exp(-dt/tau));
    
    % === 预测 ===
    SOC_pred = SOC_prev - (dt/Cn) * I;
    Vp_pred = A_d * Vp_prev + B_d * I;
    
    % OCV 查表
    OCV_SOC = ocv_lookup(SOC_pred);   % 1-D Lookup Table
    dOCV = ocv_slope(SOC_pred);       % dOCV/dSOC (查表或差分)
    Vt_pred = OCV_SOC - I * R0 - Vp_pred;
    
    % 雅可比
    A_k = [1, 0; 0, A_d];
    H_k = [dOCV, -1];
    
    % 预测协方差
    Q = diag([1e-6, 1e-4]);
    P_pred = A_k * P_prev * A_k' + Q;
    
    % === 更新 ===
    R = 0.01;
    S = H_k * P_pred * H_k' + R;
    K = P_pred * H_k' / S;             % 卡尔曼增益
    
    innovation = Vt_meas - Vt_pred;    % 创新
    
    % 更新状态
    x_est = [SOC_pred; Vp_pred] + K * innovation;
    SOC = x_est(1);
    Vp = x_est(2);
    
    % 更新协方差
    P = (eye(2) - K * H_k) * P_pred;
end
```

#### 3.4.5 EKF 收敛特性

```
初始 SOC 偏差 20% 时:
  - 前 1-2min 快速收敛至误差 < 5%
  - 5min 后稳定在误差 < 2%
  
SOC 误差 = |SOC_EKF - SOC_True|

关键条件:
  - 电流持续充放电 (无电流时 Vp→0, 模型退化, 只能依赖安时积分)
  - 电池温度 > 0°C (低温时模型参数 R0/Rp/Cp 变化大)
```

### 3.5 SOC 融合策略

```
┌─────────────────────────────────────────────────────┐
│                 SOC 融合策略                          │
│                                                      │
│  输入: SOC_Ah (安时积分), OCV_SOC, Model_Confidence  │
│  输出: SOC_Display (仪表显示), SOC_BMS (内部控制)     │
│                                                      │
│  ┌─────────┐                                         │
│  │ 上电自检 │                                         │
│  └────┬────┘                                         │
│       ▼                                              │
│  ┌──────────────┐    Yes    ┌──────────────────┐     │
│  │ 静置 > 30min? │─────────→│ SOC_init = OCV法 │     │
│  │ & |I| < 0.5A? │          └──────────────────┘     │
│  └──────┬───────┘                                     │
│         │ No                                          │
│         ▼                                             │
│  ┌──────────────────────────┐                        │
│  │ SOC_init = 上次下电存储值  │                        │
│  └────────────┬─────────────┘                        │
│               ▼                                      │
│  ┌──────────────────────────────────────┐            │
│  │            EKF 融合估计               │            │
│  │  SOC_Ah + Vt测量 → EKF → SOC(k)      │            │
│  └────────────┬─────────────────────────┘            │
│               ▼                                      │
│  ┌──────────────────────────────────────┐            │
│  │  边界条件检查:                         │            │
│  │  · |I| < 1A 持续60s → OCV校正         │            │
│  │  · SOC < 5% → 强制低电量保护           │            │
│  │  · SOC > 100% → 钳位                   │            │
│  └────────────┬─────────────────────────┘            │
│               ▼                                      │
│          SOC_Display / SOC_BMS                       │
└─────────────────────────────────────────────────────┘
```

---

## 四、SOH 估计

### 4.1 容量估计法

```
SOH_capacity = C_current / C_nominal × 100%

充电积分法 (最常用):
  满充过程: SOC 从 SOC₁→SOC₂ (例如 20%→80%)
  实际充入容量: C_charged = ∫ I_charge × η dt
  
  C_current = C_charged / (SOC₂ - SOC₁)

  示例:
    SOC₁ = 20%, SOC₂ = 80%, C_charged = 30Ah
    C_current = 30 / 0.6 = 50Ah
    SOH = 50 / 55 (额定) × 100% = 90.9%

条件:
  - 温度 15-35°C (标准条件)
  - 充电电流 < 0.5C (小倍率, 减少极化影响)
  - SOC 差 > 40% (> 20Ah 积分, 降低相对误差)
```

### 4.2 内阻估计法

```
SOH_resistance = (R_EOL - R_current) / (R_EOL - R_BOL) × 100%

R0 估计:
  利用电流阶跃时的瞬态电压变化:

  R0 = |ΔV| / |ΔI|

  示例: 电流从 0A→50A, 电压瞬时从 350V→345V
  R0 = |345-350| / |50-0| = 5/50 = 0.1Ω

  Rp 估计:
  利用稳态电压：V_steady - OCV = I × (R0 + Rp)
  总内阻 R_total = R0 + Rp = |V_steady - OCV| / |I|

HIL 测试:
  - 注入不同 SOC 下的脉冲电流, 验证 BMS 内阻计算结果
  - 模拟老化电池 (增大内阻), 验证 SOH 是否下降
```

### 4.3 SOP (State of Power) — 峰值功率估计

```
SOP = min(P_voltage_limit, P_current_limit, P_SOC_limit)

电压限制:
  P_voltage_discharge = Vt_min × (OCV - Vt_min) / R_total
  (防止放电时端电压低于 V_min, 如 2.8V/节)

  P_voltage_charge = Vt_max × (Vt_max - OCV) / R_total
  (防止充电时端电压高于 V_max, 如 4.2V/节)

电流限制:
  P_current = OCV × I_max - I_max² × R_total
  I_max 由电池规格决定 (如 3C 持续, 5C 10s 峰值)

SOC 限制:
  SOC > 90%: 限制充电功率
  SOC < 10%: 限制放电功率

最终输出:
  SOP_Charge_30s  [kW]   — 30秒充电峰值功率
  SOP_Discharge_30s [kW] — 30秒放电峰值功率
  SOP_Charge_Cont  [kW]  — 持续充电功率
  SOP_Discharge_Cont [kW] — 持续放电功率
```

---

## 五、均衡管理 (Cell Balancing)

### 5.1 被动均衡 (Passive Balancing)

```
原理: 高电压电芯并联放电电阻, 以热能形式消耗多余电量

电路:
  每个电芯并联:
    电芯正极 ─┬─── → AFE 采样
             │
             ├──/\/\/\──[开关]──┐
             │    R_balance     │
             │                 GND
             │
    电芯负极 ─┴─── → AFE 采样

参数选择:
  R_balance = V_cell_max / I_balance
  如: 4.2V / 0.1A = 42Ω (取 39Ω 或 47Ω 标称值)
  
  功率: P = 4.2V × 0.1A = 0.42W → 选用 1W 电阻 (降额)

均衡逻辑:
  IF V_cell_max - V_cell_min > 30mV           — 启动阈值
     AND V_cell_max > 3.5V                     — 只在 SOC > ~30% 均衡
     AND T_Bat < 45°C                          — 温度保护
  THEN
    打开最高电压电芯的均衡开关
    占空比 PWM, 如 80% ON / 20% OFF           — 防过热
```

**Simulink 实现**:

```
均衡选择逻辑 (Stateflow):

  [Idle] ───(Vmax-Vmin > 30mV) & (SOC > 30%) & (T < 45°C)──→ [Balancing]
  
  [Balancing]:
    entry: balance_cell = argmax(V_cell_array)
           pwm_duty = 0.8
    during: IF Vmax-Vmin < 10mV → [Idle]     — 均衡完成
            IF T > 50°C → [Pause]             — 过温暂停
            IF 均衡时间 > 3600s → [Pause]     — 超时保护
  
  [Pause]:
    entry: balance_cell = 0
           wait 60s → IF T < 45°C → [Balancing]
```

### 5.2 主动均衡 (Active Balancing)

```
类型对比:

┌──────────┬──────────────┬──────────┬──────────┬──────────┐
│   类型    │    原理       │  效率    │  成本    │  复杂度   │
├──────────┼──────────────┼──────────┼──────────┼──────────┤
│ 电容飞渡  │ 电容在电芯间切换│ ~85%    │   低     │   低     │
│ 电感转移  │ Buck-Boost 拓扑│ ~90%    │   中     │   中     │
│ 变压器    │ 多绕组反激     │ ~95%    │   高     │   高     │
│ 模块级    │ DC/DC 模组间   │ ~92%    │   高     │   中     │
└──────────┴──────────────┴──────────┴──────────┴──────────┘

主动均衡不需要 HIL 重点关注, 因为:
  - 均衡策略由 BMS 厂商固件实现
  - HIL 测试主要验证均衡使能条件和故障保护逻辑
```

---

## 六、故障诊断与保护

### 6.1 故障分级与响应

```
                     故障分级

  Level 1 (警告)          Level 2 (降级)         Level 3 (严重)
  ─────────────          ─────────────          ─────────────
  ·单体压差 > 50mV       ·单体过压 > 4.25V      ·单体过压 > 4.30V
  ·温度偏高 > 50°C       ·单体欠压 < 2.5V       ·单体欠压 < 2.0V
  ·SOC 偏差 > 5%         ·温度 > 60°C            ·温度 > 65°C
  ·绝缘电阻偏低           ·绝缘 < 100Ω/V          ·绝缘 < 50Ω/V
  ·均衡电流偏小           ·充电过流 > 1.1×Imax   ·放电短路
                         ·通信超时 > 500ms       ·碰撞信号触发
  
  响应: 亮告警灯          响应: 限功率至 50%      响应: 立即断开继电器
  功率不限制              发送降级 CAN 报文        发送紧急停机 CAN
```

### 6.2 关键故障检测算法

#### 6.2.1 过压/欠压检测

```
过压 (单体级):
  IF V_cell > V_OV_Threshold (如 4.25V)
     AND 持续时间 > Debounce_Time (如 2s)
  THEN
    Set DTC P1A01 (Over Voltage)

  Hysteresis: 故障清除需 V_cell < 4.15V 持续 5s

欠压 (单体级):
  IF V_cell < V_UV_Threshold (如 2.5V)
     AND 持续时间 > Debounce_Time (如 2s)
  THEN
    Set DTC P1A02 (Under Voltage)
```

**Simulink 实现**:

```
Comparator + Debounce:
  [V_cell] → [> 4.25] → [Debounce 2s] → [Set DTC]
  On 条件: 比较器输出 1 → 计时器+, 到 2s 触发
  Off 条件: 比较器输出 0 → 计时器→0 (或保持一个周期)
```

#### 6.2.2 绝缘检测

```
注入法原理:

  ┌──────────────────────┐
  │       电池包总正      │
  │         │             │
  │    ┌────┴────┐        │
  │    │  R_iso+  │       │   R_iso+ : 正极对地绝缘电阻
  │    │         │        │   R_iso- : 负极对地绝缘电阻
  │    └────┬────┘        │
  │         ├──── GND     │
  │    ┌────┴────┐        │
  │    │  R_iso-  │       │
  │    │         │        │
  │    └────┬────┘        │
  │         │             │
  │       电池包总负      │
  └──────────────────────┘

检测步骤:
  1. 测量初始电压 Vp0 (正极对地), Vn0 (负极对地)
  2. 在正极对地并联已知电阻 Rk (如 500kΩ)
  3. 测量 Vp1, Vn1
  4. 解方程:
       Vp0/R_iso+ = Vn0/R_iso-                          (初始)
       Vp1/R_iso+ + Vp1/Rk = Vn1/R_iso-                 (并入 Rk 后)
       
       → R_iso+ = Rk × (Vp0×Vn1 - Vn0×Vp1) / (Vn0×Vp1)
       → R_iso- = Rk × (Vp0×Vn1 - Vn0×Vp1) / (Vp0×Vn1 - Vp0×Vp1)
       
       R_iso = min(R_iso+, R_iso-)  取较差的

判定:
  R_iso > 500 Ω/V → 正常
  R_iso 100-500 Ω/V → 告警 (Level 1)
  R_iso 50-100 Ω/V → 降级 (Level 2)
  R_iso < 50 Ω/V → 紧急断开 (Level 3)
```

#### 6.2.3 传感器故障诊断

```
信号合理性检查:
  |∑V_cell - V_pack| < Threshold (如 5V)

  如果偏差 > 5V: 某单体电压采样故障或总压传感器故障

信号冻结检测:
  IF V_cell(t) == V_cell(t-1) == V_cell(t-2) ... 持续 > 10 次采样
     AND |I| > 5A (有充放电, 电压应该变化)
  THEN
    传感器可能冻结 (数据未刷新)

信号卡滞检测:
  IF 电压始终在不合理值 (如 5V, 而电芯物理上限 4.3V)
  THEN
    采样通道短路到 5V 电源轨

信号跳变检测:
  IF |V_cell(t) - V_cell(t-1)| > 跳变阈值 (如 0.5V/10ms)
  THEN
    信号异常跳变, 可能是 AFE 通信误码
```

### 6.3 DTC 状态机 (ISO 14229-1)

```
            ┌────────────────────────────────────────┐
            │          DTC 状态机                      │
            │                                         │
            │  ┌──────┐    testFailed    ┌──────────┐ │
            │  │ bit0 │─────────────────→│  bit1     │ │
            │  │  0   │←─────────────────│  (本循环)  │ │
            │  └──────┘  操作循环结束    └────┬─────┘ │
            │                                 │       │
            │                       连续失败 N 个循环  │
            │                                 │       │
            │                                 ▼       │
            │  ┌──────┐   Clear DTC     ┌──────────┐ │
            │  │ bit3 │←─────────────────│  bit2    │ │
            │  │confirmed│   (0x14服务)  │ pending  │ │
            │  └──────┘                 └──────────┘ │
            │                                         │
            │  bit4: testNotCompletedSinceLastClear   │
            │  bit5: testFailedSinceLastClear         │
            │  bit6: testNotCompletedThisOpCycle      │
            │  bit7: warningIndicatorRequested        │
            └────────────────────────────────────────┘
```

**Simulink Stateflow 实现**:

```
状态: [OK] [Pending] [Confirmed] [Aging] [Healing]

转换条件:
  OK → Pending: 首次检测到故障
  Pending → Confirmed: 连续 N 个操作循环检测到故障 (N=2 或 3)
  Confirmed → Aging: Clear DTC 命令 + 故障条件已消除
  Aging → OK: 完成 Aging 循环数 (如 40 个暖机循环)
  Confirmed → Confirmed: 故障复现 → 重新开始确认
```

---

## 七、继电器控制与上下电时序

### 7.1 上电时序

```
┌─────────────────────────────────────────────────────────────┐
│                      上电时序 (Power Up)                     │
│                                                              │
│  VCU唤醒 (KL15 ON)                                           │
│       │                                                      │
│       ▼                                                      │
│  BMS 自检 (单体电压/温度/绝缘)  ← 约 100ms                    │
│       │                                                      │
│       ▼ (自检OK)                                             │
│  闭合主负继电器 (Main-)                                      │
│       │                                                      │
│       ▼ (延时 20ms)                                          │
│  闭合预充继电器 (Precharge)                                   │
│       │                                                      │
│       ▼                                                      │
│  监测电容电压 V_cap...                                       │
│  V_cap = V_bat × (1 - e^(-t/(R_pre×C_dc-link)))             │
│       │                                                      │
│       ▼ (V_cap > 90% × V_bat  OR  5×τ 超时)                 │
│  闭合主正继电器 (Main+)                                      │
│       │                                                      │
│       ▼ (延时 20ms)                                          │
│  断开预充继电器                                              │
│       │                                                      │
│       ▼                                                      │
│  发送 "BMS Ready" CAN 报文 → VCU                             │
│                                                              │
│  总耗时: ~300-500ms                                           │
└─────────────────────────────────────────────────────────────┘

预充电阻选型:
  R_pre = 20-50Ω (典型)
  C_dc-link = 500-2000μF (电机控制器直流母线电容)
  τ = R_pre × C_dc-link = 10-100ms

预充电流 (峰值): I_peak = V_bat_max / R_pre
  如: 400V / 30Ω = 13.3A (持续 ~10-50ms, 可接受)
```

### 7.2 下电时序

```
┌─────────────────────────────────────────────────────────────┐
│                      下电时序 (Power Down)                   │
│                                                              │
│  VCU 请求下电 (KL15 OFF) 或 BMS 紧急停机                      │
│       │                                                      │
│       ▼                                                      │
│  断开主正继电器 (Main+)                                      │
│       │                                                      │
│       ▼ (延时 20ms)                                          │
│  等待电容放电...                                              │
│  V_cap = V_bat × e^(-t / (R_discharge × C_dc-link))          │
│       │                                                      │
│       ▼ (V_cap < 60V 安全电压)                               │
│  断开主负继电器 (Main-)                                      │
│       │                                                      │
│       ▼                                                      │
│  保存数据到 NVM (SOC, SOH, 故障记录)                          │
│       │                                                      │
│       ▼                                                      │
│  BMS 进入 Sleep 模式                                         │
│                                                              │
│  总耗时: ~5-10s (主要等电容放电)                              │
└─────────────────────────────────────────────────────────────┘
```

### 7.3 快充时序 (GB/T 27930)

```
车辆 (BMS)                       充电桩
    │                               │
    │──── 插枪, CC2 连接确认 ────→  │
    │←─── 充电桩握手报文 (CHM) ────  │
    │──── BMS 握手报文 (BHM) ─────→  │
    │←─── 充电桩辨识 (BRM) ─────────  │
    │──── BMS 辨识 (BCP) ──────────→  │  (电池类型/额定电压/容量)
    │←─── 时间同步 (CTS) ──────────  │
    │──── 时间同步确认 (CTS) ──────→  │
    │←─── 充电桩状态 (CML) ────────  │  (最大输出能力)
    │──── BMS 充电准备 (BRO) ──────→  │  (充电参数就绪)
    │←─── 充电桩输出准备 (CRO) ────  │
    │──── BMS 充电参数 (BCL) ──────→  │  (请求电压/电流)
    │←─── 充电桩充电状态 (CCS) ────  │  (实际输出)
    │          ...                    │
    │──── BMS 停止充电 (BST) ──────→  │  (充电完成或故障)
    │←─── 充电桩停止 (CST) ────────  │
```

---

## 八、HIL 测试集成

### 8.1 BMS HIL 测试台架

```
┌────────────────────────────────────────────────────────┐
│                    HIL 仿真机 (PXI/RT)                  │
│                                                         │
│  ┌──────────────────┐    ┌──────────────────────────┐  │
│  │  电池模型         │    │  车辆模型                  │  │
│  │  ·单体电压(96ch)  │    │  ·驾驶循环 (WLTC/NEDC)     │  │
│  │  ·温度传感器(NTC) │    │  ·充电桩模拟 (快充/慢充)   │  │
│  │  ·总电流/总电压    │    │  ·热模型 (液冷/风冷)      │  │
│  │  ·绝缘电阻模拟     │    │  ·残余总线仿真 (VCU/MCU...) │  │
│  │  ·SOC/SOH动态     │    │                           │  │
│  └────────┬─────────┘    └─────────────┬─────────────┘  │
│           │                            │                │
│  ┌────────┴────────────────────────────┴─────────────┐  │
│  │              IO 板卡                               │  │
│  │  ·模拟输出: 单体电压(0-5V, 96ch, 16bit)             │  │
│  │  ·电阻模拟: NTC 热敏电阻 (100Ω-100kΩ)              │  │
│  │  ·电流模拟: Hall 传感器 (双向 0-5V, 2.5V=0A)       │  │
│  │  ·CAN 通信: 2ch (动力CAN + 充电CAN)                │  │
│  │  ·数字IO: 继电器状态反馈 (12V/24V)                  │  │
│  │  ·故障注入: 每通道可编程开路/短路/漂移               │  │
│  └───────────────────────┬────────────────────────────┘  │
│                          │                               │
└──────────────────────────┼───────────────────────────────┘
                           │
                     ┌─────┴─────┐
                     │  BMS (DUT) │
                     │  + 电池包  │ (可选真实电池包做部分验证)
                     └───────────┘
```

### 8.2 Simulink 电池模型

```
电池单体模型 (Simscape Electrical 或自定义):

  输入: I_load (负载电流, 放电为正)
       T_amb (环境温度)
  
  输出: V_cell (单体端电压)
       SOC
       T_cell (电池温度)
  
  模型内部:
    ┌─────────────────────────────────────────────┐
    │                                             │
    │  电流 I ──→ [安时积分] ──→ SOC              │
    │                 │                           │
    │                 ▼                           │
    │            [OCV查表]                        │
    │                 │                           │
    │                 ├──→ [+]──→ Vt (端电压)      │
    │                 │      ↑                    │
    │            [R0×I] ────(-)                   │
    │                 │      ↑                    │
    │            [Vp RC网络]──(-)                  │
    │                                             │
    │  电流 I ──→ [焦耳热 I²×R] ──→ [热模型] ──→ T_cell
    │                 ↑                           │
    │            [热参数: Rth, Cth]               │
    └─────────────────────────────────────────────┘
```

### 8.3 关键 HIL 测试用例

| 测试编号 | 测试项 | 测试方法 | 通过标准 |
|----------|--------|----------|----------|
| BMS_HIL_001 | SOC 精度 (WLTC循环) | 运行完整 WLTC, 对比 HIL 模型真实 SOC vs BMS 上报 SOC | 误差 < 5% |
| BMS_HIL_002 | 单体过压保护 | 注入 V_cell1 = 4.3V 持续 3s | BMS 报 DTC, 限功率或断继电器 |
| BMS_HIL_003 | 单体欠压保护 | 注入 V_cell1 = 2.4V 持续 3s | BMS 报 DTC, 断继电器 |
| BMS_HIL_004 | 过温保护 | 注入 T_max = 65°C | BMS 报 DTC, 降低充放电功率 |
| BMS_HIL_005 | 绝缘故障 | 注入 R_iso+ = 30kΩ | BMS 报绝缘故障 DTC, 仪表亮灯 |
| BMS_HIL_006 | 上电时序 | 模拟 KL15 ON, 检查继电器闭合时序 | 时序符合规范, 预充 ΔV < 20V |
| BMS_HIL_007 | 预充超时 | 短路预充电阻, V_cap 无法上升 | BMS 检测超时, 不闭合主正 |
| BMS_HIL_008 | 传感器开路 | 断开 1 路单体电压采样线 | BMS 报传感器故障 DTC, 进入降级模式 |
| BMS_HIL_009 | CAN 通信丢失 | 停止发送 VCU 报文 | BMS 检测超时 > 500ms, 触发安全状态 |
| BMS_HIL_010 | 均衡功能 | 注入压差 50mV, 观察均衡开关 | 压差 < 10mV 后均衡停止 |
| BMS_HIL_011 | 快充握手 | 模拟 GB/T 27930 充电桩报文 | 握手成功, BCP 参数正确 |
| BMS_HIL_012 | 碰撞信号 | 注入碰撞 CAN 信号 | BMS 立即断开所有继电器 |

---

## 九、CAN 报文定义示例 (DBC)

### 9.1 BMS 发送给 VCU 的关键报文

```
BO_ 0x301 BMS_Status: 8 BMS
  SG_ BMS_SOC : 0|8@1+ (1,0) [0|100] "%" VCU
  SG_ BMS_SOH : 8|8@1+ (1,0) [0|100] "%" VCU
  SG_ BMS_BatVolt : 16|16@1+ (0.1,0) [0|500] "V" VCU
  SG_ BMS_BatCurr : 32|16@1- (0.1,-1000) [-500|500] "A" VCU
  SG_ BMS_MaxDischgPwr : 48|16@1+ (0.1,0) [0|300] "kW" VCU
  SG_ BMS_MaxChgPwr : 48|16@1+ (0.1,0) [0|300] "kW" VCU  (复用, 不同报文)

BO_ 0x302 BMS_Fault: 8 BMS
  SG_ BMS_FaultLevel : 0|2@1+ (1,0) [0|3] "" VCU     — 0/1/2/3
  SG_ BMS_OverVoltage : 2|1@1+ (1,0) [0|1] "" VCU
  SG_ BMS_UnderVoltage : 3|1@1+ (1,0) [0|1] "" VCU
  SG_ BMS_OverTemp : 4|1@1+ (1,0) [0|1] "" VCU
  SG_ BMS_IsolationFault : 5|1@1+ (1,0) [0|1] "" VCU
  SG_ BMS_RelayStatus : 8|4@1+ (1,0) [0|15] "" VCU   — bit0:Main+,bit1:Main-,bit2:Pre,bit3:FC+
```

### 9.2 VCU 发送给 BMS 的关键报文

```
BO_ 0x201 VCU_Cmd: 8 VCU
  SG_ VCU_KL15 : 0|1@1+ (1,0) [0|1] "" BMS        — KL15 状态
  SG_ VCU_ModeReq : 1|4@1+ (1,0) [0|15] "" BMS    — 0:Normal,1:Charge,2:Diag
  SG_ VCU_CrashSignal : 5|1@1+ (1,0) [0|1] "" BMS — 碰撞信号
  SG_ VCU_ChargeReq : 8|1@1+ (1,0) [0|1] "" BMS   — 快充请求
```

---

## 十、面试要点速查

### 10.1 高频问题

| 问题 | 要点 |
|------|------|
| SOC 估计方法有哪些? | 安时积分(简单但有累积误差)/OCV法(需要静置)/EKF(最优融合)/数据驱动(神经网络) |
| EKF vs 安时积分? | EKF融合了安时积分+电压反馈, 能收敛到真值; Ah积分独立运行会漂移 |
| 为什么需要预充? | 直流母线大电容直接接电池会产生巨大浪涌电流, 预充电阻限流后缓慢充电 |
| 被动均衡 vs 主动均衡? | 被动: 高SOC放电→热, 简单便宜; 主动: 能量转移, 效率高但贵 |
| 绝缘检测原理? | 注入法: 正极对地接已知电阻, 测量两次电压分配, 解方程算绝缘电阻 |
| Bus Off 是什么? | CAN 控制器 TEC>255 后脱离总线, 需重新初始化才能恢复通信 |
| DTC 状态字节 bit0-7? | testFailed/pending/confirmed/aging/healing 状态机 |
| 为什么磷酸铁锂 SOC 难估计? | OCV 平台区斜率趋零, 电压变化极小, 严重依赖安时积分+偶尔满充满放校正 |

### 10.2 Simulink 建模高频问题

| 问题 | 要点 |
|------|------|
| 定步长 vs 变步长? | HIL 必须定步长(实时性保证), 典型 1ms |
| Stateflow 适合什么? | 状态机逻辑: 继电器时序/DTC状态机/均衡控制/模式切换 |
| 如何验证模型精度? | 对比 HIL 模型输出与真实电池测试数据, 电压误差<10mV, SOC误差<2% |
| MBD (Model-Based Design)? | Simulink建模→代码生成(Embedded Coder)→刷写到BMS控制器 |
| SIL/HIL 测试区别? | SIL: 模型vs模型, 纯软件; HIL: 真实控制器+仿真被控对象, 硬件在环 |
