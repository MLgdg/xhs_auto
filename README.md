# 小红书自动发帖工具

一个**完全独立**的 Python 网页应用，输入一个主题 → AI 生成 20 条小红书风格干货图文 → 按设定频率自动发布。

## 功能

- 🤖 **AI 内容生成**：输入主题，大模型扩展 20 个知识点，每条 ~300 字（标题党 + 干货 + 生活化故事，无 AI 味）
- 🖼️ **自动配图**：用 PIL 把标题/正文渲染成小红书风格的图文卡片（封面 + 正文）
- ⏰ **定时发帖**：在网页上设置发帖间隔（分钟），后台线程自动轮发
- 🌐 **浏览器常驻**：发完帖不关浏览器，保持登录态，下次复用
- 🔐 **扫码登录**：浏览器弹窗扫码，cookie 自动保存

## 项目结构

```
xhs_auto_post/
├── app.py               # Flask 后端入口
├── config.py            # 全局配置（.env 加载）
├── llm_generator.py     # LLM 内容生成
├── image_render.py      # 图文卡片渲染（PIL）
├── xhs_publisher.py     # 发帖封装（常驻浏览器）
├── scheduler.py         # 队列管理 + 后台调度
├── templates/index.html # 前端页面
├── vendor/              # 内置依赖（无需外部项目）
│   ├── xhs_uploader.py  # 精简版小红书上传器
│   ├── utils.py          # 日志 / stealth 注入 / 图片校验
│   └── stealth.min.js    # 反爬检测脚本
├── data/                # 运行时数据（cookie、队列、状态）
├── fonts/               # 中文字体（可选）
├── requirements.txt
└── .env.example
```

## 快速开始

### 1. 安装依赖

```bash
cd xhs_auto_post
pip install -r requirements.txt
```

安装浏览器驱动：

```bash
python -m patchright install chromium
```

### 2. 配置

```bash
cp .env.example .env
# 编辑 .env，填入 LLM_API_KEY（DashScope 通义千问 API Key）
```

获取 DashScope API Key：<https://dashscope.console.aliyun.com/apiKey>

想换其他 OpenAI 兼容模型，改 `LLM_BASE_URL` 和 `LLM_MODEL` 即可。

### 3. 准备中文字体（可选）

macOS 自动使用系统 PingFang，无需额外操作。其他系统把任意 `.ttf` 中文字体放到 `fonts/` 下。

### 4. 启动

```bash
python app.py
```

浏览器访问 **http://127.0.0.1:5500**

### 5. 使用流程

1. 点击 **登录小红书（扫码）** → 弹出浏览器扫码登录
2. 填写主题（如 "心理学冷知识"），点击 **AI 生成** → 等待几十秒
3. 设置发帖间隔（如 60 分钟），点击 **开始**

## 注意事项

- 程序在本机跑，需要图形界面（弹浏览器扫码 + 发帖）
- 小红书有风控，建议间隔 ≥ 30 分钟
- 默认 `HEADLESS=false` 方便观察，稳定后可改 true
- 发完帖浏览器保持打开状态，不会关闭，持续保持登录态
- Cookie 和队列数据保存在 `data/` 目录下，重启不丢失
