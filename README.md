# 🚀 免费领取官方 80GB~96GB 顶级显卡算力 · 一键转 OpenAI 接口

> **直说重点，不绕弯子：**
> 1. **这是干嘛的**：把 Google AI Ultra 官方明确送的 **80GB~96GB 顶级显卡（A100 / G4）+ 30TB 云盘**，全自动配好 **Colab + ComfyUI + FLUX3 / MiniMax H3 模型**，直接变成你本地的 **OpenAI `/v1` 接口**（画图 / 15 秒视频 / 对话全都能直接调）。
> 2. **为什么用这个**：自己手动搭 Colab + ComfyUI + 找免登模型源 + 接接口动辄折腾一整天；用本工具，点一下自动装完直接吐出接口地址和 API Key。
> 3. **算力收购 / 出售 & 互助群（QQ 群：`950916664`）**：
>    - 💰 **手上有闲置 Ultra 算力用不完**：群里支持 **低价收购 / 对接出售你的算力**，别让官方送的算力白白过期浪费；
>    - ⚡ **没有 Ultra 账号 / 不想自己配环境**：群里可直接 **低价买现成算力或成品 API**，也能交流怎么拿号、拿现成绿色安装包。

<p align="center">
  <img src="./assets/qq-group-qr.png" alt="AI交流群 QQ群号 950916664" width="240" />
</p>

---

## 📥 怎么下载安装？（注意别下错！）

> ⚠️ **注意**：不要点右上角绿色 `Code → Download ZIP`（那是纯源码，需要自己装 Python）。  
> **普通用户请直接下载免安装绿色版：**

1. 点击右侧 **[Releases 页面](https://github.com/dafage10086/ultra-colab-api/releases)** → 下载最新版的 **`UltraColabAPI-Windows-x64.zip`**（或直接下 **`UltraColabAPI.exe`**）。
2. 解压后**双击 `UltraColabAPI.exe`**，浏览器自动弹出中文操作页面（`http://127.0.0.1:8790`）。

*(如果你是开发者想跑源码：下载源码后 Windows 双击 `一键启动.bat`，Mac/Linux 跑 `./start.sh`，Docker 跑 `docker compose up -d`。)*

---

## ⚡ 上手实操（就 4 步，不藏着掖着）

1. **开启系统代理**：确保右上角显示 `🌐 Google 连通`。
2. **连接你的 Google AI Ultra 账号**：首次填入你自己的 Google OAuth Client ID（不会弄进群拿 1 分钟图文）→ 点 **「连接 Google Ultra 账号」** → 自动检测 30TB 云盘与旗舰显卡资格。
3. **一键部署 Colab + ComfyUI + 模型**：勾选你要用的 **高清画图（FLUX3） / 视频生成（MiniMax H3） / 对话** → 点 **「一键启动官方 A100 算力」**，工具自动领卡、自动装 ComfyUI、自动从公开免登源拉模型（首次等几分钟，以后复用云盘缓存秒开）。
4. **复制接口直接用**：点 **「复制 Base URL」** 和 **「复制 API Key」**，直接填进 Cherry Studio、ChatBox、漫剧软件或 New API：

| 填写项 | 内容 |
| :--- | :--- |
| **Base URL** | `http://127.0.0.1:8790/v1` |
| **API Key** | 页面自动生成的 `sk-ultra-...` |
| **生图模型** | `flux-3-fast`（极速 8 步）/ `flux-3-pro`（高清 28 步） |
| **视频模型** | `minimax-h3-video`（支持 5~15 秒） |
| **对话模型** | `qwen-ultra-chat` |

用完点顶部大红按钮 **「⏹ 不用时点我关机」**，立刻释放显卡，省官方算力！

---

## 🗑️ 反面教材：仓库里的宣传视频（最垃圾的视频，引以为戒）

- 视频文件：[assets/ultra_colab_douyin_promo.mp4](./assets/ultra_colab_douyin_promo.mp4)
- **说明**：这是全仓库**最垃圾的宣传视频**，特意留在仓库里当反面教材，**引以为戒**——做工具还是老老实实拼功能和体验，千万别拍这种纯 PPT 式的拉胯宣传视频。

---

## 📄 开源协议

基于 [MIT License](./LICENSE) 完全开源，所有账号令牌仅保存在你本机 `data/` 目录，欢迎点 **⭐ Star** 收藏！
