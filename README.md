# aplaybox-downloader

模之屋（[aplaybox.com](https://www.aplaybox.com) / PlayBox）模型搜索与下载命令行工具。

一个轻量、无第三方依赖（仅 Python 标准库）的下载器，支持**搜索、查看详情、自动点赞+收藏以满足下载规则、下载、自动解压并修正中文文件名乱码**。

> ⚠️ **免责声明**：本工具仅供下载你有权下载的内容。模之屋上的模型多为作者二次创作，请务必遵守各作品页面标注的 **Distribution rules**（是否允许商用 / 二次配布 / 修改 / 署名等），以及原始版权方（如 miHoYo 米哈游等）的相关条款。**禁止商用、禁止违规传播。** 因不当使用产生的一切后果由使用者自负。

## 特性

- 纯标准库，Python 3.8+ 直接运行，无需 `pip install`
- 搜索模型 / 动作 / 用户 / 文章
- 单个下载与按关键词批量下载
- 自动点赞 + 收藏以满足模之屋「下载交互规则」
- 下载后自动解压 zip，并修正 zip 中文名 GBK 乱码
- 支持从浏览器 cookie 文件里一键提取 `access_token`

## 安装

```bash
git clone https://github.com/<you>/aplaybox-downloader.git
cd aplaybox-downloader
# 无需安装依赖
python aplaybox_downloader.py --help
```

## 获取登录 Token

模之屋下载需要登录态。Token 存在浏览器 cookie 的 `access_token_cookie` 里。

### 方式 A：浏览器开发者工具（推荐）

1. 用浏览器登录 `https://www.aplaybox.com`
2. 按 `F12` → **Application / 应用** → **Cookies** → `https://www.aplaybox.com`
3. 找到 **`access_token_cookie`**，复制它的值（一长串 `eyJ...`）

### 方式 B：从网络请求头复制

`F12` → **Network / 网络** → 点任意 `api.aplaybox.com` 请求 → **Request Headers** →
复制 `Authorization: Bearer eyJ...` 中 `Bearer ` 后面的部分。

### 保存 Token

三种任选其一：

```bash
# 1) 命令行参数
python aplaybox_downloader.py --token "eyJ..." search 原神

# 2) 环境变量
export APLAYBOX_TOKEN="eyJ..."      # Windows PowerShell: $env:APLAYBOX_TOKEN="eyJ..."

# 3) 配置文件（推荐，自动读取）
mkdir -p ~/.config/aplaybox
echo "eyJ..." > ~/.config/aplaybox/token
```

也可用 `export` 子命令从 cookie JSON / curl 文件里自动提取：

```bash
python aplaybox_downloader.py export cookies.json --out ~/.config/aplaybox/token
```

## 用法

```bash
# 搜索模型（默认第 1 页 20 条）
python aplaybox_downloader.py search "原神"

# 搜索并指定页/条数/类型
python aplaybox_downloader.py search "崩坏" --type model --per-page 10 --page 2

# 查看某个作品详情（uuid 来自搜索结果）
python aplaybox_downloader.py info cMs81SDQ7TWN

# 下载单个作品到指定目录并解压（会自动点赞+收藏以满足规则）
python aplaybox_downloader.py download cMs81SDQ7TWN --out ./models --extract

# 按关键词批量下载前 5 个
python aplaybox_downloader.py batch "原神" --out ./models --limit 5 --extract

# 不想自动点赞收藏（你自己手动过规则）：
python aplaybox_downloader.py download <uuid> --no-like
```

## 关于「下载交互规则」

部分作品要求下载前先**点赞**和**收藏**。本工具默认会自动点赞 + 收藏来满足该规则（会真实改变你账号的点赞/收藏记录）。如不希望如此，加 `--no-like`，自行在网页上完成规则后再下载。

若作品需要**下载密码**，用 `--password` 传入。若触发**验证码 (TCaptcha)**，目前需在浏览器中手动过一次，工具暂不自动处理。

## 输出格式说明

模之屋上的原神/崩坏等模型常见为 **MMD（`.pmx`）** 或 `.fbx` 打包成 zip。

- `.pmx` 导入 Blender 需要安装 **`mmd_tools`** 插件（Blender → 偏好设置 → 插件 → 搜索 mmd_tools）。
- `.fbx` 可直接用 Blender 导入。

## 免责与合规

- 本仓库**不包含**任何模型资源，仅提供下载工具。
- 使用者需自行确保下载与使用行为符合：
  - 模之屋各作品的 Distribution rules；
  - 原版权方（miHoYo 等）的最终用户许可协议；
  - 你所在地区的法律法规。
- 作者不对任何因使用本工具导致的版权纠纷或损失负责。

## License

MIT License，详见 [LICENSE](LICENSE)。
