# RingTrace 使用指南

用微环直通端的扫波长透射谱，提取每个谐振谷的中心波长、线宽、消光比和加载 Q 值。已知环长并确认模式归属后，可用相邻谐振频率间距估算群折射率。

[English README](../README.md) · [模拟谱示例](demo.png) · [数值验证](../benchmarks/recovery.py)

## 从模拟谱开始

准备 Python 3.10 或更高版本，在仓库目录运行以下命令。

```sh
python -m pip install .
python -m ringtrace demo -o demo --pdf
```

打开 `demo/report.png` 查看总览，`demo/fits.pdf` 每页展示一个拟合窗口及其残差。示例采用半径 15 µm 的全通型微环，设定群折射率 4.15，波长步长 2 pm，叠加弯曲基线、微弱波纹、随机噪声和尖峰。默认示例可找到 7 个谐振谷，间距约 766.48 GHz。所有示例均为模拟数据。

## 导入实验数据

仪器导出文件应采用 UTF-8 编码，首行含列名，列间用英文逗号分隔，小数点用英文句点。默认列名如下，实际分析请保留完整光谱和谐振谷两侧的基线。

```csv
wavelength_nm,power_db
1549.996,-12.122
1549.998,-13.887
1550.000,-14.694
```

- 第一列为真空波长，单位 nm。第二列为对数功率，单位 dB。入射参考稳定时也可使用 dBm。
- 线性功率透过率先按 `10 * log10(T)` 转换。若仪器输出正值插入损耗，请取负值，确保谐振处向下凹陷。
- 软件自动按波长升序排列。重复波长的功率在 dB 域取均值。存在热滞后或漂移时，请将正扫和反扫分别导出。
- 同一条扫谱至少需要 15 个不同波长。建议在预期线宽内采集 10 个以上采样点，并在两侧各留出数倍线宽的基线。

```sh
ringtrace fit sweep.csv -o report --radius-um 15 --pdf
ringtrace fit racetrack.csv -o report2 --length-um 132.5 --wavelength-column "波长" --power-column "直通功率"
```

圆环用 `--radius-um` 传入中心线半径。跑道型微环用 `--length-um` 传入含直段在内的完整往返长度。两者均以 µm 为单位。若不提供几何尺寸，仍可获得 Q 值和间距。输出路径必须是新目录，以保护已有结果。

默认最小谷深为 0.8 dB，弱谐振可尝试 `--min-depth-db 0.4`。实际检测显著度阈值还受噪声约束，取设定值与估计噪声标准差六倍中的较大值。

## 批量分析 PICoupon 器件

将每个微环的谱按器件编号命名，例如 `scans/R6000G120.csv`，配合 PICoupon 生成的 `devices.csv` 清单运行 `ringtrace batch devices.csv scans -o summary.csv`。程序从 `radius_nm` 读取环中心线半径，保留间隙字段。模拟谱批处理可加 `--synthetic` 标记。

下面第一条命令使用自带的精简清单，第二条读取同级 PICoupon 仓库的完整清单，两者均生成模拟谱和汇总表。

```sh
python examples/picoupon_demo.py -o coupon-demo
python examples/picoupon_demo.py -o full-demo --manifest ../picoupon/docs/devices.csv
```

模拟设定群折射率为 4.15，半径为 6、10、14 µm 时，频率间距依次约为 1916、1150、821 GHz。同一半径下固定耦合曲线和噪声，不据此推断真实器件间隙对耦合的影响。

`summary.csv` 逐行保留参考器件（`reference`）、缺测（`missing`）、读取异常（`error`）、无有效拟合（`no_fit`）、需复核（`flagged`）和通过筛查（`ok`）的器件。中位数只使用通过筛查的单峰或间距。建议对需复核的器件单独运行 `ringtrace fit` 并加上 `--pdf` 检查残差。

## 判断结果是否可信

先看 `report.png` 的整段透射谱，再检查 `fits.pdf` 中各个谐振谷和残差。`resonances.csv` 保存单峰结果，`spacing.csv` 保存相邻间距和可用的群折射率。`analysis.json` 还记录检测阈值和未能拟合的候选位置及原因。

| 标记 | 建议检查 |
| --- | --- |
| `short_baseline` | 至少一侧的数据未延伸到中心外 1.6 倍线宽，检查扫描边界和邻峰 |
| `sparse_sampling` | 中心两侧各一倍线宽范围内合计少于 10 个有效点，或存在超过 0.3 倍线宽的空档 |
| `poor_fit` | 保留点的残差均方根超过消光比的 10%，检查非对称性和基线 |
| `many_outliers` | 剔除超过 5% 的局部采样点，检查尖峰、截断或模式分裂 |
| `uncertain_fit` | Q 值标准误不可用或超过点估计的 15% |
| `review_fit` | 相邻两条线至少有一条需要复核 |
| `rejected_between` | 两条线之间存在未通过拟合的候选谷，可能漏模 |
| `irregular_spacing` | 至少有三个间距时，该频率间距相对中位数偏差超过 12% |

存在间距标记时保留实测间距，群折射率留空。总览图的中位数只使用未标记的数据。所有阈值均为筛查经验值，无标记也需要检查模式归属。

## 模型和边界

检测阶段对三个相邻采样点取中位数以抑制孤立尖峰。拟合阶段使用合并重复波长后的未平滑数据，在光频域用带局部线性 dB 基线的洛伦兹凹陷模型。先用稳健损失筛查异常点，再对保留点做最小二乘拟合。

线宽 $\Gamma$ 按**线性功率下降量的一半**定义，加载品质因数 $Q_L=f_0/\Gamma$。`center_se_pm` 和 `loaded_q_se` 是在局部模型与保留点给定条件下的近似标准误，未计入仪器展宽、波长标定误差、热漂移和模型偏差。

确认两个谐振属于同一模式族的相邻阶次后，可将频率间距视为自由光谱范围，按 $n_g\approx c/(L\,\mathrm{FSR})$ 估计群折射率。若漏模、出现多个偏振模式或双峰分裂，应先完成模式分辨。单次直通功率谱拟合无法唯一判断欠耦合和过耦合，也不能直接给出唯一的本征 Q 值。相关依据可查阅 [Bogaerts 等的硅微环综述](https://doi.org/10.1002/lpor.201100017) 和 [McKinnon 等的耦合与损耗研究](https://doi.org/10.1364/OE.17.018971)。
