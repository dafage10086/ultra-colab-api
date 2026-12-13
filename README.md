# 🚀 Ultra Colab API — 一键把 Google AI Ultra 官方送的算力变成 OpenAI `/v1` 接口

> ⭐ **重要前提：本工具专为 Google AI Ultra 官方订阅用户设计！**  
> 你的 Google AI Ultra 订阅里，官方明确赠送了 **Colab 旗舰 GPU（A100 80GB）算力单元** 和 **30 TB Google Drive 云盘空间**。  
> 本开源项目帮你一键接通自己的 Drive 与 Colab，把原本放着吃灰的官方算力直接变成标准 **OpenAI `/v1` 生图 / 生视频 / 对话 API**，填进任何软件即刻可用！

---

## ✨ 为什么用它？（大白话版）

- **完全合规、用你自己的官方权益**：不破解、不绕过限制，100% 本地运行，直接调度你本人 Google AI Ultra 账号里的官方算力与云盘。
- **自动检测 Ultra 资格**：登录 Google 后自动核验云盘容量（30 TB）与 A100 显卡配额，省去新手折腾报错。
- **零命令行、3 步点鼠标上手**：
  1. 双击 **`一键启动.bat`**（或直接下载 Releases 里的绿色单文件 `UltraColabAPI.exe`）；
  2. 在自动弹出的网页里点 **「连接 Google Ultra 账号」**；
  3. 点 **「一键启动官方 A100 算力」** → 点 **「复制 Base URL」** 和 **「复制 API Key」** 直接用！
- **标准 OpenAI 协议全家桶**：
  - 🎨 **生图**：`POST /v1/images/generations`（`flux-3-fast` / `flux-3-pro`）
  - 🎬 **生视频**：`POST /v1/videos` + `GET /v1/videos/{id}`（`minimax-h3-video`，支持 5~15 秒）
  - 💬 **对话**：`POST /v1/chat/completions`（`qwen-ultra-chat`）
- **贴心省算力**：界面顶部常驻 **「⏹ 不用时点我关机」**，用完一键释放 Colab 实例，不白扣官方算力单元（CU）。

---

## 📥 极速安装（选最方便你的一种）

### 方式一：Windows 小白一键启动（推荐）
1. 下载本项目压缩包并解压（或直接去 **Releases** 下载免安装绿色版 `UltraColabAPI.exe`）。
2. 双击目录里的 **`一键启动.bat`**（首次运行会自动建好独立环境，约 30 秒）。
3. 浏览器会自动打开控制台：`http://127.0.0.1:8790`

### 方式二：macOS / Linux
```bash
chmod +x start.sh
./start.sh
```

### 方式三：Docker 一行启动
```bash
docker compose up -d
```

---

## 🔌 怎么填进 Cherry Studio / ChatBox / 漫剧软件 / New API？

打开任意支持 OpenAI 格式的客户端，直接填入控制台第 3 步生成的两项信息即可：

| 配置项 | 填写内容 |
| :--- | :--- |
| **Base URL（接口地址）** | `http://127.0.0.1:8790/v1` |
| **API Key** | 控制台自动生成的 `sk-ultra-...` |
| **生图模型名** | `flux-3-fast`（极速 8 步）或 `flux-3-pro`（电影级 28 步） |
| **视频模型名** | `minimax-h3-video`（支持 `seconds: 5 ~ 15`） |
| **对话模型名** | `qwen-ultra-chat` |

---

## 🛠️ 开发者：一键打包成 Windows 绿色单文件 `.exe`

如果你想把本项目打包成免安装 `.exe` 发给客户直接双击用：

```bash
pip install pyinstaller -r requirements.txt
python scripts/build_windows_exe.py
```

产物在 `dist/UltraColabAPI.exe`，无需安装 Python，发给客户双击即开！

---

## ⚙️ 可选配置（品牌名与非 Ultra 引导入口）

复制 `config.example.json` 为 `config.json`（已加入 `.gitignore`，不会泄露你的私人信息），可自定义控制台标题、端口，以及当检测到访客不是 Ultra 账号时展示的云端托管 API 引导链接：

```json
{
  "host": "127.0.0.1",
  "port": 8790,
  "brand": {
    "app_title": "Ultra Colab API · 官方算力一键转接口",
    "fallback_api_label": "没有 Ultra 账号？点此使用免配置云端 API",
    "fallback_api_url": "https://your-api-site.example.com"
  }
}
```

---

## ❓ 常见问题

1. **普通免费 Google 账号能用吗？**  
   不能。普通免费账号只有 15 GB 云盘且没有 A100 旗舰显卡配额，放不下 20 GB+ 的生图/视频大模型。本工具**仅限 Google AI Ultra 官方订阅用户**使用。
2. **提示“无法访问 Google”怎么办？**  
   请先开启本机代理并打开“系统代理 / TUN 模式”，刷新页面看到右上角变成绿色的 `🌐 Google 连通` 即可。
3. **会泄露我的 Google 账号或 API Key 吗？**  
   不会。所有 OAuth 令牌和本地 API Key 仅保存在你电脑本地的 `data/` 目录中，代码 100% 开源可审计。

---

## 📄 开源协议

本项目基于 [MIT License](./LICENSE) 开源，欢迎 Star、Fork 与二次开发！
