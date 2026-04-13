# Abaqus Phase-Field Fatigue UEL Automation Toolkit
**Abaqus UEL 相场疲劳自动化预处理工具**

> **Disclaimer & Acknowledgement / 声明与致谢**
> 本工具包的底层生成逻辑专为 **Kristensen 等人提出的 Quasi-Newton 疲劳相场计算框架 (Phase-Field Fracture)** 及其对应的二次开发子程序量身定制。
> 工具涉及的虚单元叠层算法、`Depvar` 本构映射要求以及材料参数设定，均基于以下经典文献中阐述的研究框架及其拓展应用：
> *[1] Kristensen, P. K., & Martínez-Pañeda, E. (2020). "Phase field fracture modelling using quasi-Newton methods and a new adaptive step scheme." Theoretical and Applied Fracture Mechanics, 107, 102446.*
> 向原作者在相场计算底层架构与代码实现上的开源精神及杰出贡献致敬。

在 Abaqus 中使用用户自定义单元（UEL）进行相场断裂（Phase-Field Fracture）或疲劳模拟时，因为原生的 UEL 无法向内置的可视化模块直接输出云图，通常必须借助"**双网格重叠叠加法（Dummy Visualization Mesh）**"来渲染结果，同时必须修改 `.inp` 中的长串代码。

过去这类方法需要搭配 Matlab 脚本解析节点，再手工复制数以万行的单元映射到底层文本里，且要手动挂载 `*Depvar` 材料与 `*Section` 的指向，整个过程不仅极为繁琐而且极易犯错破坏原有的边界条件。

本开源工具包旨在**一口气干掉所有前处理的脏活累活**！在 CAE 中导出一个白板网格 `.inp` 文件后，直接运行下方脚本即可生成拥有标准预埋 UEL、自动载荷步配置、材料自动指派的最终结果。

---

## 🛠 功能特性 (Features)

1. **自动单元克隆分离 (Dummy Mesh Generation)**：
   全自动搜寻模型原有的弹性层 `*Element` 网格，并根据网格的最大 ID 使用最接近的数量级（Offset）自动克隆并堆叠第二套名为 `Visualization` 的虚单元。脚本会智能保留原始单元类型（如 `CPE4`），不再盲目追加温度自由度后缀（如 `CPE4T`），杜绝因自由度不匹配导致的内核报错。

2. **全自动底层注入 (Properties & Depvar Injection)**：
   在 `*Part` 块内、首个 `*ELEMENT` 块正上方自动声明 U1 用户定义单元头：
   ```
   *************************************************
   *User element, nodes=4, type=U1, properties=6, coordinates=2, var=48
   1,2
   1,3
   ****************************************************
   ```
   这个位置经过反复验证，是唯一不会触发 Abaqus `pre.exe` 的 `1073741819 Access Violation` 内存崩溃的安全注入点。同时自动分配 6 大 `*UEL PROPERTY` 核心参数（E, ν, lc, Gc, k, fatigue）。

3. **本构转换与接管 (UMAT Remapping)**：
   在没有 `*Material` 的情况下也能无中生有为您生成专门支持结果重绘的 `*Depvar`（强制锁定为 12 个状态变量的输出限制，自动匹配 S11–S12、E11–E12、PHI、ALP、ALB、Ac 等刚好12个字段）和 `*User Material` 模板，并自动把原本指派给旧元素的 `*Solid Section` 拦截指向至虚单元身上。

4. **求解器劫持与智能清洗 (Step & Controls Override)**：
   不管你的 CAE 源文件导出的是 `*Coupled Temperature-displacement`、`*Dynamic`、`*Visco` 还是其他分析步类型，脚本统统将其强制替换为 `*Static, direct`。同时：
   - 原文件中所有潜伏的 `*Controls`、`*Output`、`*Restart` 块会被**精准清理**（根除 `Fixed time increment is too large` 报错）；
   - 在 `*End Step` 正前方（即所有 `*Boundary` 之后）统一注入一套经过验证的收敛控制系统：
     ```
     *Solution Technique, type=QUASI-NEWTON, reform kernel=25
     *Controls, reset
     *Controls, parameters=time incrementation
      10000,10000,8000,12000,500, 5, , , ,
      , , , , , , , ,
     ```
   > ⚠️ **关键：** `*Controls` 必须放在 `*Boundary` **之后**才能正确生效。如果放在 `*Boundary` 之前，Abaqus 会使用源文件中残余的默认控制参数覆盖你的设置，导致第一增量步迭代次数暴增（如从 2 次膨胀到 13 次）、收敛行为完全走形，最终计算结果大相径庭。这一顺序敏感性问题是本工具包经过多轮实测后发现并修复的。

5. **循环载荷波形生成器 (Amplitude Generator)**：
   单独附带了一个整数计算步递增的三角形循环疲劳波特表生成器，方便配合高周/低周疲劳循环位移使用。

---

## 🚀 脚本 1：核心转化器 (`convert_to_uel.py`)

用于读取普通含基础网格的 `.inp` 文件，并吐出一个完美修改后、直接可用求解器提交计算的 `.inp` 文件。

### 基本运行
在终端中直接敲下如下命令即可执行转换：

```bash
python convert_to_uel.py [输入原有模型.inp] [输出加工模型.inp]
```
*例如：*
```bash
python convert_to_uel.py Standard_Mesh.inp UEL_Output.inp
```

### 参数客制化配置
如果你的材料参数与默认值不同，在运行时附带标志即可覆盖，全套支持 6 个核心 `FatigueQN.f` 会挂载的核心数值，支持的附加参数如下：

| 参数名称 | 解释描述 | 默认值 | 示例用法 |
| --- | --- | --- | --- |
| `--E` | 杨氏弹性模量 (Young's Modulus) | `210000.0` | `--E 200000.0` |
| `--nu` | 泊松比 (Poisson's ratio) | `0.3` | `--nu 0.33` |
| `--lc` | 相场特征长度 (Length parameter) | `0.004` | `--lc 0.05` |
| `--Gc` | 临界能量释放率 (Critical energy) | `2.7` | `--Gc 3.0` |
| `--k` | 刚度退化调节极小值 (Numerical conditioning) | `1e-7` | `--k 1e-6` |
| `--fatigue` | 疲劳循环开关 (1打开循环/0单调加载) | `1` | `--fatigue 0` |
| `--nodes` | 每个单元节点的数量 | `4` (四节点平面应变)| `--nodes 8` |
| `--var` | UEL 底层储存空间需求 (默认: 12 个变量 × 4 个节点) | `48` | `--var 48` |

> ⚠️ **注意**：`--k` 参数（刚度退化极小值）在疲劳分析中的影响会因循环累积而被放大。`1e-6` 和 `1e-7` 虽然在单调加载中几乎无差别，但在疲劳循环跳跃（Cycle Jump）场景下可能导致裂纹扩展速率出现肉眼可见的偏差。请确保与你的 Fortran 子程序中设定的 `k` 值保持一致。

*带参完整示例：*
```bash
python convert_to_uel.py mesh.inp run_uel.inp --E 200000 --Gc 2.7 --lc 0.05
```

### 生成的 INP 内部结构

脚本生成的 `.inp` 文件严格遵循以下 Step 内部布局顺序（**顺序敏感**）：

```
*Material, name=...
*Depvar
      12,
1, S11, S11
...
12, Ac, Ac
*User Material, constants=0
** ------------------------------------
*Step, name=Fatigue, nlgeom=NO, amplitude=STEP, inc=500000, unsymm=YES
*Static, direct
1., 1000., 1e-15, 1.
*Solution Technique, type=QUASI-NEWTON          ← ① 占位声明
...
*Boundary, amplitude=Amp-1                      ← ② 边界条件（保持源文件原位）
Set-5, 2, 2, 0.002
...
*Solution Technique, type=QUASI-NEWTON, reform kernel=25  ← ③ 压阵注入（必须在 Boundary 之后）
*Controls, reset
*Controls, parameters=time incrementation
 10000,10000,8000,12000,500, 5, , , ,
 , , , , , , , ,
*Restart, write, frequency=0
*Output, field, frequency=1
*Node Output
U, RF, NT
*Element Output, elset=Specimen-1.Visualization
SDV
*End Step
```

---

## 🌊 脚本 2：疲劳载荷表引擎 (`generate_amplitude.py`)

Abaqus 中的固定 `*Step` 计算步在处理这种按"1, 2, 3, 4"连续单步整数推进循环的本构时，如果你不想手搓长达千行的拉压历程表格，可以使用这个脚本当作你的生成器。

该工具专门生产标准时间对应坐标的 `Amplitude.txt` 文件，**时间采取 1.0 的整倍数递进**逻辑：
- `Time = 1` 抵达拉伸终点 (Pmax)
- `Time = 2` 返回坐标轴零点
- `Time = 3` 抵达压缩反向终点 (Pmin)
- `Time = 4` 返回原点完成单个周期的围合

### 基本运行与参数

```bash
python generate_amplitude.py --N 250 --Pmax 0.002 --Pmin -0.002
```

| 参数名称 | 解释描述 | 默认值 |
| --- | --- | --- |
| `--out` | 输出文件名 | `Amplitude.txt` |
| `--N` | 需要生成的完整疲劳大周期数量 | `250` |
| `--Pmax` | 最高边界条件承载幅值或位移 (峰值) | `0.002` |
| `--Pmin` | 反向最低承载幅值或位移 (谷值) | `-0.002` |

> **提示**：如果 `--N` 设置为 250 圈，那么它会生成长达 $250 \times 4 = 1000$ 个计算小增量步。确保你在 `ABAQUS *.inp` 里的 `*Step` 总步进耗时填的也是 1000.0，以保证循环能够走完！

---

## 📝 标准工作流建议 (Workflow)

对于刚接手该课题或初次使用本开源流程的使用者，我们建议：
1. **建模**：在 Abaqus CAE 当中画好几何、设定好约束（Boundary）、随便给个实体 Section（不需要附任何特殊的弹性法则，脚本会自动吃掉）。
2. **导出**：右键点击 Job -> `Write Input`，仅仅导出未经 UEL 处理的基础网格（`Job-1.inp`）。
3. **转化**：在模型目录下，用 `convert_to_uel.py` 在三秒内"变"出你想要的所有设置代码。
4. **查缺补漏**：通过 `generate_amplitude.py` 生成你专属的验证波形，并保证转化出来的模型里包含 `*include, input=Amplitude.txt`。
5. **计算**：把全新的 `.inp` 和你编写好的 `FatigueQN.f` (或者 Fortran 子程序) 放在同一个路径下，使用控制台直接运行 `abaqus job=run_uel user=FatigueQN.f` 开始冲浪！

---

## 🌍 环境配置与持续部署流 (Configuration & Deployment Workflow)

在团队协作或持续跑批处理 (Batch Run) 的场景下，硬编码运行参数是不推荐的。本预处理库原生支持环境变量读取与隔离机制。

### 1. 使用 `.env` 配置参数隔离
仓库中提供了一份 `.env.example`，您可以将其在本地环境或者服务器上复制并重命名为 `.env`：
```bash
cp .env.example .env
```
通过在此文件中配置默认参数（例如 `DEFAULT_E=210000.0`，`DEFAULT_GC=2.7`），您可以保护核心代码的整洁度，避免将敏感的绝对路径或私人 API 密钥硬编码到 Python 文件中。**请注意，`.gitignore` 已经配置了排除 `.env`，确保不会意外将其推送（Push）到公共远端产生安全风险。**

### 2. 开源分发与二次开发防泄漏指南
作为底层算力开发者，向前端 UI 工程师、计算中台或者通过 GitHub 发布本封装脚本时，务必注意：
* **绝密数据清除**：请勿在 Python 文件开头保留绝对路径测试语句，例如 `C:/Users/Administrator/Desktop/model.inp`。这会泄露设备的计算机名字与磁盘盘符。本工具自带参数式解析入口 `sys.argv`，完美做到了与私人环境强解耦。
* **脱敏后置**：所有与你的具体实验相关的前置材料参数，请一律放进 `.env`，或通过命令行入参（`--E`, `--Gc`）执行。Python 前端程序应只保留参数解析、文本正则表达式逻辑，以及与 Abaqus 引擎交互的指令通道。

---

## 🐛 已知坑位与排雷记录 (Known Pitfalls)

| 症状 | 根因 | 脚本如何处理 |
| --- | --- | --- |
| `pre.exe` 报 `1073741819 Access Violation` 闪退 | `*User element` 声明被放在了 `*Part` 内部非法位置 | 脚本在首个 `*ELEMENT` 块正上方注入，经验证为唯一安全位置 |
| `Fixed time increment is too large` | 源文件残余的 `*Controls` 参数与注入的冲突 | 全量清理原有 `*Controls`、`*Output`、`*Restart`，统一在 `*End Step` 前重写 |
| 两个 INP 结构看起来一样，计算结果却大相径庭 | `*Controls` 放在 `*Boundary` **之前**，被后面的默认参数覆盖 | 强制将 `*Controls` 注入到 `*End Step` 正前方，确保在一切 `*Boundary` 之后生效 |
| Visualization 虚单元报自由度不匹配 | 脚本盲目追加 `T` 后缀（如 `CPE4` → `CPE4T`） | 保留原始单元类型，不再自动追加后缀 |
| `QUASI-NEWTON MAY NOT BE USED WITH UNSYMMETRIC` 警告 | `*Step` 声明了 `unsymm=YES` | 这是预期行为，Abaqus 会自动回退到 Full Newton，不影响计算正确性 |

🌟 *If this script saved your poor hands from hitting Ctrl+C / Ctrl+V thousands of times, star this repo!*
