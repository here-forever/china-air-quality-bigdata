"""全国城市空气质量时空大数据 —— 课程实习项目核心包。

模块划分
--------
config    配置加载与路径解析
download  ODS 层：按天并发下载原始 CSV（断点续传 + 校验 + 清单）
parse     CSV 宽表 -> 长表（city × hour × type），一次读取同时产出质量元数据
aqi       HJ 633-2012 分指数表与 AQI 口径校验
quality   DWD 层质量规则：覆盖度、缺失结构、异常值
impute    缺测插补基线（前值/线性/季节朴素/空间邻域）与掩蔽评估
features  特征工程（滞后、滑动、周期编码）
models    预测基线（LightGBM / sklearn 回退）与评估
did       双重差分（DID）因果评估 + 置换安慰剂
"""

from .config import P, Paths, Settings, load_settings, resolve_date_range  # noqa: F401

__version__ = "0.1.0"
