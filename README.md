# nekodrop-store

[插件应用开发文档 / Native app guide](DEVELOPERS.md) · [Rust 示例 / Checklist](examples/checklist)

The official module store of [nekodrop](https://github.com/zheznanohana/nekodrop). nekodrop shows it in **Settings → Store**; every module here was reviewed by the maintainer before it was listed. How to write a module: [MODULE-GUIDE.md](https://github.com/zheznanohana/nekodrop/blob/main/docs/MODULE-GUIDE.md).

nekodrop 的官方模块商店，显示在 nekodrop 的「设置 → 商店」里。这里的每个模块都经过维护者审核才上架。怎么写模块见 [MODULE-GUIDE.md](https://github.com/zheznanohana/nekodrop/blob/main/docs/MODULE-GUIDE.md)。

## Submitting a module / 提交模块

> Since nekodrop **v3.0.8**, nekodrop no longer ships a Python runtime: modules must use a **native `.exe` entry** (`"entry": { "type": "exe", "program": "….exe" }`) and manifest `"api": 2` or `"api": 3`. Python script plugins are no longer accepted.
>
> 从 nekodrop **v3.0.8** 起不再内置 Python 运行环境：模块必须使用**原生 `.exe` 入口**（`"entry": { "type": "exe", "program": "….exe" }`）和 `"api": 2` 或 `3` 清单，不再接受 Python 脚本插件。

1. **Mapping / 映射** *(recommended for compiled `.exe` modules / 推荐用于编译好的 `.exe` 模块)*: keep the module in your own repository (`plugin.json` at its root, `.nekoplugin` in a GitHub Release) and add `mappings/<id>.json`: / 模块留在你自己的仓库（根目录放 `plugin.json`，Release 里放 `.nekoplugin`），新增 `mappings/<id>.json`：

   ```json
   { "repo": "you/your-module", "tag": "v1.0.0", "asset": "com.you.module-1.0.0.nekoplugin", "sha256": "…" }
   ```

   Each new version is a new pull request. / 每个新版本再提一次 PR。
2. **Package folder / 模块目录**: a pull request adding `plugins/<id>/` (the module folder with `plugin.json` and the `.exe` at its root; include a link to the source repository in the PR for review). / 提 PR，新增 `plugins/<id>/`（根目录放 `plugin.json` 和入口 `.exe`，并在 PR 里附上源码仓库地址以便审核）。
3. **From the app / 从 App 上传**: nekodrop → Settings → Store → **Submit to the store…**. It checks and packs the module, opens the submission form here, and opens Explorer at the file to drop in. A pull request is made from it automatically. / 「设置 → 商店 → 上传到商店…」会自动检查并打包模块，打开这里的提交表单，把文件拖进去即可自动生成 PR。

## Submitting a theme / 提交主题

Send a pull request adding `themes/<id>/`:

| File | |
| --- | --- |
| `<id>.nekotheme` | One JSON file, or a ZIP with `theme.json`, `assets/` and `fonts/`. `id` matches the folder and is not a built-in one. `author` is required, and `version` too for `schemaVersion` 3. |
| `preview.png` (or `.jpg` / `.webp`) | At most 2 MB. Show the light and the dark look side by side when the theme has both. |
| `README.md` | Optional: a short description and the oldest nekodrop version it needs. |

Limits: 256 KB for JSON, 4 MB for a picture, 12 MB for a font, 16 MB for the pack. The [theme guide](https://github.com/zheznanohana/nekodrop/blob/main/docs/wiki/Theme-Guide-en.md) lists every field; [`themes/pixel-pop`](themes/pixel-pop) is a complete example in one JSON file. Shapes, icons, art, radar and motion need nekodrop v3.6.10 or later; older versions use only the colours, corner radii and layout.

Before sending, run `nekodrop.exe --validate-theme <id>.nekotheme` and look at it with `nekodrop.exe --demo --theme=<id>.nekotheme`, also with `--dark`. Use only art and fonts you may redistribute. To publish a new version, raise `version` and replace the file.

The current client reads `theme.json`. `styles.xaml` (old WPF client) and `styles.css` (v3, retired WebView builds) are still accepted for older versions and ignored by the current one.

提 PR 新增 `themes/<id>/`：

| 文件 | |
| --- | --- |
| `<id>.nekotheme` | 单个 JSON，或包含 `theme.json`、`assets/`、`fonts/` 的 ZIP。`id` 与文件夹同名，不能和内置主题重名。必须写 `author`；`schemaVersion` 为 3 时还要写 `version`。 |
| `preview.png`（或 `.jpg` / `.webp`） | 不超过 2 MB。主题有深浅两套时，把两套并排放在一张图里。 |
| `README.md` | 可选：一段简介，写明最低需要哪个版本的 nekodrop。 |

大小限制：JSON 256 KB，单张图 4 MB，单个字体 12 MB，整包 16 MB。全部字段见[主题制作指南](https://github.com/zheznanohana/nekodrop/blob/main/docs/wiki/Theme-Guide.md)，[`themes/pixel-pop`](themes/pixel-pop) 是一个只用单个 JSON 的完整例子。形状、图标、图片、雷达和动画需要 nekodrop v3.6.10 或更新版本，更旧的版本只用到配色、圆角和布局。

提交前运行 `nekodrop.exe --validate-theme <id>.nekotheme`，再用 `nekodrop.exe --demo --theme=<id>.nekotheme` 看效果，加 `--dark` 看深色。只用你有权分发的图片和字体。发新版时调高 `version` 并替换文件。

现在的客户端只读 `theme.json`。`styles.xaml`（旧版 WPF）和 `styles.css`（v3，已停用的 WebView 版）仍然接受，供旧版本使用，新客户端会忽略。

## Adapter experiments / 网卡实验包

**nekodrop v3.4.1 Preview** · [JSON Schema](tools/nekoexp.schema.json) · [开发说明](https://github.com/zheznanohana/nekodrop/wiki/Experiments)

1. 新增 `experiments/<id>/<id>.nekoexp`，UTF-8 JSON，最大 32 KiB。目录名与包 ID 一致，使用小写字母、数字、短横线或下划线，以字母或数字开头。用点分版本号，如 `1.0.0`。
2. `hardware` 列出适用的 PCI 或 USB 硬件 ID。每个 `features` 项写明名称、说明、开启和关闭的动作。两个动作使用同一组键，按设备能力组合网卡选项、信道、缓冲区和通道数。
3. 在 **商店 → 从文件安装** 本地试用，到 **网卡与高级 → 实验性功能** 验证开关与还原。运行 `python tools/store.py validate` 并提交 PR，附网卡型号、测试条件、前后结果及恢复步骤。

合并后，发布工作流将下载地址、字节数、硬件 ID 和 SHA-256 写入签名索引的 `experiments` 数组。更新时修改版本号并再次提交 PR。

Submit a pull request adding `experiments/<id>/<id>.nekoexp` (UTF-8 JSON, 32 KiB maximum). Match the folder ID and use a dotted version. List exact PCI or USB hardware IDs and define paired on/off actions for each feature. Test both states using **Store → Install from file** and **Card & advanced → Experimental**. Include the hardware, test conditions, before/after results and restore steps. Run `python tools/store.py validate`. Publication adds the hardware IDs, SHA-256, size and download URL to the signed index.

## Review / 审核

Before merging, the maintainer reads the module: what it runs, the permissions it asks for and why, and where it sends data (include a link to your source code and build steps for compiled `.exe` binaries). Modules must use manifest `"api": 2` or `"api": 3` (`"api": 3` requires `"minNekodrop": "3.0.0"` or later and may also use `"kind": "integration"`, `capabilities`, and `service-state` / `send-urls` / `network-events`), must use `"entry": { "type": "exe", "program": "….exe" }` (Python script modules are rejected), may not use `org.nekodrop.` ids, and must name a publisher. A theme may contain only `theme.json`, a sandboxed `styles.xaml`, restricted `styles.css` (v3 only), images in `assets/` and fonts in `fonts/` — no scripts or programs; `author` is required and the id must not be a built-in one. `tools/store.py validate` runs on every pull request.

合并前维护者会看：它运行什么、申请了哪些权限和原因、数据发到哪里（编译后的 `.exe` 请附上源码仓库和构建说明以便核对）。模块必须是 `"api": 2` 或 `"api": 3`（`"api": 3` 需设置 `"minNekodrop": "3.0.0"` 或更高，支持 `"kind": "integration"`、`capabilities` 以及 `service-state` / `send-urls` / `network-events`），必须使用原生 `.exe` 入口（`"entry": { "type": "exe", "program": "….exe" }`，拒绝 Python 脚本模块），不能用 `org.nekodrop.` 开头的 id，必须写发布者。主题只能包含 `theme.json`、受沙盒限制的 `styles.xaml`、受限的 `styles.css`（仅 v3）、`assets/` 里的图片和 `fonts/` 里的字体，不能带脚本或程序；必须写 `author`，id 不能和内置主题重名。每个 PR 都会自动跑 `tools/store.py validate`。

## How the list is trusted / 目录怎么保证可信

After a merge, CI packs each module (published as a release `<id>-<version>`), pins its SHA-256 in `index.json` and signs `index.json` (`index.json.sig`, ECDSA P-256). nekodrop has the public key built in and ignores a list whose signature does not check, so mirrors can carry the files but cannot change them.

合并后 CI 打包每个模块（发布为 `<id>-<version>` 的 Release），把 SHA-256 写进 `index.json` 并签名。nekodrop 内置公钥，签名不对的目录直接忽略，所以镜像只能转发，改不了内容。

## Key rotation / 换密钥

nekodrop trusts two keys: the CI key (secret `STORE_SIGNING_KEY`) and an offline backup that never goes into CI. If the CI key is lost or leaked, sign `index.json` with the backup by hand (`openssl dgst -sha256 -sign backup.pem index.json | base64 -w0`), commit it as `index.json.sig`, and release a nekodrop that trusts a new pair. `index.json.sig` may hold one signature per line during the change.

nekodrop 信任两把密钥：CI 用的（secret `STORE_SIGNING_KEY`）和一把从不进 CI 的离线备用钥。CI 密钥丢失或泄露时，用备用钥手动签 `index.json`，再发一个信任新密钥对的 nekodrop。换钥期间 `index.json.sig` 可以每行一个签名。

## Maintainer setup / 维护者设置

- Secret `STORE_SIGNING_KEY`: the ECDSA P-256 private key (PEM) whose public key is in nekodrop's `ServiceProtocol` (`OFFICIAL_STORE_PUBLIC_KEYS` / `StoreCatalog.cs`).
- Settings → Actions → General: allow GitHub Actions to create pull requests (for app submissions).
- Labels: `submission`.
