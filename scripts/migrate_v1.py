#!/usr/bin/env python3
"""One-time migration from v1 catalog.txt (37) + highlights.txt (17) + snapshot.json.

Pure Python 3 stdlib only. Splits v1 catalog into:
- data/curated_foundations.json (24 evergreen infrastructure repos with release tracking)
- data/curated_radar_seed.json (13 app-level repos from catalog.txt + 17 hand-written highlights)
"""

from __future__ import annotations

import glob
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
BURST_DIR = ROOT.parent / "burst"
META_DIR = ROOT.parent / "meta"
DATA_DIR = ROOT / "data"

# 24 evergreen foundations grouped cleanly for the Foundations view
FOUNDATION_SPECS: dict[str, dict[str, Any]] = {
    # Group 1: 端侧大模型与推理底座 (11)
    "ggml-org/llama.cpp": {
        "group": "端侧大模型与推理底座",
        "cat": "edge-llm",
        "hw": ["树莓派", "Android", "NPU/桌面"],
        "run_mode": "offline",
        "hw_req": "GGUF 量化 · 按模型参数规模",
        "one_liner": "端侧本地运行量化大语言模型的事实标准，支持 CPU/GPU 跨平台零依赖推理。",
        "highlights": ["生态最全的 GGUF 量化标准", "支持 Metal / CUDA / Vulkan / ARM NEON", "内置 OpenAI 兼容本地 API 服务端"],
        "created": "2023-03-10",
        "license": "MIT",
    },
    "espressif/esp-dl": {
        "group": "端侧大模型与推理底座",
        "cat": "runtime",
        "hw": ["ESP32-S3", "ESP32-P4", "ESP32"],
        "run_mode": "offline",
        "hw_req": "ESP32-S3 / P4 SIMD",
        "one_liner": "乐鑫官方神经网络推理库，利用 ESP32-S3/P4 向量指令加速 INT8/INT16 推理。",
        "highlights": ["乐鑫官方维护，深度适配 ESP-IDF", "支持 INT8/INT16 量化与 ESP-PPQ 协同", "内置人脸与行人检测官方示例"],
        "created": "2021-10-12",
        "license": "Apache-2.0",
    },
    "espressif/esp-tflite-micro": {
        "group": "端侧大模型与推理底座",
        "cat": "runtime",
        "hw": ["ESP32-S3", "ESP32"],
        "run_mode": "offline",
        "hw_req": "ESP-IDF 工程 · 按模型算子",
        "one_liner": "把 TensorFlow Lite Micro 接入 ESP-IDF，带乐鑫芯片底层算子优化。",
        "highlights": ["官方 ESP-IDF 组件集成", "复用 TFLite Micro 生态模型", "提供语音唤醒与手势示例"],
        "created": "2021-06-08",
        "license": "Apache-2.0",
    },
    "tensorflow/tflite-micro": {
        "group": "端侧大模型与推理底座",
        "cat": "runtime",
        "hw": ["STM32", "MCU"],
        "run_mode": "offline",
        "hw_req": "极低 RAM 微控制器 · 无 OS 依赖",
        "one_liner": "专为内存受限微控制器打造的 TinyML 推理运行时，适合传感器分类与关键词检测。",
        "highlights": ["零动态内存分配，适配裸机 MCU", "支持 Arm CMSIS-NN 等硬件加速内核", "工业与教学领域最成熟的 TinyML 基线"],
        "created": "2021-04-28",
        "license": "Apache-2.0",
    },
    "ARM-software/CMSIS-NN": {
        "group": "端侧大模型与推理底座",
        "cat": "runtime",
        "hw": ["STM32", "MCU"],
        "run_mode": "offline",
        "hw_req": "Arm Cortex-M (DSP / Helium MVE)",
        "one_liner": "Arm 官方 Cortex-M 量化神经网络底层算子库，显著压低卷积与全连接周期数。",
        "highlights": ["针对 Cortex-M DSP/MVE 深度汇编与 SIMD 优化", "无缝对接 TFLite Micro 与 ExecuTorch", "低内存占用适合工业 MCU 部署"],
        "created": "2022-03-15",
        "license": "Apache-2.0",
    },
    "airockchip/rknn-toolkit2": {
        "group": "端侧大模型与推理底座",
        "cat": "runtime",
        "hw": ["RK3588", "RK356x"],
        "run_mode": "host_tool",
        "hw_req": "开发机转换量化 + 板端 NPU 推理",
        "one_liner": "瑞芯微官方 NPU 模型转换、量化与性能分析工具链，RK3588 部署必经之路。",
        "highlights": ["支持 PyTorch / ONNX / TFLite 转 RKNN 格式", "提供精度分析与混合量化", "与板端 librknnrt 运行库配套"],
        "created": "2021-11-01",
        "license": "Apache-2.0",
    },
    "Tencent/ncnn": {
        "group": "端侧大模型与推理底座",
        "cat": "runtime",
        "hw": ["Android", "树莓派", "NPU/桌面"],
        "run_mode": "offline",
        "hw_req": "零依赖 C++ · ARM NEON / Vulkan",
        "one_liner": "腾讯开源的零依赖 C++ 推理框架，ARM NEON 与 Vulkan 端侧优化成熟。",
        "highlights": ["零第三方依赖，二进制体积极小", "内置 pnnx 模型转换工具链", "手机、树莓派与 RISC-V 实战资料丰富"],
        "created": "2017-07-04",
        "license": "BSD-3-Clause",
    },
    "alibaba/MNN": {
        "group": "端侧大模型与推理底座",
        "cat": "edge-llm",
        "hw": ["Android", "iOS", "NPU/桌面"],
        "run_mode": "offline",
        "hw_req": "移动/嵌入式多后端推理",
        "one_liner": "阿里开源的轻量端侧推理引擎，兼顾视觉模型与手机本地大语言模型部署。",
        "highlights": ["覆盖视觉、多模态与端侧 LLM 推理", "支持 CPU / Metal / OpenCL / Vulkan 多后端", "自带量化压缩与安卓示例应用"],
        "created": "2019-04-28",
        "license": "Apache-2.0",
    },
    "google-ai-edge/LiteRT-LM": {
        "group": "端侧大模型与推理底座",
        "cat": "edge-llm",
        "hw": ["Android", "iOS", "NPU/桌面"],
        "run_mode": "offline",
        "hw_req": "Google LiteRT 移动端/端侧后端",
        "one_liner": "Google AI Edge 官方端侧生成式模型运行时，为移动与桌面应用提供本地对话能力。",
        "highlights": ["Google LiteRT 生态官方 LLM 推理引擎", "适配 Gemma 等端侧小参数模型", "统一跨端 GPU/NPU/CPU 调度"],
        "created": "2025-02-10",
        "license": "Apache-2.0",
    },
    "microsoft/onnxruntime": {
        "group": "端侧大模型与推理底座",
        "cat": "runtime",
        "hw": ["Android", "树莓派", "NPU/桌面"],
        "run_mode": "offline",
        "hw_req": "跨平台 ONNX 执行提供器",
        "one_liner": "微软开源的跨硬件 ONNX 推理引擎，让训练导出与边缘多后端部署共用同一模型格式。",
        "highlights": ["支持 CPU / DirectML / CoreML / NNAPI / TensorRT 后端", "跨语言绑定完善（Python/C++/C#/Rust）", "端云统一模型格式降低迁移成本"],
        "created": "2018-11-15",
        "license": "MIT",
    },
    "pytorch/executorch": {
        "group": "端侧大模型与推理底座",
        "cat": "runtime",
        "hw": ["Android", "iOS", "MCU"],
        "run_mode": "offline",
        "hw_req": "手机 NPU 至微控制器便携运行时",
        "one_liner": "PyTorch 官方端侧部署运行时，把 PyTorch 模型以极小体积直接导出到手机与 MCU。",
        "highlights": ["PyTorch 原生导出链路，减少格式转换损耗", "支持高通、联发科、Apple、Arm Ethos-U 等委托后端", "运行时轻量适合严苛内存约束"],
        "created": "2023-10-10",
        "license": "BSD-3-Clause",
    },
    # Group 2: 离线语音、视觉与板卡生态底座 (10)
    "78/xiaozhi-esp32": {
        "group": "离线语音、视觉与板卡生态底座",
        "cat": "voice",
        "hw": ["ESP32-S3", "ESP32"],
        "run_mode": "hybrid",
        "hw_req": "常见 ESP32-S3 语音开发板",
        "one_liner": "中文社区装机量领先的开源 ESP32 语音对话固件，支持离线唤醒与 MCP 外设控制。",
        "highlights": ["开箱适配数十款国产 ESP32-S3 语音套件", "支持通过 MCP 协议控制本地硬件外设", "配套屏幕表情与实时双向语音流"],
        "vibe_coding": True,
        "created": "2024-11-12",
        "license": "MIT",
    },
    "k2-fsa/sherpa-onnx": {
        "group": "离线语音、视觉与板卡生态底座",
        "cat": "voice",
        "hw": ["树莓派", "Android", "NPU/桌面"],
        "run_mode": "offline",
        "hw_req": "ARM Linux / Android / 桌面",
        "one_liner": "新一代 Kaldi 团队出品的全离线语音套件，一套搞定中文 ASR、TTS、VAD 与唤醒词。",
        "highlights": ["中文离线识别与合成质量第一梯队", "支持流式低延迟转写，断网可用", "提供 C++/Python/Rust/Android/iOS 等十余种绑定"],
        "created": "2023-01-11",
        "license": "Apache-2.0",
    },
    "espressif/esp-sr": {
        "group": "离线语音、视觉与板卡生态底座",
        "cat": "voice",
        "hw": ["ESP32-S3", "ESP32-P4", "ESP32"],
        "run_mode": "offline",
        "hw_req": "ESP32-S3 / P4（带麦克风阵列）",
        "one_liner": "乐鑫官方离线语音框架：降噪、回声消除、WakeNet 唤醒与离线命令词识别。",
        "highlights": ["集成工业级 AFE 降噪与回声消除", "支持自定义中文离线命令词", "官方持续维护，适配多款乐鑫语音开发板"],
        "created": "2019-06-18",
        "license": "Apache-2.0",
    },
    "ggml-org/whisper.cpp": {
        "group": "离线语音、视觉与板卡生态底座",
        "cat": "voice",
        "hw": ["树莓派", "Android", "NPU/桌面"],
        "run_mode": "offline",
        "hw_req": "ARM / Apple Silicon / CUDA",
        "one_liner": "Whisper 纯 C/C++ 高性能离线移植版，零 Python 依赖做本地语音转写。",
        "highlights": ["纯 C/C++ 零依赖编译部署", "支持全尺寸量化权重与 CoreML/CUDA 加速", "附带实时麦克风流式听写示例"],
        "created": "2022-09-25",
        "license": "MIT",
    },
    "alphacep/vosk-api": {
        "group": "离线语音、视觉与板卡生态底座",
        "cat": "voice",
        "hw": ["树莓派", "Android", "NPU/桌面"],
        "run_mode": "offline",
        "hw_req": "轻量离线语音模型（约 50MB 起）",
        "one_liner": "轻量易集成的离线语音识别工具包，适合在树莓派和移动端快速接入本地转写。",
        "highlights": ["小模型体积约 50MB，树莓派低配也能跑", "支持中文等 20+ 语言与零延迟流式接口", "Python / Java / Node.js / C++ 绑定齐全"],
        "created": "2019-10-18",
        "license": "Apache-2.0",
    },
    "airockchip/rknn_model_zoo": {
        "group": "离线语音、视觉与板卡生态底座",
        "cat": "vision",
        "hw": ["RK3588", "RK356x"],
        "run_mode": "offline",
        "hw_req": "瑞芯微 NPU 开发板",
        "one_liner": "瑞芯微官方 NPU 模型示例库，覆盖 YOLO 检测、分割、姿态估计与语音的转换与板端代码。",
        "highlights": ["官方验证的 YOLO/CLIP/Whisper 等多类示例", "同时给出 Python 转换脚本与 C++ 板端部署代码", "直接作为 RK3588/RK356x 工程起点"],
        "created": "2023-03-01",
        "license": "Apache-2.0",
    },
    "google-ai-edge/mediapipe": {
        "group": "离线语音、视觉与板卡生态底座",
        "cat": "vision",
        "hw": ["Android", "iOS", "NPU/桌面"],
        "run_mode": "offline",
        "hw_req": "摄像头实时端侧感知",
        "one_liner": "Google 跨平台端侧实时感知方案，开箱提供手势、姿态、人脸关键点与分割流水线。",
        "highlights": ["移动端实时帧率优化成熟", "覆盖手部/人脸/人体姿态等高频交互感知", "开箱模型丰富，适合快速原型验证"],
        "created": "2019-06-13",
        "license": "Apache-2.0",
    },
    "openmv/openmv": {
        "group": "离线语音、视觉与板卡生态底座",
        "cat": "framework",
        "hw": ["STM32", "MCU"],
        "run_mode": "offline",
        "hw_req": "OpenMV 视觉微控制器板卡",
        "one_liner": "用 MicroPython 在微控制器摄像头上直接写机器视觉脚本，支持颜色追踪与轻量模型推理。",
        "highlights": ["MicroPython 降低嵌入式视觉开发门槛", "集成传统机器视觉与轻量神经网络推理", "配套 OpenMV IDE 可实时看帧缓存"],
        "created": "2014-05-09",
        "license": "MIT",
    },
    "sipeed/MaixPy": {
        "group": "离线语音、视觉与板卡生态底座",
        "cat": "framework",
        "hw": ["NPU/桌面", "MCU"],
        "run_mode": "offline",
        "hw_req": "MaixCAM 边缘视觉开发板",
        "one_liner": "MaixCAM 的 Python 边缘视觉框架，几行代码串起摄像头、屏幕与 YOLO。",
        "highlights": ["中文文档和板级例程完备", "开箱支持摄像头预览、屏幕显示与 NPU 加速", "适合快速搭建低成本视觉边缘原型"],
        "created": "2023-11-20",
        "license": "Apache-2.0",
    },
    "dusty-nv/jetson-containers": {
        "group": "离线语音、视觉与板卡生态底座",
        "cat": "framework",
        "hw": ["Jetson"],
        "run_mode": "host_tool",
        "hw_req": "NVIDIA Jetson + JetPack Docker",
        "one_liner": "Jetson 模块化 AI 容器构建工具，省去 CUDA、PyTorch 与推理库手动适配。",
        "highlights": ["自动匹配 JetPack 与 CUDA 版本组合镜像", "覆盖 llama.cpp、vLLM、ROS2 与视觉推理栈", "大幅缩短 Jetson 环境搭建时间"],
        "created": "2023-06-05",
        "license": "MIT",
    },
    # Group 3: 具身机器人与硬件 Vibe Coding 底座 (3)
    "huggingface/lerobot": {
        "group": "具身机器人与硬件 Vibe Coding 底座",
        "cat": "hardware-bot",
        "hw": ["NPU/桌面", "树莓派", "PCB/机器人"],
        "run_mode": "offline",
        "hw_req": "开源低成本机械臂 + 训练/推理机",
        "one_liner": "Hugging Face 开源具身智能框架，把千元级桌面机械臂的示教采集与模仿学习标准化。",
        "highlights": ["内置 SO-100/SO-101 等低成本开源机械臂适配", "直连 Hugging Face 公开机器人数据集与策略权重", "支持仿真验证与真机回放"],
        "created": "2024-03-08",
        "license": "Apache-2.0",
    },
    "w1ne/labwired-core": {
        "group": "具身机器人与硬件 Vibe Coding 底座",
        "cat": "vibe-hw",
        "hw": ["ESP32", "STM32", "MCU"],
        "run_mode": "host_tool",
        "hw_req": "Rust 仿真环境 + MCP 客户端",
        "one_liner": "把电路与 MCU 固件放进确定性仿真环境，通过 MCP 让 AI 编程助手自动跑回归硬件测试。",
        "highlights": ["让 Vibe Coding 能够验证嵌入式固件与外设行为", "原生暴露 MCP 协议接入主流 AI 编码助手", "支持可重复的固件回归测试"],
        "vibe_coding": True,
        "created": "2025-11-04",
        "license": "MIT",
    },
    "Adancurusul/embedded-debugger-mcp": {
        "group": "具身机器人与硬件 Vibe Coding 底座",
        "cat": "vibe-hw",
        "hw": ["ESP32", "STM32", "MCU"],
        "run_mode": "host_tool",
        "hw_req": "JTAG/SWD 调试探针 + MCP",
        "one_liner": "通过 MCP 把物理嵌入式调试探针接入 AI 助手，直接读取目标板寄存器与调用栈排障。",
        "highlights": ["打通真实硬件调试探针与 AI 编程助手", "支持结合目标芯片状态定位固件问题", "Rust 实现轻量可控"],
        "vibe_coding": True,
        "created": "2025-05-12",
        "license": "MIT",
    },
}

# Remaining 13 app-level items from catalog.txt -> Radar Discovery seed
CATALOG_RADAR_SPECS: dict[str, dict[str, Any]] = {
    "espressif/esp-who": {
        "cat": "vision",
        "hw": ["ESP32-S3", "ESP32"],
        "run_mode": "offline",
        "hw_req": "ESP32-S3 + 摄像头模组",
        "one_liner": "乐鑫官方嵌入式视觉应用框架，在 ESP32 摄像头端直接完成人脸检测、识别与猫脸识别。",
        "highlights": ["从摄像头采集到推理输出完整板级示例", "纯本地离线执行，适配多款 ESP-EYE/S3-EYE 板卡", "基于 ESP-DL 底层算子加速"],
        "created": "2019-01-16",
        "license": "Apache-2.0",
    },
    "espressif/esp-detection": {
        "cat": "vision",
        "hw": ["ESP32-S3", "ESP32-P4", "ESP32"],
        "run_mode": "offline",
        "hw_req": "ESP32-S3 / P4 + 摄像头",
        "one_liner": "将轻量化 YOLO 目标检测带到 ESP 系列芯片，在摄像头端直接框出画面目标。",
        "highlights": ["乐鑫官方 YOLO 轻量化端侧检测工程", "提供训练、量化导出到板端部署完整流程", "适合低功耗边缘监控与识别原型"],
        "created": "2024-06-18",
        "license": "Apache-2.0",
    },
    "espressif/esp-ppq": {
        "cat": "runtime",
        "hw": ["ESP32-S3", "ESP32-P4", "ESP32"],
        "run_mode": "host_tool",
        "hw_req": "开发机 Python 量化环境",
        "one_liner": "乐鑫官方离线神经网络量化工具，为 ESP-DL 自动生成低误差 INT8/INT16 模型。",
        "highlights": ["直接输出 ESP-DL 兼容量化格式", "支持校准集精度分析与逐层误差对比", "乐鑫官方持续迭代"],
        "created": "2024-07-02",
        "license": "Apache-2.0",
    },
    "k2-fsa/sherpa-ncnn": {
        "cat": "voice",
        "hw": ["树莓派", "Android", "NPU/桌面"],
        "run_mode": "offline",
        "hw_req": "ncnn 零依赖 · 低算力设备",
        "one_liner": "基于 ncnn 的纯离线实时语音转写与 VAD 人声活动检测，轻量低内存且断网可用。",
        "highlights": ["基于 ncnn 零重型依赖，适合低配 ARM 设备", "支持流式语音识别与静音片段跳过", "Kaldi 新一代团队维护"],
        "created": "2022-09-14",
        "license": "Apache-2.0",
    },
    "dusty-nv/jetson-inference": {
        "cat": "vision",
        "hw": ["Jetson"],
        "run_mode": "offline",
        "hw_req": "NVIDIA Jetson + TensorRT",
        "one_liner": "Jetson 端侧视觉经典教程与 TensorRT 示例库，覆盖分类、目标检测、分割与姿态估计。",
        "highlights": ["TensorRT 加速，内置摄像头与视频流管线", "同时支持 C++ 与 Python 调用", "Jetson 新手跑通端侧视觉的首选参考"],
        "created": "2016-12-16",
        "license": "MIT",
    },
    "kisaragi-mochi/stackchan-mcp": {
        "cat": "vibe-hw",
        "hw": ["ESP32-S3", "ESP32"],
        "run_mode": "hybrid",
        "hw_req": "M5Stack Stack-chan 桌面机器人",
        "one_liner": "通过 MCP 让 AI 助手直接驱动 Stack-chan 桌面机器人的表情、语音和舵机动作。",
        "highlights": ["将开源桌面机器人封装为标准 MCP 工具", "探索 AI 助手对话与实体表情/动作联动", "适配 M5Stack 生态"],
        "vibe_coding": True,
        "created": "2025-06-10",
        "license": "MIT",
    },
    "happyme531/open_rknpu2_lm_infer": {
        "cat": "edge-llm",
        "hw": ["RK3588"],
        "run_mode": "offline",
        "hw_req": "RK3588 NPU · 需内核 RKNPU2 驱动",
        "one_liner": "完全开源的瑞芯微 RK3588 NPU 大模型推理引擎，用 Rust 释放板端离线生成能力。",
        "highlights": ["全开源实现，打破闭源 RKLLM 黑盒限制", "Rust 编写，直接对接 RKNPU2 驱动", "适合评估 RK3588 板端离线大模型性能"],
        "created": "2026-10-14",
        "license": "AGPL-3.0",
    },
    "iamankushpandit/esp_ai": {
        "cat": "voice",
        "hw": ["ESP32-S3"],
        "run_mode": "offline",
        "hw_req": "ESP32-S3 (Freenove FNK0104B)",
        "one_liner": "在单颗 ESP32-S3 上串起离线语音转写、微型语言模型与语音合成，断网也能语音对话。",
        "highlights": ["端到端全离线语音对话链路（ASR+SLM+TTS）", "直接跑在 ESP32-S3 单芯片上", "附带具体开发板引脚配置参考"],
        "created": "2026-08-22",
        "license": "MIT",
    },
    "FlashCat-Jordan/Flashduck": {
        "cat": "hardware-bot",
        "hw": ["ESP32-S3"],
        "run_mode": "hybrid",
        "hw_req": "ESP32-S3 + 6 舵机 + LVGL 屏幕",
        "one_liner": "开源 ESP32-S3 六舵机桌面行走机器鸭，自带动画大眼与语音/本地 Agent 双交互。",
        "highlights": ["六舵机实体行走 + LVGL 单眼动态表情", "支持语音助手与 DuckClaw 本地 Agent 双系统", "国产开源项目，中文文档与结构件齐全"],
        "created": "2026-10-31",
        "license": "MIT",
        "featured": True,
        "curation_badge": "editor_pick",
    },
    "raullenchai/esp32-thinks": {
        "cat": "voice",
        "hw": ["ESP32-S3", "ESP32"],
        "run_mode": "cloud",
        "hw_req": "ESP32 + 麦克风/旋钮/扬声器",
        "one_liner": "用唤醒词或旋钮发起语音对话的 ESP32 助手，STT、对话与 TTS 可自由混搭兼容服务。",
        "highlights": ["语音转写、大模型与合成解耦可替换", "支持唤醒词与实体旋钮两种交互入口", "方便按成本组合多家 OpenAI 兼容接口"],
        "created": "2026-05-15",
        "license": "MIT",
    },
    "ananhq/anan-iphone-use": {
        "cat": "vibe-hw",
        "hw": ["ESP32-S3", "ESP32"],
        "run_mode": "hybrid",
        "hw_req": "ESP32 (如 M5Stack) USB HID",
        "one_liner": "把 ESP32 变成 iPhone 物理 USB 输入设备，借 MCP 让 AI 助手操作真机。",
        "highlights": ["通过硬件 USB HID 绕开软件自动化限制", "原生提供 MCP 接口供编程助手调用", "附 M5Stack 接线与适配说明"],
        "vibe_coding": True,
        "created": "2026-06-20",
        "license": "MIT",
    },
    "infracv/rf-detr-cpp": {
        "cat": "vision",
        "hw": ["Jetson", "NPU/桌面"],
        "run_mode": "offline",
        "hw_req": "Jetson / NVIDIA GPU + TensorRT",
        "one_liner": "用 TensorRT 与纯 C++ 在 Jetson 上跑 RF-DETR，实现实时检测与分割。",
        "highlights": ["纯 C++ TensorRT 部署，免 Python 运行时开销", "同时支持目标检测与实例分割任务", "支持 FP16 与 INT8 精度对比"],
        "created": "2026-04-12",
        "license": "Apache-2.0",
    },
    "Ingeimaks/ESP32-AI-Voice-Assistant": {
        "cat": "voice",
        "hw": ["ESP32-S3", "ESP32"],
        "run_mode": "cloud",
        "hw_req": "ESP32 + I2S 麦克风与功放",
        "one_liner": "串联语音转文字、Gemini 对话与语音合成的联网 ESP32 语音助手完整固件。",
        "highlights": ["端云语音对话回路清晰，上手门槛低", "直接对接 Gemini 多模态对话接口", "适合作为 ESP32 联网语音原型参考"],
        "created": "2025-11-28",
        "license": "MIT",
    },
}

# 17 hand-written items from highlights.txt (enriched with structured v2 fields)
HIGHLIGHTS_SPECS: dict[str, dict[str, Any]] = {
    "jon-lange/clank-bot": {
        "title": "Clank Bot 桌面 AI 机器人",
        "cat": "hardware-bot",
        "hw": ["树莓派", "PCB/机器人"],
        "run_mode": "hybrid",
        "hw_req": "树莓派 + 3D 打印件 + Rust",
        "one_liner": "用 Rust 和 3D 打印零件搭一台能看会说的桌面 AI 机器人，BOM 与接线图一站齐全。",
        "highlights": ["包含零件清单、3D 打印件、接线图与 Rust 控制程序", "软硬一体开源，适合创客完整复刻", "互动人格鲜明，可玩性高"],
        "tip": "先核对舵机、摄像头与供电清单的采购规格，再打印外壳结构件。",
        "curation_badge": "freshrss_pick",
    },
    "badirj/lithium": {
        "title": "Lithium MoE 推理引擎",
        "cat": "runtime",
        "hw": ["Android", "NPU/桌面"],
        "run_mode": "offline",
        "hw_req": "严格内存预算调度 · 纯 Rust",
        "one_liner": "按内存预算调度端侧推理的 Rust 引擎，支持可视化执行计划与 MoE 专家流式加载。",
        "highlights": ["先声明硬性内存预算，告别盲测 OOM", "透明输出模型执行计划", "按需流式加载混合专家权重以突破 RAM 上限"],
        "tip": "流式加载受限于闪存随机读带宽，建议先测目标设备的存储吞吐表现。",
        "curation_badge": "freshrss_pick",
    },
    "Oloid666/ai-passport-muse-voice": {
        "title": "AI Passport Muse Voice",
        "cat": "voice",
        "hw": ["ESP32-C3"],
        "run_mode": "cloud",
        "hw_req": "无 PSRAM 的 ESP32-C3",
        "one_liner": "让没有外接 PSRAM 的低成本 ESP32-C3 也能流畅播放 Muse 语音回复。",
        "highlights": ["突破无 PSRAM 内存限制实现流式语音播放", "附带 FoloToy AI Passport 非官方固件实现", "适合超低成本硬件改造参考"],
        "tip": "核对目标板卡 Flash 分区与音频功放引脚，注意网络断线重连策略。",
    },
    "CycloneAddons/mlkit-textrecognition": {
        "title": "MLKit Text Recognition Node",
        "cat": "vision",
        "hw": ["NPU/桌面", "Android"],
        "run_mode": "offline",
        "hw_req": "Node.js + C++ 原生扩展",
        "one_liner": "在 Node.js 里用 C++ 离线跑安卓 MLKit 文字识别模型，免接云端 OCR。",
        "highlights": ["复用原本面向 Android 的 TFLite 与 FlatBuffer OCR 模型", "本地离线执行，无云端按次计费与隐私外泄", "C++ 原生绑定适合边缘网关与桌面端"],
        "tip": "编译原生插件前确认本机 C++ 构建链与 Node-API 版本匹配。",
    },
    "deepopen-com/daacoo": {
        "title": "Daacoo ESP32 实时语音",
        "cat": "voice",
        "hw": ["ESP32-S3", "ESP32"],
        "run_mode": "cloud",
        "hw_req": "Arduino ESP32 · 麦/扬声器",
        "one_liner": "给 ESP32 玩具和陪伴设备接入 100+ 云端模型的实时语音框架，边缘函数热切换。",
        "highlights": ["Arduino 生态友好，快速跑通加密 WebSocket 双向语音", "边缘函数网关解耦百余种对话模型", "适合陪伴玩具与桌面摆件快速验证"],
        "tip": "核心对话依赖云端 WebSocket 服务，需提前评估网络延迟与接口计费。",
    },
    "drjazz2099/ptt-rotary-assistant": {
        "title": "老式拨盘电话语音助手",
        "cat": "voice",
        "hw": ["ESP32", "树莓派"],
        "run_mode": "offline",
        "hw_req": "旧拨盘电话 + ESP32 + Rust",
        "one_liner": "把老式拨盘电话改造成本地优先的 Rust 语音备忘助手，拿起听筒即可设提醒。",
        "highlights": ["Rust 处理本地语音逻辑，ESP32/Arduino 读拨盘脉冲", "本地优先架构保护家庭隐私", "创意十足的复古硬件二次改造方案"],
        "tip": "改装老式电话务必先用万用表确认摘机开关与拨号脉冲的电平信号。",
        "curation_badge": "freshrss_pick",
    },
    "varien199x/hako": {
        "title": "hako 端侧推理引擎",
        "cat": "runtime",
        "hw": ["Android", "NPU/桌面"],
        "run_mode": "offline",
        "hw_req": "仅 3.17 MB 纯 Rust · 零 llama.cpp",
        "one_liner": "仅 3.17 MB 的纯 Rust 端侧大模型引擎，脱离 llama.cpp，自带安卓端。",
        "highlights": ["纯 Rust 实现、彻底脱离 C++ 与 llama.cpp 绑定", "极小体积极易交叉编译，附带 TUI 与 Android 应用", "架构干净适合源码研读与二次定制"],
        "tip": "选型前先核对目标模型架构与量化格式在当前版本的算子支持范围。",
    },
    "afjk/atoms3r-offline-voice": {
        "title": "AtomS3R 离线语音实验",
        "cat": "voice",
        "hw": ["ESP32-S3"],
        "run_mode": "offline",
        "hw_req": "M5Stack AtomS3R · 8 MiB Flash",
        "one_liner": "在 8 MiB 闪存的 AtomS3R 上探索纯离线日语语音对话，压榨微型硬件极限。",
        "highlights": ["针对 M5Stack AtomS3R 超小机身定制", "在 8 MiB Flash 约束内完成纯离线语音链路实验", "为其他语种离线小模型移植提供工程范本"],
        "tip": "默认面向日语语料与 AtomS3R 硬件，迁移中文需替换声学与词表模型。",
    },
    "Atul-8/muse-car-for-seeedstudio-xiao-robot-kit": {
        "title": "XIAO 视觉小车 Muse 控制套件",
        "cat": "hardware-bot",
        "hw": ["ESP32-S3"],
        "run_mode": "hybrid",
        "hw_req": "Seeed XIAO ESP32-S3 小车套件",
        "one_liner": "把 XIAO 机器人小车的传感器与动作封装成 AI 可调用指令，支持多步动作序列编排。",
        "highlights": ["适配 Seeed Studio XIAO 开源小车套件", "将硬件传感与运动能力抽象为结构化工具指令", "支持组合多步动作序列"],
        "tip": "首次通电建议架空驱动轮验证动作序列与边界停止逻辑。",
    },
    "Lelinhala/xiaotai-Beanbot-firmware": {
        "title": "Beanbot 视觉聊天机器车固件",
        "cat": "hardware-bot",
        "hw": ["ESP32-S3"],
        "run_mode": "hybrid",
        "hw_req": "带摄像头的 ESP32-S3 移动底盘",
        "one_liner": "用带摄像头的 ESP32-S3 打造移动机器人固件，融合 AI 聊天、实时视频与遥控行驶。",
        "highlights": ["单颗 ESP32-S3 兼顾实时图传、语音聊天与底盘运动", "按住行驶交互直观，适合桌面探索小车", "完整固件工程开源"],
        "tip": "摄像头图传与电机同时工作电流峰值较高，注意电源隔离防复位。",
    },
    "AYproject/XIAO-Robot-Lab": {
        "title": "XIAO Robot Lab 废旧手机桌宠",
        "cat": "hardware-bot",
        "hw": ["Android", "ESP32-S3", "ESP32"],
        "run_mode": "hybrid",
        "hw_req": "闲置安卓手机 + ESP32 底盘",
        "one_liner": "把闲置安卓手机变成能看会说的桌宠，接上 ESP32 底盘即可自主行走并用大模型规划动作。",
        "highlights": ["榨干闲置旧手机算力与屏幕充当机器人大脑和脸部", "ESP32 专注底层轮式运动控制", "可选接入大模型自主规划交互动作"],
        "tip": "先在桌面固定手机支架重心，测试串口/蓝牙通信延迟后再放地行驶。",
    },
    "jayhaohaha/spacelink-kit": {
        "title": "SpaceLink Kit 硬件开发脚手架",
        "cat": "vibe-hw",
        "hw": ["ESP32-C3"],
        "run_mode": "host_tool",
        "hw_req": "FoloToy AI Passport / ESP32-C3",
        "one_liner": "为 ESP32-C3 提供板级支持、双分区 OTA 与统一 CLI，适配 AI 编程协作。",
        "highlights": ["统一 CLI 封装编译、烧录与双分区安全 OTA", "降低 AI 编程助手参与嵌入式固件迭代的出错率", "开箱适配 FoloToy AI Passport 板型"],
        "tip": "首次使用双分区 OTA 前务必备份出厂分区表与引导固件。",
        "vibe_coding": True,
    },
    "rossmarkflo/voice-cube": {
        "title": "Voice Cube 房间语音节点",
        "cat": "framework",
        "hw": ["ESP32-S3", "ESP32"],
        "run_mode": "hybrid",
        "hw_req": "3D 打印 + KiCad + ESPHome",
        "one_liner": "把本地语音、灯环、传感器与红外装进 3D 打印方盒，接入 Home Assistant。",
        "highlights": ["KiCad 电路板 + OpenSCAD 外壳 + ESPHome 配置全开源", "深度融合 Home Assistant 本地语音流水线", "自带红外与 433MHz 接管传统家电"],
        "tip": "可先用现成 ESP32-S3 开发板跑通 ESPHome 配置，再决定是否定制打样 PCB。",
    },
    "extremecodetv/rainy75-predict": {
        "title": "GPT-T9 (Rainy 75 键盘大模型)",
        "cat": "edge-llm",
        "hw": ["STM32", "MCU"],
        "run_mode": "offline",
        "hw_req": "ZMK 键盘固件 · 仅占 36 KB",
        "one_liner": "把 36 KB Transformer 塞进无线键盘固件，敲字时离线点亮下三个预测键。",
        "highlights": ["完整 Transformer 权重与推理代码压至 36 KB", "结合键帽 RGB 背光将端侧推理可视化", "开源从 PyTorch 训练到 ZMK 固件部署全链路"],
        "tip": "针对 Rainy 75 Pro + ZMK 验证，移植其他键盘需核对 Flash 余量与 RGB 矩阵。",
        "featured": True,
        "curation_badge": "editor_pick",
    },
    "ManusoftAI/kiste": {
        "title": "Kiste ESP32-S3 按键对讲机",
        "cat": "voice",
        "hw": ["ESP32-S3"],
        "run_mode": "hybrid",
        "hw_req": "ESP32-S3 + 局域网主机服务",
        "one_liner": "给个人 AI 助手做一台实体按键对讲机：ESP32-S3 负责收音播放，局域网电脑跑推理服务。",
        "highlights": ["按住说话（PTT）实体交互，杜绝唤醒词误触发", "轻硬件端 + 局域网本地服务端解耦架构", "适合作为私人局域网 AI 助手的随身终端"],
        "tip": "部署前确认局域网主机服务端口可达，并核对麦克风与喇叭引脚。",
    },
    "abdumutalipabay0/itwalks": {
        "title": "itwalks 3D 打印机器狗",
        "cat": "hardware-bot",
        "hw": ["ESP32", "STM32", "MCU", "PCB/机器人"],
        "run_mode": "host_tool",
        "hw_req": "3D 打印 + 舵机 + MuJoCo 仿真",
        "one_liner": "开源 3D 打印四足机器狗，自带 Claude Code 技能在仿真里自动改结构、调步态。",
        "highlights": ["开源 3D 打印结构、控制固件与 MuJoCo 仿真", "内置 Claude Code Skill，让 AI 闭环修改设计与验证行走", "低成本切入具身智能与硬件 Vibe Coding"],
        "tip": "先在电脑端跑通 MuJoCo 仿真与步态测试，确认舵机力矩后再打印实体件。",
        "vibe_coding": True,
        "featured": True,
        "curation_badge": "editor_pick",
    },
    "h5box/Nihilo": {
        "title": "Nihilo 硬件编译器",
        "cat": "vibe-hw",
        "hw": ["ESP32", "STM32", "MCU", "PCB/机器人"],
        "run_mode": "host_tool",
        "hw_req": "Rust 工具链 · 编译出 Gerber / BOM",
        "one_liner": "面向 AI Agent 的文本硬件编译器：同时描述电路、固件、PCB 和外壳并编译出制造文件。",
        "highlights": ["原理图、PCB、3D 外壳与固件统一纯文本源，契合 LLM Diff", "支持软硬件联合仿真验证配合行为", "直接输出标准 Gerber / BOM / STEP 制造文件"],
        "tip": "早期前沿项目，发板厂打样前务必在 KiCad 中复核网表与电气规则。",
        "vibe_coding": True,
        "featured": True,
        "curation_badge": "freshrss_pick",
    },
}


def load_burst_index() -> dict[str, dict[str, Any]]:
    idx: dict[str, dict[str, Any]] = {}
    if not BURST_DIR.exists():
        return idx
    for path in sorted(glob.glob(str(BURST_DIR / "*.json"))):
        try:
            rows = json.loads(Path(path).read_text(encoding="utf-8"))
        except Exception:
            continue
        for r in rows:
            fn = r.get("full_name")
            if fn:
                idx[fn.lower()] = r
    return idx


def load_meta_index() -> dict[str, dict[str, Any]]:
    idx: dict[str, dict[str, Any]] = {}
    if not META_DIR.exists():
        return idx
    for path in sorted(META_DIR.glob("*.json")):
        try:
            r = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        fn = r.get("full_name")
        if fn:
            idx[fn.lower()] = r
    return idx


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    snap_path = ROOT / "snapshot.json"
    snapshot = json.loads(snap_path.read_text(encoding="utf-8")) if snap_path.exists() else {"items": [], "releases": []}
    snap_items = {x["id"].lower(): x for x in snapshot.get("items", [])}
    releases_by_id = {r["id"].lower(): r for r in snapshot.get("releases", [])}
    burst_idx = load_burst_index()
    meta_idx = load_meta_index()

    catalog_lines = [line.strip() for line in (ROOT / "catalog.txt").read_text(encoding="utf-8").splitlines() if line.strip()]
    foundations: list[dict[str, Any]] = []
    radar_seeds: list[dict[str, Any]] = []
    seen_radar: set[str] = set()

    for line in catalog_lines:
        repo_id, title, _old_cat, _old_hw, summary, tip, keywords = line.split("|")
        key = repo_id.lower()
        snap = snap_items.get(key, {})
        meta = meta_idx.get(key) or burst_idx.get(key) or {}
        rel_raw = releases_by_id.get(key)
        release = {"tag": rel_raw["tag"], "date": rel_raw["date"], "url": rel_raw["url"]} if rel_raw else None

        stars = int(snap.get("stars") or meta.get("stargazers_count") or 0)
        pushed = (snap.get("date") or (meta.get("pushed_at") or "")[:10] or "2026-12-01")
        language = snap.get("language") or meta.get("language") or "—"
        orig_desc = (meta.get("description") or "").strip() or summary
        topics = meta.get("topics") or keywords.split()

        if repo_id in FOUNDATION_SPECS:
            spec = FOUNDATION_SPECS[repo_id]
            foundations.append({
                "id": repo_id,
                "title": title,
                "group": spec["group"],
                "cat": spec["cat"],
                "hw": spec["hw"],
                "run_mode": spec["run_mode"],
                "hw_req": spec["hw_req"],
                "one_liner": spec["one_liner"],
                "summary": summary,
                "highlights": spec["highlights"],
                "tip": tip,
                "editor_note": "",
                "original_desc": orig_desc,
                "vibe_coding": bool(spec.get("vibe_coding", False)),
                "featured": False,
                "curation_badge": "editor_pick",
                "source": "manual",
                "stars": stars,
                "created": (meta.get("created_at") or "")[:10] or spec["created"],
                "pushed": pushed,
                "language": language,
                "license": (meta.get("license") if isinstance(meta.get("license"), str) else (meta.get("license") or {}).get("spdx_id")) or spec["license"],
                "topics": topics[:10],
                "release": release,
            })
        elif repo_id in CATALOG_RADAR_SPECS:
            spec = CATALOG_RADAR_SPECS[repo_id]
            seen_radar.add(key)
            radar_seeds.append({
                "id": repo_id,
                "title": title,
                "cat": spec["cat"],
                "hw": spec["hw"],
                "run_mode": spec["run_mode"],
                "hw_req": spec["hw_req"],
                "one_liner": spec["one_liner"],
                "summary": summary,
                "highlights": spec["highlights"],
                "tip": tip,
                "editor_note": "",
                "original_desc": orig_desc,
                "vibe_coding": bool(spec.get("vibe_coding", False)),
                "featured": bool(spec.get("featured", False)),
                "curation_badge": spec.get("curation_badge", "editor_pick"),
                "source": "manual",
                "quality_score": 8,
                "stars": stars,
                "created": (meta.get("created_at") or "")[:10] or spec["created"],
                "pushed": pushed,
                "language": language,
                "license": (meta.get("license") if isinstance(meta.get("license"), str) else (meta.get("license") or {}).get("spdx_id")) or spec["license"],
                "topics": topics[:10],
                "release": release,
            })
        else:
            raise ValueError(f"Unclassified catalog.txt repo: {repo_id}")

    # Absorb highlights.txt (17 hand-written entries)
    hl_path = ROOT / "highlights.txt"
    if hl_path.exists():
        for line in hl_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            repo_id, _old_cat, _old_hw, summary = line.strip().split("|")
            key = repo_id.lower()
            if key in seen_radar or repo_id in FOUNDATION_SPECS:
                continue
            spec = HIGHLIGHTS_SPECS.get(repo_id)
            if not spec:
                raise ValueError(f"Unclassified highlights.txt repo: {repo_id}")
            meta = burst_idx.get(key) or meta_idx.get(key) or {}
            seen_radar.add(key)
            lic = meta.get("license")
            if isinstance(lic, dict):
                lic = lic.get("spdx_id")
            if not lic or lic == "NOASSERTION":
                lic = "未注明"
            radar_seeds.append({
                "id": meta.get("full_name") or repo_id,
                "title": spec["title"],
                "cat": spec["cat"],
                "hw": spec["hw"],
                "run_mode": spec["run_mode"],
                "hw_req": spec["hw_req"],
                "one_liner": spec["one_liner"],
                "summary": summary,
                "highlights": spec["highlights"],
                "tip": spec["tip"],
                "editor_note": "",
                "original_desc": (meta.get("description") or "").strip() or summary,
                "vibe_coding": bool(spec.get("vibe_coding", False)),
                "featured": bool(spec.get("featured", False)),
                "curation_badge": spec.get("curation_badge", "editor_pick"),
                "source": "manual",
                "quality_score": 8,
                "stars": int(meta.get("stargazers_count") or 0),
                "created": (meta.get("created_at") or "")[:10] or "2026-12-01",
                "pushed": (meta.get("pushed_at") or "")[:10] or "2026-12-20",
                "language": meta.get("language") or "—",
                "license": lic,
                "topics": (meta.get("topics") or [])[:10],
                "release": None,
            })

    (DATA_DIR / "curated_foundations.json").write_text(
        json.dumps(foundations, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (DATA_DIR / "curated_radar_seed.json").write_text(
        json.dumps(radar_seeds, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Migrated {len(foundations)} foundations and {len(radar_seeds)} radar seed items.")


if __name__ == "__main__":
    main()
